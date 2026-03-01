from django.conf import settings
from gtts import gTTS
from .models import UploadedFile, TranslationRecord
from PIL import Image
import pytesseract
import os
import time
import json
import traceback
import ffmpeg
import io
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from docx import Document

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except ImportError:
    arabic_reshaper = None
    def get_display(text): return text

from django.shortcuts import render, redirect
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from .models import UploadedFile, TranslationRecord, SignLanguageGesture
from .views_utils import translate_text, dub_video, speech_to_text
from .sign_db_large import sign_db
from pathlib import Path

# -------------------------------
# Optional Libraries
# -------------------------------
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

# -------------------------------
# Media Directories
# -------------------------------
os.makedirs("media/audio", exist_ok=True)
os.makedirs("media/videos", exist_ok=True)
os.makedirs("media/output", exist_ok=True)

# -------------------------------
# Page Views
# -------------------------------



from django.contrib.auth.decorators import login_required

def home(request):
    if not request.user.is_authenticated:
        return redirect('login')
    return render(request, 'index.html')


@login_required
def text_to_sign(request):
    return render(request, 'text_to_sign.html')


@login_required
def sign_to_text(request):
    return render(request, 'sign_to_text.html')


@login_required
def document_translation(request):
    return render(request, 'document_translation.html')


@login_required
def image_translation(request):
    return render(request, 'image_translation.html')


@login_required
def video_dubbing(request):
    return render(request, 'video_dubbing.html')


@login_required
def real_time_conversation(request):
    return render(request, 'real_time_conversation.html')


@login_required
def meeting_live_translation(request):
    return render(request, 'meeting_translation.html')


@login_required
def workspace_list(request):
    return render(request, 'workspace_list.html')


@login_required
def workspace_detail(request, workspace_id):
    return render(request, 'workspace.html', {'workspace_id': workspace_id})


@login_required
def shared_clipboard(request):
    return render(request, 'clipboard.html')


def api_docs(request):
    return render(request, 'api_docs.html')


@login_required
def live_sign_detection(request):
    return render(request, 'live_sign.html')



# -------------------------------
# ✅ Speech Translation API
# -------------------------------


# Set your OpenAI API key
# better to store in environment variables
# views.py






def index(request):
    return render(request, "index.html")


 



@login_required
def speech_translation(request):
    return render(request, 'speech_translation.html')



