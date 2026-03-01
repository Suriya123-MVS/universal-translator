import json
import os
import time
import asyncio
from pathlib import Path
from channels.generic.websocket import AsyncWebsocketConsumer
from .views_utils import translate_text, FF_WHISPER_AVAILABLE
from django.utils import timezone
from .models import TranslationRecord
from channels.db import database_sync_to_async

# Global model variable for lazy loading
_whisper_model = None

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None and FF_WHISPER_AVAILABLE:
        from faster_whisper import WhisperModel
        # Use 'tiny' or 'base' for speed
        model_size = "base"
        _whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _whisper_model

class MeetingTranslationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.meeting_id = self.scope['url_route']['kwargs']['meeting_id']
        self.room_group_name = f'meeting_{self.meeting_id}'
        self.audio_buffer = bytearray()
        self.header_buffer = bytearray()  # Store the WebM header
        self.last_process_time = time.time()
        self.is_first_chunk = True

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data=None, bytes_data=None):
        if bytes_data:
            # First chunk contains the WebM/Opus header
            if self.is_first_chunk:
                self.header_buffer.extend(bytes_data)
                self.is_first_chunk = False
            
            self.audio_buffer.extend(bytes_data)
            
            # Process audio every 2 seconds or if buffer is large enough
            # MediaRecorder chunks are small, wait for sufficient data
            current_time = time.time()
            if current_time - self.last_process_time > 2.0 and len(self.audio_buffer) > 64000:
                await self.process_audio_chunk()
                self.last_process_time = current_time

        if text_data:
            data = json.loads(text_data)
            # Handle control messages
            command = data.get('command')
            if command == 'set_language':
                self.target_language = data.get('language', 'en')
            elif command == 'set_engine':
                self.translation_engine = data.get('engine', 'google')
            elif command == 'toggle_voice':
                self.voice_output_enabled = data.get('enabled', False)

    async def process_audio_chunk(self):
        if not self.audio_buffer:
            return

        # Save buffer to temporary file
        ts = int(time.time() * 1000)
        webm_file = f"media/audio/ws_chunk_{self.meeting_id}_{ts}.webm"
        wav_file = webm_file.replace(".webm", ".wav")
        
        try:
            # 1. Save as WebM (always prepend the header for valid decoding)
            with open(webm_file, "wb") as f:
                if self.header_buffer:
                    f.write(self.header_buffer)
                f.write(self.audio_buffer)
            
            # Clear buffer (but keep header for next chunks)
            self.audio_buffer = bytearray()

            # 2. Transcode WebM to WAV using ffmpeg
            # -vn: no video, -ac 1: mono, -ar 16000: 16kHz
            import subprocess
            cmd = [
                'ffmpeg', '-y', '-i', webm_file,
                '-vn', '-ac', '1', '-ar', '16000',
                wav_file
            ]
            
            # Run transcoding and wait for finish
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                raise Exception(f"FFmpeg failed: {stderr.decode()}")

            # 3. Perform STT on the valid WAV file
            model = get_whisper_model()
            if model:
                segments, info = model.transcribe(wav_file, beam_size=5)
                original_text = " ".join([segment.text for segment in segments]).strip()
            else:
                from .views_utils import speech_to_text
                original_text = speech_to_text(wav_file)

            if original_text and not original_text.startswith("[SpeechRec"):
                # ... existing translation and sending logic ...
                target_lang = getattr(self, 'target_language', 'en')
                engine = getattr(self, 'translation_engine', 'google')
                translated_text, source_lang = translate_text(original_text, "auto", target_lang, engine=engine)

                response_data = {
                    'type': 'translation',
                    'original_text': original_text,
                    'translated_text': translated_text,
                    'source_lang': source_lang,
                    'target_lang': target_lang,
                    'speaker': 'Meeting_Audio',
                    'timestamp': timezone.now().isoformat()
                }

                if getattr(self, 'voice_output_enabled', False):
                    from .views_utils import TTS_AVAILABLE
                    if TTS_AVAILABLE:
                        from gtts import gTTS
                        import base64
                        from io import BytesIO
                        tts = gTTS(text=translated_text, lang=target_lang)
                        mp3_fp = BytesIO()
                        tts.write_to_fp(mp3_fp)
                        mp3_fp.seek(0)
                        audio_base64 = base64.b64encode(mp3_fp.read()).decode('utf-8')
                        response_data['audio_data'] = audio_base64

                await self.send(text_data=json.dumps(response_data))
                await self.save_translation_record(original_text, translated_text, source_lang, target_lang)

        except Exception as e:
            await self.send(text_data=json.dumps({'error': f"Audio Processing Error: {str(e)}"}))
        finally:
            for f_path in [webm_file, wav_file]:
                if os.path.exists(f_path):
                    os.remove(f_path)

    @database_sync_to_async
    def save_translation_record(self, original, translated, source, target):
        TranslationRecord.objects.create(
            original_text=original,
            translated_text=translated,
            source_language=source,
            target_language=target,
            translation_type=f"meeting_ws:{self.meeting_id}"
        )


