import base64
import os
import time
import json
import traceback
import requests
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import TranslationRecord, UploadedFile, SignLanguageGesture
from .views_utils import translate_text, dub_video
import gtts  # Google Text-to-Speech
from pathlib import Path
from typing import Optional, Tuple

# Import your large sign language database
from .sign_db_large import sign_db

# -------------------------------
# Optional Libraries
# -------------------------------
try:
    import ffmpeg
    FFMPEG_AVAILABLE = True
except ImportError:
    FFMPEG_AVAILABLE = False
try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False

try:
    import easyocr
    EASY_OCR_AVAILABLE = True
except ImportError:
    EASY_OCR_AVAILABLE = False

GOOGLE_VISION_API_KEY = os.getenv("GOOGLE_VISION_API_KEY", "").strip()
GOOGLE_VISION_AVAILABLE = bool(GOOGLE_VISION_API_KEY)

try:
    import nltk
    from nltk.tokenize import word_tokenize
except ImportError:
    import subprocess
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "nltk"])
    import nltk
    from nltk.tokenize import word_tokenize

# Ensure required NLTK data
for pkg in ['punkt', 'punkt_tab']:
    try:
        nltk.data.find(f'tokenizers/{pkg}')
    except LookupError:
        nltk.download(pkg, quiet=True)

try:
    from deep_translator import GoogleTranslator
    TRANSLATOR_AVAILABLE = True
except ImportError:
    TRANSLATOR_AVAILABLE = False
try:
    from gtts import gTTS
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False
try:
    from langdetect import detect, DetectorFactory
    DetectorFactory.seed = 0
    LANGDETECT_AVAILABLE = True
except:
    LANGDETECT_AVAILABLE = False

# Mapping between ISO language codes used in the UI and Tesseract OCR codes
TESSERACT_LANG_MAP = {
    'auto': 'eng',
    'en': 'eng',
    'hi': 'hin',
    'bn': 'ben',
    'te': 'tel',
    'ta': 'tam',
    'ml': 'mal',
    'mr': 'mar',
    'gu': 'guj',
    'pa': 'pan',
    'ur': 'urd',
    'kn': 'kan',
    'or': 'ori',
    'od': 'ori',
    'sa': 'san',
    'si': 'sin',
    'ne': 'nep',
    'as': 'asm',
    'es': 'spa',
    'fr': 'fra',
    'de': 'deu',
    'it': 'ita',
    'pt': 'por',
    'ru': 'rus',
    'ja': 'jpn',
    'ko': 'kor',
    'zh': 'chi_sim',
    'zh-cn': 'chi_sim',
    'zh-tw': 'chi_tra',
    'ar': 'ara',
    'th': 'tha',
    'vi': 'vie',
    'id': 'ind',
    'ms': 'msa',
    'tr': 'tur',
    'pl': 'pol',
    'nl': 'nld',
    'sv': 'swe',
    'da': 'dan',
    'no': 'nor',
    'fi': 'fin',
    'cs': 'ces',
    'hu': 'hun',
    'ro': 'ron',
    'bg': 'bul',
    'hr': 'hrv',
    'sk': 'slk',
    'sl': 'slv',
    'et': 'est',
    'lv': 'lav',
    'lt': 'lit'
}


def resolve_ocr_language(requested_ocr: Optional[str], source_hint: Optional[str]) -> str:
    """
    Determine the OCR language to use based on the explicit OCR language
    (when provided) or the source language picked by the user.
    """
    if requested_ocr:
        requested = requested_ocr.strip().lower()
        if requested and requested != 'auto':
            return TESSERACT_LANG_MAP.get(requested, requested)

    if source_hint:
        hint = source_hint.strip().lower()
        if hint and hint != 'auto':
            return TESSERACT_LANG_MAP.get(hint, hint)

    return 'eng'


EASY_OCR_READERS = {}
GOOGLE_VISION_ENDPOINT = "https://vision.googleapis.com/v1/images:annotate"


def extract_text_with_pytesseract(image, lang_code: str) -> Optional[str]:
    if not OCR_AVAILABLE or image is None:
        return None
    try:
        text = pytesseract.image_to_string(image, lang=lang_code)
        return text.strip() or None
    except Exception as exc:
        print(f"pytesseract error ({lang_code}): {exc}")
        return None