@csrf_exempt
def translate_speech(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST request required"}, status=400)

    audio_file = request.FILES.get("audio_file")
    target_lang = request.POST.get("target_language", "en")
    speaker_id = request.session.get('speaker_id', 'User_1') # Default or session based

    if not audio_file:
        return JsonResponse({"error": "No audio file provided"}, status=400)

    try:
        ts = int(time.time())
        audio_path = os.path.join("media/audio", f"uploaded_{ts}_{audio_file.name}")
        with open(audio_path, "wb+") as dest:
            for chunk in audio_file.chunks():
                dest.write(chunk)

        # Convert to WAV if needed
        try:
            from pathlib import Path
            ext = Path(audio_path).suffix.lower()
            if ext not in [".wav", ".flac", ".aiff", ".aif"]:
                converted_path = os.path.join("media/audio", f"converted_{ts}.wav")
                if FFMPEG_AVAILABLE:
                    import ffmpeg
                    ffmpeg.input(audio_path).output(
                        converted_path,
                        acodec='pcm_s16le', ac=1, ar='16000'
                    ).run(overwrite_output=True, quiet=True)
                    audio_path = converted_path
        except Exception as _conv_err:
            ext = Path(audio_path).suffix.lower()
            if ext not in [".wav", ".flac", ".aiff", ".aif"]:
                return JsonResponse({
                    "error": "Audio conversion failed. Please install ffmpeg or upload a WAV file."
                }, status=500)

        source_lang_hint = request.POST.get("source_language")
        hints = [source_lang_hint] if source_lang_hint else None
        original_text = speech_to_text(audio_path, hint_langs=hints)

        if not original_text or original_text.startswith("[SpeechRecognition not installed]"):
            return JsonResponse({
                "error": "Speech recognition not available or no speech detected"
            }, status=500)

        src_for_trans = source_lang_hint if source_lang_hint and source_lang_hint != "auto" else "auto"
        translated_text, source_lang = translate_text(original_text, src_for_trans, target_lang)

        audio_url = None
        audio_output_available = False
        if TTS_AVAILABLE:
            try:
                filename = f"translated_{int(time.time())}.mp3"
                tts_path = os.path.join("media/audio", filename)
                gTTS(text=translated_text, lang=target_lang).save(tts_path)
                audio_url = f"/media/audio/{filename}"
                audio_output_available = True
            except Exception:
                pass

        record = TranslationRecord.objects.create(
            original_text=original_text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type="speech"
        )

        shareable_link = request.build_absolute_uri(f'/api/view-translation/{record.id}/')

        return JsonResponse({
            "module": "live_speech_translation",
            "speaker_id": speaker_id,
            "timestamp": record.created_at.isoformat(),
            "detected_language": source_lang,
            "original_text": original_text,
            "translated_text": translated_text,
            "audio_output_available": audio_output_available,
            "audio_url": audio_url,
            "download_options": ["jpg", "pdf", "docx"],
            "shareable_link": shareable_link
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)

@login_required
def view_translation(request, record_id):
    """View a specific translation record (for shareable links)"""
    try:
        record = TranslationRecord.objects.get(id=record_id)
        return JsonResponse({
            "id": record.id,
            "original_text": record.original_text,
            "translated_text": record.translated_text,
            "source_language": record.source_language,
            "target_language": record.target_language,
            "translation_type": record.translation_type,
            "created_at": record.created_at.isoformat()
        })
    except TranslationRecord.DoesNotExist:
        return JsonResponse({"error": "Translation not found"}, status=404)


@csrf_exempt
def translate_conversation(request):
    """API for real-time conversation translation"""
    if request.method != "POST":
        return JsonResponse({"error": "POST request required"}, status=400)

    audio_file = request.FILES.get("audio_file")
    target_lang = request.POST.get("target_language", "en")
    speaker = request.POST.get("speaker", "Speaker_1")
    convo_id = request.POST.get("conversation_id", f"conv_{int(time.time())}")

    if not audio_file:
        return JsonResponse({"error": "No audio file provided"}, status=400)

    try:
        ts = int(time.time())
        audio_path = os.path.join("media/audio", f"convo_{ts}_{audio_file.name}")
        with open(audio_path, "wb+") as dest:
            for chunk in audio_file.chunks():
                dest.write(chunk)

        original_text = speech_to_text(audio_path)
        
        if not original_text or original_text.startswith("[SpeechRecognition"):
             return JsonResponse({"error": "Speech recognition failed"}, status=500)

        translated_text, source_lang = translate_text(original_text, "auto", target_lang)

        # Record the conversation entry
        TranslationRecord.objects.create(
            original_text=original_text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type=f"conversation:{convo_id}:{speaker}"
        )

        return JsonResponse({
            "module": "real_time_conversation",
            "conversation_id": convo_id,
            "speaker": speaker,
            "original_language": source_lang,
            "original_message": original_text,
            "translated_message": translated_text,
            "timestamp": timezone.now().isoformat()
        })

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@csrf_exempt
def translate_meeting_stream(request):
    """API for real-time meeting translation stream processing"""
    if request.method != "POST":
        return JsonResponse({"error": "POST request required"}, status=400)

    audio_chunk = request.FILES.get("audio_chunk")
    target_lang = request.POST.get("target_language", "en")
    platform = request.POST.get("platform", "google_meet")
    meeting_id = request.session.get('meeting_id', f"mtg_{int(time.time())}")

    if not audio_chunk:
        return JsonResponse({"error": "No audio chunk provided"}, status=400)

    try:
        ts = int(time.time() * 1000)
        chunk_path = os.path.join("media/audio", f"mtg_chunk_{ts}.wav")
        
        with open(chunk_path, "wb+") as dest:
            for chunk in audio_chunk.chunks():
                dest.write(chunk)

        original_text = speech_to_text(chunk_path)
        
        if not original_text or original_text.startswith("[SpeechRecognition"):
             # Return low-confidence/silent segment rather than 500
             return JsonResponse({
                 "module": "meeting_live_translation",
                 "platform": platform,
                 "meeting_id": meeting_id,
                 "speaker_id": "Speaker_A",
                 "detected_language": "unknown",
                 "original_text": "",
                 "translated_text": "",
                 "target_language": target_lang,
                 "subtitle_status": "low_confidence",
                 "timestamp": timezone.now().isoformat()
             })

        translated_text, source_lang = translate_text(original_text, "auto", target_lang)

        # Record the meeting entry
        TranslationRecord.objects.create(
            original_text=original_text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type=f"meeting:{meeting_id}"
        )

        return JsonResponse({
            "module": "meeting_live_translation",
            "platform": platform,
            "meeting_id": meeting_id,
            "speaker_id": "Speaker_A", # Simple diarization simulation
            "detected_language": source_lang,
            "original_text": original_text,
            "translated_text": translated_text,
            "target_language": target_lang,
            "subtitle_status": "enabled",
            "voice_output_status": "optional",
            "timestamp": timezone.now().isoformat()
        })

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

@csrf_exempt
@require_http_methods(["POST"])
def stop_recording(request):
    try:
        data = json.loads(request.body)
        transcript = data.get('transcript', '').strip()
        target_lang = data.get('target_language', 'en')
        source_lang = data.get('source_language', 'auto')

        if not transcript:
            return JsonResponse({'status': 'error', 'error': 'No transcript provided'})

        translated_text, detected_source_lang = translate_text(transcript, source_lang, target_lang)

        audio_url = None
        if TTS_AVAILABLE:
            try:
                filename = f"translated_{int(time.time())}.mp3"
                path = os.path.join("media/audio", filename)
                gTTS(text=translated_text, lang=target_lang).save(path)
                audio_url = f"/media/audio/{filename}"
            except Exception:
                pass

        TranslationRecord.objects.create(
            original_text=transcript,
            translated_text=translated_text,
            source_language=detected_source_lang,
            target_language=target_lang,
            translation_type='speech'
        )

        return JsonResponse({
            'status': 'success',
            'original_text': transcript,
            'source_language': detected_source_lang,
            'translated_text': translated_text,
            'audio_url': audio_url
        })
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'error': str(e)})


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
        if "file" not in request.FILES:
            return JsonResponse({"error": "No file uploaded"})

        file = request.FILES["file"]
        target_lang = request.POST.get("target_language", "en")
        source_lang = request.POST.get("source_language", "auto")

        uploaded = UploadedFile.objects.create(
            file=file,
            file_type="document",
            original_filename=file.name
        )

        # Return immediately — the WS consumer will do the actual processing
        return JsonResponse({
            "status": "ready",
            "job_id": str(uploaded.pk),
            "file_path": uploaded.file.path,   # absolute server path for WS consumer
            "file_name": file.name,
            "source_lang": source_lang,
            "target_lang": target_lang,
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)

# -------------------------------
# Upload Image Translation
# -------------------------------


# ----------------------------------------------------
# TESSERACT CONFIG (DYNAMIC PATHS)
# ----------------------------------------------------
# 1. Try to find Tesseract in common Windows paths if not in PATH
TESS_PATHS = [
    r"C:\Main Project\tesseract.exe",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Users\DELL 1125\AppData\Local\Tesseract-OCR\tesseract.exe",
]

tess_found = False
for p in TESS_PATHS:
    if os.path.exists(p):
        pytesseract.pytesseract.tesseract_cmd = p
        tess_found = True
        break

if not tess_found:
    print("WARNING: Tesseract executable not found in common paths. OCR may fail.")

# 2. Set TESSDATA_PREFIX relative to BASE_DIR
os.environ["TESSDATA_PREFIX"] = str(settings.BASE_DIR / "tessdata")


# ----------------------------------------------------
# PDF FONT CONFIG (UNICODE SUPPORT)
# ----------------------------------------------------
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Try to register a Unicode-capable font if available in fonts/ directory
UNICODE_FONT_PATH = settings.BASE_DIR / "fonts" / "NotoSans-Regular.ttf"
DEFAULT_FONT_NAME = "Helvetica"

if UNICODE_FONT_PATH.exists():
    pdfmetrics.registerFont(TTFont('UnicodeFont', str(UNICODE_FONT_PATH)))
    DEFAULT_FONT_NAME = "UnicodeFont"
else:
    print(f"WARNING: Unicode font not found at {UNICODE_FONT_PATH}. Multilingual PDF export may render incorrectly.")


# ----------------------------------------------------
# UPLOAD IMAGE + OCR + TRANSLATE
# ----------------------------------------------------
@csrf_exempt
@require_http_methods(["POST"])
def upload_image(request):
    try:
        # check if file exists
        if 'file' not in request.FILES:
            return JsonResponse({'error': 'No image uploaded'})

        # save file
        file = request.FILES['file']
        uploaded = UploadedFile.objects.create(
            file=file,
            file_type='image',
            original_filename=file.name
        )

        # -------- OPEN IMAGE --------
        try:
            image = Image.open(uploaded.file.path)
            if image.mode != 'RGB':
                image = image.convert('RGB')
        except Exception:
            return JsonResponse({"error": "Invalid image format"})

        # -------- IMAGE TRANSLATION FLOW --------
        from .image_processor import process_image_translation
        
        target_lang = request.POST.get("target_language", "en")
        
        # This function handles OCR, Inpainting, and Reconstruction
        result = process_image_translation(uploaded.file.path, target_lang)
        
        if result["status"] == "success":
            # Save to DB
            TranslationRecord.objects.create(
                original_text=result["extracted_text"],
                translated_text=result["translated_text"],
                source_language="auto", # image_processor handles auto
                target_language=target_lang,
                translation_type="image"
            )
            
            return JsonResponse({
                "status": "success",
                "module": "image_translation",
                "file_name": file.name,
                "extracted_text": result["extracted_text"],
                "translated_text": result["translated_text"],
                "translated_image_url": result["translated_image_url"],
                "original_image_url": result["original_image_url"]
            })
        else:
            return JsonResponse({"error": result.get("message", "Processing failed")}, status=500)

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)})

        # -------- OCR TEXT EXTRACTION + DATA --------
        try:
            # Get full OCR text
            text = pytesseract.image_to_string(image, lang=selected_langs)
            
            # Get data for layout preservation
            d = pytesseract.image_to_data(image, lang=selected_langs, output_type=pytesseract.Output.DICT)
            
            from PIL import ImageDraw, ImageFont
            draw = ImageDraw.Draw(image)
            
            # Load font
            font_size = 15
            try:
                font = ImageFont.truetetype(str(UNICODE_FONT_PATH), font_size)
            except:
                font = ImageFont.load_default()

            n_boxes = len(d['level'])
            for i in range(n_boxes):
                if d['text'][i].strip():
                    (x, y, w, h) = (d['left'][i], d['top'][i], d['width'][i], d['height'][i])
                    original_token = d['text'][i]
                    translated_token, _ = translate_text(original_token, "auto", target_lang)
                    
                    # Draw background to hide original text
                    draw.rectangle([x, y, x + w, y + h], fill="white")
                    # Draw translated text
                    draw.text((x, y), translated_token, fill="black", font=font)

            translated_image_path = uploaded.file.path.replace(".", "_translated.")
            image.save(translated_image_path)
            
            if not text.strip():
                text = "No text found"
        except Exception as e:
            print("OCR Layout Error:", e)
            text = pytesseract.image_to_string(image, lang=selected_langs) # Fallback

        # -------- TRANSLATION --------
        target_lang = request.POST.get("target_language", "en")
        translated_text, source_lang = translate_text(text, "auto", target_lang)

        # save translation record
        TranslationRecord.objects.create(
            original_text=text,
            translated_text=translated_text,
            source_language=source_lang,
            target_language=target_lang,
            translation_type="image"
        )

        # success response
        return JsonResponse({
            "module": "image_translation",
            "image_name": file.name,
            "ocr_confidence": "high",
            "source_language": source_lang,
            "target_language": target_lang,
            "layout_preserved": True,
            "extracted_text": text,
            "translated_text": translated_text,
            "translated_image_url": f"/media/uploads/{os.path.basename(translated_image_path)}",
            "download_formats": ["jpg", "png", "pdf"]
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)})

