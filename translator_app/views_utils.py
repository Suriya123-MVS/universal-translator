import os
import time
import traceback
from typing import Tuple, Optional, List
import wave

# -------------------------------
# Optional Libraries
# -------------------------------

try:
    from deep_translator import GoogleTranslator
    TRANSLATOR_AVAILABLE = True
except ImportError:
    TRANSLATOR_AVAILABLE = False

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from gtts import gTTS
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False

try:
    import ffmpeg
    FFMPEG_AVAILABLE = True
except ImportError:
    FFMPEG_AVAILABLE = False

try:
    import speech_recognition as sr
    SPEECH_RECOGNITION_AVAILABLE = True
except ImportError:
    SPEECH_RECOGNITION_AVAILABLE = False

try:
    from faster_whisper import WhisperModel
    FF_WHISPER_AVAILABLE = True
except ImportError:
    FF_WHISPER_AVAILABLE = False

# -------------------------------
# Utilities
# -------------------------------


def openai_translate(text: str, source_lang: str, target_lang: str) -> Optional[str]:
    """Translate text using OpenAI GPT-4o-mini for high accuracy."""
    if not OPENAI_AVAILABLE:
        return None
        
    try:
        from django.conf import settings
        client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        
        # Mapping common codes to names for the prompt
        lang_names = {
            'en': 'English', 'hi': 'Hindi', 'es': 'Spanish', 'fr': 'French',
            'de': 'German', 'ja': 'Japanese', 'zh': 'Chinese', 'ru': 'Russian'
        }
        target_name = lang_names.get(target_lang, target_lang)
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": f"You are a professional real-time meeting translator. Translate the following text into natural, fluent {target_name}. Only return the translation."},
                {"role": "user", "content": text}
            ],
            temperature=0.3
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"OpenAI translation error: {e}")
        return None

def translate_text(text: str, source_lang: str = 'auto', target_lang: str = 'en', engine: str = 'google') -> Tuple[str, str]:
    """
    Translate text with improved auto language detection and engine selection.
    """
    if not text.strip():
        return "", source_lang

    if not TRANSLATOR_AVAILABLE:
        return f"[Translator not installed] {text}", source_lang

    try:
        # Detect language automatically if needed
        if source_lang == 'auto':
            try:
                from langdetect import detect, DetectorFactory
                # Set seed for consistent results
                DetectorFactory.seed = 0
                
                # Check if there are any alphabetic characters to avoid "No features in text" error
                if any(c.isalpha() for c in text):
                    detected_lang = detect(text)
                else:
                    detected_lang = 'en'
                
                # Map detected language codes to supported codes
                lang_mapping = {
                    'zh-cn': 'zh',
                    'zh-tw': 'zh',
                    'pt-br': 'pt',
                    'en-us': 'en',
                    'en-gb': 'en',
                    'es-es': 'es',
                    'es-ar': 'es',
                    'fr-fr': 'fr',
                    'fr-ca': 'fr',
                    'de-de': 'de',
                    'it-it': 'it',
                    'ru-ru': 'ru',
                    'ja-jp': 'ja',
                    'ko-kr': 'ko',
                    'ar-sa': 'ar',
                    'hi-in': 'hi',
                    'bn-bd': 'bn',
                    'te-in': 'te',
                    'mr-in': 'mr',
                    'ta-in': 'ta',
                    'gu-in': 'gu',
                    'ur-pk': 'ur',
                    'kn-in': 'kn',
                    'or-in': 'or',
                    'pa-in': 'pa'
                }
                
                source_lang = lang_mapping.get(detected_lang, detected_lang)
                
                # Fallback to English if detection fails
                if not source_lang or source_lang == 'un':
                    source_lang = 'en'
                    
            except Exception as e:
                print(f"Language detection error: {e}")
                source_lang = 'en'

        # If source and target are the same, return original text
        if source_lang == target_lang:
            return text, source_lang

        if engine == 'openai' and OPENAI_AVAILABLE:
            gpt_trans = openai_translate(text, source_lang, target_lang)
            if gpt_trans:
                return gpt_trans, source_lang

        # Chunk text to avoid Google Translator limits
        max_len = 4000  # Safer limit
        chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)]
        translated_chunks = []
        
        for chunk in chunks:
            if chunk.strip():
                try:
                    translator = GoogleTranslator(source=source_lang, target=target_lang)
                    translated_chunk = translator.translate(chunk)
                    
                    if translated_chunk:
                        translated_chunks.append(str(translated_chunk))
                    else:
                        # If translation returns None, keep the original chunk as fallback
                        translated_chunks.append(chunk)
                except Exception as e:
                    print(f"Chunk translation error: {e}")
                    translated_chunks.append(chunk)
        
        if not translated_chunks:
            return text, source_lang
            
        final_translation = " ".join(translated_chunks)
        return final_translation, source_lang
        
    except Exception as e:
        traceback.print_exc()
        return f"Translation failed: {e}", source_lang