def _get_easyocr_reader(lang_hint: str):
    if not EASY_OCR_AVAILABLE:
        return None
    lang = (lang_hint or 'en').lower()
    if lang == 'auto':
        lang = 'en'
    languages = [lang]
    if lang != 'en':
        languages.append('en')
    key = tuple(languages)
    reader = EASY_OCR_READERS.get(key)
    if reader:
        return reader
    try:
        reader = easyocr.Reader(languages, gpu=False)
        EASY_OCR_READERS[key] = reader
        return reader
    except Exception as exc:
        print(f"EasyOCR init error ({languages}): {exc}")
        if languages != ['en']:
            return _get_easyocr_reader('en')
        return None


def extract_text_with_easyocr(image_path: str, lang_hint: str) -> Optional[str]:
    reader = _get_easyocr_reader(lang_hint)
    if reader is None:
        return None
    try:
        result = reader.readtext(image_path, detail=0)
        combined = "\n".join(result).strip()
        return combined or None
    except Exception as exc:
        print(f"EasyOCR read error: {exc}")
        return None


def extract_text_with_google_vision(image_path: str, lang_hint: str) -> Optional[str]:
    if not (GOOGLE_VISION_AVAILABLE and image_path):
        return None
    try:
        with open(image_path, "rb") as image_file:
            content = base64.b64encode(image_file.read()).decode('utf-8')

        language_hints = []
        if lang_hint and lang_hint != 'auto':
            language_hints.append(lang_hint)

        payload = {
            "requests": [{
                "image": {"content": content},
                "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
                "imageContext": {"languageHints": language_hints or ["en"]}
            }]
        }
        response = requests.post(
            f"{GOOGLE_VISION_ENDPOINT}?key={GOOGLE_VISION_API_KEY}",
            json=payload,
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        annotations = data.get("responses", [{}])[0]
        text = annotations.get("fullTextAnnotation", {}).get("text", "")
        return text.strip() or None
    except Exception as exc:
        print(f"Google Vision request error: {exc}")
        return None


def extract_text_from_image(image, image_path: str, pytesseract_lang: str, lang_hint: str) -> Tuple[str, str]:
    """
    Attempts OCR using Google Vision first, followed by pytesseract and EasyOCR.
    Returns extracted text and the engine name used.
    """
    if GOOGLE_VISION_AVAILABLE:
        text = extract_text_with_google_vision(image_path, lang_hint)
        if text:
            return text, 'google_vision'

    if OCR_AVAILABLE and image is not None:
        text = extract_text_with_pytesseract(image, pytesseract_lang)
        if text:
            return text, 'pytesseract'

    if EASY_OCR_AVAILABLE:
        text = extract_text_with_easyocr(image_path, lang_hint)
        if text:
            return text, 'easyocr'

    return "", 'none'

# -------------------------------
# Media Directories
# -------------------------------
os.makedirs("media/audio", exist_ok=True)
os.makedirs("media/videos", exist_ok=True)
os.makedirs("media/output", exist_ok=True)

# -------------------------------
# Page Views
# -------------------------------


def home(request):
    return render(request, 'index.html')


def speech_translation(request):
    return render(request, 'speech_translation.html')


def text_to_sign(request):
    return render(request, 'text_to_sign.html')


def sign_to_text(request):
    return render(request, 'sign_to_text.html')


def document_translation(request):
    return render(request, 'document_translation.html')


def image_translation(request):
    return render(request, 'image_translation.html')


def video_dubbing(request):
    return render(request, 'video_dubbing.html')


# -------------------------------
# ✅ Speech Translation API
# -------------------------------

@csrf_exempt
@require_http_methods(["POST"])
def stop_recording(request):
    """Speech translation API — handles speech → text → translation → audio"""
    try:
        data = json.loads(request.body)
        transcript = data.get('transcript', '').strip()
        target_lang = data.get('target_language', 'en')
        source_lang = data.get('source_language', 'auto')

        if not transcript:
            return JsonResponse({'status': 'error', 'error': 'No transcript provided'})

        # Translate
        translated_text, source_lang = translate_text(
            transcript, source_lang, target_lang)

        # Optional Text-to-Speech (TTS)
        audio_url = None
        if TTS_AVAILABLE:
            try:
                filename = f"translated_{int(time.time())}.mp3"
                path = os.path.join("media/audio", filename)
                gTTS(text=translated_text, lang=target_lang).save(path)
                audio_url = f"/media/audio/{filename}"
            except Exception as e:
                print("TTS error:", e)

        # Save record
        TranslationRecord.objects.create(
            original_text=transcript,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type='speech'
        )

        return JsonResponse({
            'status': 'success',
            'original_text': transcript,
            'source_language': source_lang,
            'translated_text': translated_text,
            'audio_url': audio_url
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'error': str(e)})

# -------------------------------
# ✅ Stop Audio Upload (manual file)
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def stop_audio_upload(request):
    """Handles saving uploaded audio files"""
    try:
        if 'file' in request.FILES:
            file = request.FILES['file']
            audio_path = os.path.join(
                "media/audio", f"{int(time.time())}_{file.name}")
            with open(audio_path, 'wb+') as destination:
                for chunk in file.chunks():
                    destination.write(chunk)
            return JsonResponse({'status': 'success', 'audio_path': f"/{audio_path}"})
        return JsonResponse({'status': 'error', 'message': 'No file received'})
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'message': str(e)})
# -------------------------------
# Helper: ASL-style Fingerspelling
# -------------------------------


