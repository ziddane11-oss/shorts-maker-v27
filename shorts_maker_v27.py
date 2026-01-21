"""
Shorts Maker V27 - Music Video Generator
==========================================
V27 새 기능:
- 🎯 Whisper 가사 참조 (대본을 힌트로 사용)
- 🥁 비트 싱크 효과 (librosa 기반)
- ✏️ 가사 편집기 (렌더링 전 수정 가능)

Changes from V26:
- Script textarea now used as Whisper prompt for better lyrics accuracy
- Beat detection with librosa for visual effects
- Lyrics editor popup before rendering
"""

import os
import sys
import json
import requests
import threading
import random
import textwrap
import shutil
import re
import time
import logging
import numpy as np
from datetime import datetime
from tkinter import filedialog, Toplevel, END
import tkinter as tk

# ==========================================
# [RESOURCE PATH] 리소스 파일 경로 해결
# ==========================================
def resource_path(relative_path):
    """
    리소스 파일 경로 해결 (개발/배포 환경 모두 지원)
    Nuitka/PyInstaller --onefile 빌드 시 sys._MEIPASS에 리소스가 추출됨
    """
    try:
        # Nuitka/PyInstaller 배포 환경
        base_path = sys._MEIPASS
    except AttributeError:
        # 개발 환경
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# ==========================================
# [CONFIG] 상수 설정
# ==========================================
CONFIG_FILE = resource_path("config_v27.json")
CLIP_DURATION = 2.5  # 각 이미지 클립 길이 (초)
CAPTION_FONT_SIZE = 80  # 자막 폰트 크기
CAPTION_WORDS_PER_CHUNK = 4  # 자막에서 한 번에 보여줄 단어 수
CAPTION_WRAP_WIDTH = 14  # 자막 줄바꿈 문자 수
MAX_API_RETRIES = 3  # API 재시도 횟수
API_RETRY_DELAY = 2  # 재시도 대기 시간 (초)

# 비트 싱크 설정
BEAT_ZOOM_INTENSITY = 0.08  # 비트에 맞춘 줌 강도 (0.0 ~ 0.2)
BEAT_SHAKE_INTENSITY = 10  # 쉐이크 강도 (픽셀)

# 폰트 경로 설정 (순서대로 시도)
FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/impact.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
]

FONT_PATH = None
for candidate in FONT_CANDIDATES:
    if os.path.exists(candidate):
        FONT_PATH = candidate
        break

# ==========================================
# [LOGGING] 로깅 설정
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler("shorts_maker_v27.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==========================================
# [IMPORTS] 의존성 체크
# ==========================================
MISSING_DEPS = []

# Pillow
try:
    from PIL import Image, ImageDraw, ImageFont
    import PIL.Image
    if not hasattr(PIL.Image, 'ANTIALIAS'):
        PIL.Image.ANTIALIAS = PIL.Image.LANCZOS
except ImportError:
    MISSING_DEPS.append("Pillow (pip install Pillow)")

# pydub
try:
    from pydub import AudioSegment
    import imageio_ffmpeg
    AudioSegment.converter = imageio_ffmpeg.get_ffmpeg_exe()
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    MISSING_DEPS.append("pydub (pip install pydub imageio-ffmpeg)")

# librosa (비트 감지용)
try:
    import librosa
    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    logger.warning("librosa 없음. 비트 싱크 비활성화. (pip install librosa)")

# Google Generative AI
try:
    from google import genai
    from google.genai import types
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    logger.warning("Google AI 라이브러리 없음. Google 엔진 사용 불가. (pip install google-genai)")

# CustomTkinter
try:
    import customtkinter as ctk
    from tkinter import messagebox
except ImportError:
    MISSING_DEPS.append("customtkinter (pip install customtkinter)")

# OpenAI
try:
    from openai import OpenAI
except ImportError:
    MISSING_DEPS.append("openai (pip install openai)")

# MoviePy (v2.x 호환) - PyInstaller 빌드 환경에서 체크 비활성화
# try:
#     from moviepy import (
#         ImageClip, AudioFileClip, CompositeVideoClip, 
#         CompositeAudioClip, concatenate_videoclips
#     )
#     from moviepy.video.tools.subtitles import SubtitlesClip
#     import moviepy.audio.fx as afx
# except ImportError:
#     MISSING_DEPS.append("moviepy (pip install moviepy)")

# MoviePy는 항상 사용 가능하다고 가정 (빌드 시 포함됨)
from moviepy import (
    ImageClip, AudioFileClip, CompositeVideoClip, 
    CompositeAudioClip, concatenate_videoclips
)
from moviepy.video.tools.subtitles import SubtitlesClip
import moviepy.audio.fx as afx

# 필수 의존성 체크
if MISSING_DEPS:
    error_msg = "⚠️ 필수 라이브러리가 없습니다:\n" + "\n".join(f"  - {d}" for d in MISSING_DEPS)
    logger.error(error_msg)
    print(error_msg)
    print("\n위 패키지들을 설치한 후 다시 실행해주세요.")
    sys.exit(1)

# ==========================================
# [STYLES] 이미지 스타일 프리셋
# ==========================================
STYLES = {
    "🕹️ B급 키치 (병맛 최적화)": "Vaporwave aesthetic, 90s internet meme style, surreal humor, bold neon colors, intentionally absurd composition, dramatic lighting, exaggerated expressions",
    "📚 웹툰 스타일 (꽉 찬 화면)": "Korean webtoon style, single full-screen panel, vibrant colors, clean line art, dynamic composition, emotional expressions, manhwa aesthetic",
    "🎬 시네마틱 블랙코미디": "Cinematic photorealistic, 'Black Mirror' style, dark humor, dystopian atmosphere, dramatic lighting, 4K film quality, satirical undertones"
}

# ==========================================
# [USER-FRIENDLY ERRORS] 사용자 친화적 에러 메시지
# ==========================================
ERROR_MESSAGES = {
    "audio_invalid": "🎵 음악 파일을 열 수 없습니다.\n\n해결 방법:\n• 파일이 손상되지 않았는지 확인하세요\n• MP3, WAV, M4A 형식인지 확인하세요\n• 다른 음악 파일을 시도해보세요",
    "audio_too_short": "🎵 음악 파일이 너무 짧습니다 (3초 이상 필요).\n\n더 긴 음악 파일을 선택해주세요.",
    "api_openai_fail": "⚠️ OpenAI API 연결 실패.\n\n해결 방법:\n• API 키가 올바른지 확인하세요\n• 인터넷 연결을 확인하세요\n• 계정 크레딧이 남아있는지 확인하세요",
    "api_eleven_fail": "⚠️ ElevenLabs API 연결 실패.\n\n해결 방법:\n• API 키가 올바른지 확인하세요\n• 월간 사용량을 확인하세요",
    "api_google_fail": "⚠️ Google AI API 연결 실패.\n\n해결 방법:\n• API 키가 올바른지 확인하세요\n• AI Studio에서 Imagen API가 활성화되어 있는지 확인하세요",
    "no_images": "🖼️ 이미지를 생성하지 못했습니다.\n\n해결 방법:\n• 프롬프트가 너무 길거나 부적절한 내용이 없는지 확인하세요\n• 다른 프롬프트로 시도해보세요",
    "video_render_fail": "🎬 영상 렌더링 실패.\n\n해결 방법:\n• 디스크 공간이 충분한지 확인하세요\n• 다른 프로그램을 닫고 다시 시도하세요",
}


# ==========================================
# [UTILS] 유틸리티 함수
# ==========================================

# 🔑 Pro 라이선스 시크릿 키 (Nuitka 컴파일 시 난독화됨)
PRO_LICENSE_KEY = "SHORTSMAKER_PRO_2026_VIP"

def load_config():
    """설정 파일 로드"""
    default = {"openai_key": "", "is_pro": False}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return {**default, **json.load(f)}
        except Exception as e:
            logger.warning(f"설정 파일 로드 실패: {e}")
    return default


def save_config(openai_key, is_pro=False):
    """설정 파일 저장"""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "openai_key": openai_key,
                "is_pro": is_pro
            }, f, indent=2)
    except Exception as e:
        logger.error(f"설정 저장 실패: {e}")