# ─────────────────────────────────────────────────────────────
# Real-Time Document Translation Consumer
# ws/doc/<job_id>/
# ─────────────────────────────────────────────────────────────
class DocTranslationConsumer(AsyncWebsocketConsumer):
    """
    Streams document translation paragraph-by-paragraph.
    Protocol:
      Client sends (after connect):  {file_path, target_lang, source_lang}
      Server sends per paragraph:    {type:'extracted', index, total, text}
                                     {type:'translated', index, total, text}
      Server sends when done:        {type:'done', docx_url, total}
      Server sends on error:         {type:'error', message}
    """

    async def connect(self):
        self.job_id = self.scope['url_route']['kwargs']['job_id']
        await self.accept()

    async def disconnect(self, close_code):
        pass

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        data = json.loads(text_data)
        file_path   = data.get('file_path')
        target_lang = data.get('target_lang', 'en')
        source_lang = data.get('source_lang', 'auto')

        if not file_path or not os.path.exists(file_path):
            await self.send(json.dumps({'type':'error', 'message': 'File not found'}))
            return
        
        # ... existing logic ...

# ─────────────────────────────────────────────────────────────
# Real-Time Streaming Neural Dubbing Consumer
# ws/dubbing/<video_id>/
# ─────────────────────────────────────────────────────────────
class StreamingDubbingConsumer(AsyncWebsocketConsumer):
    """
    Handles real-time audio interception and streaming TTS for video dubbing.
    - Receives: Audio chunks from the client (WebM/Opus).
    - Processes: Transcode -> STT -> Translate -> TTS.
    - Sends: Synthesized audio chunks (MP3/WAV) for real-time playback.
    """
    async def connect(self):
        self.video_id = self.scope['url_route']['kwargs']['video_id']
        self.room_group_name = f'dubbing_{self.video_id}'
        self.audio_buffer = bytearray()
        self.header_buffer = bytearray()
        self.is_first_chunk = True
        self.target_language = 'en'
        
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if bytes_data:
            if self.is_first_chunk:
                self.header_buffer.extend(bytes_data)
                self.is_first_chunk = False
            self.audio_buffer.extend(bytes_data)
            
            # Process every 1 second of audio
            if len(self.audio_buffer) > 32000: 
                await self.process_and_dub()

        if text_data:
            data = json.loads(text_data)
            if data.get('command') == 'set_language':
                self.target_language = data.get('language', 'en')

    async def process_and_dub(self):
        # 1. Save temp chunk
        ts = int(time.time() * 1000)
        webm_path = f"media/audio/dub_chunk_{ts}.webm"
        wav_path = webm_path.replace(".webm", ".wav")
        
        try:
            with open(webm_path, "wb") as f:
                f.write(self.header_buffer + self.audio_buffer)
            self.audio_buffer = bytearray()

            # 2. Transcode
            import subprocess
            subprocess.run(['ffmpeg', '-y', '-i', webm_path, '-ac', '1', '-ar', '16000', wav_path], capture_output=True)

            # 3. STT -> Translate
            from .views_utils import translate_text, speech_to_text
            original_text = speech_to_text(wav_path)
            
            if original_text and len(original_text) > 2:
                translated_text, _ = translate_text(original_text, "auto", self.target_language)
                
                # 4. Neural TTS (Streaming)
                from gtts import gTTS
                import base64
                from io import BytesIO
                
                tts = gTTS(text=translated_text, lang=self.target_language)
                mp3_fp = BytesIO()
                tts.write_to_fp(mp3_fp)
                mp3_fp.seek(0)
                
                audio_b64 = base64.b64encode(mp3_fp.read()).decode('utf-8')
                
                await self.send(json.dumps({
                    'type': 'dub_chunk',
                    'audio': audio_b64,
                    'text': translated_text,
                    'original': original_text
                }))

        except Exception as e:
            print(f"Dubbing processing error: {e}")
        finally:
            for p in [webm_path, wav_path]:
                if os.path.exists(p): os.remove(p)
            await self._send_error('File not found on server.')
            return

        await self.stream_translation(file_path, target_lang, source_lang)

    # ──────────────────────────────────────────
    # Core streaming logic
    # ──────────────────────────────────────────
    async def stream_translation(self, file_path, target_lang, source_lang):
        ext = Path(file_path).suffix.lower()
        try:
            paragraphs = await asyncio.get_event_loop().run_in_executor(
                None, self._extract_paragraphs, file_path, ext
            )
        except Exception as e:
            await self._send_error(f'Extraction failed: {e}')
            return

        if not paragraphs:
            await self._send_error('No text found in document.')
            return

        total = len(paragraphs)
        translated_paragraphs = []

        for i, para_info in enumerate(paragraphs):
            raw_text = para_info['text']

            # Stream extracted text
            await self.send(text_data=json.dumps({
                'type': 'extracted',
                'index': i,
                'total': total,
                'text': raw_text,
                'style': para_info.get('style', 'Normal'),
            }))

            # Translate (run in thread so we don't block the event loop)
            translated, detected_lang = await asyncio.get_event_loop().run_in_executor(
                None, translate_text, raw_text, source_lang, target_lang
            )
            translated_paragraphs.append({
                'text': translated,
                'style': para_info.get('style', 'Normal'),
                'bold': para_info.get('bold', False),
                'italic': para_info.get('italic', False),
                'font_size': para_info.get('font_size'),
            })

            # Stream translated text
            await self.send(text_data=json.dumps({
                'type': 'translated',
                'index': i,
                'total': total,
                'text': translated,
                'style': para_info.get('style', 'Normal'),
            }))

            # Small yield so the event loop stays responsive
            await asyncio.sleep(0)

        # Build final DOCX
        try:
            docx_url = await asyncio.get_event_loop().run_in_executor(
                None, self._build_docx, translated_paragraphs
            )
            await self.send(text_data=json.dumps({
                'type': 'done',
                'docx_url': docx_url,
                'total': total,
            }))
        except Exception as e:
            await self._send_error(f'DOCX build failed: {e}')

    # ──────────────────────────────────────────
    # Sync helpers (run in executor)
    # ──────────────────────────────────────────
    @staticmethod
    def _extract_paragraphs(file_path, ext):
        """Return list of {text, style, bold, italic, font_size} dicts."""
        result = []
        if ext == '.docx':
            from docx import Document
            doc = Document(file_path)
            for para in doc.paragraphs:
                t = para.text.strip()
                if not t:
                    continue
                first_run = para.runs[0] if para.runs else None
                result.append({
                    'text': para.text,
                    'style': para.style.name if para.style else 'Normal',
                    'bold': first_run.bold if first_run else False,
                    'italic': first_run.italic if first_run else False,
                    'font_size': int(first_run.font.size / 12700) if (first_run and first_run.font.size) else None,
                })
            # Tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for para in cell.paragraphs:
                            t = para.text.strip()
                            if t:
                                result.append({'text': para.text, 'style': 'Table Contents', 'bold': False, 'italic': False, 'font_size': None})

        elif ext == '.pdf':
            import fitz
            pdf = fitz.open(file_path)
            for page in pdf:
                blocks = page.get_text('dict')['blocks']
                for block in blocks:
                    if block.get('type') != 0:
                        continue
                    for line in block.get('lines', []):
                        line_text = ' '.join(
                            s['text'] for s in line.get('spans', []) if s['text'].strip()
                        ).strip()
                        if not line_text:
                            continue
                        max_size = max((s['size'] for s in line.get('spans', [])), default=11)
                        # Map font size to heading style
                        if max_size >= 22:   style = 'Heading 1'
                        elif max_size >= 18: style = 'Heading 2'
                        elif max_size >= 14: style = 'Heading 3'
                        else:                style = 'Normal'
                        result.append({'text': line_text, 'style': style, 'bold': False, 'italic': False, 'font_size': round(max_size)})
            pdf.close()

        elif ext == '.txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    t = line.strip()
                    if t:
                        result.append({'text': t, 'style': 'Normal', 'bold': False, 'italic': False, 'font_size': None})

        return result

    @staticmethod
    def _build_docx(translated_paragraphs):
        """Build DOCX from translated paragraphs and return the media URL."""
        from docx import Document
        from docx.shared import Pt
        from django.conf import settings
        import os, time

        out_doc = Document()
        heading_styles = {'Heading 1', 'Heading 2', 'Heading 3', 'Heading 4'}

        for p in translated_paragraphs:
            style = p.get('style', 'Normal')
            text  = p.get('text', '')
            if style in heading_styles:
                level = int(style.split()[-1]) if style.split()[-1].isdigit() else 1
                out_doc.add_heading(text, level=level)
            else:
                para = out_doc.add_paragraph(text, style='Normal' if style not in out_doc.styles else style)
                if para.runs:
                    run = para.runs[0]
                    run.bold   = p.get('bold', False)
                    run.italic = p.get('italic', False)
                    fs = p.get('font_size')
                    if fs:
                        run.font.size = Pt(fs)

        filename   = f"translated_{int(time.time())}.docx"
        output_dir = os.path.join(settings.MEDIA_ROOT, 'output')
        os.makedirs(output_dir, exist_ok=True)
        out_doc.save(os.path.join(output_dir, filename))
        return f"/media/output/{filename}"

    async def _send_error(self, message):
        await self.send(text_data=json.dumps({'type': 'error', 'message': message}))