def generate_fingerspelling(word):
    """Generate realistic ASL-style finger gestures for each alphabet letter."""
    asl_alphabet = {
        'A': ('✊', "Fist closed, thumb along the side"),
        'B': ('🖐️', "Palm out, fingers together, thumb across palm"),
        'C': ('🤲', "Curve hand to form a 'C' shape"),
        'D': ('☝️', "Index up, thumb and middle touch to form 'D'"),
        'E': ('🤏', "Fingers bent toward palm, thumb touching tips"),
        'F': ('👌', "Thumb and index make a circle, others extended"),
        'G': ('👉', "Index and thumb parallel, pointing sideways"),
        'H': ('✌️', "Index and middle finger together, pointing sideways"),
        'I': ('🤙', "Little finger extended, others closed"),
        'J': ('🤟', "Little finger draws 'J' in air"),
        'K': ('✌️', "Index and middle raised with thumb between them"),
        'L': ('🫱', "Index and thumb form an 'L' shape"),
        'M': ('✊', "Thumb tucked under three fingers"),
        'N': ('✊', "Thumb tucked under two fingers"),
        'O': ('🫢', "Hand forms an 'O' shape"),
        'P': ('🫵', "Like 'K' but tilted downward"),
        'Q': ('👇', "Like 'G' but pointing downward"),
        'R': ('🤞', "Index crossed over middle finger"),
        'S': ('✊', "Fist closed, thumb across front"),
        'T': ('✊', "Thumb between index and middle finger"),
        'U': ('✌️', "Index and middle together pointing upward"),
        'V': ('✌️', "Index and middle apart forming 'V'"),
        'W': ('🖖', "Three fingers up forming 'W'"),
        'X': ('☝️', "Index bent like a hook"),
        'Y': ('🤙', "Thumb and pinky extended, others closed"),
        'Z': ('✍️', "Index draws a 'Z' in air")
    }

    gestures = []
    for ch in word:
        if ch.isalpha():
            letter = ch.upper()
            if letter in asl_alphabet:
                emoji, desc = asl_alphabet[letter]
                gestures.append({
                    'word': letter,
                    'gesture': emoji,
                    'description': f"ASL sign for '{letter}': {desc}"
                })
            else:
                gestures.append({
                    'word': letter,
                    'gesture': "✋",
                    'description': f"No ASL mapping found for '{letter}'"
                })
        else:
            gestures.append({
                'word': ch,
                'gesture': "🔣",
                'description': f"Non-letter symbol '{ch}'"
            })
    return gestures


# -------------------------------
# API: Text → Sign Language
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def api_text_to_sign(request):
    try:
        data = json.loads(request.body)
        text = data.get('text', '').strip()

        if not text:
            return JsonResponse({'status': 'error', 'message': 'No text provided.'})

        words = word_tokenize(text.lower())
        gestures = []

        for word in words:
            if word in sign_db:
                gestures.append({
                    'word': word,
                    'gesture': sign_db[word].split()[0],
                    'description': sign_db[word]
                })
            else:
                gestures.extend(generate_fingerspelling(word))

        return JsonResponse({
            'status': 'success',
            'input_text': text,
            'sign_gestures': gestures
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'message': str(e)})