def validate_license_key(key):
    """라이선스 키 검증"""
    return key.strip() == PRO_LICENSE_KEY


def validate_audio_file(file_path):
    """오디오 파일 유효성 검사"""
    if not os.path.exists(file_path):
        return False, 0, "파일이 존재하지 않습니다."
    
    if not PYDUB_AVAILABLE:
        file_size = os.path.getsize(file_path)
        if file_size < 1000:
            return False, 0, "파일이 너무 작습니다."
        return True, 0, None
    
    try:
        audio = AudioSegment.from_file(file_path)
        duration = len(audio) / 1000.0
        if duration < 3:
            return False, duration, ERROR_MESSAGES["audio_too_short"]
        return True, duration, None
    except Exception as e:
        logger.error(f"오디오 검증 실패: {e}")
        return False, 0, ERROR_MESSAGES["audio_invalid"]


def api_call_with_retry(func, max_retries=MAX_API_RETRIES, delay=API_RETRY_DELAY):
    """API 호출을 재시도 로직으로 래핑"""
    last_error = None
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            last_error = e
            logger.warning(f"API 호출 실패 (시도 {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                time.sleep(delay * (attempt + 1))
    raise last_error


def prepare_hiphop_beat():
    """BGM 파일 준비 (ElevenLabs 성우용)"""
    bgm_path = "hiphop_beat.mp3"
    url = "https://github.com/rafaelreis-hotmart/Audio-Sample-files/raw/master/sample.mp3"
    
    if os.path.exists(bgm_path):
        return bgm_path
    
    try:
        logger.info("BGM 다운로드 중...")
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        with open(bgm_path, "wb") as f:
            f.write(r.content)
        return bgm_path
    except Exception as e:
        logger.warning(f"BGM 다운로드 실패: {e}")
        return None


def backup_project(title, script, scenes, audio, imgs):
    """프로젝트 파일 백업"""
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    safe_title = "".join([c for c in title if c.isalnum() or c in (' ', '_')])
    safe_title = safe_title.strip().replace(" ", "_")[:15] or "Project"
    
    folder = f"Milkit_V27_{ts}_{safe_title}"
    os.makedirs(folder, exist_ok=True)
    
    with open(f"{folder}/0_사용자대본.txt", "w", encoding="utf-8") as f:
        f.write(f"프로젝트: {title}\n\n[Script/Lyrics]\n{script}\n\n[Prompts]\n")
        for s in scenes:
            f.write(f"- {s}\n")
    
    if audio and os.path.exists(audio):
        shutil.copy(audio, f"{folder}/1_MainAudio.mp3")
    
    img_dir = f"{folder}/2_이미지"
    os.makedirs(img_dir, exist_ok=True)
    for i, p in enumerate(imgs):
        if os.path.exists(p):
            shutil.copy(p, f"{img_dir}/scene_{i + 1}.png")
    
    logger.info(f"프로젝트 백업 완료: {folder}")
    return folder


# ==========================================
# [BEAT SYNC] 비트 감지 및 효과
# ==========================================
def detect_beats(audio_path):
    """
    librosa를 사용해 오디오에서 비트 타이밍 추출
    Returns: list of beat times in seconds
    """
    if not LIBROSA_AVAILABLE:
        logger.warning("librosa 없음: 비트 싱크 비활성화")
        return []
    
    try:
        logger.info("🥁 비트 감지 중...")
        y, sr = librosa.load(audio_path, sr=22050)
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr)
        logger.info(f"🥁 템포: {tempo:.1f} BPM, 비트 수: {len(beat_times)}")
        return beat_times.tolist()
    except Exception as e:
        logger.warning(f"비트 감지 실패: {e}")
        return []


def create_beat_zoom_effect(beat_times, total_duration, base_zoom=1.0):
    """
    비트 타이밍에 맞춰 줌 효과를 적용하는 람다 함수 생성
    Returns: zoom function(t) -> scale factor
    """
    if not beat_times:
        return lambda t: base_zoom
    
    beat_set = set(round(b, 2) for b in beat_times)
    
    def zoom_func(t):
        t_rounded = round(t, 2)
        # 비트 근처(±0.1초)에서 줌 효과
        for beat in beat_times:
            if abs(t - beat) < 0.1:
                # 비트 순간: 줌 인
                intensity = BEAT_ZOOM_INTENSITY * (1 - abs(t - beat) / 0.1)
                return base_zoom + intensity
        return base_zoom
    
    return zoom_func


def create_beat_shake_effect(beat_times):
    """
    비트 타이밍에 맞춰 쉐이크 효과를 위한 오프셋 생성
    Returns: shake function(t) -> (x_offset, y_offset)
    """
    if not beat_times:
        return lambda t: (0, 0)
    
    def shake_func(t):
        for beat in beat_times:
            if abs(t - beat) < 0.05:
                # 비트 순간: 랜덤 쉐이크
                shake = BEAT_SHAKE_INTENSITY * (1 - abs(t - beat) / 0.05)
                return (random.uniform(-shake, shake), random.uniform(-shake, shake))
        return (0, 0)
    
    return shake_func


