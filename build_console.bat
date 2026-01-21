@echo off
echo ================================================
echo Shorts Maker V27 - PyInstaller 빌드 (콘솔 모드)
echo ================================================

REM 이전 빌드 정리
if exist "ShortsMaker_V27_Console.exe" del "ShortsMaker_V27_Console.exe"
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"
if exist "*.spec" del "*.spec"

echo.
echo [1/2] PyInstaller 빌드 시작 (콘솔창 표시)...
echo.

pyinstaller ^
    --onefile ^
    --console ^
    --name=ShortsMaker_V27_Console ^
    --add-data="bg_gradient.png;." ^
    --add-data="google_logo.png;." ^
    --add-data="openai_logo.png;." ^
    --add-data="config_v27.json;." ^
    --hidden-import=PIL._tkinter_finder ^
    --hidden-import=moviepy ^
    --hidden-import=moviepy.video.io.VideoFileClip ^
    --hidden-import=moviepy.audio.io.AudioFileClip ^
    --hidden-import=moviepy.video.VideoClip ^
    --hidden-import=moviepy.audio.AudioClip ^
    --hidden-import=moviepy.video.compositing.CompositeVideoClip ^
    --hidden-import=moviepy.audio.AudioClip ^
    --hidden-import=moviepy.video.io.ffmpeg_tools ^
    --hidden-import=moviepy.video.fx.all ^
    --hidden-import=moviepy.audio.fx.all ^
    --hidden-import=moviepy.video.tools.subtitles ^
    --copy-metadata imageio ^
    --copy-metadata imageio_ffmpeg ^
    --collect-all imageio_ffmpeg ^
    --collect-all customtkinter ^
    --collect-all openai ^
    --collect-all librosa ^
    --noconfirm ^
    shorts_maker_v27.py

if errorlevel 1 (
    echo.
    echo [에러] 빌드 실패!
    echo.
    pause
    exit /b 1
)

echo.
echo [2/2] 빌드 완료!
echo.
echo 실행 파일 위치: dist\ShortsMaker_V27_Console.exe
echo.

REM EXE를 현재 폴더로 복사
copy dist\ShortsMaker_V27_Console.exe ShortsMaker_V27_Console.exe

echo.
echo ✅ ShortsMaker_V27_Console.exe 생성 완료!
echo 이 버전은 콘솔창이 표시되어 오류 메시지를 확인할 수 있습니다.
echo.
pause
