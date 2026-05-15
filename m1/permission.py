"""
permission.py
Basic, safe permission viewer + minimal editor for your FileSphere project.
- Provides show_permission_window(parent, path, current_theme)
- Unix: view + simple Owner/Group/Others checkboxes labelled in plain language -> Preview/Save/Undo (uses os.chmod)
- Windows: view icacls output and a single simple helper button to "Give Myself Access" (requires Administrator).

This version replaces technical terms with user-friendly labels: "Allow Opening", "Allow Viewing", "Allow Editing", "Allow Running".
Keep this file minimal and conservative — view + safe chmod.
"""

import os
import sys
import stat
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


def _is_windows():
    return sys.platform.startswith("win")


def _run_icacls(path):
    try:
        out = subprocess.check_output(["icacls", str(path)], stderr=subprocess.STDOUT, text=True, shell=False)
        return out
    except subprocess.CalledProcessError as e:
        return getattr(e, 'output', str(e))
    except Exception as e:
        return str(e)


def _whoami():
    try:
        if _is_windows():
            out = subprocess.check_output(["whoami"], text=True).strip()
            return out
        else:
            return os.getlogin()
    except Exception:
        try:
            return os.environ.get('USER') or os.environ.get('USERNAME') or ''
        except Exception:
            return ''


def _open_containing_folder(path):
    p = Path(path)
    folder = str(p.parent if p.is_file() else p)
    try:
        if _is_windows():
            if p.is_file():
                subprocess.Popen(["explorer", "/select,", str(p)])
            else:
                os.startfile(folder)
        elif sys.platform == 'darwin':
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
    except Exception:
        try:
            os.startfile(folder)
        except Exception:
            messagebox.showerror("Open folder failed", f"Could not open folder: {folder}")


def _mode_to_octal(mode_int):
    return oct(mode_int & 0o777)


def _mode_to_rwx(mode_int):
    return stat.filemode(mode_int)