# ─────────────────────────────────────────────────────────────
# Real-Time Camera Translation Consumer
# ws/camera/
# ─────────────────────────────────────────────────────────────
class CameraTranslationConsumer(AsyncWebsocketConsumer):
    """
    Receives binary JPEG frames from the browser camera.
    Runs OCR + translation on each frame and returns
    bounding-box + translated text for canvas overlay.

    Protocol:
      Client sends:  binary JPEG bytes
                     text JSON: {target_lang, source_lang}   (control)
      Server sends:  {type:'result', blocks:[{original,translated,x,y,w,h,conf}]}
                  or {type:'error', message}
    """

    async def connect(self):
        self.target_lang = 'en'
        self.source_lang = 'auto'
        self._processing  = False          # throttle flag
        await self.accept()

    async def disconnect(self, close_code):
        pass

    async def receive(self, text_data=None, bytes_data=None):
        # ── Control message (language selection) ──
        if text_data:
            try:
                data = json.loads(text_data)
                self.target_lang = data.get('target_lang', self.target_lang)
                self.source_lang = data.get('source_lang', self.source_lang)
            except Exception:
                pass
            return

        # ── Binary JPEG frame ──
        if bytes_data:
            if self._processing:
                return                     # drop frame — still busy
            self._processing = True
            try:
                blocks = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self._process_frame,
                    bytes(bytes_data),
                    self.target_lang,
                    self.source_lang,
                )
                await self.send(text_data=json.dumps({
                    'type': 'result',
                    'blocks': blocks,
                }))
            except Exception as e:
                await self.send(text_data=json.dumps({'type': 'error', 'message': str(e)}))
            finally:
                self._processing = False

    # ── Sync helper (runs in thread pool) ──────────────────────
    @staticmethod
    def _process_frame(jpeg_bytes, target_lang, source_lang):
        import io, tempfile, os, time
        from PIL import Image
        import pytesseract
        from pytesseract import Output
        from .views_utils import translate_text, batch_translate

        # Configure Tesseract path (same as image_processor.py)
        TESS_PATHS = [
            r"C:\Main Project\tesseract.exe",
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Users\DELL 1125\AppData\Local\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        for p in TESS_PATHS:
            if os.path.exists(p):
                pytesseract.pytesseract.tesseract_cmd = p
                break

        # Load image from bytes
        img = Image.open(io.BytesIO(jpeg_bytes)).convert('RGB')

        # OCR with bounding boxes
        data = pytesseract.image_to_data(img, output_type=Output.DICT)

        # Group words into lines
        lines = {}
        n = len(data['level'])
        for i in range(n):
            conf = int(data['conf'][i])
            word = data['text'][i].strip()
            if conf < 40 or not word:
                continue
            key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
            if key not in lines:
                lines[key] = []
            lines[key].append(i)

        if not lines:
            return []

        # Collect line texts + bounding boxes
        line_texts = []
        line_boxes  = []
        for key, indices in lines.items():
            line_text = ' '.join(data['text'][i] for i in indices).strip()
            if not line_text:
                continue
            x = min(data['left'][i] for i in indices)
            y = min(data['top'][i] for i in indices)
            r = max(data['left'][i] + data['width'][i] for i in indices)
            b = max(data['top'][i] + data['height'][i] for i in indices)
            line_texts.append(line_text)
            line_boxes.append({'x': x, 'y': y, 'w': r - x, 'h': b - y})

        # Batch translate
        translated_texts = batch_translate(line_texts, source_lang, target_lang)

        # Build result blocks
        blocks = []
        for original, translated, box in zip(line_texts, translated_texts, line_boxes):
            blocks.append({
                'original':   original,
                'translated': translated,
                'x': box['x'],
                'y': box['y'],
                'w': box['w'],
                'h': box['h'],
            })
        return blocks


# ─────────────────────────────────────────────────────────────
# Real-Time Multilingual Collaborative Workspace Consumer
# ws/workspace/<workspace_id>/
# ─────────────────────────────────────────────────────────────
class WorkspaceConsumer(AsyncWebsocketConsumer):
    """
    Handles shared document state and multilingual chat.
    Chat messages are auto-translated for each recipient in real-time.
    """
    async def connect(self):
        self.workspace_id = self.scope['url_route']['kwargs']['workspace_id']
        self.room_group_name = f'workspace_{self.workspace_id}'
        self.user_lang = 'en'  # Default

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
            
        data = json.loads(text_data)
        msg_type = data.get('type')

        if msg_type == 'join':
            self.user_lang = data.get('language', 'en')
            # Send status message
            await self.send(text_data=json.dumps({
                'type': 'status',
                'message': f'Connected to workspace {self.workspace_id} with language: {self.user_lang}'
            }))

        elif msg_type == 'chat':
            # Broadcast the message to the group
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'message': data.get('message'),
                    'sender': data.get('sender', 'Anonymous'),
                    'source_lang': self.user_lang
                }
            )

        elif msg_type == 'doc_edit':
            # Broadcast the document update to the group
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'doc_update',
                    'content': data.get('content'),
                    'sender': self.channel_name
                }
            )

    async def chat_message(self, event):
        """
        Translates received group chat message specifically for this connection's language.
        """
        original_text = event['message']
        source_lang = event['source_lang']
        sender = event['sender']

        # Only translate if target language is different from source
        if self.user_lang != source_lang:
            try:
                translated, _ = await asyncio.get_event_loop().run_in_executor(
                    None, translate_text, original_text, source_lang, self.user_lang
                )
            except Exception:
                translated = original_text
        else:
            translated = original_text

        await self.send(text_data=json.dumps({
            'type': 'chat',
            'message': translated,
            'original': original_text,
            'sender': sender,
            'timestamp': timezone.now().isoformat()
        }))

    async def doc_update(self, event):
        """
        Syncs document content across all participants except the sender.
        """
        if self.channel_name != event['sender']:
            await self.send(text_data=json.dumps({
                'type': 'doc_sync',
                'content': event['content']
            }))

