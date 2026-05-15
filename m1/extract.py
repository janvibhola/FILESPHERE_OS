"""
extract.py

Extract icon images (PNG) from .ico files and embedded icons in .exe/.dll on Windows.

Usage:
    python extract.py

Creates ./icons/ with extracted PNG files.
"""

from pathlib import Path
import os
import sys
import traceback
from PIL import Image, ImageOps

# We only run the Win32 HICON -> PIL conversion on Windows
IS_WINDOWS = sys.platform.startswith("win")

# ------------------------------------------------------------------
# Utility helpers
# ------------------------------------------------------------------
def ensure_dir(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)

def safe_print(*a, **k):
    try:
        print(*a, **k)
    except Exception:
        pass

# ------------------------------------------------------------------
# ICO file extraction (Pillow)
# ------------------------------------------------------------------
def save_ico_file_as_png(src: Path, out: Path, max_size=(256,256)):
    try:
        im = Image.open(src)
        # Some ICOs contain multiple sizes; prefer largest then scale down
        try:
            im = im.convert("RGBA")
        except Exception:
            im = im.convert("RGB")
        if max_size:
            im = ImageOps.contain(im, max_size)
        ensure_dir(out)
        im.save(out, "PNG")
        return True
    except Exception as e:
        safe_print(f"Failed to convert .ico {src}: {e}")
        return False