def batch_translate(texts: List[str], source_lang: str = 'auto', target_lang: str = 'en') -> List[str]:
    """
    Translate a list of strings in fewer requests using batching.
    """
    if not texts:
        return []
    
    if not TRANSLATOR_AVAILABLE:
        return [f"[No Translator] {t}" for t in texts]

    # Delimiter that is unlikely to be translated or mangled
    # Using a rare sequence of characters
    DELIMITER = " |||| "
    
    try:
        # Group texts into chunks that fit in Google's limit (approx 4500-5000 chars)
        batched_results = []
        current_batch = []
        current_length = 0
        
        for text in texts:
            if not text.strip():
                # For empty lines, we just add they're original to results when we process the batch
                # but to keep it simple, we treat them as individual items
                pass
            
            if current_length + len(text) + len(DELIMITER) > 4000:
                # Process current batch
                combined_text = DELIMITER.join(current_batch)
                trans_text, detected = translate_text(combined_text, source_lang, target_lang)
                
                # Split back
                parts = trans_text.split(DELIMITER)
                # Ensure we have as many parts as we put in
                if len(parts) == len(current_batch):
                    batched_results.extend(parts)
                else:
                    # Fallback: if split fails, translate individually for this batch
                    for item in current_batch:
                        t, _ = translate_text(item, source_lang, target_lang)
                        batched_results.append(t)
                
                current_batch = []
                current_length = 0
            
            current_batch.append(text)
            current_length += len(text) + len(DELIMITER)
            
        # Process final batch
        if current_batch:
            combined_text = DELIMITER.join(current_batch)
            trans_text, detected = translate_text(combined_text, source_lang, target_lang)
            parts = trans_text.split(DELIMITER)
            if len(parts) == len(current_batch):
                batched_results.extend(parts)
            else:
                for item in current_batch:
                    t, _ = translate_text(item, source_lang, target_lang)
                    batched_results.append(t)
                    
        return batched_results
        
    except Exception as e:
        print(f"Batch translation failed: {e}")
        # Final fallback: translate individually
        final_results = []
        for text in texts:
            t, _ = translate_text(text, source_lang, target_lang)
            final_results.append(t)
        return final_results


LANG_CODE_MAP = {
    # 3-letter (tesseract-style) codes
    'eng': 'en-US', 'hin': 'hi-IN', 'ben': 'bn-BD', 'tel': 'te-IN', 'tam': 'ta-IN',
    'kan': 'kn-IN', 'mal': 'ml-IN', 'mar': 'mr-IN', 'guj': 'gu-IN', 'ori': 'or-IN', 'pan': 'pa-IN',
    'urd': 'ur-PK', 'nep': 'ne-NP', 'jpn': 'ja-JP', 'kor': 'ko-KR', 'chi_sim': 'zh-CN', 'chi_tra': 'zh-TW',
    'ara': 'ar-SA', 'tha': 'th-TH', 'vie': 'vi-VN', 'ind': 'id-ID', 'msa': 'ms-MY', 'tur': 'tr-TR',
    'pol': 'pl-PL', 'deu': 'de-DE', 'ita': 'it-IT', 'spa': 'es-ES', 'fra': 'fr-FR', 'rus': 'ru-RU',
    'ukr': 'uk-UA', 'ces': 'cs-CZ', 'hun': 'hu-HU', 'ron': 'ro-RO', 'bul': 'bg-BG', 'hrv': 'hr-HR',
    'slk': 'sk-SK', 'slv': 'sl-SI', 'est': 'et-EE', 'lav': 'lv-LV', 'lit': 'lt-LT', 'por': 'pt-PT',
    # 2-letter (UI) codes
    'en': 'en-US', 'hi': 'hi-IN', 'bn': 'bn-BD', 'te': 'te-IN', 'ta': 'ta-IN', 'mr': 'mr-IN',
    'gu': 'gu-IN', 'ur': 'ur-PK', 'kn': 'kn-IN', 'or': 'or-IN', 'pa': 'pa-IN',
    'es': 'es-ES', 'fr': 'fr-FR', 'de': 'de-DE', 'it': 'it-IT', 'pt': 'pt-PT', 'ru': 'ru-RU',
    'ja': 'ja-JP', 'ko': 'ko-KR', 'zh': 'zh-CN', 'ar': 'ar-SA', 'th': 'th-TH', 'vi': 'vi-VN',
    'id': 'id-ID', 'ms': 'ms-MY', 'tr': 'tr-TR', 'pl': 'pl-PL', 'nl': 'nl-NL', 'sv': 'sv-SE',
    'da': 'da-DK', 'no': 'nb-NO', 'fi': 'fi-FI', 'cs': 'cs-CZ', 'hu': 'hu-HU', 'ro': 'ro-RO',
    'bg': 'bg-BG', 'hr': 'hr-HR', 'sk': 'sk-SK', 'sl': 'sl-SI', 'et': 'et-EE', 'lv': 'lv-LV', 'lt': 'lt-LT'
}