# ─────────────────────────────────────────────────────────────
# Real-Time Shared Clipboard Consumer
# ws/clipboard/
# ─────────────────────────────────────────────────────────────
class ClipboardConsumer(AsyncWebsocketConsumer):
    """
    Simulates a shared clipboard. 
    Ideal for copy-pasting across devices with auto-translation.
    """
    async def connect(self):
        # In a real app, this might be based on self.scope['user'].id
        # For this lesson, we'll use a single global room "shared_clip"
        self.room_name = "shared_clip"
        self.room_group_name = "clipboard_group"
        self.user_lang = 'en'

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
            
        data = json.loads(text_data)
        msg_type = data.get('type')

        if msg_type == 'join':
            self.user_lang = data.get('language', 'en')

        elif msg_type == 'update':
            # Someone updated their clipboard, broadcast to everyone else
            content = data.get('content')
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'clipboard_sync',
                    'content': content,
                    'source_lang': self.user_lang,
                    'sender': self.channel_name
                }
            )

    async def clipboard_sync(self, event):
        """
        Receives an update from the group and sends it to the browser.
        It translates the content for this specific user.
        """
        if self.channel_name == event['sender']:
            return # Don't send back to the person who typed it

        content = event['content']
        source_lang = event['source_lang']

        # Real-time translation pattern
        if self.user_lang != source_lang:
            try:
                translated, _ = await asyncio.get_event_loop().run_in_executor(
                    None, translate_text, content, source_lang, self.user_lang
                )
            except Exception:
                translated = content
        else:
            translated = content

        await self.send(text_data=json.dumps({
            'type': 'sync',
            'content': translated,
            'original': content
        }))


