# icon_gen.py  (modified to prefer new 64x64 icons)
import os
from pathlib import Path
from typing import Optional, Tuple, List

from PIL import Image, ImageOps, UnidentifiedImageError

# Optional dependencies: OpenCV for video frame extraction, PyPDF2 for PDF text
try:
    import cv2
except Exception:  # cv2 not installed or import failed
    cv2 = None

try:
    import PyPDF2
except Exception:
    PyPDF2 = None

# ---------------------------------------------------------------------
# Configuration: icons folder and mappings
# ---------------------------------------------------------------------
BASE_DIR = os.path.dirname(__file__)
ICONS_DIR = os.path.join(BASE_DIR, "icons")
ICON_SIZE_DIR = os.path.join(ICONS_DIR, "64")  # prefer icons/64 when present

# Map file "kinds" to icon filenames (these are the names you asked for)
EXT_ICON_MAP = {
    "folder": "folder.png",
    "image": "image.png",
    "video": "video.png",
    "pdf": "pdf.png",
    "pptx": "pptx.png",
    "docx": "docx.png",
    "txt": "txt.png",
    "py": "py.png",
    "exe": "exe.png",
    # keep 'default' entry for unspecified extensions
    "default": "file.png",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".flv", ".webm"}

# ---------------------------------------------------------------------
# Utility checks
# ---------------------------------------------------------------------
def opencv_available() -> bool:
    """Return True if OpenCV (cv2) is importable."""
    return cv2 is not None

# ---------------------------------------------------------------------
# Icon & image loaders (return PIL.Image objects)
# ---------------------------------------------------------------------
def _choose_icon_name_for_path(path: str) -> Optional[str]:
    """Choose icon filename for a path according to mapping."""
    if os.path.isdir(path):
        return EXT_ICON_MAP.get("folder")
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXTS:
        return EXT_ICON_MAP.get("image")
    if ext in VIDEO_EXTS:
        return EXT_ICON_MAP.get("video")
    key = ext.lstrip(".")
    return EXT_ICON_MAP.get(key, EXT_ICON_MAP.get("default"))

def _candidate_paths_for_icon(name: str) -> List[str]:
    """
    Return list of candidate absolute paths to check for an icon,
    in order of preference (64/ first, then root icons dir).
    """
    candidates = []
    # prefer 64/ subdirectory first (high-resolution or exact 64x64 pack)
    if ICON_SIZE_DIR:
        candidates.append(os.path.join(ICON_SIZE_DIR, name))
    # then top-level icons directory
    candidates.append(os.path.join(ICONS_DIR, name))
    # as a last resort search any file with matching name under ICONS_DIR
    # (this helps if icons are nested or placed elsewhere under icons/)
    if os.path.isdir(ICONS_DIR):
        for root, _, files in os.walk(ICONS_DIR):
            if name in files:
                candidates.append(os.path.join(root, name))
                break
    return candidates

def find_icon_for_path(path: str) -> Optional[str]:
    """
    Return absolute filesystem path to an icon image (png/jpg) if available, else None.
    Searches ICONS_DIR/64 first (preferred), then ICONS_DIR, then any match under ICONS_DIR.
    """
    if not os.path.isdir(ICONS_DIR):
        return None
    name = _choose_icon_name_for_path(path)
    if not name:
        return None
    for candidate in _candidate_paths_for_icon(name):
        if candidate and os.path.exists(candidate):
            return candidate
    return None

def load_icon_image(icon_path: str, max_size: Tuple[int, int] = (520, 320)) -> Optional[Image.Image]:
    """
    Load an icon image from disk and return a PIL.Image (RGBA/RGB) fitted to max_size.
    - Does not upscale small icons; uses ImageOps.contain so 64x64 icons remain crisp.
    - Returns None on failure.
    """
    try:
        im = Image.open(icon_path).convert("RGBA")
        if max_size:
            # contain -> preserves aspect and prevents upscaling beyond provided size
            im = ImageOps.contain(im, max_size)
        return im
    except Exception:
        return None

def load_image_pil(path: str, max_size: Tuple[int, int] = (520, 320)) -> Optional[Image.Image]:
    """
    Load a normal image file (jpg/png etc.) and return PIL.Image fitted to max_size.
    """
    try:
        im = Image.open(path)
        # convert to an appropriate mode
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA") else im.convert("RGB")
        if max_size:
            im = ImageOps.contain(im, max_size)
        return im
    except (UnidentifiedImageError, Exception):
        return None

# ---------------------------------------------------------------------
# Video frame extraction using OpenCV (no ffmpeg)
# ---------------------------------------------------------------------
def _pil_from_cv2_frame(frame, max_size: Optional[Tuple[int,int]] = None) -> Optional[Image.Image]:
    """Convert OpenCV BGR frame (numpy array) to PIL.Image and resize to max_size."""
    try:
        # OpenCV frame is BGR; convert to RGB
        frame_rgb = frame[:, :, ::-1]
        im = Image.fromarray(frame_rgb)
        if max_size:
            im = ImageOps.contain(im, max_size)
        # convert to RGB to be consistent
        return im.convert("RGB")
    except Exception:
        return None