# ------------------------------------------------------------------
# Windows: extract icons via shell32.ExtractIconExW + convert HICON -> PIL
# This section uses ctypes to call Win32 APIs and convert an HICON to a bitmap
# and create a PIL Image from the returned DIB bits.
# ------------------------------------------------------------------
if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    shell32 = ctypes.windll.shell32

    # constants
    LR_DEFAULTCOLOR = 0x0
    DI_NORMAL = 0x0003
    # BITMAPINFOHEADER / BITMAPINFO structs used by GetDIBits
    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [
            ("bmiHeader", BITMAPINFOHEADER),
            ("bmiColors", ctypes.c_uint32 * 3)  # not used for 32-bit
        ]

    def extract_icon_handles_from_file(file_path: str):
        """
        Use ExtractIconExW to get icon handles from exe/dll.
        Returns list of HICON (as integers)
        """
        try:
            # First call to get count
            # ExtractIconExW expects wide strings
            path_w = ctypes.c_wchar_p(file_path)
            # -1 asks for count
            count = shell32.ExtractIconExW(path_w, -1, None, None, 0)
            if count <= 0:
                return []
            # allocate arrays
            large = (wintypes.HICON * count)()
            small = (wintypes.HICON * count)()
            got = shell32.ExtractIconExW(path_w, 0, large, small, count)
            handles = []
            # prefer large icons first, but include small too
            for i in range(got):
                if large[i]:
                    handles.append(large[i])
                elif small[i]:
                    handles.append(small[i])
            return handles
        except Exception as e:
            safe_print("ExtractIconExW failed:", e)
            return []

    def hicon_to_pil(hicon, size=(256,256)):
        """
        Convert a Win32 HICON to PIL.Image using CreateCompatibleDC + DrawIconEx + GetDIBits.
        Returns a PIL Image (RGBA) or None on failure.
        """
        if not hicon:
            return None
        try:
            # Create a memory DC compatible with screen
            hdc = user32.GetDC(None)
            memdc = gdi32.CreateCompatibleDC(hdc)
            # Create a DIB section bitmap
            width, height = size
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = width
            bmi.bmiHeader.biHeight = -height  # negative for top-down DIB
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0  # BI_RGB
            # create DIB section
            bits_ptr = ctypes.c_void_p()
            hbitmap = gdi32.CreateDIBSection(memdc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
            if not hbitmap:
                # cleanup
                if memdc:
                    gdi32.DeleteDC(memdc)
                if hdc:
                    user32.ReleaseDC(None, hdc)
                return None
            oldbmp = gdi32.SelectObject(memdc, hbitmap)
            # Draw icon into memdc
            ok = user32.DrawIconEx(memdc, 0, 0, hicon, width, height, 0, 0, DI_NORMAL)
            if not ok:
                # try smaller size (32)
                user32.DrawIconEx(memdc, 0, 0, hicon, 64, 64, 0, 0, DI_NORMAL)
            # Prepare buffer for GetDIBits
            buf_size = width * height * 4
            buf = (ctypes.c_ubyte * buf_size)()
            lines = gdi32.GetDIBits(memdc, hbitmap, 0, height, ctypes.byref(buf), ctypes.byref(bmi), 0)
            if lines == 0:
                # cleanup
                gdi32.SelectObject(memdc, oldbmp)
                gdi32.DeleteObject(hbitmap)
                gdi32.DeleteDC(memdc)
                user32.ReleaseDC(None, hdc)
                return None
            # convert buffer to bytes and create PIL image (BGRA -> RGBA)
            raw = bytes(buf)
            # raw is in BGRA order per DIB; convert
            from PIL import Image
            img = Image.frombuffer("RGBA", (width, height), raw, "raw", "BGRA", 0, 1)
            # cleanup
            gdi32.SelectObject(memdc, oldbmp)
            gdi32.DeleteObject(hbitmap)
            gdi32.DeleteDC(memdc)
            user32.ReleaseDC(None, hdc)
            return img
        except Exception as e:
            safe_print("hicon_to_pil failed:", e)
            try:
                # best-effort cleanup
                gdi32.DeleteDC(memdc)
            except Exception:
                pass
            return None

# ------------------------------------------------------------------
# Main extraction walkthrough
# ------------------------------------------------------------------
def scan_and_extract_icons(root_dir: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    files = list(root_dir.rglob("*"))
    total = len(files)
    saved = 0
    failed = 0

    safe_print(f"Scanning {root_dir} for icons (found {total} files)...")
    for i, p in enumerate(files, start=1):
        if p.is_dir():
            continue
        suffix = p.suffix.lower()
        try:
            if suffix == ".ico":
                out = out_dir / (p.stem + ".png")
                if save_ico_file_as_png(p, out):
                    saved += 1
                else:
                    failed += 1
                continue

            # images - convert to png icons too
            if suffix in {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}:
                out = out_dir / (p.stem + ".png")
                try:
                    im = Image.open(p)
                    im = ImageOps.contain(im, (256,256))
                    im.save(out, "PNG")
                    saved += 1
                except Exception as e:
                    safe_print("image conversion failed for", p, e)
                    failed += 1
                continue

            # attempt to extract from exe/dll (Windows only)
            if IS_WINDOWS and suffix in {".exe", ".dll", ".ocx"}:
                handles = extract_icon_handles_from_file(str(p))
                if not handles:
                    safe_print(f"No icons found in {p}")
                    failed += 1
                    continue
                # save up to 5 icons per file
                for idx, h in enumerate(handles[:6], start=1):
                    out_name = f"{p.stem}_icon{idx}.png"
                    out = out_dir / out_name
                    try:
                        # attempt large size first (256)
                        img = hicon_to_pil(h, size=(256,256))
                        if img is None:
                            img = hicon_to_pil(h, size=(64,64))
                        if img is None:
                            safe_print(f"Failed to convert HICON for {p} (index {idx})")
                            continue
                        # ensure RGBA and scale to 128 or 64 as needed
                        try:
                            img = img.convert("RGBA")
                        except Exception:
                            img = img.convert("RGB")
                        img = ImageOps.contain(img, (256,256))
                        out = out_dir / out_name
                        ensure_dir(out)
                        img.save(out, "PNG")
                        saved += 1
                    except Exception as e:
                        safe_print(f"Failed to save icon for {p}: {e}")
                        failed += 1
                continue
            # other files ignored
        except Exception:
            safe_print("Exception scanning file", p)
            traceback.print_exc()
            failed += 1
    safe_print(f"Done. Saved {saved} icons, failed {failed} items. Output folder: {out_dir.resolve()}")

# ------------------------------------------------------------------
# CLI entry
# ------------------------------------------------------------------
if __name__ == "__main__":
    root_dir = Path.cwd()
    out_dir = Path.cwd() / "icons"
    # allow a path argument
    import argparse
    parser = argparse.ArgumentParser(prog="extract.py", description="Extract icons from current directory (Windows).")
    parser.add_argument("--src", "-s", help="Source folder (defaults to cwd)", default=str(root_dir))
    parser.add_argument("--out", "-o", help="Output icons folder (defaults to ./icons)", default=str(out_dir))
    args = parser.parse_args()
    root_dir = Path(args.src).expanduser().resolve()
    out_dir = Path(args.out).expanduser().resolve()
    safe_print("Starting icon extraction...")
    try:
        scan_and_extract_icons(root_dir, out_dir)
    except Exception as e:
        safe_print("Extraction failed:", e)
        traceback.print_exc()
        sys.exit(1)
