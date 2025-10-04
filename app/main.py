# app/main.py
from fastapi import FastAPI, UploadFile, File, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from rembg import remove
from PIL import Image, ImageOps, ImageFilter, ImageEnhance
import io, traceback, os

app = FastAPI(title="Passport Photo / Background Remover")

# ---- Paths ----
BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

# Mount static frontend folder
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", response_class=HTMLResponse)
async def home():
    index_file = STATIC_DIR / "index.html"
    return index_file.read_text(encoding="utf-8")

# ---- Helpers ----
def pil_from_bytes(b: bytes) -> Image.Image:
    return Image.open(io.BytesIO(b)).convert("RGBA")

def bytes_from_pil(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()

def remove_bg_bytes(pil_img: Image.Image) -> Image.Image:
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)
    out_bytes = remove(buf.getvalue())
    return pil_from_bytes(out_bytes)  # returns RGBA

# ---- Passport photo generator ----
def make_passport(subject_rgba: Image.Image,
                  size=(600, 600),
                  border_px: int = 8,
                  bg_color=(255, 255, 255)) -> Image.Image:
    """
    Passport photo generator with proper scaling:
    - Head height ≈ 70% of photo height
    - Eye line positioned ~58% from bottom
    - Soft edges + shadow for natural blending
    """
    subj = subject_rgba.convert("RGBA")

    # ---- crop tightly around subject ----
    bbox = subj.getbbox()
    subj = subj.crop(bbox)

    # ---- canvas ----
    canvas = Image.new("RGB", size, bg_color)

    # scale subject: head height ≈ 70% of canvas
    target_h = int(size[1] * 0.70)
    w, h = subj.size
    scale = target_h / float(h)
    target_w = int(w * scale)
    tmp = subj.resize((target_w, target_h), Image.LANCZOS)

    # ---- soften alpha ----
    alpha = tmp.split()[3]
    softened_alpha = alpha.filter(ImageFilter.GaussianBlur(radius=2))
    tmp.putalpha(softened_alpha)

    # ---- color adjustment ----
    subj_rgb = tmp.convert("RGB")
    subj_rgb = ImageEnhance.Color(subj_rgb).enhance(0.95)
    subj_rgb = ImageEnhance.Brightness(subj_rgb).enhance(0.97)
    subj_final = subj_rgb.convert("RGBA")
    subj_final.putalpha(softened_alpha)

    # ---- eye-line placement (~58% from bottom) ----
    eye_line_y = int(size[1] * 0.58)
    paste_y = eye_line_y - int(tmp.height * 0.45)  # ~45% from top of head to eyes
    paste_x = (size[0] - tmp.width) // 2

    # ---- drop shadow ----
    shadow_mask = softened_alpha.filter(ImageFilter.GaussianBlur(radius=10))
    shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_pos = (paste_x + 8, paste_y + 10)
    shadow_img = Image.new("RGBA", tmp.size, (0, 0, 0, 120))
    shadow_layer.paste(shadow_img, shadow_pos, mask=shadow_mask)
    canvas = Image.alpha_composite(canvas.convert("RGBA"), shadow_layer).convert("RGB")

    # ---- paste subject ----
    canvas = canvas.convert("RGBA")
    canvas.paste(subj_final, (paste_x, paste_y), mask=subj_final.split()[3])

    # ---- border ----
    bordered = ImageOps.expand(canvas.convert("RGB"), border=border_px, fill=(200, 200, 200))
    return bordered

# ---- Endpoint 1: Background remover (only transparent) ----
@app.post("/remove-bg/", response_class=FileResponse)
async def remove_bg_endpoint(
    file: UploadFile = File(...)
):
    """
    Removes background → always returns transparent PNG.
    """
    try:
        raw = await file.read()
        inp = pil_from_bytes(raw)
        subject = remove_bg_bytes(inp)

        out_path = OUTPUT_DIR / f"removed_{Path(file.filename).stem}.png"
        subject.save(out_path, format="PNG")
        return FileResponse(out_path, media_type="image/png")

    except Exception as e:
        traceback.print_exc()
        return {"error": str(e)}

# ---- Endpoint 2: Passport photo generator (white | blue only) ----
@app.post("/passport/", response_class=FileResponse)
async def passport_endpoint(
    file: UploadFile = File(...),
    bg: str = Query("white", enum=["white", "blue"]),
    border: int = Query(8, description="border thickness in pixels, default 8")
):
    """
    Generates passport-size (600x600) photo with solid bg (white or blue).
    """
    try:
        raw = await file.read()
        inp = pil_from_bytes(raw)

        subject = remove_bg_bytes(inp)

        # choose bg color
        bg_color = (0, 102, 204) if bg == "blue" else (255, 255, 255)

        final_img = make_passport(subject, size=(600, 600), border_px=border, bg_color=bg_color)

        out_path = OUTPUT_DIR / f"passport_{Path(file.filename).stem}.jpg"
        final_img.save(out_path, format="JPEG", quality=95)

        return FileResponse(out_path, media_type="image/jpeg")

    except Exception as e:
        traceback.print_exc()
        return {"error": str(e)}
