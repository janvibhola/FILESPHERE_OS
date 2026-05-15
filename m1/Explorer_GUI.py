# Explorer_GUI.py
# Minimal change: removed left navigation buttons (Home, Explore, Analyze, Tools, Settings)
# All other functionality preserved exactly as in your provided file.

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog, Menu
from tkinter.font import Font
from tkinter import font as tkfont
import os
import threading
import re, shutil, time, platform, subprocess, csv
from datetime import datetime
from pathlib import Path

# project imports
from scanner import scan_with_cpp
from utils import human_readable_size, human_size
from themes import LIGHT, DARK
from explorer import build_explorer_ui
from analyzer import analyze_files
from create import create_folder, create_file
from export import export_csv, export_pdf
import charts
from Open import open_file
import icon_gen
import disk_visualizer
import recyclebin
import compression
import cleanup_recommendation
import permission

# ----------------- GUI implementation -----------------
FILTERS = {
    "All": None,
    "Images": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"),
    "PDF": (".pdf",),
    "Text": (".txt", ".log", ".py", ".md", ".csv"),
    "Video": (".mp4", ".mov", ".mkv", ".avi", ".wmv"),
    "Office": (".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt"),
    "Archives": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "Others": ()
}

# Custom dark palette (do not mutate imported DARK)
DARK_CUSTOM = DARK.copy() if isinstance(DARK, dict) else {}
DARK_CUSTOM.update({
    "bg": "#0f1113",
    "fg": "#e7e7ea",
    "accent": "#7a2bff",
    "tree_bg": "#151619",
    "tree_fg": "#e7e7ea",
    "tree_selected_bg": "#2b1b4d",
    "tree_selected_fg": "#ffffff",
    "card_panel": "#1b1c1f",
    "card_panel_shadow": "#151518",
    "card_panel_border": "#222326",
    "button_top": "#7a2bff",
    "button_bottom": "#5f00d9",
    "button_fg": "#ffffff",
    "select_bg": "#2b1b4d",
    "select_fg": "#ffffff",
    "toolbar_button_fg": "#ffffff",
})

# small helper used elsewhere in the app
def export_pdf_doc(path, title, rows, keys):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
    from reportlab.lib.styles import getSampleStyleSheet
    doc = SimpleDocTemplate(path)
    styles = getSampleStyleSheet()
    elems = [Paragraph(title, styles['Title']), Spacer(1, 12)]
    table_data = [keys]
    for r in rows:
        table_data.append([str(r.get(k, '')) for k in keys])
    elems.append(Table(table_data))
    doc.build(elems)