@csrf_exempt
def translate_sign_text(request):
    """
    Receives detected sign text (e.g. 'thank you'),
    translates it to target language (e.g. 'hi' → 'धन्यवाद'),
    and returns the translated text.
    """
    try:
        if request.method != "POST":
            return JsonResponse({"error": "Only POST allowed"}, status=405)

        data = json.loads(request.body.decode("utf-8"))
        detected_text = data.get("detected_text", "")
        target_lang = data.get("target_lang", "en")

        if not detected_text:
            return JsonResponse({"error": "No detected text provided"}, status=400)

        if not TRANSLATOR_AVAILABLE:
            translated_text = f"Translator not installed, text: {detected_text}"
        else:
            translated_text = GoogleTranslator(
                source="auto", target=target_lang).translate(detected_text)

        response = {
            "original_text": detected_text,
            "translated_text": translated_text,
            "target_lang": target_lang,
        }
        return JsonResponse(response, status=200)

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)

# -------------------------------
# Upload Document Translation
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def upload_document(request):
    try:
        if 'file' not in request.FILES:
            return JsonResponse({'error': 'No file uploaded'})

        file = request.FILES['file']
        uploaded = UploadedFile.objects.create(
            file=file, file_type='document', original_filename=file.name)

        file_path = uploaded.file.path
        text = ""
        source_lang_hint = (request.POST.get('source_language', 'auto') or 'auto').strip()
        requested_ocr_lang = request.POST.get('ocr_language', '')
        ocr_lang = resolve_ocr_language(requested_ocr_lang, source_lang_hint)
        pytesseract_lang = ocr_lang.lower().strip()

        ocr_engine = 'none'

        if file.name.lower().endswith(".pdf"):
            try:
                import fitz  # PyMuPDF
                with fitz.open(file_path) as pdf:
                    for page in pdf:
                        text += page.get_text()
                ocr_engine = 'pdf_text'
            except Exception:
                text = "PDF text extraction failed."
        else:
            image = None
            if PIL_AVAILABLE:
                try:
                    image = Image.open(file_path)
                    if image.mode != 'RGB':
                        image = image.convert('RGB')
                except Exception as img_error:
                    print(f"Image open error for document: {img_error}")

            extracted_text, ocr_engine = extract_text_from_image(
                image, file_path, pytesseract_lang, source_lang_hint)
            text = extracted_text or ""
            if not text.strip():
                if not (OCR_AVAILABLE or EASY_OCR_AVAILABLE):
                    text = "OCR not available."
                else:
                    text = "No text found"

        if not text.strip():
            text = "No readable text found in document."

        target_lang = request.POST.get('target_language', 'en')
        translated_text, source_lang = translate_text(
            text, source_lang_hint or 'auto', target_lang)

        TranslationRecord.objects.create(
            original_text=text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type='document'
        )

        return JsonResponse({
            'status': 'success',
            'extracted_text': text,
            'translated_text': translated_text,
            'ocr_language': pytesseract_lang,
            'source_language': source_lang,
            'ocr_engine': ocr_engine
        })
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'error': str(e)})


# -------------------------------
# Upload Image Translation
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def upload_image(request):
    """
    Handle image OCR and translation.
    Provides clearer error reporting when OCR dependencies are missing
    or when OCR fails.
    """
    try:
        if 'file' not in request.FILES:
            return JsonResponse(
                {'status': 'error', 'error': 'No image uploaded'},
                status=400
            )

        if not (PIL_AVAILABLE or EASY_OCR_AVAILABLE):
            return JsonResponse(
                {
                    'status': 'error',
                    'error': 'Neither Pillow nor EasyOCR is installed. Install Pillow for pytesseract or EasyOCR for fallback OCR.'
                },
                status=500
            )

        if not (OCR_AVAILABLE or EASY_OCR_AVAILABLE):
            return JsonResponse(
                {
                    'status': 'error',
                    'error': 'No OCR engine available. Install Tesseract+pytesseract or easyocr to enable text extraction.'
                },
                status=500
            )

        file = request.FILES['file']
        uploaded = UploadedFile.objects.create(
            file=file, file_type='image', original_filename=file.name)

        target_lang = (request.POST.get('target_language', 'en') or 'en').strip()
        source_lang_hint = (request.POST.get('source_language', 'auto') or 'auto').strip()
        requested_ocr_lang = request.POST.get('ocr_language', '')
        ocr_lang = resolve_ocr_language(requested_ocr_lang, source_lang_hint)
        pytesseract_lang = ocr_lang.lower().strip()

        image = None
        if PIL_AVAILABLE:
            try:
                image = Image.open(uploaded.file.path)
                if image.mode != 'RGB':
                    image = image.convert('RGB')
            except Exception as img_error:
                if not EASY_OCR_AVAILABLE:
                    return JsonResponse(
                        {
                            'status': 'error',
                            'error': f'Failed to open image: {img_error}'
                        },
                        status=400
                    )
                print(f"PIL open warning: {img_error}")

        extracted_text, ocr_engine = extract_text_from_image(
            image, uploaded.file.path, pytesseract_lang, source_lang_hint)

        if not extracted_text.strip():
            extracted_text = "No text found"

        translated_text, source_lang = translate_text(
            extracted_text, source_lang_hint or 'auto', target_lang)

        TranslationRecord.objects.create(
            original_text=extracted_text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type='image'
        )

        return JsonResponse({
            'status': 'success',
            'extracted_text': extracted_text,
            'translated_text': translated_text,
            'ocr_language': pytesseract_lang,
            'target_language': target_lang,
            'source_language': source_lang,
            'ocr_engine': ocr_engine
        })
    except Exception as e:
        traceback.print_exc()
        return JsonResponse(
            {'status': 'error', 'error': str(e)},
            status=500
        )

