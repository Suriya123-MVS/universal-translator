from pathlib import Path
from googletrans import Translator
import speech_recognition as sr
from deep_translator import GoogleTranslator
from gtts import gTTS


def translate_text(text, source_lang, target_lang):
    try:
        translated = GoogleTranslator(
            source="auto", target=target_lang).translate(text)
        return translated, source_lang
    except Exception:
        return "Translation failed", source_lang

    from gtts import gTTS


MEDIA_DIR = Path("media/translations")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def transcribe_audio(file_path, lang='en'):
    r = sr.Recognizer()
    with sr.AudioFile(file_path) as source:
        audio = r.record(source)
    try:
        return r.recognize_google(audio, language=lang)
    except sr.UnknownValueError:
        return ''
    except sr.RequestError:
        return ''


def translate_text(text, source_lang='en', target_lang='en'):
    translator = Translator()
    return translator.translate(text, src=source_lang, dest=target_lang).text


def text_to_speech(text, lang='en'):
    if not text:
        return ''
    tts = gTTS(text=text, lang=lang)
    filename = MEDIA_DIR / f"{hash(text)}.mp3"
    tts.save(filename)
    return f"/media/translations/{filename.name}"
