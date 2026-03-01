import os
import time
import traceback
from pathlib import Path
from django.conf import settings
from .views_utils import translate_text, batch_translate

# ────────────────────────────────────────────
# Optional Libraries
# ────────────────────────────────────────────
try:
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.oxml.ns import qn
    from copy import deepcopy
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

try:
    import fitz  # PyMuPDF – text extraction only
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


# ────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────

def _clear_paragraph_runs(para):
    """Remove all runs from a paragraph without touching its style."""
    for run in para.runs:
        run._element.getparent().remove(run._element)


def _set_paragraph_text(para, new_text, src_run=None):
    """
    Replace paragraph text while keeping the paragraph style (Heading 1, Normal …).
    Copies bold / italic / font-size from the first original run when available.
    """
    _clear_paragraph_runs(para)
    run = para.add_run(new_text)
    if src_run:
        run.bold = src_run.bold
        run.italic = src_run.italic
        if src_run.font.size:
            run.font.size = src_run.font.size
        if src_run.font.color.type is not None:
            try:
                run.font.color.rgb = src_run.font.color.rgb
            except Exception:
                pass
    return run


def _heading_level_from_font_size(font_size):
    """Map PDF font sizes to approximate DOCX heading levels."""
    if font_size >= 22:
        return 1
    if font_size >= 18:
        return 2
    if font_size >= 14:
        return 3
    return 0  # 0 = normal paragraph


