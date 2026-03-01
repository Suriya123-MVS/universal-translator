import os
import io
import time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageStat
import pytesseract
from pytesseract import Output
from .views_utils import translate_text
from django.conf import settings

# ----------------------------------------------------
# TESSERACT CONFIG (DYNAMIC PATHS)
# ----------------------------------------------------
TESS_PATHS = [
    r"C:\Main Project\tesseract.exe",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Users\DELL 1125\AppData\Local\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]

def configure_tesseract():
    # Try to find Tesseract in common Windows paths if not in PATH
    for p in TESS_PATHS:
        if os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p
            return True
    
    # Check if 'tesseract' is accessible via environment PATH
    import subprocess
    try:
        subprocess.run(["tesseract", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except:
        return False

# Initialize
TESSERACT_AVAILABLE = configure_tesseract()
os.environ["TESSDATA_PREFIX"] = str(settings.BASE_DIR / "tessdata")

def get_text_data(image):
    """
    Extract text and bounding boxes from image using Tesseract OCR.
    """
    data = pytesseract.image_to_data(image, output_type=Output.DICT)
    return data

def get_dominant_color(image, box):
    """
    Find dominant color in a box, useful for text or background.
    """
    x, y, w, h = box
    region = image.crop((x, y, x + w, y + h))
    # Resizing to 1x1 to get average color
    small_region = region.resize((1, 1), Image.Resampling.BILINEAR)
    return small_region.getpixel((0, 0))

def inpaint_text(image, data):
    """
    Remove original text by filling bounding boxes with background colors.
    Improved: samples edge pixels to handle gradients.
    """
    draw = ImageDraw.Draw(image)
    width, height = image.size
    
    n_boxes = len(data['level'])
    for i in range(n_boxes):
        if int(data['conf'][i]) > 0:
            x, y, w, h = (data['left'][i], data['top'][i], data['width'][i], data['height'][i])
            
            # Sample background color from around the edges of the box
            edge_samples = []
            # Top and bottom edges
            for dx in range(-2, w + 3):
                for dy in [-2, h + 2]:
                    sx, sy = x + dx, y + dy
                    if 0 <= sx < width and 0 <= sy < height:
                        edge_samples.append(image.getpixel((sx, sy)))
            # Left and right edges
            for dy in range(-2, h + 3):
                for dx in [-2, w + 2]:
                    sx, sy = x + dx, y + dy
                    if 0 <= sx < width and 0 <= sy < height:
                        edge_samples.append(image.getpixel((sx, sy)))

            if edge_samples:
                # Use median color to avoid outliers (like parts of the text)
                r = sorted([s[0] for s in edge_samples])[len(edge_samples)//2]
                g = sorted([s[1] for s in edge_samples])[len(edge_samples)//2]
                b = sorted([s[2] for s in edge_samples])[len(edge_samples)//2]
                bg_color = (r, g, b)
            else:
                bg_color = (255, 255, 255)
            
            draw.rectangle([x, y, x + w, y + h], fill=bg_color)
            
    return image

def detect_text_color(original_image, indices, data):
    """
    Try to detect the color of the text in the original image.
    Uses indices to group words in a line.
    """
    colors = []
    for i in indices:
        x, y, w, h = (data['left'][i], data['top'][i], data['width'][i], data['height'][i])
        region = original_image.crop((x, y, x + w, y + h))
        
        # Simple heuristic: find the color furthest from the background (edge) color
        # Or just use the median of the darkest/lightest pixels if it's text
        # For a more robust approach, we resize and find the non-background mode
        stat = ImageStat.Stat(region)
        colors.append(tuple(map(int, stat.median)))
        
    # Average the medians of all words in the line
    if not colors: return (0, 0, 0)
    avg_r = sum(c[0] for c in colors) // len(colors)
    avg_g = sum(c[1] for c in colors) // len(colors)
    avg_b = sum(c[2] for c in colors) // len(colors)
    return (avg_r, avg_g, avg_b)

def render_translated_text(image, original_image, data, target_lang):
    """
    Render translated text with detected styles.
    """
    draw = ImageDraw.Draw(image)
    font_path = settings.BASE_DIR / "fonts" / "NotoSans-Regular.ttf"
    
    n_boxes = len(data['level'])
    lines = {}
    for i in range(n_boxes):
        if int(data['conf'][i]) > 0 and data['text'][i].strip():
            line_key = f"{data['block_num'][i]}_{data['line_num'][i]}"
            if line_key not in lines: lines[line_key] = []
            lines[line_key].append(i)

    for line_key, indices in lines.items():
        # Line Box
        l = min(data['left'][i] for i in indices)
        t = min(data['top'][i] for i in indices)
        r = max(data['left'][i] + data['width'][i] for i in indices)
        b = max(data['top'][i] + data['height'][i] for i in indices)
        w, h = r - l, b - t
        
        orig_text = " ".join(data['text'][i] for i in indices).strip()
        translated_text, _ = translate_text(orig_text, 'auto', target_lang)
        
        if not translated_text: continue
        
        # Detect Style
        text_color = detect_text_color(original_image, indices, data)
        font_size = int(h * 0.9) # Slightly smaller than box height
        if font_size < 10: font_size = 10
        
        try:
            font = ImageFont.truetype(str(font_path) if font_path.exists() else "arial.ttf", font_size)
        except:
            font = ImageFont.load_default()

        # Dynamic Font Scaling to fit width if text is too long
        # PIL doesn't have a simple text_width in older versions, 
        # but in newer ones we use font.getbbox or font.getlength
        try:
            text_w = font.getlength(translated_text)
            if text_w > w and w > 0:
                font_size = int(font_size * (w / text_w))
                if font_size < 8: font_size = 8
                font = ImageFont.truetype(str(font_path) if font_path.exists() else "arial.ttf", font_size)
        except:
            pass

        # Center vertically in the original box
        try:
            bbox = font.getbbox(translated_text) # (left, top, right, bottom)
            actual_h = bbox[3] - bbox[1]
            vertical_offset = (h - actual_h) // 2
        except:
            vertical_offset = 0

        draw.text((l, t + vertical_offset), translated_text, fill=text_color, font=font)
        
    return image

def process_image_translation(image_path, target_lang):
    """
    Full pipeline: OCR -> Translation -> Reconstruction
    """
    if not TESSERACT_AVAILABLE:
        if not configure_tesseract():
            return {
                "status": "error", 
                "message": "Tesseract OCR engine not found. Please install it from: https://github.com/UB-Mannheim/tesseract/wiki and restart the server."
            }

    try:
        orig_img = Image.open(image_path)
        if orig_img.mode != 'RGB':
            orig_img = orig_img.convert('RGB')
        
        # 1. Get OCR Data
        data = get_text_data(orig_img)
        
        # 2. Inpaint (Remove old text)
        # We pass a copy because inpaint modifies the image
        temp_img = orig_img.copy()
        inpainted_img = inpaint_text(temp_img, data)
        
        # 3. Render Translated Text
        # Note: we need original_image for color detection
        final_img = render_translated_text(inpainted_img, orig_img, data, target_lang)
        
        # Save output
        timestamp = int(time.time())
        output_filename = f"translated_{timestamp}.jpg"
        output_dir = os.path.join(settings.MEDIA_ROOT, "output")
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, output_filename)
        
        # High quality JPEG
        final_img.save(output_path, "JPEG", quality=95, subsampling=0)
        
        # Consolidate extracted and translated text for response
        extracted_text = " ".join(data['text']).strip()
        translated_text, _ = translate_text(extracted_text, 'auto', target_lang)
        
        return {
            "status": "success",
            "extracted_text": extracted_text,
            "translated_text": translated_text,
            "translated_image_url": f"/media/output/{output_filename}",
            "original_image_url": f"/media/{os.path.relpath(image_path, settings.MEDIA_ROOT)}"
        }
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}