def show_permission_window(parent, path=None, current_theme=None):
    """
    Friendly permission viewer + minimal editor with plain-language labels.
    Signature: show_permission_window(parent, path, current_theme)

    - If path omitted: prompt user to pick a folder.
    - Windows: show icacls output and a simple "Give Myself Access (View + Edit)" action.
    - Unix-like: show Owner/Group/Others checkboxes with plain labels and Preview/Save/Undo using os.chmod.
    """
    if not path:
        path = filedialog.askdirectory(parent=parent, title="Select folder to view permissions")
        if not path:
            return

    p = Path(path)
    if not p.exists():
        messagebox.showerror("Not found", f"Path does not exist:\n{path}", parent=parent)
        return

    win = tk.Toplevel(parent)
    win.title(f"Permissions — {path}")
    win.transient(parent)
    try:
        win.grab_set()
    except Exception:
        pass

    # try apply theme background if provided
    bg = None; fg = None
    try:
        if current_theme:
            bg = current_theme.get('bg')
            fg = current_theme.get('fg')
            if bg:
                win.configure(bg=bg)
    except Exception:
        bg = None

    # Header summary (simple)
    header = tk.Frame(win, bg=bg)
    header.pack(fill='x', padx=8, pady=8)

    info_lines = []
    try:
        st = p.stat()
        info_lines.append(f"Exists: True")
        info_lines.append(f"Type: {'Folder' if p.is_dir() else 'File'}")
        info_lines.append(f"Mode (oct): {_mode_to_octal(st.st_mode)}")
        info_lines.append(f"Perm string: {_mode_to_rwx(st.st_mode)}")
    except Exception as e:
        info_lines.append(f"Could not read details: {e}")

    lbl_title = tk.Label(header, text=f"Permissions for:  {str(p)}", anchor='w', justify='left', bg=bg, fg=fg, font=("Segoe UI", 10, 'bold'))
    lbl_title.pack(fill='x')
    lbl_info = tk.Label(header, text='\n'.join(info_lines), anchor='w', justify='left', bg=bg, fg=fg)
    lbl_info.pack(fill='x', pady=(4,6))

    # Tree and raw output
    tree_frame = tk.Frame(win, bg=bg)
    tree_frame.pack(fill='both', expand=False, padx=8, pady=(2,6))

    cols = ('who', 'what')
    tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=6)
    tree.heading('who', text='Who can access')
    tree.heading('what', text='What they are allowed to do')
    tree.column('who', width=260, anchor='w')
    tree.column('what', width=700, anchor='w')
    tree.pack(fill='both', expand=True)

    raw_frame = tk.Frame(win)
    raw_frame.pack(fill='both', expand=False, padx=8, pady=(4,6))
    raw_box = tk.Text(raw_frame, height=8, wrap='none')
    raw_box.pack(side='left', fill='both', expand=True)
    sb = tk.Scrollbar(raw_frame, orient='vertical', command=raw_box.yview)
    sb.pack(side='right', fill='y')
    raw_box.config(yscrollcommand=sb.set)

    # Buttons
    btn_frame = tk.Frame(win, bg=bg)
    btn_frame.pack(fill='x', padx=8, pady=8)

    def export_raw():
        raw = raw_box.get('1.0', 'end').strip()
        if not raw:
            messagebox.showinfo('No data', 'No detailed information to export.', parent=win); return
        out = filedialog.asksaveasfilename(parent=win, defaultextension='.txt', filetypes=[('Text files','*.txt'),('All files','*.*')])
        if not out: return
        try:
            with open(out, 'w', encoding='utf-8') as f:
                f.write(raw)
            messagebox.showinfo('Saved', f'Exported to {out}', parent=win)
        except Exception as e:
            messagebox.showerror('Save failed', str(e), parent=win)

    def open_containing():
        _open_containing_folder(p)

    btn_open = tk.Button(btn_frame, text='Open containing folder', command=open_containing)
    btn_export = tk.Button(btn_frame, text='Export details', command=export_raw)
    btn_close = tk.Button(btn_frame, text='Close', command=lambda: win.destroy())
    btn_open.pack(side='left')
    btn_export.pack(side='left', padx=(6,0))
    btn_close.pack(side='right')

    previous_mode = None

    if _is_windows():
        # Windows: show icacls output, display simple rows and present a friendly helper
        raw = _run_icacls(p)
        raw_box.delete('1.0', 'end')
        raw_box.insert('1.0', raw)

        # populate tree with simple mapping: principal -> raw rights text
        tree.delete(*tree.get_children())
        for line in raw.splitlines():
            s = line.strip()
            if not s:
                continue
            # heuristic: split principal and rights
            if ':' in s:
                who, rest = s.split(':', 1)
                tree.insert('', 'end', values=(who.strip(), rest.strip()))
            else:
                tree.insert('', 'end', values=(s, ''))

        info_lbl = tk.Label(win, text='This shows who can access the folder. To change access you may need Administrator rights.\nUse the button below to give yourself simple View+Edit access if you have rights.', bg=bg, fg=fg, justify='left', wraplength=800)
        info_lbl.pack(fill='x', padx=8, pady=(4,6))

        def grant_current_user_simple():
            user = _whoami() or 'CURRENT_USER'
            if not messagebox.askyesno('Confirm', f"Give yourself View+Edit access on:\n{p}\n\nProceed?", parent=win):
                return
            try:
                cmd = ['icacls', str(p), '/grant', f'{user}:(R,W)']
                out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True)
                messagebox.showinfo('Success', 'Action result:\n' + out, parent=win)
                new_raw = _run_icacls(p)
                raw_box.delete('1.0', 'end'); raw_box.insert('1.0', new_raw)
                tree.delete(*tree.get_children())
                for line in new_raw.splitlines():
                    s = line.strip()
                    if not s:
                        continue
                    if ':' in s:
                        who, rest = s.split(':', 1)
                        tree.insert('', 'end', values=(who.strip(), rest.strip()))
                    else:
                        tree.insert('', 'end', values=(s, ''))
            except subprocess.CalledProcessError as e:
                messagebox.showerror('Failed', f'Operation failed:\n{getattr(e, "output", str(e))}', parent=win)
            except Exception as e:
                messagebox.showerror('Failed', str(e), parent=win)

        grant_btn = tk.Button(win, text='Give Myself Access (View + Edit) — Admin may be required', command=grant_current_user_simple)
        grant_btn.pack(padx=8, pady=(4,8), anchor='w')

        return

    else:
        # Unix-like: show simple, user-friendly checkboxes mapped to read/write/execute
        try:
            st = p.stat()
            current_mode = st.st_mode & 0o777
            previous_mode = current_mode
        except Exception:
            current_mode = None

        tree.delete(*tree.get_children())
        tree.insert('', 'end', values=('Owner', stat.filemode(st.st_mode)))
        tree.insert('', 'end', values=('Group', stat.filemode(st.st_mode)))
        tree.insert('', 'end', values=('Others', stat.filemode(st.st_mode)))

        editor = tk.Frame(win, bg=bg)
        editor.pack(fill='x', padx=8, pady=(6,8))

        # Plain-language checkbox variables
        vars = {
            'owner_open': tk.IntVar(value=1 if (current_mode & 0o400) else 0),
            'owner_view': tk.IntVar(value=1 if (current_mode & 0o400) else 0),
            'owner_edit': tk.IntVar(value=1 if (current_mode & 0o200) else 0),
            'owner_run': tk.IntVar(value=1 if (current_mode & 0o100) else 0),
            'group_open': tk.IntVar(value=1 if (current_mode & 0o040) else 0),
            'group_view': tk.IntVar(value=1 if (current_mode & 0o040) else 0),
            'group_edit': tk.IntVar(value=1 if (current_mode & 0o020) else 0),
            'group_run': tk.IntVar(value=1 if (current_mode & 0o010) else 0),
            'other_open': tk.IntVar(value=1 if (current_mode & 0o004) else 0),
            'other_view': tk.IntVar(value=1 if (current_mode & 0o004) else 0),
            'other_edit': tk.IntVar(value=1 if (current_mode & 0o002) else 0),
            'other_run': tk.IntVar(value=1 if (current_mode & 0o001) else 0),
        }

        # Layout with plain labels
        row = 0
        tk.Label(editor, text='', bg=bg).grid(row=row, column=0, padx=2)
        tk.Label(editor, text='Allow Opening', bg=bg).grid(row=row, column=1)
        tk.Label(editor, text='Allow Viewing', bg=bg).grid(row=row, column=2)
        tk.Label(editor, text='Allow Editing', bg=bg).grid(row=row, column=3)
        tk.Label(editor, text='Allow Running', bg=bg).grid(row=row, column=4)
        row += 1

        tk.Label(editor, text='Owner (You)', bg=bg).grid(row=row, column=0, sticky='w', pady=4)
        tk.Checkbutton(editor, variable=vars['owner_open'], bg=bg).grid(row=row, column=1)
        tk.Checkbutton(editor, variable=vars['owner_view'], bg=bg).grid(row=row, column=2)
        tk.Checkbutton(editor, variable=vars['owner_edit'], bg=bg).grid(row=row, column=3)
        tk.Checkbutton(editor, variable=vars['owner_run'], bg=bg).grid(row=row, column=4)
        row += 1

        tk.Label(editor, text='Group', bg=bg).grid(row=row, column=0, sticky='w', pady=4)
        tk.Checkbutton(editor, variable=vars['group_open'], bg=bg).grid(row=row, column=1)
        tk.Checkbutton(editor, variable=vars['group_view'], bg=bg).grid(row=row, column=2)
        tk.Checkbutton(editor, variable=vars['group_edit'], bg=bg).grid(row=row, column=3)
        tk.Checkbutton(editor, variable=vars['group_run'], bg=bg).grid(row=row, column=4)
        row += 1

        tk.Label(editor, text='Others', bg=bg).grid(row=row, column=0, sticky='w', pady=4)
        tk.Checkbutton(editor, variable=vars['other_open'], bg=bg).grid(row=row, column=1)
        tk.Checkbutton(editor, variable=vars['other_view'], bg=bg).grid(row=row, column=2)
        tk.Checkbutton(editor, variable=vars['other_edit'], bg=bg).grid(row=row, column=3)
        tk.Checkbutton(editor, variable=vars['other_run'], bg=bg).grid(row=row, column=4)
        row += 1

        preview_label = tk.Label(win, text='', bg=bg)
        preview_label.pack(fill='x', padx=8, pady=(4,6))

        def compute_new_mode():
            # Map plain-language boxes to traditional rwx bits
            def bits(open_flag, view_flag, edit_flag, run_flag):
                # We map: Open/View -> read bit, Edit -> write bit, Run -> execute bit
                r = 1 if (open_flag or view_flag) else 0
                w = 1 if edit_flag else 0
                x = 1 if run_flag else 0
                return (4 if r else 0) | (2 if w else 0) | (1 if x else 0)

            o = bits(vars['owner_open'].get(), vars['owner_view'].get(), vars['owner_edit'].get(), vars['owner_run'].get())
            g = bits(vars['group_open'].get(), vars['group_view'].get(), vars['group_edit'].get(), vars['group_run'].get())
            oth = bits(vars['other_open'].get(), vars['other_view'].get(), vars['other_edit'].get(), vars['other_run'].get())
            new_mode = (o << 6) | (g << 3) | oth
            return new_mode

        def on_preview():
            nm = compute_new_mode()
            preview_label.config(text=f'Show Changes: new mode {oct(nm)} ({stat.filemode(nm)})')

        def on_save():
            nonlocal previous_mode
            nm = compute_new_mode()
            if not messagebox.askyesno('Confirm', f'Save changes: apply {oct(nm)} to\n{p}\n\nProceed?', parent=win):
                return
            try:
                os.chmod(str(p), nm)
                previous_mode = nm
                st2 = p.stat()
                tree.delete(*tree.get_children())
                tree.insert('', 'end', values=('Owner', stat.filemode(st2.st_mode)))
                tree.insert('', 'end', values=('Group', stat.filemode(st2.st_mode)))
                tree.insert('', 'end', values=('Others', stat.filemode(st2.st_mode)))
                raw_box.delete('1.0', 'end'); raw_box.insert('1.0', f'Applied new mode: {oct(nm)}\n')
                messagebox.showinfo('Saved', f'Permissions updated: {oct(nm)}', parent=win)
            except PermissionError:
                messagebox.showerror('Permission denied', 'Could not change permissions. Try running the app as the owner or with elevated rights.', parent=win)
            except Exception as e:
                messagebox.showerror('Failed', str(e), parent=win)

        def on_undo():
            nonlocal previous_mode
            if previous_mode is None:
                messagebox.showinfo('Nothing to undo', 'No previous change to undo.', parent=win); return
            if not messagebox.askyesno('Undo', f'Restore previous permissions {oct(previous_mode)}?', parent=win):
                return
            try:
                os.chmod(str(p), previous_mode)
                st2 = p.stat()
                tree.delete(*tree.get_children())
                tree.insert('', 'end', values=('Owner', stat.filemode(st2.st_mode)))
                tree.insert('', 'end', values=('Group', stat.filemode(st2.st_mode)))
                tree.insert('', 'end', values=('Others', stat.filemode(st2.st_mode)))
                raw_box.delete('1.0', 'end'); raw_box.insert('1.0', f'Restored previous mode: {oct(previous_mode)}\n')
                messagebox.showinfo('Restored', 'Permissions restored.', parent=win)
            except Exception as e:
                messagebox.showerror('Restore failed', str(e), parent=win)

        controls = tk.Frame(win, bg=bg)
        controls.pack(fill='x', padx=8, pady=(4,8))
        btn_preview = tk.Button(controls, text='Show Changes Before Saving', command=on_preview)
        btn_save = tk.Button(controls, text='Save Changes', command=on_save)
        btn_undo = tk.Button(controls, text='Undo (restore previous)', command=on_undo)
        btn_preview.pack(side='left')
        btn_save.pack(side='left', padx=6)
        btn_undo.pack(side='left', padx=6)

        try:
            raw_box.delete('1.0', 'end')
            raw_box.insert('1.0', f'Current mode: {oct(current_mode)}\n{stat.filemode(st.st_mode)}\n')
        except Exception:
            pass

        return

# End of file
