# explorer.py
import os
import re
import shutil
import time
import platform
import subprocess
import csv
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, Menu, messagebox

# Helper parsers (kept from original to be self-contained)
def _get_field(fdict, key_candidates, default=None):
    if not isinstance(fdict, dict):
        return default
    for k in key_candidates:
        if k in fdict:
            return fdict[k]
    lower = {kk.lower(): vv for kk, vv in fdict.items()}
    for k in key_candidates:
        if k.lower() in lower:
            return lower[k.lower()]
    return default

def _parse_size_value(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s == "":
        return 0.0
    try:
        return float(s)
    except Exception:
        pass
    try:
        parts = s.split()
        if len(parts) == 2:
            num = float(parts[0].replace(',', ''))
            unit = parts[1].upper()
            multipliers = {"B": 1, "KB": 1024, "K": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}
            for u, m in multipliers.items():
                if unit.startswith(u):
                    return num * m
    except Exception:
        pass
    m = re.search(r"(\d+(\.\d+)?)", s)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return 0.0

def _parse_time_value(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s == "":
        return 0.0
    if s.isdigit():
        try:
            return float(s)
        except Exception:
            pass
    try:
        return float(s)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.timestamp()
        except Exception:
            pass
    try:
        dt = datetime.fromisoformat(s)
        return dt.timestamp()
    except Exception:
        pass
    m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        try:
            y = int(m.group(1)); mo = int(m.group(2)); d = int(m.group(3))
            dt = datetime(y, mo, d)
            return dt.timestamp()
        except Exception:
            pass
    return 0.0

# --------------------- Public helper functions ---------------------

def populate_tree_into(tree_widget, files, files_index=None, human_readable_size=None, preserve_order=False):
    """
    Populate a ttk.Treeview with the provided list `files`.
    - tree_widget: ttk.Treeview instance
    - files: list of dicts or path strings
    - files_index: optional dict mapping path->metadata (will be updated if provided)
    - human_readable_size: optional function(size_bytes)->str (if not provided, a simple fallback is used)
    - preserve_order: if True, do NOT re-sort `files` internally (use the order passed in).
      Default False for backward compatibility.
    """
    if files_index is None:
        files_index = {}
    if human_readable_size is None:
        def human_readable_size(n):
            try:
                n = int(n)
            except Exception:
                return ""
            for unit in ['B','KB','MB','GB','TB']:
                if n < 1024:
                    return f"{n} {unit}"
                n = n / 1024
            return f"{n:.1f} PB"

    tree_widget.delete(*tree_widget.get_children())
    nodes = {}

    def _sort_key(x):
        if isinstance(x, dict):
            return (x.get('Type','').lower() != "folder", x.get('Path',''))
        return (True, str(x))

    # If preserve_order is False (default), we still keep the legacy behaviour of
    # placing folders before files and sorting by path. If preserve_order is True,
    # we respect the ordering provided by the caller (useful when caller already
    # applied filtering+sorting).
    if preserve_order:
        files_sorted = list(files)
    else:
        try:
            files_sorted = sorted(files, key=_sort_key)
        except Exception:
            # fallback to input order if something goes wrong
            files_sorted = list(files)

    for idx, f in enumerate(files_sorted):
        try:
            path = f['Path'] if isinstance(f, dict) else str(f)
        except Exception:
            path = str(f)
        try:
            name = f.get("Name", os.path.basename(path)) if isinstance(f, dict) else os.path.basename(path)
        except Exception:
            name = os.path.basename(path)
        parent_path = os.path.dirname(path)
        parent_node = nodes.get(parent_path, "")
        tag = "folder" if (isinstance(f, dict) and f.get('Type','').lower() == "folder") or os.path.isdir(path) else "file"
        size_val = f.get("Size") if isinstance(f, dict) else None
        size_str = human_readable_size(size_val) if tag == "file" and size_val is not None else ""
        row_tag = "evenrow" if idx % 2 == 0 else "oddrow"
        try:
            node = tree_widget.insert(parent_node, 'end', text=name,
                                      values=(name,
                                              path,
                                              f.get('Type','folder') if isinstance(f, dict) else ("Folder" if os.path.isdir(path) else "File"),
                                              size_str,
                                              f.get('Created','') if isinstance(f, dict) else "",
                                              f.get('Modified','') if isinstance(f, dict) else "",
                                              f.get('Extension','') if isinstance(f, dict) else os.path.splitext(path)[1]),
                                      tags=(tag, row_tag))
        except Exception:
            # insertion can fail for weird characters; try safer insertion
            node = tree_widget.insert(parent_node, 'end', text=str(name),
                                      values=(str(name), str(path), "Folder" if os.path.isdir(path) else "File", size_str, "", "", ""),
                                      tags=(tag, row_tag))
        # update files_index if provided
        try:
            files_index[path] = f
        except Exception:
            pass
        if (isinstance(f, dict) and f.get('Type','').lower() == "folder") or os.path.isdir(path):
            nodes[path] = node
            if any((isinstance(c, dict) and c.get('Path','').startswith(path + os.sep)) or (isinstance(c, str) and str(c).startswith(path + os.sep)) for c in files_sorted):
                tree_widget.insert(node, 'end', text="")

def format_metadata_for_details(path, files_index=None, human_readable_size=None):
    """
    Build details text for a path.
    - files_index: optional dict mapping path->metadata
    - human_readable_size: optional formatter
    """
    if human_readable_size is None:
        def human_readable_size(n):
            try:
                n = int(n)
            except Exception:
                return ""
            for unit in ['B','KB','MB','GB','TB']:
                if n < 1024:
                    return f"{n} {unit}"
                n = n / 1024
            return f"{n:.1f} PB"

    md = {}
    if isinstance(files_index, dict):
        md = files_index.get(path) or {}
    # prefer metadata if available, otherwise fallback to filesystem
    if isinstance(md, dict) and md:
        name = md.get("Name", os.path.basename(path))
        pth = md.get("Path", path)
        typ = md.get("Type", "Folder" if os.path.isdir(path) else "File")
        size_val = md.get("Size", None)
        size = human_readable_size(size_val) if size_val is not None else ""
        created = md.get("Created", "")
        modified = md.get("Modified", "")
        ext = md.get("Extension", "") or Path(path).suffix
    else:
        name = os.path.basename(path)
        pth = path
        typ = "Folder" if os.path.isdir(path) else "File"
        try:
            size_val = os.path.getsize(path) if os.path.exists(path) and os.path.isfile(path) else ""
        except Exception:
            size_val = ""
        size = human_readable_size(size_val) if size_val != "" else ""
        created = ""
        modified = ""
        try:
            if os.path.exists(path):
                st = os.stat(path)
                try:
                    created = datetime.fromtimestamp(getattr(st, "st_ctime", 0)).strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    created = ""
                try:
                    modified = datetime.fromtimestamp(getattr(st, "st_mtime", 0)).strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    modified = ""
        except Exception:
            pass
        ext = Path(path).suffix

    text = (f"📂 Name: {name}\n\n"
            f"📍 Path:\n{pth}\n\n"
            f"📄 Type: {typ}\n\n"
            f"📏 Size: {size} ({md.get('Size', size) if isinstance(md, dict) else size} bytes)\n\n"
            f"🕒 Created: {created}\n"
            f"✏ Modified: {modified}\n"
            f"🔖 Extension: {ext}")
    return text

def filter_files(all_files, keyword, type_val="All", FILTERS=None):
    """
    Filter a list of files (dicts or path strings) by keyword and filter type.
    Returns a list of filtered objects from all_files.
    """
    kw = (keyword or "").strip().lower()
    ext_selector = (type_val or "All").strip()
    filtered = []
    if FILTERS is None:
        FILTERS = {}

    for f in all_files:
        try:
            if isinstance(f, dict):
                name = str(_get_field(f, ("Name", "name", "Filename", "filename"), "")).lower()
                extension = str(_get_field(f, ("Extension", "extension", "ext"), "") or os.path.splitext(str(_get_field(f, ("Path","path"), "")))[1]).lower()
                path = str(_get_field(f, ("Path", "path"), "")).lower()
                size_str = str(_get_field(f, ("Size", "size", "Bytes", "bytes"), ""))
            else:
                name = os.path.basename(str(f)).lower()
                extension = os.path.splitext(str(f))[1].lower()
                path = str(f).lower()
                size_str = ""
            # search matching
            if kw:
                if not (kw in name or kw in extension or kw in path or kw in size_str):
                    continue

            # extension/type matching (supporting mapping from FILTERS)
            if ext_selector and ext_selector.lower() != "all":
                mapped = FILTERS.get(ext_selector)
                if mapped is not None and isinstance(mapped, (list, tuple)):
                    if not mapped:
                        # "Others" -> skip
                        continue
                    if ('.' + extension.lstrip('.')) not in tuple(e.lower() for e in mapped):
                        continue
                else:
                    norm = ext_selector.lstrip('.').lower()
                    if extension.lstrip('.') != norm:
                        continue

            filtered.append(f)
        except Exception:
            continue

    return filtered

# --------------------- build_explorer_ui ---------------------

def build_explorer_ui(
    window,
    all_files,
    path_entry,                       # tk.Entry instance from main app (to sync initial path)
    analyze_workspace_click,          # function to re-run analysis when needed
    current_theme,
    human_readable_size,              # helper fn from utils
    icon_gen,                         # module for previews/icons
    recyclebin,                       # module to move files to trash
    open_file,                        # function to open a file
    FILTERS,
):
    """
    Build the file-explorer UI into the provided `window`.

    This function is intentionally self-contained: it keeps an internal files_index
    for explorer-specific metadata (so the explorer preview and details work without
    relying on the main GUI's files_index). The module-level helpers above may also
    be called externally by the main GUI (pass its files_index/human_readable_size).
    """
    # local files index for explorer
    files_index = {}

    # clipboard holds mode ('copy'|'cut') and list of paths
    clipboard = {"mode": None, "paths": []}

    top = tk.Frame(window, bg=current_theme["accent"], pady=8)
    top.pack(fill='x', padx=5, pady=(5, 0))
    lbl_path = tk.Label(top, text="📂 Folder Path:", bg=current_theme["accent"], fg=current_theme["fg"])
    lbl_path.pack(side='left', padx=5)
    path_entry_local = tk.Entry(top, bg=current_theme["tree_bg"], fg=current_theme["tree_fg"], insertbackground=current_theme["tree_fg"], relief="flat", width=56)
    path_entry_local.pack(side='left', padx=5)
    try:
        path_entry_local.delete(0, tk.END)
        path_entry_local.insert(0, path_entry.get())
    except Exception:
        pass

    # Search + Filter + Sort area
    search_container_local = tk.Frame(top, bg=current_theme["accent"])
    search_container_local.pack(side='right', padx=5)
    search_label_local = tk.Label(search_container_local, text="🔎 Search:", bg=current_theme["accent"], fg=current_theme["fg"])
    search_label_local.pack(side='left', padx=(0, 5))
    search_entry_local = tk.Entry(search_container_local, bg=current_theme["tree_bg"], fg=current_theme["tree_fg"], insertbackground=current_theme["tree_fg"], relief="flat", width=30)
    search_entry_local.pack(side='left', padx=(0, 5))

    filter_label_local = tk.Label(search_container_local, text="Filter:", bg=current_theme["accent"], fg=current_theme["fg"])
    filter_label_local.pack(side='left', padx=(6, 4))
    filetypes_local = ["All"] + [k for k in FILTERS.keys() if k != "All"]
    type_var_local = tk.StringVar(value="All")
    type_menu_local = ttk.Combobox(search_container_local, textvariable=type_var_local, values=filetypes_local, width=12, state="readonly", style="Custom.TCombobox")
    type_menu_local.pack(side='left')

    sort_label = tk.Label(search_container_local, text="Sort:", bg=current_theme["accent"], fg=current_theme["fg"])
    sort_label.pack(side='left', padx=(8, 4))
    sort_options = ["Name A→Z", "Name Z→A", "Size ↑", "Size ↓", "Created ↑", "Created ↓", "Modified ↑", "Modified ↓"]
    sort_var = tk.StringVar(value=sort_options[0])
    sort_cb = ttk.Combobox(search_container_local, textvariable=sort_var, values=sort_options, width=14, state="readonly", style="Custom.TCombobox")
    sort_cb.pack(side='left')

    paned = ttk.PanedWindow(window, orient="horizontal")
    paned.pack(side="left", fill="both", expand=True, padx=(6, 4), pady=4)
    tree_frame_local = tk.Frame(paned, bg=current_theme["bg"])
    paned.add(tree_frame_local, weight=3)
    details_frame_local = tk.Frame(paned, bg=current_theme["bg"])
    paned.add(details_frame_local, weight=2)

    # Treeview with scrollbars
    local_tree = ttk.Treeview(tree_frame_local, columns=("Name", "Path", "Type", "Size", "Created", "Modified", "Extension"), show='tree headings')
    local_tree.heading("#0", text="Name")
    for col in ("Name", "Path", "Type", "Size", "Created", "Modified", "Extension"):
        local_tree.heading(col, text=col)
        local_tree.column(col, width=150 if col != "Path" else 280, anchor='w')

    vsb = ttk.Scrollbar(tree_frame_local, orient='vertical', command=local_tree.yview)
    hsb = ttk.Scrollbar(tree_frame_local, orient='horizontal', command=local_tree.xview)
    local_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    local_tree.grid(row=0, column=0, sticky='nsew')
    vsb.grid(row=0, column=1, sticky='ns')
    hsb.grid(row=1, column=0, sticky='ew')
    tree_frame_local.grid_rowconfigure(0, weight=1)
    tree_frame_local.grid_columnconfigure(0, weight=1)

    preview_holder = tk.Frame(details_frame_local, bg=current_theme["bg"])
    preview_holder.pack(fill="both", expand=False, padx=8, pady=(8, 6))
    preview_canvas = tk.Label(preview_holder, bg=current_theme["bg"])
    preview_canvas.pack(fill="both", expand=True)
    meta_box = tk.Text(details_frame_local, wrap="word", bg=current_theme["bg"], fg=current_theme["fg"], relief="flat", padx=10, pady=10, state="disabled", height=12)
    meta_box.pack(fill="both", expand=True, padx=5, pady=5)

    local_tree.tag_configure("folder", background=current_theme.get("folder_bg", current_theme.get("tree_bg")))
    local_tree.tag_configure("file", background=current_theme.get("file_bg", current_theme.get("tree_bg")))
    local_tree.tag_configure("evenrow", background=current_theme.get("even_row", current_theme.get("tree_bg")))
    local_tree.tag_configure("oddrow", background=current_theme.get("odd_row", current_theme.get("bg")))

    # Sorting helpers relying on local_get_field
    def _apply_sorting(files_list):
        key = sort_var.get()
        if not files_list:
            return files_list

        def _size_key(item):
            val = _get_field(item, ("Size", "size", "Bytes", "bytes")) if isinstance(item, dict) else 0
            return _parse_size_value(val)

        def _created_key(item):
            val = _get_field(item, ("Created", "created", "ctime", "created_at")) if isinstance(item, dict) else ""
            return _parse_time_value(val)

        def _modified_key(item):
            val = _get_field(item, ("Modified", "modified", "mtime", "modified_at")) if isinstance(item, dict) else ""
            return _parse_time_value(val)

        if key == "Name A→Z":
            return sorted(files_list, key=lambda x: str(_get_field(x, ("Name", "name", "Filename", "filename"), "")).lower())
        if key == "Name Z→A":
            return sorted(files_list, key=lambda x: str(_get_field(x, ("Name", "name", "Filename", "filename"), "")).lower(), reverse=True)
        if key == "Size ↑":
            return sorted(files_list, key=_size_key)
        if key == "Size ↓":
            return sorted(files_list, key=_size_key, reverse=True)
        if key == "Created ↑":
            return sorted(files_list, key=_created_key)
        if key == "Created ↓":
            return sorted(files_list, key=_created_key, reverse=True)
        if key == "Modified ↑":
            return sorted(files_list, key=_modified_key)
        if key == "Modified ↓":
            return sorted(files_list, key=_modified_key, reverse=True)
        return files_list

    def populate_tree_into_local(tree_widget, files):
        # wrapper to call module helper while keeping local files_index and human_readable_size
        # pass preserve_order=True so that the ordering computed by caller (filter+sort) is respected
        populate_tree_into(tree_widget, files, files_index=files_index, human_readable_size=human_readable_size, preserve_order=True)

    def populate_tree_local(filtered_files=None):
        files = filtered_files if filtered_files is not None else (all_files if all_files else [])
        if not files:
            csv_path = os.path.join(os.path.dirname(__file__), "files_metadata.csv")
            if os.path.exists(csv_path):
                try:
                    with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
                        reader = csv.DictReader(f)
                        files = list(reader)
                except Exception:
                    files = []

        q = (search_entry_local.get() or "").strip().lower()
        ext_filter_val = (type_var_local.get() or "All").strip()
        ext_filter_norm = ext_filter_val.lstrip('.').lower() if ext_filter_val.lower() != "all" else None

        working = []
        for f in files:
            if isinstance(f, dict):
                name = str(_get_field(f, ("Name", "name", "Filename", "filename"), "")).lower()
                path = str(_get_field(f, ("Path", "path"), "")).lower()
                ext_raw = _get_field(f, ("Extension", "extension", "ext"), "") or os.path.splitext(path)[1]
                ext = str(ext_raw).lower().lstrip('.')
                size_str = _get_field(f, ("Size", "size", "Bytes", "bytes"), "")
            else:
                path = str(f)
                name = os.path.basename(path).lower()
                ext = os.path.splitext(path)[1].lower().lstrip('.')
                size_str = ""

            if q:
                if not (q in name or q in path or q in ext or q in str(size_str).lower()):
                    continue

            if ext_filter_norm:
                mapped = FILTERS.get(ext_filter_val)
                if mapped is not None and isinstance(mapped, (list, tuple)):
                    if not mapped:
                        continue
                    if ('.' + ext) not in tuple(e.lower() for e in mapped):
                        continue
                else:
                    if ext != ext_filter_norm:
                        continue

            working.append(f)

        # apply UI sort choice
        sorted_working = _apply_sorting(working)
        # populate tree but keep the order computed above (preserve_order=True)
        populate_tree_into_local(local_tree, sorted_working)

    preview_image_ref = {"img": None}

    def format_metadata_for_details_local(path):
        # wrapper to call module-level formatter with local files_index
        return format_metadata_for_details(path, files_index=files_index, human_readable_size=human_readable_size)

    def show_meta_and_preview(path):
        meta_box.config(state="normal")
        meta_box.delete("1.0", "end")
        meta_box.insert("1.0", format_metadata_for_details_local(path))
        meta_box.config(state="disabled")

        preview_canvas.config(image="", text="")
        preview_image_ref["img"] = None

        try:
            pil_im, text_preview, temp_files = icon_gen.get_preview_for_path(path, max_size=(420, 240))
        except Exception:
            pil_im = None
            text_preview = None
            temp_files = []

        if text_preview:
            meta_box.config(state="normal")
            meta_box.delete("1.0", "end")
            meta_box.insert("1.0", text_preview + "\n\n" + format_metadata_for_details_local(path))
            meta_box.config(state="disabled")

        if pil_im is not None:
            try:
                photo = icon_gen.create_photoimage_from_pil(pil_im)
                if photo:
                    preview_canvas.config(image=photo)
                    preview_image_ref["img"] = photo
            except Exception:
                pass
            for t in (temp_files or []):
                try:
                    if os.path.exists(t):
                        os.unlink(t)
                except Exception:
                    pass
            return

        try:
            icon_path = icon_gen.find_icon_for_path(path)
        except Exception:
            icon_path = None

        if icon_path:
            try:
                ico_pil = icon_gen.load_icon_image(icon_path, max_size=(200, 200))
                if ico_pil:
                    photo = icon_gen.create_photoimage_from_pil(ico_pil)
                    if photo:
                        preview_canvas.config(image=photo)
                        preview_image_ref["img"] = photo
                        return
            except Exception:
                pass

        preview_canvas.config(text=os.path.basename(path), fg=current_theme["fg"])

    def local_on_select(event):
        sel = local_tree.selection()
        if not sel: return
        iid = sel[0]
        vals = local_tree.item(iid, "values")
        path = vals[1] if len(vals) > 1 else ""
        show_meta_and_preview(path)

    def local_on_double(event):
        sel = local_tree.identify_row(event.y)
        if not sel: return
        vals = local_tree.item(sel, "values")
        path = vals[1] if len(vals) > 1 else ""
        if not path: return
        if os.path.isdir(path):
            children = local_tree.get_children(sel)
            if children:
                populate_tree_local()
                if local_tree.item(sel, "open"):
                    local_tree.item(sel, open=False)
                else:
                    local_tree.item(sel, open=True)
            else:
                populate_tree_local()
        else:
            open_file(path)

    def _set_clipboard(paths, mode):
        clipboard["mode"] = mode
        clipboard["paths"] = list(paths)
        status_text = f"{len(paths)} item(s) copied to clipboard" if mode == "copy" else f"{len(paths)} item(s) cut to clipboard"
        messagebox.showinfo("Clipboard", status_text)

    def _paste_to_target(target_dir):
        if not clipboard["paths"]:
            messagebox.showinfo("Paste", "Clipboard is empty.")
            return
        failures = []
        done = 0
        for p in clipboard["paths"]:
            try:
                src = Path(p)
                if not src.exists():
                    failures.append((p, "Source missing"))
                    continue
                if clipboard["mode"] == "copy":
                    if src.is_dir():
                        dest = Path(target_dir) / src.name
                        if dest.exists():
                            dest = dest.with_name(dest.name + f".copy.{int(time.time())}")
                        shutil.copytree(src, dest)
                    else:
                        dest = Path(target_dir) / src.name
                        if dest.exists():
                            dest = dest.with_name(dest.name + f".copy.{int(time.time())}")
                        shutil.copy2(src, dest)
                else:
                    dest = Path(target_dir) / src.name
                    if dest.exists():
                        dest = dest.with_name(dest.name + f".moved.{int(time.time())}")
                    shutil.move(str(src), str(dest))
                done += 1
            except Exception as e:
                failures.append((p, str(e)))
        if clipboard["mode"] == "cut":
            clipboard["mode"] = None
            clipboard["paths"] = []
        message = f"Pasted {done} item(s)."
        if failures:
            message += f"\n{len(failures)} failed (see console)."
        messagebox.showinfo("Paste", message)
        try:
            window.populate_tree_local()
        except Exception:
            pass
        try:
            analyze_workspace_click()
        except Exception:
            pass

    def _show_in_explorer(path):
        if not path:
            return
        try:
            if platform.system().lower() == "windows":
                subprocess.run(["explorer", "/select,", str(path)])
            elif platform.system().lower() == "darwin":
                subprocess.run(["open", "-R", str(path)])
            else:
                subprocess.run(["xdg-open", os.path.dirname(str(path))])
        except Exception:
            try:
                os.startfile(str(path))
            except Exception:
                messagebox.showwarning("Open", "Could not open location in file manager.")

    def _move_to_bin(p):
        if not p: return
        if not messagebox.askyesno("Move to Recycle Bin", f"Move {p} to Recycle Bin?"):
            return
        try:
            recyclebin.move_to_trash(Path(p))
            messagebox.showinfo("Moved", f"Moved {p} to Recycle Bin")
            try:
                window.populate_tree_local()
            except Exception:
                pass
            try:
                analyze_workspace_click()
            except Exception:
                pass
        except Exception as e:
            messagebox.showerror("Failed", str(e))

    def local_on_right(event):
        sel = local_tree.identify_row(event.y)
        if not sel:
            menu_empty = Menu(window, tearoff=0)
            menu_empty.add_command(label="Paste here", command=lambda: _paste_to_target(path_entry_local.get() or os.getcwd()))
            try:
                menu_empty.tk_popup(event.x_root, event.y_root)
            finally:
                menu_empty.grab_release()
            return

        vals = local_tree.item(sel, "values")
        path = vals[1] if len(vals) > 1 else ""
        sel_items = local_tree.selection()
        sel_paths = []
        for iid in sel_items:
            v = local_tree.item(iid, "values")
            if v and len(v) > 1:
                sel_paths.append(v[1])

        menu = Menu(window, tearoff=0)
        menu.add_command(label="Open", command=lambda p=path: open_file(p))
        menu.add_separator()
        menu.add_command(label="Copy", command=lambda: _set_clipboard(sel_paths, "copy"))
        menu.add_command(label="Cut", command=lambda: _set_clipboard(sel_paths, "cut"))

        def _paste_target_dir():
            if os.path.isfile(path):
                return os.path.dirname(path)
            return path or path_entry_local.get() or os.getcwd()

        menu.add_command(label="Paste", command=lambda: _paste_to_target(_paste_target_dir()))
        menu.add_separator()
        menu.add_command(label="Show in Explorer", command=lambda p=path: _show_in_explorer(p))
        menu.add_command(label="Delete → Recycle Bin", command=lambda p=path: _move_to_bin(p))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    local_tree.bind("<<TreeviewSelect>>", local_on_select)
    local_tree.bind("<Double-1>", local_on_double)
    local_tree.bind("<Button-3>", local_on_right)

    def on_filter_local(event=None):
        q = search_entry_local.get()
        try:
            path_entry.delete(0, tk.END); path_entry.insert(0, q)
        except Exception:
            pass
        try:
            # If main UI has a type_var it will be updated externally; here we just populate local
            pass
        except Exception:
            pass
        populate_tree_local()

    type_menu_local.bind("<<ComboboxSelected>>", on_filter_local)
    search_entry_local.bind("<KeyRelease>", on_filter_local)
    sort_cb.bind("<<ComboboxSelected>>", lambda e: populate_tree_local())

    # expose methods to window object
    window.tree = local_tree
    window.populate_tree_local = populate_tree_local
    window.details_box_local = meta_box
    window.preview_canvas = preview_canvas

    # initial fill
    populate_tree_local()