# -------------------------------
# Upload Video for Dubbing
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def upload_video(request):
    try:
        if 'file' not in request.FILES:
            return JsonResponse({'status': 'error', 'error': 'No file uploaded'})

        file = request.FILES['file']
        video_path = os.path.join(
            "media/videos", f"{int(time.time())}_{file.name}")
        with open(video_path, 'wb+') as dest:
            for chunk in file.chunks():
                dest.write(chunk)

        target_lang = request.POST.get('target_language', 'en')
        source_lang = request.POST.get('source_language', 'auto')

        # Extract audio from video first
        audio_path = os.path.join(
            "media/audio", f"extracted_{int(time.time())}.wav")

        try:
            # Use ffmpeg to extract audio
            import ffmpeg
            ffmpeg.input(video_path).output(audio_path, acodec='pcm_s16le',
                                            ac=1, ar='16000').run(overwrite_output=True, quiet=True)

            # Convert audio to text
            from .views_utils import speech_to_text
            original_text = speech_to_text(audio_path)

            if not original_text or original_text.startswith("[SpeechRecognition not installed]"):
                original_text = "Audio extraction failed - using placeholder text"

            # Translate the text
            translated_text, detected_source_lang = translate_text(
                original_text, source_lang, target_lang)

            # Dub the video with translated text
            dubbed_video_path, tts_audio_path = dub_video(
                video_path, translated_text, target_lang)

            if not dubbed_video_path:
                return JsonResponse({'status': 'error', 'error': 'Video dubbing failed'})

            # Save translation record
            TranslationRecord.objects.create(
                original_text=original_text,
                translated_text=translated_text,
                source_language=detected_source_lang,
                target_language=target_lang,
                translation_type='video'
            )

            return JsonResponse({
                'status': 'success',
                'original_text': original_text,
                'translated_text': translated_text,
                'source_language': detected_source_lang,
                'dubbed_video_url': f"/{dubbed_video_path}"
            })

        except Exception as e:
            print(f"Error in video processing: {e}")
            # Fallback: just dub with a placeholder text
            placeholder_text = f"Video dubbed to {target_lang}"
            dubbed_video_path, tts_audio_path = dub_video(
                video_path, placeholder_text, target_lang)

            if not dubbed_video_path:
                return JsonResponse({'status': 'error', 'error': 'Video dubbing failed'})

            return JsonResponse({
                'status': 'success',
                'original_text': 'Audio extraction failed',
                'translated_text': placeholder_text,
                'source_language': 'unknown',
                'dubbed_video_url': f"/{dubbed_video_path}"
            })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'error': str(e)})

# -------------------------------
# Audio Upload API (for manual file uploads)
# -------------------------------