def speech_to_text(audio_path: str, hint_langs: Optional[List[str]] = None) -> str:
    if not SPEECH_RECOGNITION_AVAILABLE:
        return "[SpeechRecognition not installed]"

    try:
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 300
        recognizer.dynamic_energy_threshold = True
        recognizer.pause_threshold = 0.8
        recognizer.phrase_threshold = 0.3
        recognizer.non_speaking_duration = 0.8

        # Determine total audio duration
        try:
            with wave.open(audio_path, 'rb') as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                total_sec = int(frames / float(rate))
        except Exception:
            total_sec = 30

        # Pick a language code to use by probing a short initial segment
        probe_sec = min(15, total_sec)
        chosen_lang = None

        ordered_codes: List[str] = []
        if hint_langs:
            for h in hint_langs:
                if h in LANG_CODE_MAP:
                    ordered_codes.append(LANG_CODE_MAP[h])
                else:
                    ordered_codes.append(h)

        if not ordered_codes:
            ordered_codes = [
                LANG_CODE_MAP['eng'], LANG_CODE_MAP['hin'], LANG_CODE_MAP['ben'], LANG_CODE_MAP['tel'], LANG_CODE_MAP['tam'],
                LANG_CODE_MAP['kan'], LANG_CODE_MAP['mal'], LANG_CODE_MAP['mar'], LANG_CODE_MAP['guj'], LANG_CODE_MAP['ori'], LANG_CODE_MAP['pan'],
                LANG_CODE_MAP['urd'], LANG_CODE_MAP['nep'], LANG_CODE_MAP['jpn'], LANG_CODE_MAP['kor'], LANG_CODE_MAP['chi_sim'], LANG_CODE_MAP['chi_tra'],
                LANG_CODE_MAP['ara'], LANG_CODE_MAP['tha'], LANG_CODE_MAP['vie'], LANG_CODE_MAP['ind'], LANG_CODE_MAP['msa'], LANG_CODE_MAP['tur'],
                LANG_CODE_MAP['pol'], LANG_CODE_MAP['deu'], LANG_CODE_MAP['ita'], LANG_CODE_MAP['spa'], LANG_CODE_MAP['fra'], LANG_CODE_MAP['rus'],
                LANG_CODE_MAP['ukr'], LANG_CODE_MAP['ces'], LANG_CODE_MAP['hun'], LANG_CODE_MAP['ron'], LANG_CODE_MAP['bul'], LANG_CODE_MAP['hrv'],
                LANG_CODE_MAP['slk'], LANG_CODE_MAP['slv'], LANG_CODE_MAP['est'], LANG_CODE_MAP['lav'], LANG_CODE_MAP['lit'], LANG_CODE_MAP['por']
            ]

        with sr.AudioFile(audio_path) as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.3)
            probe_audio = recognizer.record(source, duration=probe_sec)

        # Try auto first
        try:
            text = recognizer.recognize_google(probe_audio)
            if text and text.strip():
                chosen_lang = None
        except Exception:
            pass

        # If auto failed, try hints/priority languages
        if chosen_lang is None:
            for code in ordered_codes:
                try:
                    text = recognizer.recognize_google(probe_audio, language=code)
                    if text and text.strip():
                        chosen_lang = code
                        break
                except sr.UnknownValueError:
                    continue
                except sr.RequestError:
                    continue

        # Transcribe the entire audio in segments and concatenate
        segment_sec = 25
        result_parts: List[str] = []
        for start in range(0, total_sec, segment_sec):
            with sr.AudioFile(audio_path) as source:
                try:
                    audio_seg = recognizer.record(source, offset=start, duration=segment_sec)
                except Exception:
                    continue
                try:
                    if chosen_lang:
                        seg_text = recognizer.recognize_google(audio_seg, language=chosen_lang)
                    else:
                        seg_text = recognizer.recognize_google(audio_seg)
                    if seg_text and seg_text.strip():
                        result_parts.append(seg_text)
                except sr.UnknownValueError:
                    continue
                except sr.RequestError:
                    continue

        final_text = " ".join(result_parts).strip()
        if final_text:
            return final_text

        return "No speech detected in audio file"

    except Exception as e:
        traceback.print_exc()
        return f"Speech recognition failed: {e}"


def dub_video(video_path, text, target_lang='en'):
    """Dub video with translated text using TTS and ffmpeg-python"""
    try:
        import ffmpeg

        timestamp = int(time.time())
        tts_audio_path = f"media/audio/tts_{timestamp}.mp3"
        output_video_path = f"media/output/dubbed_{timestamp}.mp4"

        # Generate TTS audio
        from gtts import gTTS
        tts = gTTS(text=text, lang=target_lang)
        tts.save(tts_audio_path)

        # FFmpeg input streams
        video_input = ffmpeg.input(video_path)
        audio_input = ffmpeg.input(tts_audio_path)

        # Merge video + new audio using filter_complex
        ffmpeg.output(
            video_input.video,        # Video stream
            audio_input.audio,        # Audio stream
            output_video_path,
            vcodec='copy',
            acodec='aac',
            strict='experimental',
            shortest=None
        ).run(overwrite_output=True)

        return output_video_path, tts_audio_path

    except ffmpeg.Error as e:
        print("FFmpeg error:", e.stderr.decode())
        return None, None
    except Exception as e:
        print("Error in dub_video:", e)
        return None, None