# ─────────────────────────────────────────────────────────────
# Developer API Consumer (Real-Time Translation Service)
# ws/api/translate/
# ─────────────────────────────────────────────────────────────
class APIConsumer(AsyncWebsocketConsumer):
    """
    A public-facing WebSocket API for developers to integrate real-time
    translation into their own applications.
    """
    async def connect(self):
        self.source_lang = 'auto'
        self.target_lang = 'en'
        await self.accept()
        
        # Send a welcome/connection established message
        await self.send(text_data=json.dumps({
            'status': 'connected',
            'message': 'Universal Translator WebSocket API connected. Send {"type": "config", "target_lang": "es"} to configure.',
            'current_config': {
                'source_lang': self.source_lang,
                'target_lang': self.target_lang
            }
        }))

    async def disconnect(self, close_code):
        pass # No group cleanup needed for direct 1-1 API connections

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
            
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send_error("Invalid JSON payload.")
            return

        msg_type = data.get('type')

        if msg_type == 'config':
            # Allow the developer to change languages on the fly
            self.source_lang = data.get('source_lang', self.source_lang)
            self.target_lang = data.get('target_lang', self.target_lang)
            await self.send(text_data=json.dumps({
                'status': 'configured',
                'config': {
                    'source_lang': self.source_lang,
                    'target_lang': self.target_lang
                }
            }))

        elif msg_type == 'translate':
            text = data.get('text')
            packet_id = data.get('id', None) # Optional ID for the developer to track async responses
            
            if not text:
                await self.send_error("Missing 'text' field in translate request.", packet_id)
                return

            try:
                # Execute the translation without blocking the async event loop
                translated, detected_lang = await asyncio.get_event_loop().run_in_executor(
                    None, translate_text, text, self.source_lang, self.target_lang
                )
                
                response = {
                    'type': 'result',
                    'original': text,
                    'translated': translated,
                    'detected_source_lang': detected_lang if self.source_lang == 'auto' else self.source_lang,
                    'target_lang': self.target_lang
                }
                if packet_id is not None:
                    response['id'] = packet_id
                    
                await self.send(text_data=json.dumps(response))
                
            except Exception as e:
                await self.send_error(f"Translation failed: {str(e)}", packet_id)

        else:
            await self.send_error(f"Unknown message type: {msg_type}. Expected 'config' or 'translate'.")

    async def send_error(self, message, packet_id=None):
        error_response = {
            'type': 'error',
            'message': message
        }
        if packet_id is not None:
            error_response['id'] = packet_id
        await self.send(text_data=json.dumps(error_response))


