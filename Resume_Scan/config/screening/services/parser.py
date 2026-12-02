"""
ResumeScan AI — Ephemeral Parser & Zero-Retention Ingestion Service
Extracts text from PDF/DOCX streams strictly in-memory without persistent disk storage.
Generates SHA-256 cryptographic fingerprints before purging raw document bytes.
"""
import io
import hashlib
import logging

logger = logging.getLogger(__name__)


def generate_file_hash(file_bytes: bytes) -> str:
    """
    Computes SHA-256 fingerprint of the ephemeral file bytes.
    Used for candidate verification without retaining the resume file.
    """
    return hashlib.sha256(file_bytes).hexdigest()


def is_image_only_pdf(pdf_stream: io.BytesIO) -> bool:
    """
    Detects if a PDF document contains embedded images but no extractable text.
    """
    try:
        import pdfplumber
        pdf_stream.seek(0)
        with pdfplumber.open(pdf_stream) as pdf:
            has_images = False
            for page in pdf.pages:
                if getattr(page, 'images', None) and len(page.images) > 0:
                    has_images = True
                text = page.extract_text() or ""
                if text.strip():
                    return False
            return has_images
    except Exception:
        return False


def extract_text_from_file(file_name: str, file_bytes: bytes) -> str:
    """
    Extracts raw text from PDF and DOCX in-memory bytes without saving to disk.
    Handles:
    - Normal text-based PDFs (via pdfplumber and pypdf fallback)
    - Image-only / scanned PDFs (detected and safely returns "")
    - Corrupted or truncated PDFs (never crashes, returns "")
    - Word documents (.docx via python-docx)
    - Empty documents (returns "")

    Zero-Retention: Operates strictly with io.BytesIO streams.
    """
    text = ""
    lower_name = file_name.lower()

    if lower_name.endswith('.pdf'):
        # Attempt 1: pdfplumber (superior layout and text preservation)
        try:
            import pdfplumber
            stream = io.BytesIO(file_bytes)
            with pdfplumber.open(stream) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
        except Exception as exc1:
            logger.warning(f"pdfplumber encountered issue for {file_name}: {exc1}. Attempting pypdf fallback.")
            # Attempt 2: pypdf fallback
            try:
                import pypdf
                stream = io.BytesIO(file_bytes)
                reader = pypdf.PdfReader(stream)
                for page in reader.pages:
                    p_text = page.extract_text()
                    if p_text:
                        text += p_text + "\n"
            except Exception as exc2:
                logger.error(f"pypdf fallback also failed for {file_name}: {exc2}")
                return ""

    elif lower_name.endswith('.docx'):
        # Extract from python-docx
        try:
            import docx
            stream = io.BytesIO(file_bytes)
            doc = docx.Document(stream)
            text = "\n".join([p.text for p in doc.paragraphs if p.text and p.text.strip()])
        except Exception as exc:
            logger.error(f"python-docx extraction failed for {file_name}: {exc}")
            return ""

    return text.strip()
