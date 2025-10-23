import pyautogui
import time
import pyperclip
import os
import glob
import re
import sys

# --- Configuration ---
# Timing parameters for reliability
pyautogui.PAUSE = 0.05       # Pause between individual key presses (e.g., Ctrl then L)
TAB_SWITCH_PAUSE = 0.7       # Longer pause after switching tabs (0.7 seconds)
COPY_PROCESS_PAUSE = 0.5     # Longer pause after Ctrl+C to ensure clipboard is updated
URL_SELECTION_PAUSE = 0.3    # Pause after Ctrl+L to ensure URL is selected

# Number of tabs to capture (Must be set to the EXACT number of open tabs)
num_tabs_to_capture = 90    # Updated to match your actual tab count

# Retry and timeout settings
MAX_RETRIES_PER_TAB = 3      # Maximum retries if URL capture fails
CLIPBOARD_TIMEOUT = 2.0      # Maximum time to wait for clipboard to update
STUCK_TAB_THRESHOLD = 3      # If same URL appears this many times, consider tab stuck
BLANK_TAB_INDICATORS = ['chrome://newtab/', 'about:blank', 'edge://newtab/', 'about:newtab']
AUTO_SKIP_STUCK_TABS = True  # Automatically skip tabs that appear stuck after max retries

# Set to track and store unique URLs
unique_urls = set()
previous_url = ""
stuck_count = 0
consecutive_same_url = 0
last_5_urls = []
refresh_attempted_tabs = set()  # Track which tabs we've already tried refreshing

# --- Function to Determine Unique Filename (urls_XXX.txt) ---
def get_unique_filename(base_name="urls"):
    # Find all existing files matching the pattern (e.g., urls_001.txt)
    existing_files = glob.glob(f'{base_name}_[0-9][0-9][0-9].txt')
    
    highest_num = 0
    
    # Check if files were found and extract the highest number
    if existing_files:
        for filename in existing_files:
            # Use regex to find the number part of the filename
            match = re.search(r'(\d+)\.txt$', filename)
            if match:
                current_num = int(match.group(1))
                if current_num > highest_num:
                    highest_num = current_num
    
    # Calculate the next number
    next_num = highest_num + 1
    
    # Format the number as a 3-digit string (e.g., 1 -> 001)
    new_filename = f'{base_name}_{next_num:03d}.txt'
    return new_filename