def start_app(theme="light"):
    root = tk.Tk()
    root.title("✨ FileSphere Explorer ✨")
    root.geometry("1400x820")
    root.minsize(1000, 640)

    # ---------------- STATE ----------------
    files_index = {}
    all_files = []
    analysis_results = {}
    current_theme = LIGHT if theme == "light" else DARK_CUSTOM

    # windows
    dup_win = None
    report_win = None
    explorer_win = None

    # widget registries
    dup_widgets = {}
    report_widgets = {}

    # card widgets registry
    card_widgets = []

    # fonts
    style = ttk.Style(root)
    style.theme_use("clam")
    header_font = Font(family="Segoe UI", size=11, weight="bold")
    normal_font = Font(family="Segoe UI", size=10)

    # ---------------- theme helpers ----------------
    def apply_common_styles():
        try:
            style.configure("Custom.TCombobox",
                            fieldbackground=current_theme["tree_bg"],
                            background=current_theme["tree_bg"],
                            foreground=current_theme["tree_fg"])
            style.map("Custom.TCombobox",
                      fieldbackground=[('readonly', current_theme["tree_bg"])],
                      background=[('readonly', current_theme["tree_bg"])],
                      foreground=[('readonly', current_theme["tree_fg"])])
            style.configure("Treeview",
                            background=current_theme["tree_bg"],
                            foreground=current_theme["tree_fg"],
                            fieldbackground=current_theme["tree_bg"],
                            font=normal_font)
            style.configure("Treeview.Heading",
                            background=current_theme.get("accent", "#7a2bff"),
                            foreground=current_theme.get("tree_selected_fg", "#ffffff"),
                            font=header_font)
            style.map("Treeview",
                      background=[("selected", current_theme.get("tree_selected_bg", "#2b1b4d"))],
                      foreground=[("selected", current_theme.get("tree_selected_fg", "#ffffff"))])
        except Exception:
            pass

    def apply_theme_to_window(win):
        if not win or not win.winfo_exists():
            return
        try:
            win.configure(bg=current_theme["bg"])
        except Exception:
            pass

    def apply_theme():
        # ensure root and major containers use the theme bg
        root.configure(bg=current_theme["bg"])
        top_frame.configure(bg=current_theme["accent"])
        # nav_frame removed — keep safe check
        if nav_frame:
            try:
                nav_frame.configure(bg=current_theme["bg"])
            except Exception:
                pass
        content_frame.configure(bg=current_theme["bg"])
        cards_frame.configure(bg=current_theme["bg"])   # important: cards_frame bg = theme bg
        details_frame.configure(bg=current_theme["bg"])
        folder_path_label.configure(bg=current_theme["accent"], fg=current_theme["fg"])
        try:
            path_entry.configure(bg=current_theme["tree_bg"], fg=current_theme["tree_fg"], insertbackground=current_theme["tree_fg"])
        except Exception:
            pass
        try:
            search_entry.configure(bg=current_theme["tree_bg"], fg=current_theme["tree_fg"], insertbackground=current_theme["tree_fg"])
        except Exception:
            pass
        details_box.configure(bg=current_theme["bg"], fg=current_theme["fg"], insertbackground=current_theme["fg"],
                              selectbackground=current_theme.get("select_bg", current_theme["bg"]), selectforeground=current_theme.get("select_fg", current_theme["fg"]))

        # update cards visuals and ensure their outer/frame BG uses theme bg so gaps are dark
        for c in card_widgets:
            try:
                outer = c["frame"]
                inner = c["inner"]
                icon = c.get("icon")
                label = c["label"]
                subtitle = c.get("subtitle")
                btn = c.get("button")

                # outer padding background must be theme bg
                outer.configure(bg=current_theme["bg"])

                # inner card panel
                if current_theme == DARK_CUSTOM:
                    inner_bg = current_theme.get("card_panel", "#1b1c1f")
                else:
                    inner_bg = c.get("card_bg", "#ffffff")
                inner.configure(bg=inner_bg)

                if icon:
                    try:
                        icon.configure(bg=inner_bg, fg=current_theme.get("accent", current_theme["fg"]))
                    except Exception:
                        pass
                try:
                    label.configure(bg=inner_bg, fg=current_theme["fg"])
                except Exception:
                    pass
                if subtitle:
                    try:
                        subtitle.configure(bg=inner_bg, fg=current_theme["fg"])
                    except Exception:
                        pass

                # style button background/color inside its container (best-effort)
                if isinstance(btn, tk.Frame):
                    for child in btn.winfo_children():
                        if isinstance(child, tk.Canvas):
                            try:
                                child.delete("btn")
                            except Exception:
                                pass
                        elif isinstance(child, tk.Button):
                            try:
                                child.configure(bg=current_theme.get("button_top", "#7a2bff"), fg=current_theme.get("button_fg", "#ffffff"))
                            except Exception:
                                pass
                elif isinstance(btn, tk.Button):
                    try:
                        btn.configure(bg=current_theme.get("button_top", "#7a2bff"), fg=current_theme.get("button_fg", "#ffffff"))
                    except Exception:
                        pass
            except Exception:
                pass

        apply_common_styles()
        bold_font = tkfont.Font(family="Helvetica", size=10, weight="bold")
        for btn in (browse_btn, scan_btn, analyze_btn, create_btn, theme_btn):
            try:
                btn.configure(bg=top_frame.cget("bg"), fg=current_theme.get("toolbar_button_fg", current_theme["fg"]),
                              activebackground=current_theme.get("tree_selected_bg", current_theme["bg"]), relief="flat", bd=0, padx=10, pady=5, font=bold_font)
            except Exception:
                pass

        refresh_duplicates_window(); refresh_report_window()
        apply_theme_to_window(root)

    def toggle_theme():
        nonlocal current_theme
        if current_theme == LIGHT:
            current_theme = DARK_CUSTOM
        else:
            current_theme = LIGHT
        apply_theme()
        show_analysis_cards()

    # ---------------- browse / scan / analyze ----------------
    def browse_folder():
        folder = filedialog.askdirectory()
        if folder:
            path_entry.delete(0, tk.END); path_entry.insert(0, folder)

    def scan_folder():
        folder = path_entry.get()
        if not os.path.isdir(folder):
            messagebox.showerror("Error", "Invalid folder path!"); return
        def task():
            scan_btn.config(state="disabled"); analyze_btn.config(state="disabled")
            try:
                files = scan_with_cpp(folder)
                if files:
                    all_files.clear(); all_files.extend(files)
                    for f in files:
                        if isinstance(f, dict):
                            files_index[f['Path']] = f
                    if explorer_win and explorer_win.winfo_exists() and hasattr(explorer_win, "populate_tree_local"):
                        explorer_win.populate_tree_local()
                    messagebox.showinfo("Done", f"Scanned {len(files)} items.")
            finally:
                scan_btn.config(state="normal"); analyze_btn.config(state="normal")
        threading.Thread(target=task, daemon=True).start()

    def analyze_progress(percent, msg):
        status_label.config(text=f"{msg} — {percent}%")

    def analyze_workspace_click():
        if not all_files:
            messagebox.showinfo("Analyze", "No files to analyze. Please Scan a folder first."); return
        def task():
            analyze_btn.config(state="disabled"); scan_btn.config(state="disabled")
            try:
                stats = analyze_files(all_files, compute_hashes_for_duplicates=True, progress_callback=analyze_progress)
                nonlocal analysis_results; analysis_results.clear(); analysis_results.update(stats)
                root.after(0, show_analysis_cards); root.after(0, lambda: messagebox.showinfo("Analysis", "Analysis complete."))
            except Exception as e:
                messagebox.showerror("Analysis Error", str(e))
            finally:
                analyze_btn.config(state="normal"); scan_btn.config(state="normal")
        threading.Thread(target=task, daemon=True).start()

    # ---------------- create ----------------
    def show_create_menu():
        menu = Menu(root, tearoff=0)
        menu.add_command(label="📁 Folder", command=lambda: create_item("folder"))
        menu.add_command(label="📄 Text (.txt)", command=lambda: create_item("txt"))
        menu.add_command(label="🧾 Word (.docx)", command=lambda: create_item("docx"))
        menu.add_command(label="📊 Excel (.csv)", command=lambda: create_item("csv"))
        menu.add_command(label="📘 PDF (.pdf)", command=lambda: create_item("pdf"))
        menu.tk_popup(create_btn.winfo_rootx(), create_btn.winfo_rooty() + create_btn.winfo_height())

    def create_item(kind):
        if kind == "folder":
            parent = filedialog.askdirectory(initialdir=path_entry.get() or os.getcwd(), title="Select parent folder")
            if not parent: return
            name = simpledialog.askstring("Folder name", "Enter folder name:")
            if not name: return
            try:
                full = create_folder(parent, name); messagebox.showinfo("Created", f"Folder created: {full}")
            except Exception as e:
                messagebox.showerror("Create failed", str(e))
        else:
            ext_map = {"txt": ".txt", "docx": ".docx", "csv": ".csv", "pdf": ".pdf"}
            def_ext = ext_map.get(kind, "")
            initialdir = path_entry.get() or os.getcwd()
            save_path = filedialog.asksaveasfilename(initialdir=initialdir, defaultextension=def_ext,
                                                     filetypes=[(f"{kind.upper()} files", f"*{def_ext}"),("All files", "*.*")],
                                                     title=f"Create {kind.upper()}")
            if not save_path: return
            try:
                created = create_file(save_path, kind); messagebox.showinfo("Created", f"File created: {created}")
            except Exception as e:
                messagebox.showerror("Create failed", str(e))

    # ---------------- open windows dups/report/explorer ----------------
    def make_window(title, min_w=700, min_h=450):
        win = tk.Toplevel(root); win.title(title); win.minsize(min_w, min_h); apply_theme_to_window(win); return win

    dup_group_map = {}; item_to_path = {}

    def open_duplicates_window():
        nonlocal dup_win
        if dup_win and dup_win.winfo_exists(): dup_win.deiconify(); dup_win.lift(); return
        dup_win = make_window("Duplicates"); dup_widgets.clear()
        lbl = tk.Label(dup_win, text="📂 Duplicates", font=header_font, bg=current_theme["bg"], fg=current_theme["fg"]); lbl.pack(fill="x", padx=10, pady=(10,6)); dup_widgets["lbl"]=lbl
        container = tk.Frame(dup_win, bg=current_theme["bg"]); container.pack(fill="both", expand=True, padx=10, pady=6); dup_widgets["container"]=container
        btn_bar = tk.Frame(dup_win, bg=current_theme["bg"]); btn_bar.pack(fill="x", padx=10, pady=(2,10)); dup_widgets["btn_bar"]=btn_bar
        def on_close(): nonlocal dup_win; dup_win.destroy(); dup_win=None
        dup_win.protocol("WM_DELETE_WINDOW", on_close); refresh_duplicates_window(); show_analysis_cards()

    def open_report_window():
        nonlocal report_win
        if report_win and report_win.winfo_exists():
            report_win.deiconify();
            report_win.lift();
            return
        # simply open the charts window which creates its own Toplevel.
        report_win = charts.show_report_window(
            parent=root,
            analysis_results=all_files,
            current_theme=current_theme,
            filters=FILTERS
        )

        # store reference so your refresh functions can still find it
        def on_close():
            nonlocal report_win
            try:
                report_win.destroy()
            except Exception:
                pass
            report_win = None

        try:
            report_win.protocol("WM_DELETE_WINDOW", on_close)
        except Exception:
            pass

    # ---------------- show analysis cards ----------------
    def show_analysis_cards():
        # duplicates card
        if dup_win and dup_win.winfo_exists():
            cont = dup_widgets.get("container"); bar = dup_widgets.get("btn_bar")
            if cont:
                for w in cont.winfo_children(): w.destroy()
                dup_tree = ttk.Treeview(cont, columns=("group","name","path","size"), show="headings", selectmode="extended", height=12)
                dup_tree.heading("group", text="Group"); dup_tree.heading("name", text="Name"); dup_tree.heading("path", text="Path"); dup_tree.heading("size", text="Size")
                dup_tree.column("group", width=80, anchor="center"); dup_tree.column("name", width=180, anchor="w"); dup_tree.column("path", width=420, anchor="w"); dup_tree.column("size", width=100, anchor="e")
                dup_tree.pack(fill="both", expand=True); dup_widgets["tree"]=dup_tree
                dup_groups = analysis_results.get("duplicate_groups", []); dup_group_map.clear(); item_to_path.clear()
                for gi, g in enumerate(dup_groups, start=1):
                    paths = list(g.get("paths", [])); dup_group_map[gi]=paths
                    for p in paths:
                        name = os.path.basename(p); size = g.get("size", 0)
                        iid = dup_tree.insert("", "end", values=(gi, name, p, human_readable_size(size))); item_to_path[iid]=(gi,p)
                def dup_double_click(event):
                    sel = dup_tree.identify_row(event.y);
                    if not sel: return
                    gi, path = item_to_path.get(sel,(None,None))
                    if path and os.path.isfile(path): open_file(path)
                dup_tree.bind("<Double-1>", dup_double_click)
                def dup_right_click(event):
                    sel = dup_tree.identify_row(event.y);
                    if not sel: return
                    dup_tree.selection_set(sel)
                    gi, path = item_to_path.get(sel,(None,None))
                    menu = Menu(dup_tree, tearoff=0)
                    menu.add_command(label="Open File", command=lambda: open_file(path) if path else None)
                    menu.add_command(label="Move to Recycle Bin", command=lambda: delete_selected_duplicates(dup_tree))
                    menu.add_command(label="Export selected (CSV)", command=lambda: export_selected_duplicates_csv(dup_tree))
                    try: menu.tk_popup(event.x_root, event.y_root)
                    finally: menu.grab_release()
                dup_tree.bind("<Button-3>", dup_right_click)
            if bar:
                for w in bar.winfo_children(): w.destroy()
                btn_del = tk.Button(bar, text="🗑 Move Selected to Recycle Bin", bg=current_theme.get("button_top", "#7a2bff"), fg=current_theme.get("button_fg", "#ffffff"), relief="flat", bd=0, padx=10, pady=6, command=lambda: delete_selected_duplicates(dup_widgets.get("tree")))
                btn_exp = tk.Button(bar, text="⬇ Export Selected (CSV)", bg=current_theme.get("button_top", "#7a2bff"), fg=current_theme.get("button_fg", "#ffffff"), relief="flat", bd=0, padx=10, pady=6, command=lambda: export_selected_duplicates_csv(dup_widgets.get("tree")))
                btn_del.pack(side="left"); btn_exp.pack(side="left", padx=6)
        # report thumbnail area
        if report_win and report_win.winfo_exists():
            holder = report_widgets.get("holder")
            if holder:
                for w in holder.winfo_children(): w.destroy()
                if analysis_results:
                    try:
                        if hasattr(charts, "create_file_size_pie"):
                            thumb = charts.create_file_size_pie(holder, analysis_results, thumbnail=True)
                            try:
                                thumb.get_tk_widget().bind("<Button-1>", lambda e: charts.show_large_pie_chart(analysis_results))
                            except Exception:
                                pass
                    except Exception:
                        pass

    def delete_selected_duplicates(dup_tree):
        if dup_tree is None: return
        sel = dup_tree.selection()
        if not sel: messagebox.showinfo("No selection", "Select duplicates to delete."); return
        groups_selected = {}
        for iid in sel:
            gi, path = item_to_path.get(iid,(None,None))
            if gi is None: continue
            groups_selected.setdefault(gi, []).append(path)
        final_delete = []
        for gi, sel_paths in groups_selected.items():
            all_paths = dup_group_map.get(gi, [])
            if len(sel_paths) >= len(all_paths):
                keep = all_paths[0]
                for p in sel_paths:
                    if p != keep: final_delete.append(p)
            else:
                final_delete.extend(sel_paths)
        if not final_delete:
            messagebox.showinfo("Nothing to delete", "Selection would delete all files in a group; kept one per group automatically."); return
        preview = "\n".join(final_delete[:20]) + ("\n... (and more)" if len(final_delete) > 20 else "")
        if not messagebox.askyesno("Confirm Move to Recycle Bin", f"About to move {len(final_delete)} files to Recycle Bin:\n{preview}\n\nProceed?"): return
        failed = []
        moved_count = 0
        for p in final_delete:
            try:
                recyclebin.move_to_trash(Path(p))
                moved_count += 1
            except Exception as e:
                failed.append((p,str(e)))
        if failed:
            msg = "Some files could not be moved to Recycle Bin:\n" + "\n".join(f"{p} — {e}" for p,e in failed[:10])
            messagebox.showwarning("Partial failure", msg)
        else:
            messagebox.showinfo("Moved", f"Moved {moved_count} files to Recycle Bin.")
        analyze_workspace_click()

    def export_selected_duplicates_csv(dup_tree):
        if dup_tree is None: return
        sel = dup_tree.selection()
        if not sel: messagebox.showinfo("No selection", "Select duplicates to export."); return
        rows = []
        for iid in sel:
            gi, path = item_to_path.get(iid,(None,None))
            if gi is None: continue
            rows.append({"Group": gi, "Path": path})
        out_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV","*.csv")])
        if not out_path: return
        try:
            with open(out_path, "w", newline='', encoding='utf-8') as f:
                writer = csv.writer(f); writer.writerow(["Group","Path"])
                for r in rows: writer.writerow([r["Group"], r["Path"]])
            messagebox.showinfo("Exported", f"Exported {len(rows)} rows to {out_path}")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))

    def open_visualizer_window():
        disk_visualizer.open_disk_visualizer(
            parent_root=root,
            folder_getter=lambda: path_entry.get() or os.path.expanduser("~"),
            scan_with_cpp=scan_with_cpp,
            human_readable_size=human_readable_size,
            FILTERS=FILTERS,
            current_theme=current_theme
        )

    # ---------------- toolbar layout ----------------
    top_frame = tk.Frame(root, bg=current_theme["accent"], pady=8)
    top_frame.pack(fill='x', padx=5, pady=(5,0))
    folder_path_label = tk.Label(top_frame, text="📂 Folder Path:", font=header_font, bg=current_theme["accent"], fg=current_theme["fg"])
    folder_path_label.pack(side='left', padx=8)
    path_entry = tk.Entry(top_frame, font=normal_font, bg=current_theme["tree_bg"], fg=current_theme["tree_fg"], insertbackground=current_theme["tree_fg"], relief="flat", width=70)
    path_entry.pack(side='left', padx=6)
    browse_btn = tk.Button(top_frame, text="📁 Browse", command=browse_folder)
    browse_btn.pack(side='left', padx=6)
    scan_btn = tk.Button(top_frame, text="🧹 Scan", command=scan_folder)
    scan_btn.pack(side='left', padx=6)
    analyze_btn = tk.Button(top_frame, text="📊 Analyze", command=analyze_workspace_click)
    analyze_btn.pack(side='left', padx=6)
    create_btn = tk.Button(top_frame, text="➕ Create", command=show_create_menu)
    create_btn.pack(side='left', padx=6)
    theme_btn = tk.Button(top_frame, text="🌓 Toggle Theme", command=toggle_theme)
    theme_btn.pack(side='left', padx=6)
    status_label = tk.Label(top_frame, text="", bg=current_theme["accent"], fg=current_theme["fg"], anchor="e", justify="right")
    status_label.pack(side="right", padx=(8,12))

    # ---------------- main UI ----------------
    main_frame = tk.Frame(root, bg=current_theme["bg"])
    main_frame.pack(fill="both", expand=True, padx=8, pady=8)

    # NAVIGATION: removed per request.
    # Keep a placeholder variable so apply_theme is safe.
    nav_frame = None

    # content area
    content_frame = tk.Frame(main_frame, bg=current_theme["bg"])
    content_frame.pack(side="left", fill="both", expand=True)

    # cards container (must use theme bg so gaps are dark)
    cards_frame = tk.Frame(content_frame, bg=current_theme["bg"])
    cards_frame.pack(fill="both", expand=True, padx=12, pady=12)

    # pastel defaults (used for light theme only)
    default_card_colors = {
        "File Explorer": "#fde8ec",
        "File Compressor": "#eaf8ff",
        "Recycle Bin": "#e8fff0",
        "Cleanup": "#f3ecff",
        "Disk Visualizer": "#fff6ea",
        "Duplicates": "#fff1ea",
        "Reports": "#eaf6ff",
        "Permission Editor": "#fdeff0",
    }

    # ---------------- gradient rounded button used in dark theme ----------------
    def create_gradient_button(parent, text="Open", icon="⬇", width=180, height=46,
                               radius=12, top_color=None, bottom_color=None, fg="#fff",
                               command=None, font=("Segoe UI", 12, "bold")):
        container = tk.Frame(parent, bg=parent.cget("bg"))
        canvas = tk.Canvas(container, width=width, height=height, highlightthickness=0, bg=parent.cget("bg"))
        canvas.pack()
        x0, y0, x1, y1 = 6, 6, width - 6, height - 6

        def draw(top_c, bottom_c):
            canvas.delete("btn")
            canvas.create_rectangle(x0+2, y0+2, x1+2, y1+4, fill="#0b0b0b", outline="#0b0b0b", tags=("btn",))
            r = radius
            canvas.create_oval(x0, y0, x0+2*r, y0+2*r, fill=bottom_c, outline=bottom_c, tags=("btn",))
            canvas.create_oval(x1-2*r, y0, x1, y0+2*r, fill=bottom_c, outline=bottom_c, tags=("btn",))
            canvas.create_oval(x0, y1-2*r, x0+2*r, y1, fill=bottom_c, outline=bottom_c, tags=("btn",))
            canvas.create_oval(x1-2*r, y1-2*r, x1, y1, fill=bottom_c, outline=bottom_c, tags=("btn",))
            canvas.create_rectangle(x0+r, y0, x1-r, y1, fill=bottom_c, outline=bottom_c, tags=("btn",))
            canvas.create_rectangle(x0, y0+r, x1, y1-r, fill=bottom_c, outline=bottom_c, tags=("btn",))
            inset = 3
            tx0, ty0, tx1, ty1 = x0 + inset, y0 + inset, x1 - inset, y0 + (y1 - y0)//2 + 2
            tr = max(6, r - 2)
            canvas.create_oval(tx0, ty0, tx0+2*tr, ty0+2*tr, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_oval(tx1-2*tr, ty0, tx1, ty0+2*tr, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_oval(tx0, ty1-2*tr, tx0+2*tr, ty1, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_oval(tx1-2*tr, ty1-2*tr, tx1, ty1, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_rectangle(tx0+tr, ty0, tx1-tr, ty1, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_rectangle(tx0, ty0+tr, tx1, ty1-tr, fill=top_c, outline=top_c, tags=("btn",))
            canvas.create_text(width*0.28, height/2, text=icon, font=("Segoe UI Emoji", 14), fill=fg, tags=("btntxt","btn"))
            canvas.create_text(width*0.62, height/2, text=text, font=font, fill=fg, tags=("btntxt","btn"))

        top_c = top_color or current_theme.get("button_top", "#7a2bff")
        bottom_c = bottom_color or current_theme.get("button_bottom", "#5f00d9")
        draw(top_c, bottom_c)

        pressed = {"v": False}
        def brighten(hexcol, amt=0.06):
            try:
                hexcol = hexcol.lstrip("#")
                r = min(255, int(int(hexcol[0:2], 16) * (1 + amt)))
                g = min(255, int(int(hexcol[2:4], 16) * (1 + amt)))
                b = min(255, int(int(hexcol[4:6], 16) * (1 + amt)))
                return f"#{r:02x}{g:02x}{b:02x}"
            except Exception:
                return hexcol

        def on_enter(e=None):
            try:
                draw(brighten(top_c, 0.06), brighten(bottom_c, 0.03))
            except Exception:
                pass

        def on_leave(e=None):
            draw(top_c, bottom_c)

        def on_press(e=None):
            pressed["v"] = True
            try:
                canvas.move("btn", 0, 2)
            except Exception:
                pass

        def on_release(e=None):
            if pressed["v"]:
                pressed["v"] = False
                draw(top_c, bottom_c)
                if callable(command):
                    canvas.after(60, command)

        canvas.tag_bind("btn", "<Enter>", on_enter)
        canvas.tag_bind("btntxt", "<Enter>", on_enter)
        canvas.tag_bind("btn", "<Leave>", on_leave)
        canvas.tag_bind("btntxt", "<Leave>", on_leave)
        canvas.tag_bind("btn", "<ButtonPress-1>", on_press)
        canvas.tag_bind("btntxt", "<ButtonPress-1>", on_press)
        canvas.tag_bind("btn", "<ButtonRelease-1>", on_release)
        canvas.tag_bind("btntxt", "<ButtonRelease-1>", on_release)
        canvas.bind("<Enter>", on_enter)
        canvas.bind("<Leave>", on_leave)
        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<ButtonRelease-1>", on_release)

        container.canvas = canvas
        return container

    # ------------------------- make_card -------------------------
    def make_card(parent, text, command, row, col, subtitle_text=""):
        parts = text.split(" ", 1)
        icon_text = parts[0] if len(parts) > 1 and len(parts[0]) <= 4 else ""
        title_text = parts[1] if len(parts) > 1 else text

        key = title_text.strip()
        card_color_light = default_card_colors.get(key, "#ffffff")

        # outer spacer MUST use theme bg so gaps are dark
        outer = tk.Frame(parent, bg=current_theme["bg"], padx=4, pady=4)
        outer.grid(row=row, column=col, padx=12, pady=12, sticky="nsew")

        # inner card panel: use dark panel in dark mode, pastel in light
        if current_theme == DARK_CUSTOM:
            inner_bg = current_theme.get("card_panel", "#1b1c1f")
        else:
            inner_bg = card_color_light

        inner = tk.Frame(outer, bg=inner_bg, bd=0, relief="flat", padx=18, pady=18)
        inner.pack(fill="both", expand=True)

        top = tk.Frame(inner, bg=inner_bg)
        top.pack(fill="x", expand=False)

        icon_lbl = tk.Label(top, text=icon_text, font=("Segoe UI Emoji", 28), bg=inner_bg, fg=current_theme.get("accent", current_theme["fg"]))
        icon_lbl.pack(side="left", padx=(2, 12))

        title_lbl = tk.Label(top, text=title_text, font=("Segoe UI", 16, "bold"), bg=inner_bg, fg=current_theme["fg"], anchor="w", justify="left")
        title_lbl.pack(side="left", fill="x", expand=True)

        subtitle = tk.Label(inner, text=subtitle_text, font=normal_font, bg=inner_bg, fg=current_theme["fg"], anchor="nw", justify="left", wraplength=520)
        subtitle.pack(fill="both", expand=True, pady=(8, 12))

        # center the rounded gradient button (dark theme uses canvas button)
        if current_theme == DARK_CUSTOM:
            top_c = current_theme.get("button_top", "#7a2bff")
            bottom_c = current_theme.get("button_bottom", "#5f00d9")
            btn = create_gradient_button(inner, text="Open", icon="⬇", width=200, height=52, radius=12,
                                         top_color=top_c, bottom_color=bottom_c, fg=current_theme.get("button_fg", "#fff"),
                                         command=command, font=("Segoe UI", 12, "bold"))
        else:
            btn_container = tk.Frame(inner, bg=inner_bg)
            b = tk.Button(btn_container, text="⬇  Open", command=command, bg=current_theme.get("button_top", "#e5cfb3"), fg=current_theme.get("button_fg", "#000"), relief="raised", bd=1, padx=16, pady=8, font=("Segoe UI", 11, "bold"))
            b.pack()
            btn = btn_container

        btn.pack(pady=(6, 6))

        widget_ref = {"frame": outer, "inner": inner, "label": title_lbl, "icon": icon_lbl, "subtitle": subtitle, "button": btn, "card_bg": card_color_light}
        return widget_ref

    # commands for cards (preserve behavior)
    def recycle_cmd():
        recyclebin.show_recycle_window(parent=root, current_theme=current_theme)
    def compress_cmd():
        compression.show_compression_window(parent=root, initial_dir=path_entry.get() or os.path.expanduser("~"), current_theme=current_theme)
    def cleanup_cmd():
        # restored original cleanup behavior (unchanged)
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
    def permissions_cmd():
        permission.show_permission_window(parent=root, path=path_entry.get() or os.path.expanduser("~"), current_theme=current_theme)

    # card items and descriptions (Scheduler replaced by Cleanup)
    card_items = [
        ("🗃 File Explorer", lambda: open_explorer_window(), "Manage and open files"),
        ("🗜 File Compressor", lambda: compress_cmd(), "ZIP / TAR / Extract"),
        ("🗑 Recycle Bin", lambda: recycle_cmd(), "Restore or permanently delete"),
        ("🧹 Cleanup", lambda: cleanup_cmd(), "Automated cleanup recommendations"),
        ("📈 Disk Visualizer", lambda: open_visualizer_window(), "Top folders by size (table)"),
        ("🗂 Duplicates", lambda: open_duplicates_window(), "Find duplicate files"),
        ("📊 Reports", lambda: open_report_window(), "Analysis reports & charts"),
        ("🔐 Permission Editor", lambda: permissions_cmd(), "Change file/folder perms"),
    ]

    # create grid: 4 columns width
    for i, (label, cmd, desc) in enumerate(card_items):
        r = i // 4; c = i % 4
        cw = make_card(cards_frame, label, cmd, r, c, subtitle_text=desc)
        card_widgets.append(cw)

    # make columns expand evenly
    for col in range(4):
        cards_frame.grid_columnconfigure(col, weight=1, uniform="col")

    for row_idx in range((len(card_items) + 3) // 4):
        cards_frame.grid_rowconfigure(row_idx, weight=1, minsize=260)

    # right-side details (unchanged)
    details_frame = tk.Frame(main_frame, bg=current_theme["bg"], width=340)
    details_frame.pack(side="right", fill="y", padx=(8,6))
    details_box = tk.Text(details_frame, wrap="word", font=normal_font, bg=current_theme["bg"], fg=current_theme["fg"], relief="flat", padx=10, pady=10, state="disabled", height=30, width=36)
    details_box.pack(fill="both", expand=True, padx=6, pady=6)

    apply_common_styles()

    def open_explorer_window():
        nonlocal explorer_win
        if explorer_win and explorer_win.winfo_exists():
            explorer_win.deiconify()
            explorer_win.lift()
            return

        explorer_win = make_window("File Explorer")
        build_explorer_ui(explorer_win, all_files, path_entry, analyze_workspace_click, current_theme, human_readable_size, icon_gen, recyclebin, open_file, FILTERS,)

        if all_files:
            try:
                explorer_win.populate_tree_local()
            except Exception:
                pass

    # ---------------- refresh functions for windows ----------------
    def refresh_duplicates_window():
        if not dup_win or not dup_win.winfo_exists(): return
        apply_theme_to_window(dup_win)

    def refresh_report_window():
        if not report_win or not report_win.winfo_exists(): return
        apply_theme_to_window(report_win)

    # finalize
    apply_common_styles(); apply_theme()
    root.mainloop()