# ==========================================
# [AUDIO] 오디오 생성
# ==========================================
def generate_elevenlabs_voice(api_key, text, output_path):
    """ElevenLabs 성우 음성 생성"""
    logger.info("🎙️ ElevenLabs 성우 생성 중...")
    
    voice_id = "2EiwWnXFnvU5JabPnv8n"  # Clyde
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
        "xi-api-key": api_key
    }
    data = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.45,
            "similarity_boost": 0.7,
            "style": 0.75
        }
    }
    
    def make_request():
        res = requests.post(url, json=data, headers=headers, timeout=60)
        if res.status_code != 200:
            raise Exception(f"ElevenLabs API 오류: {res.status_code}")
        return res.content
    
    try:
        content = api_call_with_retry(make_request)
        with open(output_path, "wb") as f:
            f.write(content)
        return True
    except Exception as e:
        logger.error(f"ElevenLabs 생성 실패: {e}")
        return False


# ==========================================
# [IMAGES] 이미지 생성
# ==========================================
def generate_images_google(api_key, prompts, style_prefix, progress_callback=None):
    """Google Imagen으로 이미지 생성"""
    logger.info("🍌 Google Imagen 가동 중...")
    
    if not GOOGLE_AVAILABLE:
        raise Exception("Google AI 라이브러리가 설치되지 않았습니다.")
    
    try:
        client = genai.Client(api_key=api_key)
    except Exception as e:
        raise Exception(f"Google API 연결 실패: {e}")
    
    img_paths = []
    if os.path.exists("images_v27"):
        shutil.rmtree("images_v27")
    os.makedirs("images_v27")
    
    for i, user_prompt in enumerate(prompts):
        clean_prompt = re.sub(r'^\d+[\.\)]\s*', '', user_prompt).strip()
        final_prompt = f"{style_prefix} {clean_prompt}"
        
        if progress_callback:
            progress_callback(i, len(prompts))
        
        logger.info(f"이미지 생성 중 ({i + 1}/{len(prompts)})...")
        
        def make_image_request():
            return client.models.generate_images(
                model='imagen-3.0-generate-001',
                prompt=final_prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio="9:16",
                    safety_filter_level="block_only_high",
                    person_generation="allow_adult"
                )
            )
        
        try:
            response = api_call_with_retry(make_image_request)
            path = f"images_v27/scene_{i}.png"
            if response.generated_images:
                response.generated_images[0].image.save(path)
                img_paths.append(path)
                logger.info(f"이미지 저장: {path}")
            else:
                raise Exception("이미지 생성 결과 없음")
        except Exception as e:
            logger.warning(f"이미지 {i+1} 생성 실패: {e}")
            img = Image.new('RGB', (1024, 1792), color='black')
            path = f"images_v27/scene_{i}.png"
            img.save(path)
            img_paths.append(path)
    
    return img_paths


def generate_images_dalle(client, prompts, style_prefix, progress_callback=None):
    """DALL-E로 이미지 생성"""
    logger.info("🎨 DALL-E 가동 중...")
    
    if os.path.exists("images_v27"):
        shutil.rmtree("images_v27")
    os.makedirs("images_v27")
    
    img_paths = []
    
    for i, user_prompt in enumerate(prompts):
        clean_prompt = re.sub(r'^\d+[\.\)]\s*', '', user_prompt).strip()
        final_prompt = f"{style_prefix} {clean_prompt}"
        
        if progress_callback:
            progress_callback(i, len(prompts))
        
        logger.info(f"이미지 생성 중 ({i + 1}/{len(prompts)})...")
        
        def make_dalle_request():
            return client.images.generate(
                model="dall-e-3",
                prompt=final_prompt,
                size="1024x1792",
                quality="standard",
                n=1
            )
        
        try:
            res = api_call_with_retry(make_dalle_request)
            img_data = requests.get(res.data[0].url, timeout=30).content
            path = f"images_v27/scene_{i}.png"
            with open(path, "wb") as f:
                f.write(img_data)
            img_paths.append(path)
            logger.info(f"이미지 저장: {path}")
        except Exception as e:
            logger.warning(f"이미지 {i+1} 생성 실패: {e}")
            img = Image.new('RGB', (1024, 1792), color='black')
            path = f"images_v27/scene_{i}.png"
            img.save(path)
            img_paths.append(path)
    
    return img_paths


def generate_assets(client, scenes, script_text, style_key,
                    imported_audio=None, progress_callback=None, status_callback=None):
    """전체 에셋 생성 (오디오 + 이미지) - DALL-E만 사용"""
    
    final_audio_path = "voice_v27.mp3"
    
    if imported_audio:
        logger.info(f"🎵 외부 음악 파일 사용: {imported_audio}")
        if status_callback:
            status_callback("🎵 음악 파일 검증 중...")
        
        is_valid, duration, error = validate_audio_file(imported_audio)
        if not is_valid:
            raise Exception(error)
        
        shutil.copy(imported_audio, final_audio_path)
        logger.info(f"음악 파일 복사 완료 (길이: {duration:.1f}초)")
    else:
        raise Exception("음악 파일이 필요합니다. MP3/WAV 파일을 선택해주세요.")
    
    if status_callback:
        status_callback("🖼️ 이미지 생성 중...")
    
    style_prefix = STYLES.get(style_key, "")
    
    # DALL-E만 사용
    img_paths = generate_images_dalle(client, scenes, style_prefix, progress_callback)
    
    if not img_paths:
        raise Exception(ERROR_MESSAGES["no_images"])
    
    return final_audio_path, img_paths


# ==========================================
# [VIDEO] 영상 편집
# ==========================================
def create_karaoke_caption(text):
    """자막 이미지 생성 (두 줄 이상 잘림 방지)"""
    w, h = 1080, 1920
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    try:
        if FONT_PATH:
            font = ImageFont.truetype(FONT_PATH, CAPTION_FONT_SIZE)
        else:
            font = ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
    
    lines = textwrap.wrap(text, width=CAPTION_WRAP_WIDTH)
    line_height = CAPTION_FONT_SIZE + 50  # 줄 간격 넓힘 (겹침 방지)
    
    # 총 자막 높이 계산
    total_height = len(lines) * line_height
    
    # 화면 하단에서 여유 공간 확보 (최소 100px)
    margin_bottom = 100
    max_y = h - margin_bottom - total_height
    
    # 시작 Y 위치: 65%~80% 사이에서 동적 조정
    start_y = min(int(h * 0.75), max_y)
    start_y = max(start_y, int(h * 0.65))  # 너무 위로 가지 않게
    
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = (w - text_w) // 2
        y = start_y + (i * line_height)
        
        padding = 15
        draw.rectangle(
            [x - padding, y - padding, x + text_w + padding, y + text_h + padding],
            fill=(0, 0, 0, 220)
        )
        draw.text((x, y), line, font=font, fill=(255, 255, 0, 255))
    
    return ImageClip(np.array(img))


