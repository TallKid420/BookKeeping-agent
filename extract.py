# extract.py
import pdfplumber, pytesseract, pathlib, io
from pdf2image import convert_from_path
from PIL import Image
from tqdm import tqdm

RAW_DIR = pathlib.Path("./raw_attachments")
TEXT_DIR = pathlib.Path("./extracted_text")
TEXT_DIR.mkdir(exist_ok=True)

def _pdf_to_text(pdf_path: pathlib.Path) -> str:
    # Try a pure‑text extraction first (fast, works for bank statements that are already searchable)
    try:
        with pdfplumber.open(pdf_path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        pass

    # Fallback to OCR
    images = convert_from_path(pdf_path, dpi=300, fmt="png")
    txt = ""
    for img in images:
        txt += pytesseract.image_to_string(img, lang="eng") + "\n"
    return txt

def _image_to_text(img_path: pathlib.Path) -> str:
    img = Image.open(img_path)
    return pytesseract.image_to_string(img, lang="eng")

def process_all():
    for p in tqdm(list(RAW_DIR.iterdir())):
        if p.suffix.lower() in {".pdf"}:
            txt = _pdf_to_text(p)
        elif p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            txt = _image_to_text(p)
        else:
            continue

        out_path = TEXT_DIR / (p.stem + ".txt")
        out_path.write_text(txt, encoding="utf-8")
        print(f"✅ Extracted → {out_path}")

if __name__ == "__main__":
    process_all()