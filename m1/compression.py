"""
compression.py - simple Compressor / Extractor UI that respects a provided theme dict.

Functions:
- compress_files(paths, dest_zip)
- extract_zip(zip_path, dest_dir)
- show_compression_window(parent=None, initial_dir=None, current_theme=None)
"""
from pathlib import Path
import os
import zipfile
import tkinter as tk
from tkinter import filedialog, messagebox

def compress_files(paths, dest_zip: Path):
    dest_zip = Path(dest_zip)
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_zip, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in paths:
            p = Path(p)
            if p.is_dir():
                for root, dirs, files in os.walk(p):
                    for f in files:
                        full = Path(root) / f
                        try:
                            arcname = full.relative_to(p.parent)
                        except Exception:
                            arcname = full.name
                        z.write(full, arcname)
            else:
                try:
                    z.write(p, p.name)
                except Exception:
                    pass

def extract_zip(zip_path: Path, dest_dir: Path):
    with zipfile.ZipFile(zip_path, 'r') as z:
        z.extractall(dest_dir)

def show_compression_window(parent=None, initial_dir=None, current_theme=None):
    # minimal theme defaults; merge with provided current_theme
    THEME = {
        "bg": "#fffaf0", "fg": "#222",
        "button_bg": "#d1a06c", "button_fg": "#000"
    }
    if isinstance(current_theme, dict):
        THEME.update(current_theme)

    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title("Compressor / Extractor")
    win.geometry("760x420")
    try:
        win.configure(bg=THEME["bg"])
    except Exception:
        pass

    frm = tk.Frame(win, bg=THEME["bg"]); frm.pack(fill='both', expand=True, padx=12, pady=10)

    tk.Label(frm, text="Source (file/folder)", bg=THEME["bg"], fg=THEME["fg"]).grid(row=0, column=0, sticky='w')
    src_var = tk.StringVar()
    src_entry = tk.Entry(frm, textvariable=src_var, width=80)
    src_entry.grid(row=0, column=1, sticky='we', padx=(6,6))
    def browse_src():
        # allow file or folder
        f = filedialog.askopenfilename(initialdir=initial_dir or Path.home())
        if f:
            src_var.set(f)
    btn_browse = tk.Button(frm, text="Browse", command=browse_src, bg=THEME["button_bg"], fg=THEME["button_fg"]); btn_browse.grid(row=0, column=2)

    tk.Label(frm, text="Output dir", bg=THEME["bg"], fg=THEME["fg"]).grid(row=1, column=0, sticky='w', pady=(8,0))
    out_var = tk.StringVar(value=str(Path.home()))
    out_entry = tk.Entry(frm, textvariable=out_var, width=80)
    out_entry.grid(row=1, column=1, sticky='we', padx=(6,6), pady=(8,0))
    def choose_out():
        d = filedialog.askdirectory(initialdir=initial_dir or Path.home())
        if d:
            out_var.set(d)
    btn_choose = tk.Button(frm, text="Choose", command=choose_out, bg=THEME["button_bg"], fg=THEME["button_fg"]); btn_choose.grid(row=1, column=2, pady=(8,0))

    def do_make_zip():
        s = src_var.get().strip()
        if not s:
            messagebox.showinfo("Source", "Select source files or folder")
            return
        outdir = Path(out_var.get())
        if not outdir.exists():
            messagebox.showerror("Output", "Output directory does not exist")
            return
        paths = []
        if os.path.isdir(s):
            paths.append(s)
            default_name = Path(s).name + ".zip"
        else:
            if ',' in s:
                paths = [p.strip() for p in s.split(',') if p.strip()]
            else:
                paths = [s]
            default_name = Path(paths[0]).stem + ".zip"
        dest = filedialog.asksaveasfilename(initialdir=str(outdir), defaultextension='.zip', initialfile=default_name, filetypes=[('ZIP','*.zip')])
        if not dest:
            return
        try:
            compress_files(paths, Path(dest))
            messagebox.showinfo("Done", f"Created {dest}")
            win.destroy()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def do_extract_zip():
        z = filedialog.askopenfilename(initialdir=initial_dir or Path.home(), filetypes=[('ZIP','*.zip')])
        if not z: return
        d = filedialog.askdirectory(initialdir=out_var.get() or Path.home())
        if not d: return
        try:
            extract_zip(Path(z), Path(d))
            messagebox.showinfo("Done", f"Extracted to {d}")
            win.destroy()
        except Exception as e:
            messagebox.showerror("Extract failed", str(e))

    btn_frame = tk.Frame(frm, bg=THEME["bg"]); btn_frame.grid(row=2, column=0, columnspan=3, pady=(18,6))
    btn_zip = tk.Button(btn_frame, text="Make ZIP", width=12, command=do_make_zip, bg=THEME["button_bg"], fg=THEME["button_fg"]); btn_zip.pack(side='left', padx=8)
    btn_unzip = tk.Button(btn_frame, text="Extract ZIP", width=12, command=do_extract_zip, bg=THEME["button_bg"], fg=THEME["button_fg"]); btn_unzip.pack(side='left', padx=8)

    return win