def group_words_to_phrases(segments, chunk_size=CAPTION_WORDS_PER_CHUNK):
    """Whisper 세그먼트를 구문 단위로 그룹화"""
    phrases = []
    
    for seg in segments:
        if isinstance(seg, dict):
            text = seg.get('text', '')
            start = seg.get('start', 0)
            end = seg.get('end', 0)
        else:
            text = getattr(seg, 'text', '')
            start = getattr(seg, 'start', 0)
            end = getattr(seg, 'end', 0)
        
        words = text.strip().split()
        if not words:
            continue
        
        duration = end - start
        if duration <= 0 or len(words) == 0:
            continue
        
        per_word = duration / len(words)
        current_time = start
        
        for i in range(0, len(words), chunk_size):
            chunk = words[i:i + chunk_size]
            chunk_duration = per_word * len(chunk)
            phrases.append(((current_time, current_time + chunk_duration), " ".join(chunk)))
            current_time += chunk_duration
    
    return phrases


def transcribe_with_lyrics_hint(client, audio_path, lyrics_hint=""):
    """
    Whisper로 음성 인식 (가사 힌트 사용)
    lyrics_hint: 사용자가 입력한 가사/대본 (Whisper prompt로 전달)
    """
    logger.info("📝 Whisper 자막 생성 중...")
    
    try:
        with open(audio_path, "rb") as f:
            # 🎯 핵심: prompt 파라미터로 가사 힌트 전달
            # Whisper가 이 텍스트를 참고해서 인식률 향상
            if lyrics_hint and len(lyrics_hint.strip()) > 10:
                logger.info("📝 가사 힌트 사용 중...")
                trans = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="verbose_json",
                    prompt=lyrics_hint[:500]  # 프롬프트 길이 제한
                )
            else:
                trans = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="verbose_json"
                )
        
        if hasattr(trans, 'segments'):
            segs = trans.segments
        elif isinstance(trans, dict):
            segs = trans.get('segments', [])
        else:
            segs = []
        
        return segs
    except Exception as e:
        logger.warning(f"Whisper 변환 실패: {e}")
        return []


