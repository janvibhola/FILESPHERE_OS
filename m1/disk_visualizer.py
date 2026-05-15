# disk_visualizer.py
"""
Disk Visualizer (drop-in helper) — updated to:
 - allow maximize (not transient)
 - theme the Filter/Sort comboboxes so their interior follows theme colors
 - use a proper scrollbar for the tree (packed in a frame)
 - ensure top text is readable in dark theme
"""

import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
import csv
import time

try:
    import psutil
except Exception:
    psutil = None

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

FALLBACK_THEME = {
    "bg": "#FAF7EE",
    "fg": "#222222",
    "accent": "#D7A96B",
    "card_bg": "#FFFFFF",
    "muted": "#6b6b6b",
    "button_bg": "#E6D4B8",
    "button_fg": "#1e1e1e",
    "tree_bg": "#FBF4E6",
    "tree_fg": "#1f1f1f",
    "even_row": "#FFF8F0",
    "header_fg": "#000000"
}


def open_disk_visualizer(parent_root,
                         folder_getter,
                         scan_with_cpp,
                         human_readable_size,
                         FILTERS=None,
                         current_theme=None):
    FILTERS = FILTERS or DEFAULT_FILTERS
    theme = dict(FALLBACK_THEME)
    if current_theme:
        theme.update(current_theme)

    # create a normal toplevel window (do NOT call transient -> allows maximize)
    win = tk.Toplevel(parent_root)
    win.title("Disk Visualizer")
    win.geometry("980x600")
    win.minsize(700, 420)
    # DO NOT make it transient(parent_root) — transient on some platforms removes maximize button.
    # attempt to set transient only when explicitly desired (we skip it here)

    def style_ttk_local():
        style = ttk.Style(win)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        # Treeview style
        style.configure("Disk.Treeview",
                        background=theme.get("tree_bg"),
                        foreground=theme.get("tree_fg"),
                        fieldbackground=theme.get("tree_bg"),
                        rowheight=20,
                        font=(None, 10))
        style.configure("Disk.Treeview.Heading",
                        background=theme.get("accent"),
                        foreground=theme.get("header_fg"),
                        font=(None, 10, "bold"))

        # Combobox style (this is important so the readonly combobox entry portion follows theme)
        style.configure("Disk.TCombobox",
                        fieldbackground=theme.get("tree_bg"),
                        background=theme.get("tree_bg"),
                        foreground=theme.get("tree_fg"))
        # On some platforms the readonly combobox uses different colors — map the readonly state explicitly
        style.map("Disk.TCombobox",
                  fieldbackground=[('readonly', theme.get("tree_bg"))],
                  background=[('readonly', theme.get("tree_bg"))],
                  foreground=[('readonly', theme.get("tree_fg"))])

        # Scrollbar style (optional)
        style.configure("Disk.Vertical.TScrollbar", background=theme.get("card_bg"))

    container = tk.Frame(win, bg=theme.get("bg"))
    container.pack(fill="both", expand=True, padx=8, pady=8)

    header = tk.Frame(container, bg=theme.get("bg"))
    header.pack(fill="x", padx=6, pady=(0, 6))

    title_lbl = tk.Label(header, text=f"Top items under: {folder_getter()}",
                         bg=theme.get("bg"), fg=theme.get("fg"),
                         font=(None, 12, "bold"), anchor="w", justify="left")
    title_lbl.pack(side="left", padx=(0, 8), fill="x", expand=True)

    btn_frame = tk.Frame(header, bg=theme.get("bg"))
    btn_frame.pack(side="right", padx=(6, 0))

    refresh_btn = tk.Button(btn_frame, text="🔄 Refresh", bg=theme.get("button_bg"), fg=theme.get("button_fg"))
    export_csv_btn = tk.Button(btn_frame, text="📄 Export CSV", bg=theme.get("button_bg"), fg=theme.get("button_fg"))
    export_pdf_btn = tk.Button(btn_frame, text="📘 Export PDF", bg=theme.get("button_bg"), fg=theme.get("button_fg"))
    refresh_btn.pack(side="right", padx=6)
    export_csv_btn.pack(side="right", padx=6)
    export_pdf_btn.pack(side="right", padx=6)

    controls_frame = tk.Frame(header, bg=theme.get("bg"))
    controls_frame.pack(side="right", padx=(0, 8))

    filter_var = tk.StringVar(value="All")
    ttk.Label(controls_frame, text="Filter:", background=theme.get("bg"), foreground=theme.get("fg")).pack(side="left", padx=(4, 2))
    filter_cb = ttk.Combobox(controls_frame, values=list(FILTERS.keys()), textvariable=filter_var, width=14,
                             state="readonly", style="Disk.TCombobox")
    filter_cb.pack(side="left", padx=(0, 8))

    sort_var = tk.StringVar(value="Name A→Z")
    ttk.Label(controls_frame, text="Sort:", background=theme.get("bg"), foreground=theme.get("fg")).pack(side="left", padx=(4, 2))
    sort_cb = ttk.Combobox(controls_frame,
                           values=["Name A→Z", "Name Z→A", "Size ↑", "Size ↓", "Created ↑", "Created ↓", "Modified ↑", "Modified ↓"],
                           textvariable=sort_var, width=14, state="readonly", style="Disk.TCombobox")
    sort_cb.pack(side="left", padx=(0, 8))

    # usage bar and text
    usage_frame = tk.Frame(container, bg=theme.get("bg"))
    usage_frame.pack(fill="x", padx=6, pady=(0, 6))
    # make usage label use primary fg so it is readable in dark themes
    usage_lbl = tk.Label(usage_frame, text="", bg=theme.get("bg"), fg=theme.get("fg"), anchor="w", justify="left")
    usage_lbl.pack(anchor="w", padx=(2, 0), fill="x")

    bar_canvas = tk.Canvas(usage_frame, height=18, bg=theme.get("card_bg"), bd=0, highlightthickness=0)
    bar_canvas.pack(fill="x", pady=(6, 4))

    # Frame that will hold tree + scrollbar so that layout is stable and scrollbar is visible & works
    table_frame = tk.Frame(container, bg=theme.get("bg"))
    table_frame.pack(fill="both", expand=True, padx=6, pady=6)

    cols = ("Name", "Type", "Path", "Size", "Created", "Modified")
    tv = ttk.Treeview(table_frame, columns=cols, show="headings", style="Disk.Treeview")
    for c in cols:
        tv.heading(c, text=c)
        if c == "Path":
            tv.column(c, width=420, anchor="w")
        elif c == "Name":
            tv.column(c, width=200, anchor="w")
        elif c == "Type":
            tv.column(c, width=80, anchor="center")
        elif c == "Size":
            tv.column(c, width=120, anchor="e")
        else:
            tv.column(c, width=140, anchor="w")

    # Place the tree and scrollbar properly
    vsb = ttk.Scrollbar(table_frame, orient="vertical", command=tv.yview, style="Disk.Vertical.TScrollbar")
    tv.configure(yscrollcommand=vsb.set)
    tv.pack(side="left", fill="both", expand=True)
    vsb.pack(side="right", fill="y")

    scanned_cache = {"files": None}

    def safe_get_files_from_scan():
        try:
            folder = folder_getter()
            files = scan_with_cpp(folder)
            out = []
            for f in (files or []):
                nf = dict(f)
                if "Path" not in nf and "path" in nf:
                    nf["Path"] = nf.get("path")
                if "Name" not in nf:
                    nf["Name"] = os.path.basename(nf.get("Path", ""))
                if "Size" not in nf:
                    try:
                        nf["Size"] = int(nf.get("size", 0) or 0)
                    except Exception:
                        nf["Size"] = 0
                out.append(nf)
            return out
        except Exception:
            return []

    def populate_dynamic_exts_from_files(files_list):
        exts = set()
        for f in files_list:
            name = f.get("Name") or os.path.basename(f.get("Path", ""))
            ext = os.path.splitext(name)[1].lower()
            if ext:
                exts.add(ext)
        base_keys = list(FILTERS.keys())
        additions = [e for e in sorted(exts) if e not in base_keys]
        try:
            cur = filter_var.get()
            new_vals = base_keys + additions
            filter_cb.configure(values=new_vals)
            if cur in new_vals:
                filter_var.set(cur)
        except Exception:
            pass

    def aggregate_top_level(files_list, root_dir):
        agg = {}
        root_dir = os.path.abspath(root_dir)
        for f in files_list:
            fp = os.path.abspath(f.get("Path") or "")
            if not fp.startswith(root_dir):
                continue
            rel = os.path.relpath(fp, root_dir)
            parts = rel.split(os.sep)
            top_rel = parts[0] if parts else ""
            top_path = os.path.join(root_dir, top_rel)
            try:
                sz = int(f.get("Size", 0) or 0)
            except Exception:
                sz = 0
            entry = agg.setdefault(top_path, {"path": top_path, "name": os.path.basename(top_path) or top_path, "size": 0})
            entry["size"] += sz
        return agg

    def get_times_for_path(pth):
        try:
            st = os.stat(pth)
            return (datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                    datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            try:
                c_min = None; m_max = None
                for rootp, dirs, files in os.walk(pth):
                    for name in files:
                        fp = os.path.join(rootp, name)
                        try:
                            st = os.stat(fp)
                            c = st.st_ctime; m = st.st_mtime
                            if c_min is None or c < c_min: c_min = c
                            if m_max is None or m > m_max: m_max = m
                        except Exception:
                            pass
                if c_min:
                    return (datetime.fromtimestamp(c_min).strftime("%Y-%m-%d %H:%M:%S"),
                            datetime.fromtimestamp(m_max or c_min).strftime("%Y-%m-%d %H:%M:%S"))
            except Exception:
                pass
        return ("", "")

    def count_matching_files_for_filter(filt):
        """Count files in scanned_cache that match the current filter"""
        files = scanned_cache.get("files") or []
        if not files:
            return 0
        allowed = FILTERS.get(filt, None)
        known_exts = set()
        for k, v in FILTERS.items():
            if v:
                known_exts.update([x.lower() for x in v])
        cnt = 0
        if filt == "All":
            for f in files:
                if os.path.isfile(f.get("Path") or ""):
                    cnt += 1
            return cnt
        if filt == "Others":
            for f in files:
                name = f.get("Name") or os.path.basename(f.get("Path", ""))
                ext = os.path.splitext(name)[1].lower()
                if ext and ext not in known_exts:
                    cnt += 1
            return cnt
        if filt.startswith("."):
            for f in files:
                name = f.get("Name") or os.path.basename(f.get("Path", ""))
                if os.path.splitext(name)[1].lower() == filt.lower():
                    cnt += 1
            return cnt
        if allowed is not None:
            allowed_set = set([x.lower() for x in allowed])
            for f in files:
                name = f.get("Name") or os.path.basename(f.get("Path", ""))
                ext = os.path.splitext(name)[1].lower()
                if ext and ext in allowed_set:
                    cnt += 1
            return cnt
        return 0

    def collect_rows_from_scan():
        files = scanned_cache.get("files") or []
        populate_dynamic_exts_from_files(files)

        filt = filter_var.get()
        allowed = FILTERS.get(filt, None)
        known_exts = set()
        for k, v in FILTERS.items():
            if v:
                known_exts.update([x.lower() for x in v])

        searching_files = False
        allowed_exts = None
        explicit_ext = None
        others_flag = False

        if filt == "Others":
            searching_files = True; others_flag = True
        elif filt.startswith("."):
            searching_files = True; explicit_ext = filt.lower()
        elif allowed is not None:
            searching_files = True; allowed_exts = tuple([x.lower() for x in allowed])

        rows = []
        root_dir = folder_getter()
        if not searching_files:
            agg = aggregate_top_level(files, root_dir)
            rows = []
            for top_path, info in agg.items():
                created, modified = get_times_for_path(top_path)
                typ = "Folder" if os.path.isdir(top_path) else (os.path.splitext(info["name"])[1].lower() or "file")
                rows.append((top_path, info["name"], typ, info["size"], created, modified))
            rows.sort(key=lambda r: r[3], reverse=True)
            rows = rows[:200]
        else:
            out = []
            for f in scanned_cache.get("files") or []:
                name = f.get("Name") or os.path.basename(f.get("Path", ""))
                fp = f.get("Path")
                ext = os.path.splitext(name)[1].lower()
                if explicit_ext:
                    if ext != explicit_ext:
                        continue
                elif others_flag:
                    if ext in known_exts:
                        continue
                elif allowed_exts is not None:
                    if os.path.isfile(fp) and ext not in allowed_exts:
                        continue
                try:
                    sz = int(f.get("Size", 0) or 0)
                except Exception:
                    sz = 0
                created = f.get("Created") or ""
                modified = f.get("Modified") or ""
                out.append((fp, name, ext or "file", sz, created, modified))
            out.sort(key=lambda x: x[3], reverse=True)
            rows = out[:200]

        return rows

    def populate_table():
        tv.delete(*tv.get_children())
        if scanned_cache.get("files") is None:
            threading.Thread(target=do_scan_and_populate, daemon=True).start()
            tv.insert("", "end", values=("Scanning...", "", folder_getter(), human_readable_size(0), "", ""))
            return

        rows = collect_rows_from_scan()
        filt = filter_var.get()
        searching_filter = (filt != "All") or (filt.startswith(".") and len(filt) > 0)
        if searching_filter:
            match_count = count_matching_files_for_filter(filt)
            if match_count == 0:
                tv.insert("", "end", values=(f"No matching files found for filter: {filt}", "", folder_getter(),
                                            human_readable_size(0), "", ""))
                return

        if not rows:
            tv.insert("", "end", values=("No items found", "", folder_getter(), human_readable_size(0), "", ""))
            return

        sort_key = sort_var.get()

        def row_key(r):
            if sort_key.startswith("Name"):
                return r[1].lower()
            if sort_key.startswith("Size"):
                return r[3]
            if sort_key.startswith("Created"):
                try:
                    return datetime.strptime(r[4] or "1970-01-01 00:00:00", "%Y-%m-%d %H:%M:%S")
                except Exception:
                    return datetime.fromtimestamp(0)
            if sort_key.startswith("Modified"):
                try:
                    return datetime.strptime(r[5] or "1970-01-01 00:00:00", "%Y-%m-%d %H:%M:%S")
                except Exception:
                    return datetime.fromtimestamp(0)
            return r[1].lower()

        reverse = False
        # support Z (Name Z→A) or downward arrow chars (Size ↓ etc.)
        if sort_key.endswith("Z") or sort_key.endswith("↓") or sort_key.endswith("↓"):
            reverse = True
        try:
            rows.sort(key=row_key, reverse=reverse)
        except Exception:
            pass

        for path_item, name, typ, size, created, modified in rows:
            tv.insert("", "end", values=(name, typ, path_item, human_readable_size(size), created, modified))

    def do_scan_and_populate():
        scanned_cache["files"] = []
        try:
            files = safe_get_files_from_scan()
            scanned_cache["files"] = files
        except Exception:
            scanned_cache["files"] = []
        win.after(50, populate_table)

    def update_disk_usage():
        p = folder_getter() or os.path.expanduser("~")
        root_drive = p
        try:
            if os.name == "nt":
                root_drive = os.path.splitdrive(os.path.abspath(p))[0] + "\\"
            else:
                root_drive = "/"
        except Exception:
            root_drive = p

        if psutil:
            try:
                u = psutil.disk_usage(root_drive)
                total = u.total; used = u.used; free = u.free
                pct = int((used / total) * 100) if total else 0
                usage_lbl.configure(text=f"{root_drive} — {human_readable_size(total)} total, {human_readable_size(used)} used, {human_readable_size(free)} free")
                bw = max(bar_canvas.winfo_width(), 100)
                bar_canvas.delete("all")
                bar_canvas.create_rectangle(0, 0, bw, 18, fill=theme.get("card_bg"), outline=theme.get("muted"))
                fill_w = int((pct / 100.0) * bw)
                bar_canvas.create_rectangle(0, 0, fill_w, 18, fill=theme.get("accent"), outline="")
                bar_canvas.create_text(bw - 8, 9, anchor="e", text=f"{pct}% used", fill=theme.get("fg"))
            except Exception:
                usage_lbl.configure(text="Disk usage: unavailable")
                bar_canvas.delete("all")
                bar_canvas.create_rectangle(0, 0, max(bar_canvas.winfo_width(), 100), 18, fill=theme.get("card_bg"), outline=theme.get("muted"))
        else:
            usage_lbl.configure(text="psutil not installed — disk usage unavailable")
            bar_canvas.delete("all")
            bar_canvas.create_rectangle(0, 0, max(bar_canvas.winfo_width(), 100), 18, fill=theme.get("card_bg"), outline=theme.get("muted"))

        try:
            if win.winfo_exists():
                win.after(3000, update_disk_usage)
        except Exception:
            pass

    def export_csv_action():
        items = [tv.item(iid, "values") for iid in tv.get_children()]
        if not items:
            messagebox.showinfo("Export", "Nothing to export")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(cols)
                for row in items:
                    writer.writerow(row)
            messagebox.showinfo("Export", f"Exported {len(items)} rows to {path}")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))

    def export_pdf_action():
        try:
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
            from reportlab.lib.styles import getSampleStyleSheet
        except Exception:
            messagebox.showerror("PDF", "reportlab not installed")
            return
        items = [tv.item(iid, "values") for iid in tv.get_children()]
        if not items:
            messagebox.showinfo("Export", "Nothing to export")
            return
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            doc = SimpleDocTemplate(path)
            styles = getSampleStyleSheet()
            elems = [Paragraph(f"Disk visualizer report for {folder_getter()}", styles["Title"]), Spacer(1, 12)]
            data = [cols]
            for r in items:
                data.append([str(x) for x in r])
            elems.append(Table(data))
            doc.build(elems)
            messagebox.showinfo("Export", f"Exported to {path}")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))

    refresh_btn.configure(command=lambda: threading.Thread(target=do_scan_and_populate, daemon=True).start())
    export_csv_btn.configure(command=export_csv_action)
    export_pdf_btn.configure(command=export_pdf_action)
    filter_cb.bind("<<ComboboxSelected>>", lambda e: threading.Thread(target=populate_table, daemon=True).start())
    sort_cb.bind("<<ComboboxSelected>>", lambda e: threading.Thread(target=populate_table, daemon=True).start())

    style_ttk_local()
    threading.Thread(target=do_scan_and_populate, daemon=True).start()
    update_disk_usage()
    return win