# --- Function to Force Focus Back to Browser Content ---
def force_browser_focus():
    """
    Forces focus back to the main browser content area, away from popups like Google Translate
    """
    try:
        # Method 1: Click on the page content area to steal focus back from popups
        screen_width, screen_height = pyautogui.size()
        # Click in the main content area (middle-left of screen, avoiding translate bar)
        pyautogui.click(screen_width // 3, screen_height // 2)
        time.sleep(0.2)
        
        # Method 2: Use F6 to cycle through browser elements until we get to address bar
        pyautogui.press('f6')
        time.sleep(0.2)
        
        # Method 3: Alt+D is another way to focus address bar (alternative to Ctrl+L)
        pyautogui.hotkey('alt', 'd')
        time.sleep(0.2)
        
    except Exception:
        pass  # Ignore errors during focus management

# --- Function to Handle Browser Popups ---
def dismiss_popups():
    """
    Attempts to dismiss common browser popups that might interfere
    """
    try:
        # First, try to move focus away from translate elements
        force_browser_focus()
        
        # ESC key dismisses most popups/dialogs  
        pyautogui.press('escape')
        time.sleep(0.2)
        
        # Additional ESC in case first one didn't work
        pyautogui.press('escape')
        time.sleep(0.2)
        
    except Exception:
        pass  # Ignore errors during popup dismissal

# --- Function to Safely Get Clipboard Content ---
def get_clipboard_with_timeout(timeout=CLIPBOARD_TIMEOUT):
    """
    Attempts to get clipboard content with timeout and validation
    Returns the URL if valid, None if invalid or timeout
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            content = pyperclip.paste().strip()
            # Check if content looks like a URL or is at least not empty
            if content and len(content) > 0:
                # Basic validation - should contain common URL patterns
                if any(pattern in content.lower() for pattern in ['http', 'www.', '.com', '.org', '.net', 'chrome://', 'file://']):
                    return content
                elif content.startswith(('chrome-extension://', 'edge://', 'about:')):
                    return content
                # For blank tabs, return the content even if it's just empty/new tab indicators
                elif any(indicator in content.lower() for indicator in BLANK_TAB_INDICATORS):
                    return content
                # If we got any text content (even if not URL-like), return it for analysis
                elif len(content) > 3:
                    return content
        except Exception as e:
            print(f"   └─ Clipboard read error: {e}")
        
        time.sleep(0.1)  # Small delay before retry
    
    return None

def is_blank_tab(url):
    """Check if the URL indicates a blank or new tab"""
    if not url:
        return True
    url_lower = url.lower()
    return any(indicator in url_lower for indicator in BLANK_TAB_INDICATORS)

def is_loading_tab(url):
    """Check if the tab appears to be still loading"""
    if not url:
        return True
    # Common indicators of loading tabs
    loading_indicators = ['data:text/html', 'about:blank', 'chrome://newtab']
    return any(indicator in url.lower() for indicator in loading_indicators)

def is_likely_popup_content(content):
    """Check if the clipboard content looks like popup/translate content rather than a URL"""
    if not content:
        return False
    
    content_lower = content.lower().strip()
    
    # FIRST: If it looks like a valid URL, it's probably NOT popup content
    # Check for URL patterns - if found, it's likely a real URL
    if any(pattern in content_lower for pattern in ['http://', 'https://', 'www.', 'chrome://', 'file://', 'ftp://']):
        # Even if it contains some translate words, if it's a URL structure, accept it
        return False
    
    # If it has common domain extensions, probably a URL
    if any(ext in content_lower for ext in ['.com', '.org', '.net', '.edu', '.gov', '.io', '.co', '.uk', '.de', '.fr', '.jp', '.cr']):
        # Additional check: make sure it's not just a domain name in translated text
        if content.count(' ') <= 1:  # URLs shouldn't have many spaces
            return False
    
    # NOW check for popup/translate content patterns (only for non-URL content)
    popup_indicators = [
        # English Google Translate indicators - FULL PHRASES ONLY (not single words)
        'translate this page',
        'select text to translate', 
        'google translate',
        'always translate',
        'never translate',
        'translated from',
        'detect language',
        'original text',
        'show original',
        'choose language',
        'auto-detect',
        # Portuguese (pt-PT) Google Translate indicators - FULL PHRASES ONLY
        'traduzir esta página',
        'traduzir esta pagina',
        'selecionar texto para traduzir',
        'google tradutor',
        'sempre traduzir',
        'nunca traduzir',
        'traduzido de',
        'detetar idioma',
        'detectar idioma',
        'texto original',
        'mostrar original',
        'escolher idioma',
        'deteção automática',
        'detecção automática',
        # Common non-URL error phrases
        'loading...',
        'please wait',
        'access denied',
        'not found',
        'click here',
        'learn more',
        'a carregar...',
        'aguarde',
        'acesso negado',
        'não encontrado',
        'nao encontrado',
        'clique aqui',
        'saber mais',
        # Common translate popup button text (very specific)
        'got it',
        'compreendi',
        'dispensar'
    ]
    
    # If content contains specific popup phrases, it's likely popup content
    if any(indicator in content_lower for indicator in popup_indicators):
        return True
    
    # If content is very short (less than 8 chars) and doesn't look like a URL, might be popup button
    if len(content) < 8 and not any(pattern in content_lower for pattern in ['http', '.com', '.org', '.net']):
        return True
    
    # If content is very long (over 500 chars), might be translated text
    if len(content) > 500:
        return True
    
    # If content contains many spaces and no URL indicators, likely translated text
    if content.count(' ') > 5 and not any(pattern in content_lower for pattern in ['http', '.com', '.org', '.net', 'www.']):
        return True
    
    return False

def handle_stuck_tab_recovery(tab_number):
    """Enhanced recovery methods for stuck tabs"""
    print(f"   └─ 🔄 Attempting stuck tab recovery for tab {tab_number}...")
    
    # Method 0: Dismiss any popups first
    dismiss_popups()
    
    # Method 1: Try refreshing the current tab
    pyautogui.press('f5')
    time.sleep(2.0)
    
    # Method 2: Try alternative tab switching
    pyautogui.hotkey('ctrl', 'pagedown')
    time.sleep(1.0)
    
    # Method 3: Try clicking the tab area (approximate)
    try:
        # Click somewhere in the tab bar area (this is approximate - adjust for your screen)
        pyautogui.click(200 + (tab_number * 50), 50)  # Rough tab position
        time.sleep(1.0)
    except:
        pass
    
    # Method 4: Dismiss popups again and force address bar focus
    dismiss_popups()
    pyautogui.hotkey('ctrl', 'l')
    time.sleep(0.5)

# --- Function to Check if URL Selection is Visible ---
def verify_url_selection():
    """
    Takes a screenshot and checks if there's likely a URL selection (blue highlight)
    This is a basic heuristic - you might need to adjust based on your browser theme
    """
    try:
        # Take a screenshot of the address bar area (approximate location)
        # This is a simplified check - in practice, you might want to be more specific
        screenshot = pyautogui.screenshot(region=(100, 0, 800, 100))  # Top area of screen
        
        # Convert to RGB and check for blue-ish colors (typical selection highlight)
        pixels = list(screenshot.getdata())
        blue_pixels = sum(1 for r, g, b in pixels if b > r + 30 and b > g + 30)
        
        # If we find a reasonable number of blue pixels, assume selection is active
        return blue_pixels > 50
    except Exception:
        # If screenshot fails, assume selection is there (fallback)
        return True

# --- Function to Detect Empty/New Tab Using Screenshot ---
def detect_empty_tab_visually():
    """
    Takes a screenshot and analyzes it to detect if this is an empty/new tab
    Looks for common visual indicators of new tabs
    """    
    try:
        # Take a screenshot of the main browser content area
        screen_width, screen_height = pyautogui.size()
        
        # Capture the center area of the browser window (where content would be)
        screenshot = pyautogui.screenshot(region=(
            screen_width // 4,      # Left: 1/4 from left edge
            screen_height // 4,     # Top: 1/4 from top (below address bar)
            screen_width // 2,      # Width: middle half of screen  
            screen_height // 2      # Height: middle half of screen
        ))
        
        pixels = list(screenshot.getdata())
        total_pixels = len(pixels)
        
        if total_pixels == 0:
            return False
        
        # Count white/light colored pixels (common in empty tabs)
        white_pixels = sum(1 for r, g, b in pixels if r > 240 and g > 240 and b > 240)
        light_pixels = sum(1 for r, g, b in pixels if r > 220 and g > 220 and b > 220)
        
        # Calculate percentages
        white_percentage = (white_pixels / total_pixels) * 100
        light_percentage = (light_pixels / total_pixels) * 100
        
        # If majority of the screen is white/light colored, likely an empty tab
        if white_percentage > 60 or light_percentage > 75:
            return True
            
        # Additional check: look for very uniform colors (typical of new tab pages)
        # Count the most common color
        color_counts = {}
        for r, g, b in pixels[:1000]:  # Sample first 1000 pixels for speed
            color = (r//10*10, g//10*10, b//10*10)  # Group similar colors
            color_counts[color] = color_counts.get(color, 0) + 1
        
        if color_counts:
            max_color_count = max(color_counts.values())
            uniformity_percentage = (max_color_count / min(1000, total_pixels)) * 100
            
            # If screen is very uniform (>70% same color), likely empty
            if uniformity_percentage > 70:
                return True
        
        return False
        
    except Exception as e:
        # If screenshot analysis fails, return False (assume not empty)
        print(f"   └─ 📸 Screenshot analysis error: {e}")
        return False

# --- Function to Attempt URL Capture with Retries ---
def capture_url_with_retries(tab_number, max_retries=MAX_RETRIES_PER_TAB):
    """
    Attempts to capture URL from current tab with multiple retry strategies
    """
    global previous_url, stuck_count, consecutive_same_url, last_5_urls
    
    for attempt in range(max_retries):
        print(f"   └─ Attempt {attempt + 1}/{max_retries} for tab {tab_number}")
        
        # First, check if this is visually an empty tab (before trying to copy)
        if attempt == 0:  # Only check on first attempt to save time
            print(f"   └─ 📸 Checking if tab appears empty...")
            if detect_empty_tab_visually():
                print(f"   └─ 📄 Visual detection: Tab {tab_number} appears to be empty/new")
                empty_tab_url = "about:blank"  # Standard placeholder
                previous_url = empty_tab_url
                return empty_tab_url
        
        # Ensure browser has proper focus (especially important for translate popups)
        if attempt > 0:  # Only do this on retry attempts
            print(f"   └─ 🚫 Refocusing browser away from popups...")
            force_browser_focus()
            dismiss_popups()
        
        # Strategy 1: Multiple methods to focus address bar (Google Translate steals focus)
        print(f"   └─ 🎯 Ensuring address bar focus...")
        
        # Method 1: Standard Ctrl+L
        pyautogui.hotkey('ctrl', 'l')
        time.sleep(URL_SELECTION_PAUSE)
        
        # Method 2: If that might have failed, try Alt+D (alternative address bar focus)
        pyautogui.hotkey('alt', 'd')
        time.sleep(URL_SELECTION_PAUSE)
        
        # Method 3: F6 cycles through browser elements, then Ctrl+L again
        pyautogui.press('f6')
        time.sleep(0.2)
        pyautogui.hotkey('ctrl', 'l')
        time.sleep(URL_SELECTION_PAUSE)
        
        # Verify URL selection is active
        if not verify_url_selection():
            print(f"   └─ No URL selection detected, forcing focus and trying again...")
            # Force focus back to browser content, then try address bar again
            force_browser_focus()
            
            # Try clicking roughly where address bar should be, then select all
            screen_width, screen_height = pyautogui.size()
            pyautogui.click(screen_width // 2, 60)  # Approximate address bar location
            time.sleep(0.3)
            pyautogui.hotkey('ctrl', 'a')
            time.sleep(0.2)
        
        # Copy the URL
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(COPY_PROCESS_PAUSE)
        
        # Get clipboard content with timeout
        current_url = get_clipboard_with_timeout()
        
        # Additional validation - check if we got something that looks like translated text or popup content
        if current_url and is_likely_popup_content(current_url):
            print(f"   └─ 🚫 Got translate/popup content instead of URL: '{current_url[:50]}...'")
            print(f"   └─ 🔄 Refocusing and retrying...")
            force_browser_focus()
            dismiss_popups()
            time.sleep(0.5)
            continue
        
        if current_url:
            # Track last 5 URLs to detect patterns
            last_5_urls.append(current_url)
            if len(last_5_urls) > 5:
                last_5_urls.pop(0)
            
            # Check for blank or loading tabs
            if is_blank_tab(current_url):
                if tab_number not in refresh_attempted_tabs:
                    print(f"   └─ 📄 Detected blank tab {tab_number}, refreshing...")
                    refresh_attempted_tabs.add(tab_number)
                    dismiss_popups()  # Clear any popups before refresh
                    pyautogui.press('f5')
                    time.sleep(4.0)  # Wait longer for refresh
                    continue
                else:
                    print(f"   └─ 📄 Blank tab {tab_number} already refreshed, recording as blank...")
                    # Still capture blank tabs but mark them
                    previous_url = current_url
                    return current_url  # Return the blank tab URL so it gets recorded
            
            if is_loading_tab(current_url):
                print(f"   └─ ⏳ Tab appears to be loading, waiting...")
                time.sleep(2.0)
                continue
        else:
            # Handle case where clipboard is completely empty (new tab at end of list)
            print(f"   └─ 🆕 No clipboard content - likely empty new tab")
            if tab_number not in refresh_attempted_tabs:
                print(f"   └─ 🔄 Trying to refresh empty tab {tab_number}...")
                refresh_attempted_tabs.add(tab_number)
                dismiss_popups()
                pyautogui.press('f5')
                time.sleep(4.0)
                continue
            else:
                # If still no content after refresh, record as blank
                print(f"   └─ 📄 Tab {tab_number} appears to be permanently blank/new")
                empty_tab_url = "about:blank"  # Standard placeholder for empty tabs
                previous_url = empty_tab_url
                return empty_tab_url
        
        if current_url:
            
            if is_loading_tab(current_url):
                print(f"   └─ ⏳ Tab appears to be loading, waiting...")
                time.sleep(2.0)
                continue
            
            # Enhanced stuck detection - check if same URL appears multiple times in last 5
            same_url_count = last_5_urls.count(current_url)
            if same_url_count >= 3:
                print(f"   └─ ⚠️  Detected stuck pattern (URL appears {same_url_count}/5 times): {current_url[:50]}...")
                
                # Try refreshing first, but only once per tab
                if tab_number not in refresh_attempted_tabs:
                    print(f"   └─ 🔄 First time stuck on tab {tab_number}, trying refresh (F5)...")
                    refresh_attempted_tabs.add(tab_number)
                    pyautogui.press('f5')
                    time.sleep(4.0)  # Wait longer for page to fully reload
                    
                    # Clear the URL history after refresh to give it another chance
                    last_5_urls = []
                    consecutive_same_url = 0
                    continue
                else:
                    print(f"   └─ 🚫 Already tried refreshing tab {tab_number}, using recovery methods...")
                    handle_stuck_tab_recovery(tab_number)
                    continue
            
            # Check if we're stuck on the same tab as previous
            if current_url == previous_url:
                consecutive_same_url += 1
                if consecutive_same_url >= STUCK_TAB_THRESHOLD:
                    print(f"   └─ ⚠️  Detected stuck tab (same URL {consecutive_same_url} consecutive times)")
                    
                    # Try refreshing first, but only once per tab
                    if tab_number not in refresh_attempted_tabs:
                        print(f"   └─ 🔄 First time stuck on tab {tab_number}, trying refresh (F5)...")
                        refresh_attempted_tabs.add(tab_number)
                        pyautogui.press('f5')
                        time.sleep(4.0)  # Wait longer for page to fully reload
                        consecutive_same_url = 0
                        continue
                    else:
                        print(f"   └─ 🚫 Already tried refreshing tab {tab_number}, using recovery methods...")
                        handle_stuck_tab_recovery(tab_number)
                        consecutive_same_url = 0
                        continue
            else:
                consecutive_same_url = 0
            
            previous_url = current_url
            return current_url
        else:
            print(f"   └─ Failed to get valid URL, retrying...")
            # Try refreshing if we can't get URL
            if attempt == max_retries - 1:  # Last attempt
                print(f"   └─ 🔄 Final attempt: refreshing tab...")
                pyautogui.press('f5')
                time.sleep(3.0)
            else:
                time.sleep(0.5)  # Brief pause before retry
    
    return None

# --- Main Execution ---
try:
    unique_filename = get_unique_filename()

    print("--- Enhanced Automated URL Capture Script ---")
    print(f"Output file will be: {unique_filename}")
    print(f"Target tabs: {num_tabs_to_capture}")
    print(f"Max retries per tab: {MAX_RETRIES_PER_TAB}")
    print("🔧 Enhanced Features:")
    print("  • URL presence detection")
    print("  • Advanced stuck tab detection and recovery")
    print("  • Smart refresh-first strategy for stuck/blank tabs")
    print("  • Multiple retry strategies")
    print("  • Improved clipboard handling")
    print("  • Auto-skip problematic tabs")
    print("  • Enhanced tab switching verification")
    print("\n📋 Instructions:")
    print("1. Ensure the browser window is active (frontmost)")
    print("2. Start on the first tab you want to capture")
    print("3. Script will start in 8 seconds...")
    print("\n⚠️  Press Ctrl+C to stop the script at any time")
    
    for countdown in range(8, 0, -1):
        print(f"\rStarting in {countdown}...", end="", flush=True)
        time.sleep(1)
    print("\n\n🚀 Starting capture process...\n")

    failed_tabs = []
    processed_tabs = 0

    # --- Enhanced Automation Loop ---
    for i in range(num_tabs_to_capture):
        current_tab = i + 1
        print(f"📑 Processing tab {current_tab}/{num_tabs_to_capture}...")
        
        # Attempt to capture URL with retries
        current_url = capture_url_with_retries(current_tab)
        
        if current_url:
            # Add to set. Sets automatically handle duplicates, ignoring them.
            unique_urls.add(current_url)
            processed_tabs += 1
            
            # Display URL (truncated for readability)
            display_url = current_url[:80] + "..." if len(current_url) > 80 else current_url
            print(f"   ✅ Captured: {display_url}")
            print(f"   📊 Progress: {processed_tabs} successful, {len(unique_urls)} unique URLs")
        else:
            failed_tabs.append(current_tab)
            print(f"   ❌ Failed to capture URL from tab {current_tab}")
            
            # If auto-skip is enabled, try to move past stuck tabs
            if AUTO_SKIP_STUCK_TABS:
                print(f"   └─ 🚀 Auto-skipping stuck tab, forcing tab switch...")
                pyautogui.hotkey('ctrl', 'pagedown')
                time.sleep(1.0)
        
        # Don't switch tab if this is the last iteration
        if i < num_tabs_to_capture - 1:
            print(f"   🔄 Switching to next tab...")
            
            # Dismiss popups before tab switching to prevent interference
            dismiss_popups()
            
            # Primary tab switch method
            pyautogui.hotkey('ctrl', 'tab')
            time.sleep(TAB_SWITCH_PAUSE)
            
            # Verify tab switch worked by checking if URL changed
            if current_url and len(last_5_urls) >= 2:
                # Quick check to see if we're still on the same tab
                dismiss_popups()  # Clear any popups before verification
                pyautogui.hotkey('ctrl', 'l')
                time.sleep(0.3)
                pyautogui.hotkey('ctrl', 'c')
                time.sleep(0.3)
                check_url = get_clipboard_with_timeout(timeout=1.0)
                
                if check_url == current_url or is_likely_popup_content(check_url):
                    print(f"   └─ ⚠️  Tab switch may have failed, trying alternative method...")
                    # Dismiss popups and try alternative tab switching
                    dismiss_popups()
                    pyautogui.hotkey('ctrl', 'pagedown')
                    time.sleep(1.0)
            
        print()  # Empty line for readability

    # --- Enhanced Results Summary ---
    print("="*60)
    print("📊 CAPTURE SUMMARY")
    print("="*60)
    print(f"Total tabs processed: {num_tabs_to_capture}")
    print(f"Successful captures: {processed_tabs}")
    print(f"Failed captures: {len(failed_tabs)}")
    print(f"Unique URLs found: {len(unique_urls)}")
    
    if failed_tabs:
        print(f"\n❌ Failed tabs: {', '.join(map(str, failed_tabs))}")
    
    # --- Write Results to File ---
    if unique_urls:
        # Convert set back to list, sort them alphabetically for a clean output
        sorted_urls = sorted(list(unique_urls))
        
        with open(unique_filename, 'w', encoding='utf-8') as f:
            # Write summary header
            f.write(f"# URL Capture Results - {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# Total tabs processed: {num_tabs_to_capture}\n")
            f.write(f"# Successful captures: {processed_tabs}\n")
            f.write(f"# Unique URLs: {len(sorted_urls)}\n")
            if failed_tabs:
                f.write(f"# Failed tabs: {', '.join(map(str, failed_tabs))}\n")
            f.write("#\n# URLs:\n")
            
            for url in sorted_urls:
                f.write(url + '\n')
        
        print(f"\n✅ SUCCESS! Saved {len(sorted_urls)} unique URLs to: {unique_filename}")
        
        # Show first few URLs as preview
        if len(sorted_urls) > 0:
            print(f"\n📋 Preview of captured URLs:")
            for i, url in enumerate(sorted_urls[:5]):
                print(f"   {i+1}. {url}")
            if len(sorted_urls) > 5:
                print(f"   ... and {len(sorted_urls) - 5} more URLs")
    else:
        print("\n❌ ERROR: No valid URLs were captured.")
        print("Possible issues:")
        print("  • Browser window was not active")
        print("  • Tabs were loading too slowly")
        print("  • Browser security restrictions")
        print("  • Network connectivity issues")
        
except KeyboardInterrupt:
    print(f"\n\n⏹️  Script stopped by user (Ctrl+C)")
    print(f"📊 Partial results: {len(unique_urls)} unique URLs captured")
    
    if unique_urls:
        partial_filename = get_unique_filename("urls_partial")
        sorted_urls = sorted(list(unique_urls))
        
        with open(partial_filename, 'w', encoding='utf-8') as f:
            f.write(f"# Partial URL Capture Results - {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# Script interrupted by user\n")
            f.write(f"# Unique URLs captured: {len(sorted_urls)}\n#\n")
            for url in sorted_urls:
                f.write(url + '\n')
        
        print(f"💾 Partial results saved to: {partial_filename}")

except Exception as e:
    print(f"\n💥 UNEXPECTED ERROR: {e}")
    print("📝 Troubleshooting tips:")
    print("  • Ensure Python packages are installed: pip install pyautogui pyperclip")
    print("  • Make sure browser window is active and visible")
    print("  • Try running the script as administrator")
    print("  • Check if antivirus is blocking screen automation")
    
    # Save any URLs we managed to capture
    if unique_urls:
        error_filename = get_unique_filename("urls_error")
        sorted_urls = sorted(list(unique_urls))
        
        with open(error_filename, 'w', encoding='utf-8') as f:
            f.write(f"# Error Recovery - URLs captured before error\n")
            f.write(f"# Error: {str(e)}\n")
            f.write(f"# URLs captured: {len(sorted_urls)}\n#\n")
            for url in sorted_urls:
                f.write(url + '\n')
        
        print(f"💾 Recovered URLs saved to: {error_filename}")

finally:
    print(f"\n👋 Script completed at {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if 'unique_urls' in locals():
        print(f"Final count: {len(unique_urls)} unique URLs")