# ─────────────────────────────────────────────────────────────
# Real-Time Sign Language Detection Consumer
# ws/sign-detect/
# ─────────────────────────────────────────────────────────────
class SignDetectionConsumer(AsyncWebsocketConsumer):
    """
    Receives hand landmarks from MediaPipe (client-side),
    processes them into basic text gestures, and translates them.
    """
    async def connect(self):
        self.target_lang = 'en'
        self.last_gesture = None
        await self.accept()

    async def disconnect(self, close_code):
        pass

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
            
        data = json.loads(text_data)
        msg_type = data.get('type')

        if msg_type == 'config':
            self.target_lang = data.get('target_lang', 'en')

        elif msg_type == 'translate_full':
            # NEW: Translate the entire word/sentence spelled out by the user
            text = data.get('text', '')
            target = data.get('target_lang', self.target_lang)
            
            if not text.strip():
                return

            try:
                translated, _ = await asyncio.get_event_loop().run_in_executor(
                    None, translate_text, text, 'en', target
                )
                await self.send(text_data=json.dumps({
                    'type': 'word_translation',
                    'original': text,
                    'translated': translated,
                    'target_lang': target
                }))
            except Exception as e:
                await self.send(text_data=json.dumps({
                    'type': 'error',
                    'message': f"Full translation failed: {str(e)}"
                }))

        elif msg_type == 'landmarks':
            hands_data = data.get('hands', [])
            face_data = data.get('face', [])
            
            gesture_text = self.analyze_gesture(hands_data)
            sentiment_text = self.analyze_face(face_data)
            
            # Send result if either a gesture or a sentiment is detected
            if gesture_text or sentiment_text:
                translated = ""
                if gesture_text:
                    if gesture_text != self.last_gesture:
                        self.last_gesture = gesture_text
                        try:
                            translated, _ = await asyncio.get_event_loop().run_in_executor(
                                None, translate_text, gesture_text, 'en', self.target_lang
                            )
                        except Exception:
                            translated = gesture_text
                    else:
                        # If gesture is the same, we might still want to update sentiment
                        # But for now, let's keep it simple
                        pass
                
                await self.send(text_data=json.dumps({
                    'type': 'translation',
                    'original': gesture_text or "",
                    'translated': translated or self.last_gesture or "",
                    'sentiment': sentiment_text,
                    'target_lang': self.target_lang
                }))

    def analyze_gesture(self, hands_data):
        """
        Advanced heuristic to detect American Sign Language (ASL) Alphabet (A-Z).
        Uses 3D landmark coordinates to determine finger states and relationships.
        Notes: 
        - y-axis is inverted (0 is top of image, 1 is bottom)
        - x-axis is from 0 to 1 (left to right)
        """
        if not hands_data or len(hands_data) == 0:
            return None
            
        hand = hands_data[0]
        if len(hand) < 21:
            return None
            
        import math
        
        # --- 1. Extract Key Landmarks ---
        # Wrist
        wrist = hand[0]
        
        # Thumb
        t_cmc, t_mcp, t_pip, t_tip = hand[1], hand[2], hand[3], hand[4]
        
        # Fingers (Index, Middle, Ring, Pinky)
        # Joints: MCP (knuckle), PIP (middle joint), TIP (end)
        i_mcp, i_pip, i_tip = hand[5], hand[6], hand[8]
        m_mcp, m_pip, m_tip = hand[9], hand[10], hand[12]
        r_mcp, r_pip, r_tip = hand[13], hand[14], hand[16]
        p_mcp, p_pip, p_tip = hand[17], hand[18], hand[20]
        
        # --- 2. Calculate Finger States (Up/Down/Folded) ---
        # A finger is generally "up" if its tip is significantly higher (lower y-value) than its PIP joint
        # For a more robust folded check, we see if the tip is below the MCP knuckle
        
        # Function to check if a finger is fully extended upwards
        def is_up(tip, pip, mcp):
            return tip['y'] < pip['y'] and tip['y'] < mcp['y']
            
        def is_folded(tip, pip, mcp):
            # A finger is folded/tucked if tip is below the knuckle (larger y)
            return tip['y'] > mcp['y'] - 0.05
            
        i_up = is_up(i_tip, i_pip, i_mcp)
        m_up = is_up(m_tip, m_pip, m_mcp)
        r_up = is_up(r_tip, r_pip, r_mcp)
        p_up = is_up(p_tip, p_pip, p_mcp)
        
        i_fold = is_folded(i_tip, i_pip, i_mcp)
        m_fold = is_folded(m_tip, m_pip, m_mcp)
        r_fold = is_folded(r_tip, r_pip, r_mcp)
        p_fold = is_folded(p_tip, p_pip, p_mcp)

        # Thumb logic is complex because it moves laterally.
        # We check its relative x-position to the index knuckle
        def get_dist(lm1, lm2):
            return math.hypot(lm1['x'] - lm2['x'], lm1['y'] - lm2['y'])
            
        thumb_is_out = t_tip['x'] > i_mcp['x'] + 0.05 if wrist['x'] > 0.5 else t_tip['x'] < i_mcp['x'] - 0.05 # Adjusts for left/right hand vaguely
        thumb_is_tucked = t_tip['x'] < r_mcp['x'] if wrist['x'] > 0.5 else t_tip['x'] > r_mcp['x'] # Crossing palm
        thumb_over_fingers = get_dist(t_tip, m_pip) < 0.08 or get_dist(t_tip, i_pip) < 0.08
        thumb_is_up = t_tip['y'] < t_pip['y']
        
        # --- 3. Evaluate ASL Conditions ---
        
        # Letter A: Fist, thumb pointing straight up/out alongside index MCP
        if i_fold and m_fold and r_fold and p_fold and thumb_is_up and not thumb_over_fingers and get_dist(t_tip, i_mcp) < 0.15:
            return "A"
            
        # Letter B: All fingers up and together, thumb folded across palm
        if i_up and m_up and r_up and p_up and thumb_is_tucked:
            return "B"
            
        # Letter C: Curved hand. Fingers not entirely folded, but not straight up. Thumb and index form a C.
        dist_thumb_index = get_dist(t_tip, i_tip)
        dist_thumb_base = get_dist(t_tip, wrist)
        if not i_up and not i_fold and not m_up and not m_fold and dist_thumb_index > 0.1 and dist_thumb_index < 0.3:
            # Differentiate from O where thumb and index touch
            return "C"
            
        # Letter D: Index finger up, others form a circle with thumb
        if i_up and not m_up and not r_up and not p_up and get_dist(t_tip, m_tip) < 0.1:
            return "D"
            
        # Letter E: All fingers clawed/curled inwards, thumb tucked under tips
        if i_fold and m_fold and r_fold and p_fold and get_dist(t_tip, m_tip) < 0.15 and not thumb_over_fingers:
             return "E"
             
        # Letter F: Index and thumb touching (circle), other three fingers up
        if m_up and r_up and p_up and dist_thumb_index < 0.08:
            return "F"
            
        # Letter G: Index pointing sideways, thumb parallel, others folded. 
        # (Simplified: index and thumb extended horizontally)
        if not i_up and not m_up and r_fold and p_fold and get_dist(i_tip, i_mcp) > 0.08 and get_dist(i_tip, m_tip) > 0.1:
             # Further refinement needed for precise G vs H, but basic horizontal check
             # We look if index x is significantly far from mcp x
             if abs(i_tip['x'] - i_mcp['x']) > abs(i_tip['y'] - i_mcp['y']):
                 if i_fold == False and m_fold == True:
                     return "G"
                 if i_fold == False and m_fold == False:
                     return "H"
                     
        # Letter I: Pinky up, others folded, thumb folded over index/middle
        if not i_up and not m_up and not r_up and p_up and thumb_over_fingers:
            return "I"
            
        # Letter K: Index up, middle up, index and middle spread apart, thumb between them
        if i_up and m_up and not r_up and not p_up and get_dist(i_tip, m_tip) > 0.05 and get_dist(t_tip, i_mcp) < 0.1:
            return "K" # Note: V is similar but without thumb placement
            
        # Letter L: Index up, thumb out horizontally
        if i_up and not m_up and not r_up and not p_up and thumb_is_out and thumb_is_up:
            return "L"
            
        # Letter M: Thumb tucked under index, middle, and ring fingers
        if i_fold and m_fold and r_fold and p_fold and get_dist(t_tip, r_mcp) < 0.08:
            return "M"
            
        # Letter N: Thumb tucked under index and middle fingers
        if i_fold and m_fold and r_fold and p_fold and get_dist(t_tip, m_mcp) < 0.08 and get_dist(t_tip, r_mcp) > 0.08:
            return "N"
            
        # Letter O: Fingers curved, tips of all fingers touching thumb tip
        if not i_up and not i_fold and dist_thumb_index < 0.1 and get_dist(t_tip, m_tip) < 0.1:
            return "O"
            
        # Letter R: Index and middle fingers up and crossed (impossible to distinguish from U perfectly without depth, but we try)
        if i_up and m_up and not r_up and not p_up:
             # If x coord of middle tip is on the wrong side of index tip
             if (wrist['x'] > 0.5 and m_tip['x'] > i_tip['x']) or (wrist['x'] < 0.5 and m_tip['x'] < i_tip['x']):
                 return "R"
             elif get_dist(i_tip, m_tip) < 0.05:
                 return "U"
             else:
                 return "V"
                 
        # Letter S: Fist, thumb wrapped OVER the front of the fingers
        if i_fold and m_fold and r_fold and p_fold and thumb_over_fingers:
            return "S"
            
        # Letter T: Thumb tucked ONLY under the index finger
        if i_fold and m_fold and r_fold and p_fold and get_dist(t_tip, i_mcp) < 0.08 and get_dist(t_tip, m_mcp) > 0.08:
            return "T"
            
        # Letter W: Index, middle, and ring up. Pinky folded, thumb holding pinky
        if i_up and m_up and r_up and not p_up:
            return "W"
            
        # Letter X: Index finger hooked (partially folded), others closed
        if not i_up and not i_fold and m_fold and r_fold and p_fold and thumb_is_tucked:
            return "X"
            
        # Letter Y: Thumb and Pinky up/out, middle three folded
        if not i_up and not m_up and not r_up and p_up and thumb_is_up and thumb_is_out:
            return "Y"
            
        # Z and J require motion tracking, skipping for static heuristic
        # P and Q require downward pointing, difficult to detect robustly on 2D plane
        
        return None  # No confident match

    def analyze_face(self, face_landmarks):
        """
        Heuristic for detecting facial expressions (emotions/grammar).
        Indices for MediaPipe Face Mesh (0-467).
        """
        if not face_landmarks or len(face_landmarks) < 468:
            return "Neutral"
            
        import math
        
        def get_dist(lm1, lm2):
            return math.hypot(lm1['x'] - lm2['x'], lm1['y'] - lm2['y'])
            
        # Landmarks
        upper_lip = face_landmarks[13]
        lower_lip = face_landmarks[14]
        left_corner = face_landmarks[61]
        right_corner = face_landmarks[291]
        
        # Eyebrows & Eyes
        left_eyebrow = face_landmarks[70]
        left_eye = face_landmarks[33]
        right_eyebrow = face_landmarks[336]
        right_eye = face_landmarks[263]
        
        # Feature calculations
        mouth_width = get_dist(left_corner, right_corner)
        mouth_open = get_dist(upper_lip, lower_lip)
        
        # Smile Detection (Corners raised relative to center)
        # We check y difference between corners and center lip
        avg_corner_y = (left_corner['y'] + right_corner['y']) / 2
        is_smiling = avg_corner_y > upper_lip['y'] + 0.02
        
        # Eyebrow raise (Distance from eye center)
        left_eyebrow_dist = get_dist(left_eyebrow, left_eye)
        right_eyebrow_dist = get_dist(right_eyebrow, right_eye)
        avg_eyebrow_raise = (left_eyebrow_dist + right_eyebrow_dist) / 2
        
        # Results
        if is_smiling and mouth_open > 0.05:
            return "Happy"
        if avg_eyebrow_raise > 0.1:
            if mouth_open > 0.05:
                return "Surprised"
            return "Questioning"
        if avg_eyebrow_raise < 0.04:
            return "Concentrated"
        if is_smiling: 
            return "Happy"
        if mouth_open > 0.08:
            return "Pain/Distress"
            
        return "Neutral"