# -------------------------------
# Upload Video for Dubbing
# -------------------------------



 

# -------------------------------
# Audio Upload API (for manual file uploads)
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
    Handles uploading audio files manually.
    """
    try:
        if 'file' in request.FILES:
            file = request.FILES['file']
            audio_path = os.path.join(
                "media/audio", f"{int(time.time())}_{file.name}")
            with open(audio_path, 'wb+') as destination:
                for chunk in file.chunks():
                    destination.write(chunk)

            return JsonResponse({
                'status': 'success',
                'message': 'Audio file uploaded successfully',
                'audio_path': audio_path
            })

        return JsonResponse({
            'status': 'error',
            'message': 'No file received'
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'message': str(e)})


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

        # Ensure compatible audio format (convert to WAV if needed)
        try:
            ext = Path(audio_path).suffix.lower()
            if ext not in [".wav", ".flac", ".aiff", ".aif"]:
                converted_path = os.path.join("media/audio", f"converted_{int(time.time())}.wav")
                import ffmpeg
                ffmpeg.input(audio_path).output(
                    converted_path,
                    acodec='pcm_s16le', ac=1, ar='16000'
                ).run(overwrite_output=True, quiet=True)
                audio_path = converted_path
        except Exception as _conv_err:
            ext = Path(audio_path).suffix.lower()
            if ext not in [".wav", ".flac", ".aiff", ".aif"]:
                return JsonResponse({
                    'status': 'error',
                    'error': 'Audio conversion failed. Install ffmpeg or upload a WAV file.'
                })

        # Convert audio to text
        from .views_utils import speech_to_text
        source_lang_hint = data.get('source_language')
        hints = [source_lang_hint] if source_lang_hint else None
        original_text = speech_to_text(audio_path, hint_langs=hints)

        if not original_text or original_text.startswith("[SpeechRecognition not installed]"):
            return JsonResponse({
                'status': 'error',
                'error': 'Speech recognition not available. Please install SpeechRecognition library.'
            })

        # Translate the text
        src_for_trans = source_lang if source_lang and source_lang != "auto" else "auto"
        translated_text, detected_source_lang = translate_text(
            original_text, src_for_trans, target_lang)

        # Generate TTS audio
        audio_url = None
        if TTS_AVAILABLE:
            try:
                filename = f"translated_{int(time.time())}.mp3"
                tts_path = os.path.join("media/audio", filename)
                gTTS(text=translated_text, lang=target_lang).save(tts_path)
                audio_url = f"/media/audio/{filename}"
            except Exception as e:
                print(f"TTS Error: {e}")
                import traceback
                traceback.print_exc()
                pass

        # Save translation record
        TranslationRecord.objects.create(
            original_text=original_text,
            translated_text=translated_text,
            source_language=detected_source_lang,
            target_language=target_lang,
            translation_type='speech'
        )

        return JsonResponse({
            'status': 'success',
            'original_text': original_text,
            'translated_text': translated_text,
            'source_language': detected_source_lang,
            'audio_url': audio_url
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'error', 'error': str(e)})


# -------------------------------
# Export Features
# -------------------------------

@csrf_exempt
@require_http_methods(["POST"])
def export_text_docx(request):
    try:
        data = json.loads(request.body)
        text = data.get('text', '').strip()
        if not text:
            return JsonResponse({'error': 'No text provided'}, status=400)

        document = Document()
        document.add_heading('Translated Text', 0)
        document.add_paragraph(text)
        
        buffer = io.BytesIO()
        document.save(buffer)
        buffer.seek(0)
        
        response = HttpResponse(buffer, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        response['Content-Disposition'] = 'attachment; filename="translated_text.docx"'
        return response

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def ar_translation(request):
    return render(request, 'ar_translation.html')


@csrf_exempt
@require_http_methods(["POST"])
def api_ar_translate(request):
    try:
        data = json.loads(request.body)
        image_data = data.get("image")
        target_lang = data.get("target_language", "en")
        source_lang = data.get("source_language", "auto")

        if not image_data:
            return JsonResponse({"error": "No image data provided"}, status=400)

        # Decode base64 image
        import base64
        format, imgstr = image_data.split(';base64,')
        img_bytes = base64.b64decode(imgstr)
        img = Image.open(io.BytesIO(img_bytes))

        # Perform OCR with bounding boxes
        ocr_data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

        results = []
        n_boxes = len(ocr_data['text'])
        for i in range(n_boxes):
            text = ocr_data['text'][i].strip()
            if text and int(ocr_data['conf'][i]) > 30:
                bbox = {
                    "x": ocr_data['left'][i],
                    "y": ocr_data['top'][i],
                    "w": ocr_data['width'][i],
                    "h": ocr_data['height'][i]
                }
                
                # 🎨 Color Detection for Magic Lens
                # Sample border pixels for background color
                # Sample center pixels for text color
                try:
                    # Crop the bbox area
                    crop = img.crop((bbox["x"], bbox["y"], bbox["x"] + bbox["w"], bbox["y"] + bbox["h"]))
                    crop_rgb = crop.convert("RGB")
                    pixels = list(crop_rgb.getdata())
                    width, height = crop_rgb.size
                    
                    # 1. Estimate Background (sample from the corners/edges)
                    edge_pixels = []
                    for y in [0, height-1]:
                        for x in range(width):
                            edge_pixels.append(crop_rgb.getpixel((x, y)))
                    for x in [0, width-1]:
                        for y in range(1, height-1):
                            edge_pixels.append(crop_rgb.getpixel((x, y)))
                    
                    if edge_pixels:
                        avg_bg = tuple(sum(p[i] for p in edge_pixels) // len(edge_pixels) for i in range(3))
                        bg_hex = '#{:02x}{:02x}{:02x}'.format(*avg_bg)
                    else:
                        bg_hex = "#ffffff"

                    # 2. Estimate Text Color (sample from the center area)
                    # We pick pixels that are most different from the background
                    center_pixels = []
                    for cy in range(max(0, height//4), min(height, 3*height//4)):
                        for cx in range(max(0, width//4), min(width, 3*width//4)):
                            center_pixels.append(crop_rgb.getpixel((cx, cy)))
                    
                    if center_pixels:
                        # Simple approach: find pixel with max distance from background
                        def color_dist(c1, c2):
                            return sum((c1[i] - c2[i])**2 for i in range(3))
                        
                        text_pixel = max(center_pixels, key=lambda p: color_dist(p, avg_bg))
                        text_hex = '#{:02x}{:02x}{:02x}'.format(*text_pixel)
                    else:
                        text_hex = "#000000"
                except Exception as e:
                    print(f"Color detection error: {e}")
                    bg_hex = "#ffffff"
                    text_hex = "#000000"

                results.append({
                    "text": text,
                    "translated_text": translated,
                    "bbox": bbox,
                    "bg_color": bg_hex,
                    "text_color": text_hex,
                    "confidence": int(ocr_data['conf'][i])
                })

        return JsonResponse({
            "status": "success",
            "results": results
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)

 