def edit_video(client, audio_path, img_paths, output_name, is_imported_music, 
               lyrics_hint="", edited_lyrics=None, beat_sync_enabled=True,
               is_pro=False, status_callback=None):
    """
    영상 편집 및 렌더링
    - lyrics_hint: Whisper에 전달할 가사 힌트
    - edited_lyrics: 사용자가 수정한 가사 [(start, end, text), ...]
    - beat_sync_enabled: 비트 싱크 효과 활성화
    """
    logger.info("🎬 영상 편집 시작...")
    
    clips_to_close = []
    
    try:
        voice = AudioFileClip(audio_path)
        clips_to_close.append(voice)
        total_dur = voice.duration
        
        # 비트 감지
        beat_times = []
        if beat_sync_enabled and is_imported_music:
            if status_callback:
                status_callback("🥁 비트 감지 중...")
            beat_times = detect_beats(audio_path)
        
        # 오디오 처리
        if is_imported_music:
            logger.info("🎵 외부 음악: BGM 믹싱 생략")
            final_audio = voice
        else:
            bgm_path = prepare_hiphop_beat()
            if bgm_path:
                bgm = AudioFileClip(bgm_path)
                clips_to_close.append(bgm)
                
                if bgm.duration < total_dur + 2:
                    bgm = bgm.loop(duration=total_dur + 2)
                else:
                    bgm = bgm.with_subclip(0, total_dur + 2)
                
                final_audio = CompositeAudioClip([voice, bgm.with_volume_scaled(0.12)]).with_duration(total_dur)
                clips_to_close.append(final_audio)
            else:
                final_audio = voice
        
        if not img_paths:
            raise Exception(ERROR_MESSAGES["no_images"])
        
        # 이미지 클립 생성 (비트 싱크 적용)
        image_clips = []
        current_dur = 0
        img_idx = 0
        
        # 비트 줌 함수 생성
        zoom_func = create_beat_zoom_effect(beat_times, total_dur) if beat_times else None
        
        while current_dur < total_dur:
            this_clip_dur = min(CLIP_DURATION, total_dur - current_dur)
            p = img_paths[img_idx % len(img_paths)]
            
            clip = (ImageClip(p)
                    .with_duration(this_clip_dur)
                    .resized(height=1920)
                    .with_position("center")
                    .with_start(current_dur))
            
            if beat_times and zoom_func:
                # 비트 싱크 줌 효과
                clip_start = current_dur
                clip = clip.resized(lambda t, start=clip_start: zoom_func(start + t))
            else:
                # 기본 줌 효과
                if img_idx % 2 == 0:
                    clip = clip.resized(lambda t: 1 + 0.02 * t)
                else:
                    clip = clip.resized(lambda t: 1.05 - 0.02 * t)
            
            image_clips.append(clip)
            clips_to_close.append(clip)
            current_dur += this_clip_dur
            img_idx += 1
        
        video = concatenate_videoclips(image_clips, method="compose")
        video = video.with_audio(final_audio)
        clips_to_close.append(video)
        
        # 자막 처리
        if status_callback:
            status_callback("📝 자막 생성 중...")
        
        if edited_lyrics:
            # 사용자가 수정한 가사 사용
            phrase_subs = edited_lyrics
            logger.info(f"✏️ 수정된 가사 사용: {len(phrase_subs)}개 구문")
        else:
            # Whisper로 자동 추출 (가사 힌트 사용)
            segs = transcribe_with_lyrics_hint(client, audio_path, lyrics_hint)
            phrase_subs = group_words_to_phrases(segs)
        
        if phrase_subs:
            try:
                # SubtitlesClip 대신 수동으로 자막 클립 생성 (MoviePy 2.x 호환)
                subtitle_clips = []
                for time_info, text in phrase_subs:
                    start_time, end_time = time_info
                    duration = end_time - start_time
                    if duration > 0:
                        caption_clip = (create_karaoke_caption(text)
                                       .with_duration(duration)
                                       .with_start(start_time))
                        subtitle_clips.append(caption_clip)
                        clips_to_close.append(caption_clip)
                
                if subtitle_clips:
                    video = CompositeVideoClip([video] + subtitle_clips)
                    clips_to_close.append(video)
                    logger.info(f"✅ 자막 {len(subtitle_clips)}개 추가됨")
            except Exception as e:
                logger.warning(f"자막 클립 생성 실패: {e}")
        
        # 🏷️ 워터마크 추가 (무료 버전만)
        if not is_pro:
            try:
                from PIL import Image, ImageDraw, ImageFont
                
                # 워터마크 이미지 생성
                wm_width, wm_height = 300, 40
                wm_img = Image.new('RGBA', (wm_width, wm_height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(wm_img)
                
                try:
                    wm_font = ImageFont.truetype("arial.ttf", 24)
                except:
                    wm_font = ImageFont.load_default()
                
                # 반투명 텍스트
                draw.text((10, 5), "SHORTS MAKER", font=wm_font, fill=(255, 255, 255, 100))
                
                # 임시 파일로 저장
                wm_path = "watermark_temp.png"
                wm_img.save(wm_path)
                
                # MoviePy 클립으로 변환
                wm_clip = (ImageClip(wm_path)
                           .with_duration(video.duration)
                           .with_position(('right', 'top'))
                           .with_start(0))
                
                video = CompositeVideoClip([video, wm_clip])
                clips_to_close.append(wm_clip)
                logger.info("🏷️ 워터마크 추가됨 (무료 버전)")
                if status_callback:
                    status_callback("🔒 워터마크 적용 중...")
            except Exception as e:
                logger.warning(f"워터마크 추가 실패: {e}")
        else:
            logger.info("✨ Pro 버전: 워터마크 생략")
        
        # 렌더링
        logger.info(f"💾 렌더링: {output_name}")
        if status_callback:
            status_callback("💾 영상 렌더링 중... (시간이 걸립니다)")
        
        video.write_videofile(
            output_name,
            fps=30,
            codec='libx264',
            audio_codec='aac',
            threads=4,
            preset='ultrafast',
            logger=None
        )
        
        logger.info(f"✅ 영상 완성: {output_name}")
        return output_name
        
    except Exception as e:
        logger.error(f"영상 편집 실패: {e}")
        raise Exception(f"{ERROR_MESSAGES['video_render_fail']}\n\n상세: {str(e)}")
    
    finally:
        for clip in clips_to_close:
            try:
                if hasattr(clip, 'close'):
                    clip.close()
            except Exception:
                pass


# ==========================================
# [LYRICS EDITOR] 가사 편집 팝업
# ==========================================
class LyricsEditorDialog(ctk.CTkToplevel):
    """가사 편집 팝업 다이얼로그"""
    
    def __init__(self, parent, segments, on_save_callback):
        super().__init__(parent)
        
        self.title("✏️ 가사 편집기")
        self.geometry("700x600")
        self.transient(parent)
        self.grab_set()
        
        self.segments = segments  # [(start, end, text), ...]
        self.on_save_callback = on_save_callback
        self.result = None
        
        self._build_ui()
        self._populate_data()
    
    def _build_ui(self):
        # 헤더
        ctk.CTkLabel(
            self, text="🎤 Whisper 가사 결과를 수정하세요",
            font=("Arial", 16, "bold")
        ).pack(pady=10)
        
        ctk.CTkLabel(
            self, text="틀린 가사를 직접 수정한 후 '적용' 버튼을 누르세요.",
            text_color="gray"
        ).pack()
        
        # 스크롤 가능한 프레임
        self.scroll_frame = ctk.CTkScrollableFrame(self, height=400)
        self.scroll_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # 항목들이 들어갈 리스트
        self.entry_rows = []
        
        # 버튼 프레임
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=15)
        
        ctk.CTkButton(
            btn_frame, text="❌ 취소", fg_color="gray",
            command=self.cancel, width=120
        ).pack(side="left", padx=10)
        
        ctk.CTkButton(
            btn_frame, text="✅ 적용", fg_color="#4CAF50",
            command=self.save, width=120
        ).pack(side="left", padx=10)
    
    def _populate_data(self):
        """세그먼트 데이터로 UI 채우기"""
        for i, (time_tuple, text) in enumerate(self.segments):
            start, end = time_tuple
            
            row_frame = ctk.CTkFrame(self.scroll_frame)
            row_frame.pack(fill="x", pady=2)
            
            # 시간 표시 (읽기 전용)
            time_label = ctk.CTkLabel(
                row_frame, 
                text=f"{start:.1f}s - {end:.1f}s",
                width=100,
                font=("Consolas", 12)
            )
            time_label.pack(side="left", padx=5)
            
            # 텍스트 입력
            text_entry = ctk.CTkEntry(row_frame, width=450)
            text_entry.pack(side="left", padx=5, fill="x", expand=True)
            text_entry.insert(0, text)
            
            self.entry_rows.append({
                "start": start,
                "end": end,
                "entry": text_entry
            })
    
    def save(self):
        """수정된 가사 저장"""
        result = []
        for row in self.entry_rows:
            text = row["entry"].get().strip()
            if text:  # 빈 줄 제외
                result.append(((row["start"], row["end"]), text))
        
        self.result = result
        self.on_save_callback(result)
        self.destroy()
    
    def cancel(self):
        """취소"""
        self.result = None
        self.destroy()


# ==========================================
# [GUI] 메인 애플리케이션
# ==========================================
class ShortsMakerV27(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("🎵 Shorts Maker V27 (Beat Sync Edition)")
        self.geometry("650x1100")
        self.resizable(True, True)
        
        cfg = load_config()
        self.imported_audio_path = None
        self.edited_lyrics = None  # 사용자가 수정한 가사
        self.whisper_segments = None  # Whisper 원본 결과
        
        self._build_ui(cfg)
    
    def _build_ui(self, cfg):
        """UI 구성 - 목업과 동일한 디자인"""
        # 다크 테마
        ctk.set_appearance_mode("dark")
        self.configure(fg_color="#0f0f23")
        self.geometry("580x1150")  # 창 높이 충분히 키움
        
        # 배경 그라데이션 이미지 적용
        try:
            from PIL import Image
            bg_path = os.path.join(os.path.dirname(__file__), "bg_gradient.png")
            if os.path.exists(bg_path):
                bg_img = ctk.CTkImage(Image.open(bg_path), size=(600, 1100))
                bg_label = ctk.CTkLabel(self, image=bg_img, text="")
                bg_label.place(x=0, y=0, relwidth=1, relheight=1)
        except Exception as e:
            logger.warning(f"배경 이미지 로드 실패: {e}")
        
        # 메인 프레임 (투명 배경)
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=15, pady=5)
        
        # ========== 헤더 (그라데이션 효과) ==========
        header_frame = ctk.CTkFrame(main, fg_color="transparent")
        header_frame.pack(pady=(5, 2))
        
        # 보라-핑크 그라데이션 효과 시뮬레이션
        ctk.CTkLabel(header_frame, text="॥ ", font=("Arial Black", 24), text_color="#c084fc").pack(side="left")
        ctk.CTkLabel(header_frame, text="SHORTS MAKER ", font=("Arial Black", 24), text_color="#a855f7").pack(side="left")
        ctk.CTkLabel(header_frame, text="V27 PRO", font=("Arial Black", 24), text_color="#ec4899").pack(side="left")
        
        # 서브타이틀
        sub_frame = ctk.CTkFrame(main, fg_color="transparent")
        sub_frame.pack(pady=(0, 8))
        
        ctk.CTkLabel(sub_frame, text="🎵 Beat Sync + ", font=("Arial", 12), text_color="#4ade80").pack(side="left")
        ctk.CTkLabel(sub_frame, text="💬", font=("Arial", 12), text_color="white").pack(side="left")
        ctk.CTkLabel(sub_frame, text=" ✏️ Lyrics Editor", font=("Arial", 12), text_color="#22d3ee").pack(side="left")
        
        # ========== 🔐 Pro 라이선스 상태 ==========
        self.is_pro = cfg.get("is_pro", False)
        
        license_frame = ctk.CTkFrame(main, fg_color="#1a1a40", corner_radius=8, height=36)
        license_frame.pack(fill="x", pady=(0, 10))
        license_frame.pack_propagate(False)
        
        if self.is_pro:
            self.lbl_license = ctk.CTkLabel(
                license_frame, text="✨ PRO 버전 활성화됨 (워터마크 없음)",
                text_color="#4ade80", font=("Arial", 11, "bold")
            )
        else:
            self.lbl_license = ctk.CTkLabel(
                license_frame, text="🔒 무료 버전 (워터마크 포함)",
                text_color="#f59e0b", font=("Arial", 11)
            )
        self.lbl_license.pack(side="left", padx=15, pady=8)
        
        self.btn_license = ctk.CTkButton(
            license_frame, text="🔑 Pro 인증",
            fg_color="#7c3aed", hover_color="#8b5cf6",
            text_color="white", corner_radius=6, height=28, width=90,
            font=("Arial", 11),
            command=self.activate_pro_license
        )
        self.btn_license.pack(side="right", padx=10, pady=4)
        
        # ========== ⚙ Settings & API Keys ==========
        ctk.CTkLabel(
            main, text="⚙ Settings & API Keys",
            font=("Arial", 13, "bold"), text_color="white"
        ).pack(anchor="w", pady=(12, 6))
        
        self.entries = {}
        
        def create_api_row(parent, label, key, val):
            """접이식 스타일 API 키 행"""
            row = ctk.CTkFrame(parent, fg_color="#1e1e3f", corner_radius=8, height=45)
            row.pack(fill="x", pady=2)
            row.pack_propagate(False)
            
            ctk.CTkLabel(row, text=label, text_color="#9ca3af", font=("Arial", 12)).pack(side="left", padx=15)
            ctk.CTkLabel(row, text="⌄", text_color="#6b7280", font=("Arial", 14)).pack(side="right", padx=15)
            
            entry = ctk.CTkEntry(row, show="•", fg_color="transparent", border_width=0,
                                 text_color="white", width=200)
            entry.pack(side="right", padx=5)
            entry.insert(0, val)
            self.entries[key] = entry
        
        create_api_row(main, "OpenAI Key", "openai_key", cfg["openai_key"])
        
        # DALL-E만 사용 (engine_var 기본값 설정)
        self.engine_var = ctk.StringVar(value="dall-e")
        
        # ========== 🎵 Music Source ==========
        music_box = ctk.CTkFrame(main, fg_color="#1a1a40", corner_radius=12)
        music_box.pack(fill="x", pady=15)
        
        ctk.CTkLabel(music_box, text="🎵 Music Source", font=("Arial", 13, "bold"), text_color="white").pack(pady=10)
        
        self.btn_import = ctk.CTkButton(
            music_box, text="📁 MP3/WAV 파일 불러오기",
            fg_color="#312e81", hover_color="#4338ca",
            corner_radius=6, height=35, font=("Arial", 11)
        )
        self.btn_import.configure(command=self.select_music_file)
        self.btn_import.pack(pady=5)
        
        # 웨이브폼 시각화
        wave_frame = ctk.CTkFrame(music_box, fg_color="#0c0c20", corner_radius=8, height=50)
        wave_frame.pack(fill="x", padx=15, pady=8)
        wave_frame.pack_propagate(False)
        
        # 웨이브폼 텍스트로 시뮬레이션
        self.lbl_music_status = ctk.CTkLabel(
            wave_frame, text="〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️〰️",
            text_color="#6366f1", font=("Arial", 10)
        )
        self.lbl_music_status.pack(side="left", padx=10, expand=True)
        
        self.lbl_duration = ctk.CTkLabel(wave_frame, text="00:00", text_color="#a5b4fc", font=("Arial", 10))
        self.lbl_duration.pack(side="right", padx=10)
        
        # Beat Sync 체크박스
        self.beat_sync_var = ctk.BooleanVar(value=True)
        self.chk_beat_sync = ctk.CTkCheckBox(
            music_box, text="Beat Sync Effect",
            variable=self.beat_sync_var, text_color="white",
            fg_color="#7c3aed", hover_color="#8b5cf6",
            checkmark_color="white", corner_radius=4
        )
        self.chk_beat_sync.pack(pady=(5, 12))
        
        # ========== 📂 Project Details ==========
        ctk.CTkLabel(
            main, text="📂 Project Details",
            font=("Arial", 13, "bold"), text_color="white"
        ).pack(anchor="w", pady=(12, 6))
        
        title_row = ctk.CTkFrame(main, fg_color="#1e1e3f", corner_radius=8, height=42)
        title_row.pack(fill="x", pady=2)
        title_row.pack_propagate(False)
        
        ctk.CTkLabel(title_row, text="예:", text_color="#6b7280", font=("Arial", 11)).pack(side="left", padx=12)
        self.entry_title = ctk.CTkEntry(
            title_row, placeholder_text="My_Music_Project",
            fg_color="transparent", border_width=0, text_color="white"
        )
        self.entry_title.pack(side="left", fill="x", expand=True, padx=5)
        
        # ========== 🎨 Style ==========
        ctk.CTkLabel(main, text="🎨 Style", font=("Arial", 13, "bold"), text_color="white").pack(anchor="w", pady=(12, 6))
        
        self.combo_style = ctk.CTkComboBox(
            main, values=list(STYLES.keys()),
            fg_color="#1e1e3f", border_color="#3f3f5a",
            button_color="#7c3aed", button_hover_color="#8b5cf6",
            dropdown_fg_color="#1e1e3f", dropdown_text_color="white",
            text_color="white", corner_radius=8, height=40
        )
        self.combo_style.pack(fill="x", pady=2)
        self.combo_style.set("📚 웹툰 스타일 (꽉 찬 화면)")
        
        # ========== 📜 Script ==========
        ctk.CTkLabel(main, text="📝 Script", font=("Arial", 13, "bold"), text_color="white").pack(anchor="w", pady=(12, 6))
        
        self.txt_script = ctk.CTkTextbox(
            main, height=70, fg_color="#1e1e3f", border_width=0,
            text_color="white", corner_radius=8
        )
        self.txt_script.pack(fill="x", pady=2)
        self.txt_script.insert("1.0", "여기에 노래 가사를 입력하면\nWhisper가 더 정확하게 인식합니다.")
        
        # ========== 🖼️ Prompts ==========
        ctk.CTkLabel(main, text="📷 Prompts", font=("Arial", 13, "bold"), text_color="white").pack(anchor="w", pady=(12, 6))
        
        self.txt_prompts = ctk.CTkTextbox(
            main, height=70, fg_color="#1e1e3f", border_width=0,
            text_color="white", corner_radius=8
        )
        self.txt_prompts.pack(fill="x", pady=2)
        self.txt_prompts.insert("1.0", "1. 첫 번째 장면 설명\n2. 두 번째 장면 설명\n3. 세 번째 장면 설명")
        
        # ========== 하단 버튼 ==========
        btn_row = ctk.CTkFrame(main, fg_color="transparent")
        btn_row.pack(fill="x", pady=20)
        
        # Edit Lyrics 버튼 (아웃라인)
        self.btn_edit_lyrics = ctk.CTkButton(
            btn_row, text="✏ Edit Lyrics",
            fg_color="transparent", hover_color="#1e1e3f",
            border_color="#6366f1", border_width=2,
            text_color="white", corner_radius=22, height=48, width=120,
            font=("Arial", 13),
            command=self.open_lyrics_editor,
            state="disabled"
        )
        self.btn_edit_lyrics.pack(side="left", padx=5)
        
        # Start Generation 버튼 (보라-파랑 그라데이션 효과)
        self.btn_run = ctk.CTkButton(
            btn_row, text="✦ Start Generation",
            fg_color=("#8b5cf6", "#6366f1"),  # 그라데이션 효과
            hover_color="#a78bfa",
            text_color="white", corner_radius=22, height=48,
            font=("Arial", 14, "bold"),
            command=self.start
        )
        self.btn_run.pack(side="left", fill="x", expand=True, padx=5)
        
        # 원형 프로그레스 + 스피너
        progress_frame = ctk.CTkFrame(btn_row, fg_color="transparent")
        progress_frame.pack(side="right", padx=5)
        
        self.progress_bar = ctk.CTkProgressBar(
            progress_frame, width=42, height=42,
            progress_color="#7c3aed", fg_color="#1e1e3f",
            corner_radius=21
        )
        self.progress_bar.pack(side="left")
        self.progress_bar.set(0)
        
        # 진행률 퍼센트 라벨
        self.lbl_progress_pct = ctk.CTkLabel(
            progress_frame, text="0%",
            text_color="#a78bfa", font=("Arial", 11, "bold")
        )
        self.lbl_progress_pct.pack(side="left", padx=5)
        
        # 상태 라벨 (스피너 + 텍스트)
        self.spinner_chars = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.spinner_idx = 0
        self.is_processing = False
        
        self.lbl_status = ctk.CTkLabel(
            main, text="대기 중",
            text_color="#6366f1", font=("Arial", 11)
        )
        self.lbl_status.pack(pady=8)
    
    def activate_pro_license(self):
        """Pro 라이선스 활성화 다이얼로그"""
        dialog = ctk.CTkInputDialog(
            text="구매한 라이선스 키를 입력하세요:",
            title="🔑 Pro 버전 인증"
        )
        user_key = dialog.get_input()
        
        if user_key:
            if validate_license_key(user_key):
                self.is_pro = True
                openai_key = self.entries["openai_key"].get().strip()
                save_config(openai_key, is_pro=True)
                
                self.lbl_license.configure(
                    text="✨ PRO 버전 활성화됨 (워터마크 없음)",
                    text_color="#4ade80",
                    font=("Arial", 11, "bold")
                )
                messagebox.showinfo(
                    "🎉 인증 성공!",
                    "Pro 버전이 활성화되었습니다!\n\n이제 워터마크 없이 영상이 생성됩니다."
                )
            else:
                messagebox.showerror(
                    "❌ 인증 실패",
                    "올바르지 않은 라이선스 키입니다.\n\n키를 다시 확인해주세요."
                )
    
    def update_status_safe(self, text):
        """스레드 안전한 상태 업데이트"""
        self.after(0, lambda: self.lbl_status.configure(text=text))
    
    def update_progress_safe(self, value):
        """스레드 안전한 진행률 업데이트 (퍼센트 표시)"""
        pct = int(value * 100)
        self.after(0, lambda: self.progress_bar.set(value))
        self.after(0, lambda: self.lbl_progress_pct.configure(text=f"{pct}%"))
    
    def start_spinner(self):
        """스피너 애니메이션 시작"""
        self.is_processing = True
        self._animate_spinner()
    
    def stop_spinner(self):
        """스피너 애니메이션 중지"""
        self.is_processing = False
    
    def _animate_spinner(self):
        """스피너 회전 애니메이션"""
        if self.is_processing:
            spinner = self.spinner_chars[self.spinner_idx % len(self.spinner_chars)]
            current_text = self.lbl_status.cget("text")
            # 스피너 문자 제거 후 새로 추가
            if current_text and current_text[0] in self.spinner_chars:
                current_text = current_text[2:]
            self.lbl_status.configure(text=f"{spinner} {current_text}")
            self.spinner_idx += 1
            self.after(100, self._animate_spinner)  # 100ms 간격
    
    def enable_lyrics_editor_safe(self):
        """가사 편집 버튼 활성화 (스레드 안전)"""
        self.after(0, lambda: self.btn_edit_lyrics.configure(state="normal"))
    
    def select_music_file(self):
        """음악 파일 선택"""
        file_path = filedialog.askopenfilename(
            title="음악 파일 선택",
            filetypes=[
                ("Audio Files", "*.mp3 *.wav *.m4a *.ogg *.flac"),
                ("MP3 Files", "*.mp3"),
                ("WAV Files", "*.wav"),
                ("All Files", "*.*")
            ]
        )
        
        if file_path:
            is_valid, duration, error = validate_audio_file(file_path)
            
            if is_valid:
                self.imported_audio_path = file_path
                filename = os.path.basename(file_path)
                if duration > 0:
                    self.lbl_music_status.configure(
                        text=f"✅ {filename} ({duration:.1f}초)"
                    )
                else:
                    self.lbl_music_status.configure(text=f"✅ {filename}")
                logger.info(f"음악 파일 선택: {file_path}")
                
                # 🎯 가사 입력란은 비활성화하지 않음 (힌트로 계속 사용)
            else:
                self.imported_audio_path = None
                messagebox.showwarning("파일 오류", error)
        else:
            self.imported_audio_path = None
            self.lbl_music_status.configure(text="선택된 파일 없음 (ElevenLabs 성우 사용)")
    
    def open_lyrics_editor(self):
        """가사 편집기 열기"""
        if not self.whisper_segments:
            messagebox.showinfo("안내", "먼저 영상 생성을 시작하면 Whisper가 가사를 추출합니다.")
            return
        
        def on_save(edited):
            self.edited_lyrics = edited
            logger.info(f"✏️ 가사 수정 완료: {len(edited)}개 구문")
        
        LyricsEditorDialog(self, self.whisper_segments, on_save)
    
    def start(self):
        """생성 시작"""
        openai_key = self.entries["openai_key"].get().strip()
        
        title = self.entry_title.get().strip() or "Project"
        script = self.txt_script.get("1.0", "end").strip()
        prompts = [l.strip() for l in self.txt_prompts.get("1.0", "end").strip().split('\n') if l.strip()]
        selected_style = self.combo_style.get()
        engine_mode = "dall-e"  # DALL-E만 사용
        beat_sync = self.beat_sync_var.get()
        
        if not openai_key:
            messagebox.showwarning("입력 필요", "OpenAI 키는 필수입니다.")
            return
        
        if not self.imported_audio_path:
            messagebox.showwarning(
                "입력 필요",
                "음악 파일(MP3/WAV)을 선택해주세요."
            )
            return
        
        if not prompts:
            messagebox.showwarning("입력 필요", "이미지 프롬프트를 하나 이상 입력해주세요.")
            return
        
        save_config(openai_key, is_pro=self.is_pro)
        
        self.btn_run.configure(state="disabled", text="⏳ 진행 중...")
        self.btn_edit_lyrics.configure(state="disabled")
        self.progress_bar.set(0)
        self.lbl_progress_pct.configure(text="0%")
        self.update_status_safe("영상 생성 시작...")
        self.start_spinner()  # 스피너 시작
        self.edited_lyrics = None
        self.whisper_segments = None
        
        threading.Thread(
            target=self.process,
            args=(openai_key, title, script, prompts, 
                  selected_style, engine_mode, beat_sync),
            daemon=True
        ).start()
    
    def process(self, openai_key, title, script, prompts,
                selected_style, engine_mode, beat_sync):
        """백그라운드 처리"""
        try:
            client = OpenAI(api_key=openai_key)
            
            self.update_status_safe("🚀 작업 시작...")
            self.update_progress_safe(0.1)
            
            def image_progress(current, total):
                progress = 0.2 + (current / total) * 0.4
                self.update_progress_safe(progress)
            
            audio, imgs = generate_assets(
                client=client,
                scenes=prompts,
                script_text=script,
                style_key=selected_style,
                imported_audio=self.imported_audio_path,
                progress_callback=image_progress,
                status_callback=self.update_status_safe
            )
            
            self.update_progress_safe(0.6)
            
            # Whisper로 가사 추출 (가사 힌트 사용)
            self.update_status_safe("📝 Whisper 가사 추출 중...")
            segs = transcribe_with_lyrics_hint(client, audio, script)
            self.whisper_segments = group_words_to_phrases(segs)
            
            # 가사 편집 버튼 활성화
            self.enable_lyrics_editor_safe()
            
            self.update_progress_safe(0.65)
            self.update_status_safe("📦 백업 중...")
            
            backup_project(title, script, prompts, audio, imgs)
            
            self.update_progress_safe(0.7)
            self.update_status_safe("🎬 영상 편집 중...")
            
            is_imported = bool(self.imported_audio_path)
            output = f"MusicVideo_V27_{random.randint(1000, 9999)}.mp4"
            
            edit_video(
                client=client,
                audio_path=audio,
                img_paths=imgs,
                output_name=output,
                is_imported_music=is_imported,
                lyrics_hint=script,
                edited_lyrics=self.edited_lyrics,
                beat_sync_enabled=beat_sync,
                is_pro=self.is_pro,
                status_callback=self.update_status_safe
            )
            
            self.update_progress_safe(1.0)
            self.update_status_safe("✨ 완료!")
            
            self.after(0, lambda: messagebox.showinfo(
                "성공! 🎉",
                f"뮤직비디오가 완성되었습니다!\n\n📁 파일: {output}\n\n"
                f"{'🥁 비트 싱크 적용됨' if beat_sync and LIBROSA_AVAILABLE else ''}"
            ))
            
            logger.info(f"✅ 작업 완료: {output}")
            
        except Exception as e:
            logger.error(f"작업 실패: {e}")
            self.update_status_safe("❌ 실패")
            self.update_progress_safe(0)
            
            error_msg = str(e)
            self.after(0, lambda: messagebox.showerror("오류 발생", error_msg))
        
        finally:
            self.stop_spinner()  # 스피너 중지
            self.after(0, lambda: self.btn_run.configure(
                state="normal",
                text="✦ Start Generation"
            ))


# ==========================================
# [MAIN] 진입점
# ==========================================
if __name__ == "__main__":
    logger.info("=" * 50)
    logger.info("Shorts Maker V27 시작")
    logger.info(f"librosa 사용 가능: {LIBROSA_AVAILABLE}")
    logger.info("=" * 50)
    
    app = ShortsMakerV27()
    app.mainloop()
