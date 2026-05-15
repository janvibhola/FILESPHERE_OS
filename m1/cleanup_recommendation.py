# cleanup_recommendation.py
"""
Cleanup Recommendations window.

Usage (from your GUI):
    import cleanup_recommendation
    cleanup_recommendation.open_cleanup_window(
        parent_root=root,
        folder_getter=lambda: path_entry.get() or os.path.expanduser("~"),
        scan_with_cpp=scan_with_cpp,
        human_readable_size=human_readable_size,
        FILTERS=FILTERS,
        current_theme=current_theme,
        recyclebin=recyclebin,
        open_file=open_file
    )

The window will scan the folder (using scan_with_cpp) and provide recommendations
across several tabs (Large Files, Old Files, Temp/Junk, Rare File Types, Empty Folders).
Right-click on a row to Open or Move to Recycle Bin (via recyclebin.move_to_trash).
"""

import os
import threading
import time
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, Menu
from pathlib import Path

DEFAULT_FILTERS = {
    "All": None,
    "Images": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"),
    "PDF": (".pdf",),
    "Text": (".txt", ".log", ".py", ".md", ".csv"),
    "Video": (".mp4", ".mov", ".mkv", ".avi", ".wmv"),
    "Office": (".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt"),
    "Archives": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "Others": ()
}


def _normalize_scan_entries(files):
    """
    Normalizes entries returned by scan_with_cpp to dicts with keys:
      Path, Name, Size (int), Created (str), Modified (str)
    Accepts dicts or objects; returns list of dicts.
    """
    out = []
    for f in (files or []):
        try:
            if isinstance(f, dict):
                p = f.get("Path") or f.get("path") or f.get("full_path") or ""
                name = f.get("Name") or f.get("name") or os.path.basename(p)
                size = int(f.get("Size") or f.get("size") or 0)
                created = f.get("Created") or f.get("created") or f.get("ctime") or ""
                modified = f.get("Modified") or f.get("modified") or f.get("mtime") or ""
            else:
                # fallback if scan returns strings
                p = str(f)
                name = os.path.basename(p)
                size = 0
                created = ""
                modified = ""
            out.append({"Path": p, "Name": name, "Size": size, "Created": created, "Modified": modified})
        except Exception:
            continue
    return out


def _parse_days_to_timestamp(days):
    try:
        d = int(days)
    except Exception:
        return 0
    cutoff = datetime.now() - timedelta(days=d)
    return cutoff.timestamp()