def _output_path(filename):
    path = os.path.join(settings.MEDIA_ROOT, "output", filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


# ────────────────────────────────────────────
# DocumentProcessor
# ────────────────────────────────────────────

class DocumentProcessor:

    @staticmethod
    def process(file_path, target_lang, source_lang='auto'):
        ext = Path(file_path).suffix.lower()
        if ext == '.docx':
            return DocumentProcessor.process_docx(file_path, target_lang, source_lang)
        elif ext == '.pdf':
            return DocumentProcessor.process_pdf(file_path, target_lang, source_lang)
        elif ext == '.txt':
            return DocumentProcessor.process_txt(file_path, target_lang, source_lang)
        else:
            return {"status": "error", "message": f"Unsupported file format: {ext}"}

    # ────────────────────────────────────────
    # DOCX — translate in-place, preserve ALL styles
    # ────────────────────────────────────────
    @staticmethod
    def process_docx(file_path, target_lang, source_lang):
        if not DOCX_AVAILABLE:
            return {"status": "error", "message": "python-docx library not installed."}

        try:
            doc = Document(file_path)

            # ── 1. Collect texts + paragraph objects (body paragraphs) ──
            body_items = []   # (para_object, first_run_or_None)
            texts = []

            for para in doc.paragraphs:
                raw = para.text.strip()
                if raw:
                    first_run = para.runs[0] if para.runs else None
                    body_items.append((para, first_run))
                    texts.append(para.text)

            # ── 2. Collect texts from tables ──
            table_items = []  # (cell_para, first_run_or_None)
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for para in cell.paragraphs:
                            raw = para.text.strip()
                            if raw:
                                first_run = para.runs[0] if para.runs else None
                                table_items.append((para, first_run))
                                texts.append(para.text)

            if not texts:
                return {"status": "error", "message": "No text found in document."}

            extracted_text = "\n".join(texts)

            # ── 3. Batch translate all at once ──
            translated = batch_translate(texts, source_lang, target_lang)
            translated_text = "\n".join(translated)

            # ── 4a. Apply back to body paragraphs ──
            idx = 0
            for (para, first_run) in body_items:
                _set_paragraph_text(para, translated[idx], src_run=first_run)
                idx += 1

            # ── 4b. Apply back to table cells ──
            for (para, first_run) in table_items:
                _set_paragraph_text(para, translated[idx], src_run=first_run)
                idx += 1

            # ── 5. Save ──
            out_name = f"translated_{int(time.time())}.docx"
            out_path = _output_path(out_name)
            doc.save(out_path)

            return {
                "status": "success",
                "output_url": f"/media/output/{out_name}",
                "output_filename": out_name,
                "file_type": "docx",
                "extracted_text": extracted_text,
                "translated_text": translated_text,
            }

        except Exception as e:
            traceback.print_exc()
            return {"status": "error", "message": f"DOCX processing failed: {str(e)}"}

    # ────────────────────────────────────────
    # PDF — extract blocks, detect headings, output structured DOCX
    # ────────────────────────────────────────
    @staticmethod
    def process_pdf(file_path, target_lang, source_lang):
        if not PDF_AVAILABLE:
            return {"status": "error", "message": "PyMuPDF (fitz) not installed. Run: pip install pymupdf"}

        try:
            pdf = fitz.open(file_path)

            # ── 1. Extract blocks with font-size metadata ──
            # Each entry: {'text': str, 'font_size': float}
            raw_blocks = []
            for page in pdf:
                blocks = page.get_text("dict")["blocks"]
                for block in blocks:
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        line_text = " ".join(
                            span["text"] for span in line.get("spans", [])
                            if span["text"].strip()
                        ).strip()
                        if not line_text:
                            continue
                        # Use the largest font size in the line as representative
                        max_size = max(
                            (span["size"] for span in line.get("spans", [])),
                            default=11
                        )
                        raw_blocks.append({"text": line_text, "font_size": max_size})
            pdf.close()

            if not raw_blocks:
                return {"status": "error", "message": "No text could be extracted from the PDF."}

            texts = [b["text"] for b in raw_blocks]
            extracted_text = "\n".join(texts)

            # ── 2. Batch translate ──
            translated = batch_translate(texts, source_lang, target_lang)
            translated_text = "\n".join(translated)

            # ── 3. Build DOCX preserving heading structure ──
            if not DOCX_AVAILABLE:
                return {"status": "error", "message": "python-docx not installed for DOCX output."}

            out_doc = Document()

            for block_meta, trans in zip(raw_blocks, translated):
                level = _heading_level_from_font_size(block_meta["font_size"])
                if level > 0:
                    out_doc.add_heading(trans, level=level)
                else:
                    p = out_doc.add_paragraph(trans)
                    # Preserve approximate font size as Pt
                    run = p.runs[0] if p.runs else None
                    if run:
                        run.font.size = Pt(round(block_meta["font_size"]))

            out_name = f"translated_{int(time.time())}.docx"
            out_path = _output_path(out_name)
            out_doc.save(out_path)

            return {
                "status": "success",
                "output_url": f"/media/output/{out_name}",
                "output_filename": out_name,
                "file_type": "docx",
                "extracted_text": extracted_text,
                "translated_text": translated_text,
            }

        except Exception as e:
            traceback.print_exc()
            return {"status": "error", "message": f"PDF processing failed: {str(e)}"}

    # ────────────────────────────────────────
    # TXT — translate, output DOCX
    # ────────────────────────────────────────
    @staticmethod
    def process_txt(file_path, target_lang, source_lang):
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            if not content.strip():
                return {"status": "error", "message": "Text file is empty."}

            extracted_text = content
            translated_text, _ = translate_text(content, source_lang, target_lang)

            if not DOCX_AVAILABLE:
                return {"status": "error", "message": "python-docx not installed for DOCX output."}

            out_doc = Document()
            out_doc.add_heading("Translated Document", level=1)
            for line in translated_text.split('\n'):
                out_doc.add_paragraph(line)

            out_name = f"translated_{int(time.time())}.docx"
            out_path = _output_path(out_name)
            out_doc.save(out_path)

            return {
                "status": "success",
                "output_url": f"/media/output/{out_name}",
                "output_filename": out_name,
                "file_type": "docx",
                "extracted_text": extracted_text,
                "translated_text": translated_text,
            }

        except Exception as e:
            traceback.print_exc()
            return {"status": "error", "message": f"TXT processing failed: {str(e)}"}