@csrf_exempt
@require_http_methods(["POST"])
def upload_audio_file(request):
    """
    Handles uploading audio files manually and converts to WAV format if needed.
    """
    try:
        if 'file' not in request.FILES:
            return JsonResponse({
                'status': 'error',
                'message': 'No file received'
            })

        file = request.FILES['file']

        # Validate file type
        allowed_types = ['audio/mpeg', 'audio/mp3', 'audio/wav', 'audio/wave',
                         'audio/mp4', 'audio/m4a', 'audio/ogg', 'audio/webm',
                         'audio/x-m4a', 'audio/x-wav']

        if file.content_type not in allowed_types and not file.name.lower().endswith(('.mp3', '.wav', '.m4a', '.ogg', '.webm', '.mp4')):
            return JsonResponse({
                'status': 'error',
                'message': 'Unsupported audio format. Please upload MP3, WAV, M4A, OGG, or WebM files.'
            })

        # Save uploaded file
        timestamp = int(time.time())
        original_filename = file.name
        original_path = os.path.join(
            "media/audio", f"uploaded_{timestamp}_{original_filename}")

        with open(original_path, 'wb+') as destination:
            for chunk in file.chunks():
                destination.write(chunk)

        # Convert to WAV format for speech recognition (if not already WAV)
        wav_path = os.path.join("media/audio", f"converted_{timestamp}.wav")

        try:
            if FFMPEG_AVAILABLE and not original_path.lower().endswith('.wav'):
                # Convert to WAV using ffmpeg
                import ffmpeg
                (
                    ffmpeg
                    .input(original_path)
                    .output(wav_path, acodec='pcm_s16le', ac=1, ar='16000')
                    .overwrite_output()
                    .run(quiet=True, capture_stdout=True, capture_stderr=True)
                )
                audio_path = wav_path
            else:
                # Use original file if it's already WAV or ffmpeg not available
                audio_path = original_path
        except Exception as e:
            print(f"Audio conversion error: {e}")
            # If conversion fails, try using original file
            audio_path = original_path

        return JsonResponse({
            'status': 'success',
            'message': 'Audio file uploaded successfully',
            'audio_path': audio_path
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'message': f'Upload failed: {str(e)}'})


@csrf_exempt
@require_http_methods(["POST"])
def process_audio(request):
    """
    Process uploaded audio file for speech-to-text and translation.
    """
    try:
        data = json.loads(request.body)
        audio_path = data.get('audio_path', '').strip()
        target_lang = data.get('target_language', 'en')
        source_lang = data.get('source_language', 'auto')

        if not audio_path:
            return JsonResponse({'status': 'error', 'error': 'No audio path provided'})

        # Check if file exists
        if not os.path.exists(audio_path):
            return JsonResponse({
                'status': 'error',
                'error': f'Audio file not found: {audio_path}'
            })

        # Convert audio to text
        from .views_utils import speech_to_text
        original_text = speech_to_text(audio_path)

        # Check for errors in speech recognition
        if not original_text:
            return JsonResponse({
                'status': 'error',
                'error': 'No speech detected in the audio file. Please ensure the audio contains clear speech.'
            })

        if original_text.startswith("[SpeechRecognition not installed]"):
            return JsonResponse({
                'status': 'error',
                'error': 'Speech recognition not available. Please install SpeechRecognition library.'
            })

        if original_text.startswith("Speech recognition failed"):
            return JsonResponse({
                'status': 'error',
                'error': f'Speech recognition failed: {original_text}'
            })

        if original_text == "No speech detected in audio file":
            return JsonResponse({
                'status': 'error',
                'error': 'No speech detected in the audio file. Please check the audio quality and try again.'
            })

        # Translate the text
        translated_text, detected_source_lang = translate_text(
            original_text, source_lang, target_lang)

        # Check if translation failed
        if translated_text.startswith("Translation failed"):
            return JsonResponse({
                'status': 'error',
                'error': f'Translation failed: {translated_text}'
            })

        # Generate TTS audio
        audio_url = None
        if TTS_AVAILABLE:
            try:
                filename = f"translated_{int(time.time())}.mp3"
                tts_path = os.path.join("media/audio", filename)
                gTTS(text=translated_text, lang=target_lang).save(tts_path)
                audio_url = f"/media/audio/{filename}"
            except Exception as e:
                print(f"TTS error: {e}")
                # Don't fail if TTS fails, just continue without audio

        # Save translation record
        try:
            TranslationRecord.objects.create(
                original_text=original_text,
                translated_text=translated_text,
                source_language=detected_source_lang,
                target_language=target_lang,
                translation_type='speech'
            )
        except Exception as e:
            print(f"Error saving translation record: {e}")
            # Don't fail if database save fails

        return JsonResponse({
            'status': 'success',
            'original_text': original_text,
            'translated_text': translated_text,
            'source_language': detected_source_lang,
            'audio_url': audio_url
        })

    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'error': 'Invalid JSON data'})
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'error': f'Processing failed: {str(e)}'})