def open_cleanup_window(parent_root,
                        folder_getter,
                        scan_with_cpp,
                        human_readable_size,
                        FILTERS=None,
                        current_theme=None,
                        recyclebin=None,
                        open_file=None):
    FILTERS = FILTERS or DEFAULT_FILTERS
    theme = {
        "bg": "#fffaf0", "fg": "#222", "accent": "#f5deb3",
        "button_bg": "#d1a06c", "button_fg": "#000",
        "tree_bg": "#fffaf0", "tree_fg": "#222"
    }
    if isinstance(current_theme, dict):
        theme.update(current_theme)

    win = tk.Toplevel(parent_root)
    win.title("Cleanup Recommendations")
    win.geometry("980x600")
    win.minsize(700, 420)
    try:
        win.configure(bg=theme["bg"])
    except Exception:
        pass

    # --- Top controls: robust grid layout so Apply/Reset stay visible ---
    top = tk.Frame(win, bg=theme["bg"])
    top.pack(fill="x", padx=8, pady=(8, 6))

    # Use a grid inside `top` to keep left-side controls flexible and buttons pinned right
    left_frame = tk.Frame(top, bg=theme["bg"])
    left_frame.grid(row=0, column=0, sticky="nw", padx=(0, 4))
    right_frame = tk.Frame(top, bg=theme["bg"])
    right_frame.grid(row=0, column=1, sticky="ne")

    # allow left_frame to expand (so it pushes right_frame to the right edge)
    top.grid_columnconfigure(0, weight=1)
    top.grid_columnconfigure(1, weight=0)

    title = tk.Label(left_frame, text="🪄 Cleanup Recommendations", font=("Segoe UI", 12, "bold"),
                     bg=theme["bg"], fg=theme["fg"])
    title.grid(row=0, column=0, padx=(2, 12), pady=2, sticky="w")

    # Controls go on the left_frame in a single row (use grid so they won't overflow)
    controls = tk.Frame(left_frame, bg=theme["bg"])
    controls.grid(row=0, column=1, sticky="w")

    tk.Label(controls, text="Search:", bg=theme["bg"], fg=theme["fg"]).grid(row=0, column=0, padx=4, pady=2)
    search_entry = tk.Entry(controls, width=20)
    search_entry.grid(row=0, column=1, padx=4)

    tk.Label(controls, text="Ext:", bg=theme["bg"], fg=theme["fg"]).grid(row=0, column=2, padx=6)
    ext_var = tk.StringVar(value="All")
    ext_cb = ttk.Combobox(controls, values=list(FILTERS.keys()), textvariable=ext_var, state="readonly", width=12)
    ext_cb.grid(row=0, column=3, padx=4)

    tk.Label(controls, text="Min size (KB):", bg=theme["bg"], fg=theme["fg"]).grid(row=0, column=4, padx=(8, 2))
    min_size_entry = tk.Entry(controls, width=8)
    min_size_entry.insert(0, "10")
    min_size_entry.grid(row=0, column=5, padx=4)

    tk.Label(controls, text="Older than (days):", bg=theme["bg"], fg=theme["fg"]).grid(row=0, column=6, padx=(8, 2))
    days_entry = tk.Entry(controls, width=6)
    days_entry.insert(0, "30")
    days_entry.grid(row=0, column=7, padx=4)

    # Buttons are placed in right_frame so they remain visible at the right edge
    btn_frame = tk.Frame(right_frame, bg=theme["bg"])
    btn_frame.pack(side="right", padx=(4, 0), pady=2)

    apply_btn = tk.Button(btn_frame, text="Apply Filter", bg=theme["button_bg"], fg=theme["button_fg"], padx=8, pady=4)
    apply_btn.pack(side="left", padx=6)
    reset_btn = tk.Button(btn_frame, text="Reset", bg=theme["button_bg"], fg=theme["button_fg"], padx=8, pady=4)
    reset_btn.pack(side="left")

    # Notebook for categories
    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=8, pady=(4, 8))

    tabs = {}
    tab_names = ["Large Files", "Old Files", "Temp / Junk", "Rare File Types", "Empty Folders"]
    for name in tab_names:
        frame = tk.Frame(nb, bg=theme["bg"])
        nb.add(frame, text=name)
        tabs[name] = frame

    # Each tab: Treeview + scrollbar
    tab_views = {}

    cols = ("Path", "Size", "Modified")
    for name, frame in tabs.items():
        tv_frame = tk.Frame(frame, bg=theme["bg"])
        tv_frame.pack(fill="both", expand=True, padx=6, pady=6)
        tv = ttk.Treeview(tv_frame, columns=cols, show="headings")
        for c in cols:
            tv.heading(c, text=c)
            if c == "Path":
                tv.column(c, width=600, anchor="w")
            elif c == "Size":
                tv.column(c, width=120, anchor="e")
            else:
                tv.column(c, width=160, anchor="w")
        vsb = ttk.Scrollbar(tv_frame, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        tab_views[name] = tv

    status_lbl = tk.Label(win, text="", bg=theme["bg"], fg=theme["fg"])
    status_lbl.pack(fill="x", padx=8, pady=(0,6))

    scanned = {"files": None, "scanning": False}

    def _safe_scan():
        try:
            scanned["scanning"] = True
            status_lbl.config(text="Scanning...")
            files = scan_with_cpp(folder_getter())
            norm = _normalize_scan_entries(files)
            scanned["files"] = norm
        except Exception:
            scanned["files"] = []
        finally:
            scanned["scanning"] = False
            status_lbl.config(text="Scan complete" if scanned["files"] is not None else "Scan failed")

    def refresh_scan_if_needed():
        # If not scanned yet, do a background scan
        if scanned["files"] is None and not scanned["scanning"]:
            t = threading.Thread(target=_safe_scan, daemon=True)
            t.start()

    def _file_age_days(entry):
        m = entry.get("Modified") or entry.get("Created") or ""
        # try parse as numeric timestamp
        try:
            if isinstance(m, (int, float)):
                ts = float(m)
                dt = datetime.fromtimestamp(ts)
                return (datetime.now() - dt).days
            # parse common string format
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                try:
                    dt = datetime.strptime(m, fmt)
                    return (datetime.now() - dt).days
                except Exception:
                    pass
        except Exception:
            pass
        return None

    def _collect_candidates():
        files = scanned.get("files") or []
        q = (search_entry.get() or "").strip().lower()
        ext_choice = ext_var.get() or "All"
        min_kb = 0
        try:
            min_kb = int(min_size_entry.get() or 0)
        except Exception:
            min_kb = 0
        min_bytes = min_kb * 1024
        days_cut = None
        try:
            days_cut = int(days_entry.get() or 0)
        except Exception:
            days_cut = 0
        cutoff_ts = None
        if days_cut and days_cut > 0:
            cutoff_ts = (datetime.now() - timedelta(days=days_cut)).timestamp()

        # extension mapping from FILTERS
        mapped = FILTERS.get(ext_choice, None)

        # helpers
        def ext_allowed(name):
            if mapped is None:
                return True  # All
            if ext_choice == "Others":
                # Others => extension not in any known mapping
                all_known = set()
                for k, v in FILTERS.items():
                    if v:
                        for ee in v:
                            all_known.add(ee.lower())
                ext = os.path.splitext(name)[1].lower()
                return ext and ext not in all_known
            if isinstance(mapped, (list, tuple)):
                # compare with leading dot normalized
                ext = os.path.splitext(name)[1].lower()
                return ext in tuple(e.lower() for e in mapped)
            return True

        large_candidates = []
        old_candidates = []
        temp_candidates = []
        rare_map = {}
        empty_folders = {}

        for f in files:
            p = f.get("Path") or ""
            name = f.get("Name") or os.path.basename(p)
            sz = int(f.get("Size") or 0)
            if q and q not in name.lower() and q not in p.lower():
                continue
            if not ext_allowed(name):
                continue

            # Large files: size > min_bytes
            if sz >= min_bytes:
                large_candidates.append(f)

            # Old files: modified older than cutoff
            if cutoff_ts:
                # try multiple sources
                mval = f.get("Modified") or f.get("Created") or ""
                ts = None
                # if it's numeric string
                try:
                    if isinstance(mval, (int, float)):
                        ts = float(mval)
                    else:
                        # attempt parse standard format
                        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                            try:
                                dt = datetime.strptime(str(mval), fmt)
                                ts = dt.timestamp()
                                break
                            except Exception:
                                pass
                except Exception:
                    ts = None
                if ts and ts <= cutoff_ts:
                    old_candidates.append(f)

            # Temp / Junk: small heuristics (tmp/, __pycache__, .DS_Store, thumbnails etc.)
            lowerp = p.lower()
            if ("__pycache__" in lowerp or os.path.basename(lowerp).startswith("~$") or
                    lowerp.endswith(".ds_store") or "/temp/" in lowerp or "\\temp\\" in lowerp or "/cache/" in lowerp or "\\cache\\" in lowerp):
                temp_candidates.append(f)

            # Rare types counting
            ext = os.path.splitext(name)[1].lower()
            rare_map.setdefault(ext, []).append(f)

            # For empty folder detection we'll collect folder sizes later
            parent = os.path.dirname(p) or p
            empty_folders.setdefault(parent, 0)
            empty_folders[parent] += int(sz or 0)

        # compute rare types (types with small counts)
        rare_candidates = []
        for ext, arr in rare_map.items():
            if ext == "":  # skip no-extension items
                continue
            if len(arr) < 3:  # threshold: fewer than 3 items -> rare
                rare_candidates.extend(arr)

        # empty folders: entries in empty_folders with total size 0 (or small threshold)
        empties = []
        for folder_path, total in empty_folders.items():
            try:
                # verify actual filesystem emptiness (no files)
                if os.path.isdir(folder_path):
                    # count files inside
                    has_files = False
                    for root, dirs, files in os.walk(folder_path):
                        if files:
                            has_files = True
                            break
                    if not has_files:
                        empties.append({"Path": folder_path, "Size": 0, "Modified": ""})
            except Exception:
                pass

        # sort the lists reasonably
        large_candidates.sort(key=lambda x: x.get("Size", 0), reverse=True)
        old_candidates.sort(key=lambda x: x.get("Modified", "") or x.get("Created", ""), reverse=False)
        temp_candidates.sort(key=lambda x: x.get("Size", 0), reverse=True)
        rare_candidates.sort(key=lambda x: x.get("Size", 0), reverse=True)

        return {
            "Large Files": large_candidates,
            "Old Files": old_candidates,
            "Temp / Junk": temp_candidates,
            "Rare File Types": rare_candidates,
            "Empty Folders": empties
        }

    def _populate_tab(tab_name, rows):
        tv = tab_views.get(tab_name)
        if not tv:
            return
        tv.delete(*tv.get_children())
        if not rows:
            tv.insert("", "end", values=(f"No candidates in {tab_name}", "", ""))
            return
        for r in rows:
            path = r.get("Path") or r.get("path") or ""
            sz = r.get("Size") or 0
            mod = r.get("Modified") or r.get("Created") or ""
            display_size = human_readable_size(sz)
            tv.insert("", "end", values=(path, display_size, mod))

    # Right-click menu
    def _on_right_click(event):
        widget = event.widget
        if not isinstance(widget, ttk.Treeview):
            return
        tv = widget
        iid = tv.identify_row(event.y)
        if not iid:
            # if click on empty area allow Paste (not implemented) or nothing
            return
        tv.selection_set(iid)
        vals = tv.item(iid, "values")
        path = vals[0] if vals else ""
        menu = Menu(win, tearoff=0)
        menu.add_command(label="Open", command=lambda p=path: _do_open(p))
        menu.add_command(label="Delete → Recycle Bin", command=lambda p=path: _do_move_to_bin(p))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _do_open(p):
        if not p:
            return
        try:
            if open_file:
                open_file(p)
            else:
                if os.path.isdir(p):
                    os.startfile(p)
                else:
                    os.startfile(p)
        except Exception:
            try:
                os.startfile(p)
            except Exception as e:
                messagebox.showwarning("Open", f"Could not open: {e}")

    def _do_move_to_bin(p):
        if not p:
            return
        if not recyclebin:
            messagebox.showwarning("Recycle Bin", "Recycle bin module not available.")
            return
        if not messagebox.askyesno("Move to Recycle Bin", f"Move {p} to Recycle Bin?"):
            return
        try:
            recyclebin.move_to_trash(Path(p))
            messagebox.showinfo("Moved", f"Moved {p} to Recycle Bin")
            # refresh listing
            apply_filter()
        except Exception as e:
            messagebox.showerror("Failed", str(e))

    for tv in tab_views.values():
        tv.bind("<Button-3>", _on_right_click)

    def apply_filter():
        status_lbl.config(text="Applying filter...")
        # ensure scan is present
        if scanned["files"] is None and not scanned["scanning"]:
            # force scan and then reapply
            def _scan_then_apply():
                _safe_scan()
                win.after(100, lambda: apply_filter())
            threading.Thread(target=_scan_then_apply, daemon=True).start()
            return

        data = _collect_candidates()
        for tab in tab_views.keys():
            _populate_tab(tab, data.get(tab, []))
        status_lbl.config(text="Filter applied. Click row to view path or right-click for actions.")

    def reset_filter():
        search_entry.delete(0, "end")
        ext_var.set("All")
        min_size_entry.delete(0, "end"); min_size_entry.insert(0, "10")
        days_entry.delete(0, "end"); days_entry.insert(0, "30")
        apply_filter()

    apply_btn.config(command=apply_filter)
    reset_btn.config(command=reset_filter)

    # initial actions
    refresh_scan_if_needed()

    # auto-apply once scan completes (poll until scanned)
    def _wait_and_apply():
        if scanned["scanning"]:
            win.after(200, _wait_and_apply)
            return
        # scanned completed (or failed)
        apply_filter()
    win.after(200, _wait_and_apply)

    return win
