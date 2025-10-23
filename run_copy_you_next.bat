url 14
echo ================================================
echo Copy You Next - URL Capture Tool Setup and Run
echo ================================================
echo.

REM Check if venv exists
if not exist "venv\" (
    echo [1/4] Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        echo Make sure Python is installed and added to PATH.
        pause
        exit /b 1
    )
    echo Virtual environment created successfully.
    echo.
    
    call venv\Scripts\activate.bat
    
    REM Install packages based on requirements.txt if it exists, otherwise use defaults
    if exist "requirements.txt" (
        echo [2/4] Found requirements.txt - Installing packages from file...
        pip install -r requirements.txt
    ) else (
        echo [2/4] Installing default packages...
        pip install pyautogui pyperclip
    )
    
    if errorlevel 1 (
        echo ERROR: Failed to install packages.
        pause
        exit /b 1
    )
    echo Packages installed successfully.
    echo.
) else (
    echo [INFO] Virtual environment already exists.
    call venv\Scripts\activate.bat
    echo.
    
    REM Check if required packages are installed
    echo [2/4] Checking installed packages...
    python -c "import pyautogui, pyperclip" 2>nul
    if errorlevel 1 (
        echo [INFO] Missing packages detected. Installing...
        
        REM Install from requirements.txt if it exists, otherwise install missing packages
        if exist "requirements.txt" (
            echo Installing from requirements.txt...
            pip install -r requirements.txt
        ) else (
            echo Installing default packages...
            pip install pyautogui pyperclip
        )
        
        if errorlevel 1 (
            echo ERROR: Failed to install packages.
            pause
            exit /b 1
        )
        echo Packages installed successfully.
    ) else (
        echo All required packages are installed.
    )
    echo.
)

REM Run the Python script
echo [3/4] Running Copy You Next URL Capture Tool...
echo ================================================
echo.
python Copy_you_next.py

echo.
echo ================================================
echo [4/4] Done! Press any key to exit...
pause >nul