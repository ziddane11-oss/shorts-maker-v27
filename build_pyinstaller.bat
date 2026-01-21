@echo off
echo ================================================
echo Shorts Maker V27 - PyInstaller 빌드
echo ================================================

REM 이전 빌드 정리
if exist "ShortsMaker_V27.exe" del "ShortsMaker_V27.exe"
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"
if exist "*.spec" del "*.spec"

echo.
echo [1/2] PyInstaller 빌드 시작 (5-10분 소요)...
echo.

pyinstaller ^
    --onefile ^
    --windowed ^
    --name=ShortsMaker_V27 ^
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
echo 실행 파일 위치: dist\ShortsMaker_V27.exe
echo.

REM EXE를 현재 폴더로 복사
copy dist\ShortsMaker_V27.exe ShortsMaker_V27.exe

echo.
echo ✅ ShortsMaker_V27.exe 생성 완료!
echo.
pause