def extract_video_frame_cv2(path: str, seek_ms: float = 500.0,
                            max_size: Tuple[int,int] = (520, 320)) -> Optional[Image.Image]:
    """
    Use OpenCV to extract a single frame from a video file.
      - seek_ms: millisecond position to seek to (float). 500 => ~0.5s
      - returns a PIL.Image or None on failure
    """
    if cv2 is None:
        return None
    if not os.path.exists(path) or os.path.isdir(path):
        return None
    cap = None
    try:
        cap = cv2.VideoCapture(str(path))
        if not cap or not cap.isOpened():
            try:
                cap.release()
            except Exception:
                pass
            return None
        # attempt to seek
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(seek_ms))
        except Exception:
            pass
        ret, frame = cap.read()
        if not ret or frame is None:
            # fallback: try from start
            try:
                cap.set(cv2.CAP_PROP_POS_MSEC, 0)
                ret, frame = cap.read()
            except Exception:
                ret = False
                frame = None
        try:
            cap.release()
        except Exception:
            pass
        if not ret or frame is None:
            return None
        return _pil_from_cv2_frame(frame, max_size=max_size)
    except Exception:
        try:
            if cap:
                cap.release()
        except Exception:
            pass
        return None

# ---------------------------------------------------------------------
# Text/PDF preview helpers
# ---------------------------------------------------------------------
def load_text_preview(path: str, max_chars: int = 4000) -> str:
    """Return a string preview of a text file (first max_chars)."""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            data = f.read(max_chars)
            return data
    except Exception as e:
        return f"[Text preview failed: {e}]"

def load_pdf_text_preview(path: str, max_chars: int = 4000) -> str:
    """Return text extracted from first PDF page, if PyPDF2 is available; otherwise a helpful message."""
    if PyPDF2 is None:
        return "[PDF preview not available: install PyPDF2 to extract text]\n"
    try:
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            if reader.pages:
                page = reader.pages[0]
                txt = page.extract_text() or ""
                return txt[:max_chars]
            return "[PDF has no pages]"
    except Exception as e:
        return f"[PDF preview failed: {e}]"

# ---------------------------------------------------------------------
# High-level: get_preview_for_path
# Returns: (pil_image_or_none, text_preview_or_none, temp_files_list)
# Note: temp_files_list is empty because we don't create temp files when using OpenCV.
# ---------------------------------------------------------------------
def get_preview_for_path(path: str, max_size: Tuple[int,int] = (520, 320)) -> Tuple[Optional[Image.Image], Optional[str], List[str]]:
    """
    High-level helper used by GUI:
      - For images: returns the PIL image
      - For videos: attempts to capture a frame (via OpenCV) and return it as PIL image
      - For folders/other files: returns an icon PIL image if available
      - Also returns a text preview for text/pdf files (text_preview), else None
      - temp_files list will be empty (no external temp files created)
    """
    temp_files: List[str] = []
    text_preview: Optional[str] = None
    if not os.path.exists(path):
        return None, None, temp_files

    # Folders -> icon
    if os.path.isdir(path):
        icon = find_icon_for_path(path)
        if icon:
            im = load_icon_image(icon, max_size)
            return im, None, temp_files
        return None, None, temp_files

    ext = Path(path).suffix.lower()

    # Image files
    if ext in IMAGE_EXTS:
        im = load_image_pil(path, max_size)
        return im, None, temp_files

    # Video files -> try OpenCV
    if ext in VIDEO_EXTS:
        frame_pil = extract_video_frame_cv2(path, seek_ms=500.0, max_size=max_size)
        if frame_pil:
            return frame_pil, None, temp_files
        # fallback to icon
        icon = find_icon_for_path(path)
        if icon:
            im = load_icon_image(icon, max_size)
            return im, None, temp_files
        return None, None, temp_files

    # Text / PDF previews
    if ext == ".pdf":
        text_preview = load_pdf_text_preview(path)
        icon = find_icon_for_path(path)
        im = load_icon_image(icon, max_size) if icon else None
        return im, text_preview, temp_files

    if ext in {".txt", ".md", ".log", ".csv", ".py", ".json"}:
        text_preview = load_text_preview(path)
        icon = find_icon_for_path(path)
        im = load_icon_image(icon, max_size) if icon else None
        return im, text_preview, temp_files

    # Other files -> try extension-specific icon, else default
    icon = find_icon_for_path(path)
    if icon:
        im = load_icon_image(icon, max_size)
        return im, None, temp_files

    return None, None, temp_files

# ---------------------------------------------------------------------
# Convenience: convert PIL.Image -> Tk PhotoImage inside GUI (GUI should hold reference)
# ---------------------------------------------------------------------
def create_photoimage_from_pil(pil_img):
    """
    Convert PIL.Image to ImageTk.PhotoImage. Return None if pillow/ImageTk not available.
    GUI MUST keep a reference to returned PhotoImage to avoid garbage collection.
    """
    try:
        from PIL import ImageTk
        return ImageTk.PhotoImage(pil_img)
    except Exception:
        return None

# ---------------------------------------------------------------------
# Small utility that GUI may call to check availability and advise user
# ---------------------------------------------------------------------
def availability_summary() -> dict:
    """Return small dict telling which optional subsystems are available."""
    return {
        "opencv": opencv_available(),
        "pillow": True,  # module present because we imported PIL at top
        "pyPdf2": PyPDF2 is not None,
        "icons_dir_exists": os.path.isdir(ICONS_DIR),
        "icons_64_exists": os.path.isdir(ICON_SIZE_DIR),
    }

# End of icon_gen.py
