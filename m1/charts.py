# charts.py
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import numpy as np
import os
import tkinter as tk
from tkinter import ttk, Frame, Toplevel, Listbox, Scrollbar, RIGHT, Y, BOTH, LEFT, VERTICAL

# helper for human readable sizes (simple)
def human_readable_size(num, suffix="B"):
    try:
        num = float(num)
    except Exception:
        return str(num)
    for unit in ["", "K", "M", "G", "T", "P"]:
        if abs(num) < 1024.0:
            if num >= 10:
                return f"{num:3.0f} {unit}{suffix}"
            return f"{num:3.1f} {unit}{suffix}"
        num /= 1024.0
    return f"{num:.1f} Y{suffix}"

# default theme fallbacks (will be updated from current_theme if given)
DEFAULT_THEME = {
    "bg": "#fffaf0",            # page background
    "fg": "#222",               # text color
    "tree_bg": "#fffaf0",
    "tree_fg": "#222",
    "accent": "#f5deb3",
    "button_bg": "#d1a06c",
    "button_fg": "#000",
}

def show_report_window(parent=None, analysis_results=None, current_theme=None, filters=None):
    """
    Opens the Report window. Parameters:
      - parent: tk parent window
      - analysis_results: dict with "file_sizes": {path: size}
          OR a scan result list like returned by scan_with_cpp() (list of dicts
          each containing 'Path' and 'Size').
      - current_theme: dict with colors (bg, fg, etc.)
      - filters: dict mapping filter names -> tuple of extensions or None
    """
    th = DEFAULT_THEME.copy()
    if isinstance(current_theme, dict):
        th.update(current_theme)

    # --- robust handling: accept either analysis_results dict OR a scan list ---
    stats = analysis_results or {}
    # Build file_sizes_map from either a dict-style analysis_results or a scan list.
    file_sizes_map = {}
    if isinstance(stats, dict):
        file_sizes_map = stats.get("file_sizes", {}) or {}
    elif isinstance(stats, list):
        # assume this is scan_with_cpp style list of metadata dicts
        try:
            for item in stats:
                # accept keys 'Path' or 'path'
                p = item.get("Path") or item.get("path") or item.get("PathName") if isinstance(item, dict) else None
                if not p:
                    # attempt fallback if item is a tuple or something else
                    continue
                size = item.get("Size") if isinstance(item, dict) else 0
                try:
                    size = int(size)
                except Exception:
                    # if size missing or non-numeric, default 0
                    size = 0
                file_sizes_map[p] = size
        except Exception:
            file_sizes_map = {}
    else:
        file_sizes_map = {}

    win = Toplevel(parent) if parent else Toplevel()
    win.title("Report — File Size Analysis")
    win.geometry("900x640")
    win.minsize(700, 420)
    try:
        win.configure(bg=th["bg"])
    except Exception:
        pass

    # --- Top controls ---
    top = Frame(win, bg=th["bg"])
    top.pack(fill="x", padx=10, pady=(8,6))

    tk.Label(top, text="Filter:", bg=th["bg"], fg=th["fg"]).pack(side="left")
    filter_var = tk.StringVar(value="All")
    filter_names = list(filters.keys()) if isinstance(filters, dict) and filters else ["All"]
    filter_cb = ttk.Combobox(top, textvariable=filter_var, values=filter_names, state="readonly", width=14)
    filter_cb.pack(side="left", padx=(6,10))

    tk.Label(top, text="Chart:", bg=th["bg"], fg=th["fg"]).pack(side="left")
    chart_var = tk.StringVar(value="Pie")
    chart_cb = ttk.Combobox(top, textvariable=chart_var, values=("Pie", "Bar"), state="readonly", width=8)
    chart_cb.pack(side="left", padx=(6,10))

    btn_refresh = tk.Button(top, text="Refresh", bg=th["button_bg"], fg=th["button_fg"])
    btn_refresh.pack(side="right", padx=(6,0))

    # --- Main content: chart area + right-side top items ---
    content = Frame(win, bg=th["bg"])
    content.pack(fill="both", expand=True, padx=10, pady=6)

    chart_frame = Frame(content, bg=th["bg"])
    chart_frame.pack(side=LEFT, fill=BOTH, expand=True)

    right_frame = Frame(content, width=220, bg=th["bg"])
    right_frame.pack(side=RIGHT, fill="y", padx=(8,0))

    # Legend / Top items title and listbox
    tk.Label(right_frame, text="Top items", bg=th["bg"], fg=th["fg"]).pack(anchor="ne", pady=(2,6))
    lb_frame = Frame(right_frame, bg=th["bg"])
    lb_frame.pack(fill="both", expand=True)
    listbox = Listbox(lb_frame, bg="white", fg="#111", exportselection=False)
    listbox.pack(side=LEFT, fill=BOTH, expand=True)
    vs = Scrollbar(lb_frame, orient=VERTICAL, command=listbox.yview)
    vs.pack(side=RIGHT, fill=Y)
    listbox.config(yscrollcommand=vs.set)

    status = tk.Label(win, text="", bg=th["bg"], fg=th["fg"])
    status.pack(fill="x", padx=10, pady=(0,6))

    # Canvas holder reference
    canvas_holder = {"canvas": None, "tk_widget": None}

    def build_dataset_for_filter(filter_name):
        """
        Returns (labels, sizes, ordered_items) after applying requested filter.
        ordered_items is list of tuples (path, size) sorted desc.
        """
        ext_filter = None
        if isinstance(filters, dict):
            ext_filter = filters.get(filter_name)
        # normalize ext_filter: None => accept all; tuple of exts like (".pdf",)
        selected = []
        for p, s in file_sizes_map.items():
            if ext_filter is None:
                selected.append((p, s))
            else:
                # ext_filter might be empty tuple for "Others" in your mapping; treat as always false
                if not ext_filter:
                    # if you want "Others" semantics handled elsewhere, keep consistent with GUI caller
                    continue
                # compare lower-case suffix
                ext = os.path.splitext(p)[1].lower()
                if ext in tuple(e.lower() for e in ext_filter):
                    selected.append((p, s))
        ordered = sorted(selected, key=lambda x: x[1] or 0, reverse=True)
        labels = [os.path.basename(p) for p, _ in ordered]
        sizes = [s for _, s in ordered]
        return labels, sizes, ordered

    def draw_chart():
        # clear old canvas
        if canvas_holder["tk_widget"] is not None:
            try:
                canvas_holder["tk_widget"].pack_forget()
                canvas_holder["tk_widget"].destroy()
            except Exception:
                pass
            canvas_holder["canvas"] = None
            canvas_holder["tk_widget"] = None

        # gather data for filter
        name = filter_var.get()
        labels, sizes, ordered = build_dataset_for_filter(name)

        # fallback if nothing selected (show message)
        if not labels or sum([float(x or 0) for x in sizes]) == 0:
            fig = Figure(figsize=(8, 6), dpi=110)
            fig.patch.set_facecolor(th["bg"])
            ax = fig.add_subplot(111)
            ax.set_facecolor(th["bg"])
            ax.text(0.5, 0.5, "No data", ha="center", va="center", color=th["fg"], fontsize=14)
            canvas = FigureCanvasTkAgg(fig, master=chart_frame)
            canvas.draw()
            widget = canvas.get_tk_widget()
            widget.pack(fill="both", expand=True)
            canvas_holder["canvas"] = canvas
            canvas_holder["tk_widget"] = widget
            listbox.delete(0, tk.END)
            status.config(text="No items for the selected filter.")
            return

        # use top N with Others aggregated
        N = 10
        top = ordered[:N]
        others = ordered[N:]
        pie_labels = [os.path.basename(p) for p, _ in top]
        pie_sizes = [s for _, s in top]
        if others:
            pie_labels.append("Other")
            pie_sizes.append(sum(s for _, s in others))

        # create fig and axes using theme
        fig = Figure(figsize=(8, 6), dpi=110)
        fig.patch.set_facecolor(th["bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(th["bg"])

        chart_type = chart_var.get()
        if chart_type == "Pie":
            colors = plt.cm.tab20.colors[:len(pie_sizes)]
            wedges, texts = ax.pie(
                pie_sizes,
                startangle=90,
                colors=colors,
                textprops=dict(color=th["fg"], fontsize=9),
                wedgeprops=dict(edgecolor=th["bg"]),
                radius=0.85
            )
            ax.axis("equal")

            # place percentage labels outside
            total = float(sum(pie_sizes))
            for i, w in enumerate(wedges):
                ang = (w.theta2 - w.theta1) / 2.0 + w.theta1
                x = np.cos(np.deg2rad(ang))
                y = np.sin(np.deg2rad(ang))
                x_text = 1.05 * x
                y_text = 1.05 * y
                pct = 100.0 * pie_sizes[i] / total if total else 0.0
                ax.text(x_text, y_text, f"{pct:.1f}%", ha="center", va="center",
                        fontsize=9, color=th["fg"],
                        rotation=ang if abs(x) < 0.5 else 0,
                        rotation_mode='anchor')
            # draw legend box to the right inside Matplotlib (so layout is identical to examples)
            ax.legend(wedges, pie_labels, title="Files", loc="center left", bbox_to_anchor=(1.02, 0.5),
                      fontsize=10, title_fontsize=11, frameon=True, facecolor=th["bg"], edgecolor="#aaa", labelcolor=th["fg"])
        else:
            # Bar chart: show top files as bars
            # We'll show top N items (no "Other" aggregated)
            bar_labels = [os.path.basename(p) for p, _ in top]
            bar_values = [s for _, s in top]
            x = np.arange(len(bar_labels))
            bars = ax.bar(x, bar_values)
            ax.set_xticks(x)
            ax.set_xticklabels(bar_labels, rotation=30, ha='right', fontsize=9, color=th["fg"])
            ax.set_ylabel("Bytes", color=th["fg"])
            ax.tick_params(axis='y', labelcolor=th["fg"])
            # format y ticks using human_readable_size for readability
            try:
                max_v = max(bar_values) if bar_values else 0
                ticks = [0, max_v / 2.0, max_v] if max_v > 0 else [0]
                ax.set_yticks(ticks)
                ax.set_yticklabels([human_readable_size(t) for t in ticks], color=th["fg"])
            except Exception:
                pass
            # annotate bars
            for rect, val in zip(bars, bar_values):
                ax.text(rect.get_x() + rect.get_width() / 2.0, val + max(max(bar_values)*0.01, 1),
                        human_readable_size(val), ha='center', va='bottom', fontsize=9, color=th["fg"])

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=chart_frame)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.pack(fill="both", expand=True)
        canvas_holder["canvas"] = canvas
        canvas_holder["tk_widget"] = widget

        # populate right-hand listbox with top items
        listbox.delete(0, tk.END)
        # show human-friendly size + basename
        for p, s in ordered[:200]:   # limit to avoid insane lists; scrollbar present
            listbox.insert(tk.END, f"{human_readable_size(s)}  {os.path.basename(p)}")
        status.config(text=f"{len(ordered)} item(s) matched")

    # initial draw
    draw_chart()

    # bind controls
    def on_refresh():
        # refresh underlying data if caller updated analysis_results externally.
        # We re-read file_sizes_map from outer stats reference.
        nonlocal file_sizes_map
        if isinstance(analysis_results, dict):
            file_sizes_map = (analysis_results.get("file_sizes", {}) or {})
        elif isinstance(analysis_results, list):
            # repopulate map from scan list
            try:
                new_map = {}
                for item in analysis_results:
                    p = item.get("Path") or item.get("path") or None
                    if not p:
                        continue
                    size = item.get("Size")
                    try:
                        size = int(size)
                    except Exception:
                        size = 0
                    new_map[p] = size
                file_sizes_map = new_map
            except Exception:
                file_sizes_map = {}
        draw_chart()

    btn_refresh.config(command=on_refresh)
    filter_cb.bind("<<ComboboxSelected>>", lambda e: draw_chart())
    chart_cb.bind("<<ComboboxSelected>>", lambda e: draw_chart())

    # allow resizing redraw so Matplotlib fits new size
    def on_resize(event):
        # keep existing canvas, but redraw to adapt layout
        try:
            draw_chart()
        except Exception:
            pass

    chart_frame.bind("<Configure>", lambda e: None)  # avoid aggressive redraws on every pixel change

    # return window (caller can keep reference)
    return win
