"""
recyclebin.py -- improved Windows restore handling + cross-platform move-to-trash.

Functions:
- move_to_trash(path)
- list_trash_items()
- restore_from_trash(item)
- permanently_delete_from_trash(item)
- show_recycle_window(parent=None, current_theme=None)

Notes:
- On Windows the restore logic uses pywin32 when available (recommended).
- If pywin32 is not installed programmatic restore is not possible; the UI will open the OS Recycle Bin.
- Permanent delete attempts to remove the trashed/moved file (or invoke a COM "delete" verb when available).
"""
from pathlib import Path
import os
import platform
import shutil
import time
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, Menu

PLATFORM = platform.system().lower()

# try send2trash for safe native move-to-trash
try:
    from send2trash import send2trash
    _HAVE_SEND2TRASH = True
except Exception:
    send2trash = None
    _HAVE_SEND2TRASH = False

# try pywin32 COM for Windows Recycle listing/restore
_WIN_COM_AVAILABLE = False
if PLATFORM == "windows":
    try:
        import pythoncom  # ensure pywin32 present
        import win32com.client as win32com_client
        _WIN_COM_AVAILABLE = True
    except Exception:
        _WIN_COM_AVAILABLE = False

# ---------- Trash / Recycle helpers ----------

def _mac_trash_path():
    p = Path.home() / ".Trash"
    p.mkdir(parents=True, exist_ok=True)
    return p

def _xdg_trash_paths():
    home = Path.home()
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        base = Path(xdg) / "Trash"
    else:
        base = home / ".local" / "share" / "Trash"
    files = base / "files"
    info = base / "info"
    files.mkdir(parents=True, exist_ok=True)
    info.mkdir(parents=True, exist_ok=True)
    return files, info

def move_to_trash(path):
    """
    Move file/folder to system Trash/Recycle Bin.
    Raises FileNotFoundError if path doesn't exist.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(path))
    # prefer send2trash if available
    if _HAVE_SEND2TRASH:
        send2trash(str(p))
        return True

    # Windows fallback: use SHFileOperationW via ctypes if send2trash missing
    if PLATFORM == "windows":
        try:
            import ctypes, ctypes.wintypes
            FO_DELETE = 3
            FOF_ALLOWUNDO = 0x40
            FOF_NOCONFIRMATION = 0x10
            from ctypes import byref
            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.wintypes.HWND),
                    ("wFunc", ctypes.c_uint),
                    ("pFrom", ctypes.c_wchar_p),
                    ("pTo", ctypes.c_wchar_p),
                    ("fFlags", ctypes.c_uint16),
                    ("fAnyOperationsAborted", ctypes.c_bool),
                    ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", ctypes.c_wchar_p),
                ]
            shf = SHFILEOPSTRUCTW()
            shf.hwnd = 0
            shf.wFunc = FO_DELETE
            p_from = str(p) + "\0\0"
            shf.pFrom = ctypes.c_wchar_p(p_from)
            shf.pTo = None
            shf.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION
            shell32 = ctypes.windll.shell32
            res = shell32.SHFileOperationW(byref(shf))
            if res != 0:
                raise OSError("SHFileOperationW failed")
            return True
        except Exception:
            # fallback local recycle (last resort)
            recycle_local = Path.cwd() / ".filesphere_recycle"
            recycle_local.mkdir(exist_ok=True)
            target = recycle_local / (p.name + f".{int(time.time())}")
            shutil.move(str(p), str(target))
            return True

    # macOS fallback: move to ~/.Trash
    if PLATFORM == "darwin":
        t = _mac_trash_path()
        target = t / p.name
        if target.exists():
            target = t / (p.name + f".{int(time.time())}")
        shutil.move(str(p), str(target))
        return True

    # Linux/FreeDesktop: implement spec
    files_dir, info_dir = _xdg_trash_paths()
    target = files_dir / p.name
    if target.exists():
        target = files_dir / (p.name + f".{int(time.time())}")
    shutil.move(str(p), str(target))
    deletion_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    orig_path = str(p.resolve())
    info_path = info_dir / (target.name + ".trashinfo")
    content = "[Trash Info]\nPath=%s\nDeletionDate=%s\n" % (orig_path, deletion_iso)
    with open(info_path, "w", encoding="utf-8") as f:
        f.write(content)
    return True

# ---------- Windows: list & restore via Shell COM ----------

def _list_windows_recycle():
    """
    Returns list of dicts representing items in Windows Recycle Bin.
    Each dict includes:
      - name
      - orig_path
      - deleted
      - type
      - size
      - com_item (shell COM object) - for restore attempts
    """
    if not _WIN_COM_AVAILABLE:
        return None
    shell = win32com_client.Dispatch("Shell.Application")
    try:
        recycle = shell.NameSpace("shell:RecycleBinFolder")
    except Exception:
        try:
            recycle = shell.NameSpace(10)
        except Exception:
            return None
    items = []
    try:
        all_items = list(recycle.Items())
    except Exception:
        all_items = []
    for it in all_items:
        try:
            name = recycle.GetDetailsOf(it, 0) or getattr(it, "Name", "") or ""
            orig = recycle.GetDetailsOf(it, 1) or getattr(it, "Path", "") or ""
            deleted = recycle.GetDetailsOf(it, 2) or ""
            typ = recycle.GetDetailsOf(it, 3) or ""
            size = recycle.GetDetailsOf(it, 4) or ""
            items.append({
                "name": name,
                "orig_path": orig,
                "deleted": deleted,
                "type": typ,
                "size": size,
                "com_item": it
            })
        except Exception:
            continue
    return items

def _invoke_restore_on_com_item(com_item):
    """
    Try to invoke restore on a COM shell item.
    Returns True if we believe it succeeded.
    """
    try:
        # Try common RESTORE action
        try:
            com_item.InvokeVerb("RESTORE")
            return True
        except Exception:
            pass

        # Try iterating verbs and invoking one with 'restore' in name (case-insensitive)
        try:
            verbs = com_item.Verbs()
            for i in range(verbs.Count):
                v = verbs.Item(i)
                vname = str(v.Name)
                if "restore" in vname.lower() or "undelete" in vname.lower():
                    try:
                        v.DoIt()
                        return True
                    except Exception:
                        continue
        except Exception:
            pass

        # As last attempt: call InvokeVerb with the localized name 'R&estore'
        try:
            com_item.InvokeVerb("R&estore")
            return True
        except Exception:
            pass

    except Exception:
        pass
    return False

def _force_windows_recycle_refresh():
    """
    Attempt to force the Shell to refresh its view of the Recycle Bin.
    """
    if PLATFORM != "windows" or not _WIN_COM_AVAILABLE:
        return
    try:
        shell = win32com_client.Dispatch("Shell.Application")
        _ = shell.NameSpace("shell:RecycleBinFolder").Items().Count
    except Exception:
        pass

# ---------- FreeDesktop/macOS listing & restore ----------

def _list_linux_trash():
    files_dir, info_dir = _xdg_trash_paths()
    items = []
    for info_file in info_dir.glob("*.trashinfo"):
        try:
            name = info_file.stem
            with open(info_file, "r", encoding="utf-8") as f:
                txt = f.read()
            orig = ""
            dt = ""
            for line in txt.splitlines():
                if line.startswith("Path="):
                    orig = line[len("Path="):]
                if line.startswith("DeletionDate="):
                    dt = line[len("DeletionDate="):]
            moved = files_dir / name
            size = _safe_size(moved)
            items.append({
                "name": name,
                "moved": str(moved),
                "orig_path": orig,
                "deleted": dt,
                "size": size,
                "info_path": str(info_file)
            })
        except Exception:
            continue
    items.sort(key=lambda x: x.get("deleted",""), reverse=True)
    return items

def _list_macos_trash():
    t = _mac_trash_path()
    items = []
    for child in t.iterdir():
        try:
            size = _safe_size(child)
            items.append({
                "name": child.name,
                "moved": str(child),
                "orig_path": "(unknown)",
                "deleted": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(child.stat().st_mtime)),
                "size": size
            })
        except Exception:
            continue
    items.sort(key=lambda x: x.get("deleted",""), reverse=True)
    return items

def _safe_size(p):
    try:
        p = Path(p)
        if p.is_file():
            return p.stat().st_size
        total = 0
        for root, dirs, files in os.walk(p):
            for f in files:
                try:
                    total += (Path(root) / f).stat().st_size
                except Exception:
                    pass
        return total
    except Exception:
        return 0

# unified listing
def list_trash_items():
    if PLATFORM == "windows":
        return _list_windows_recycle()
    elif PLATFORM == "darwin":
        return _list_macos_trash()
    else:
        return _list_linux_trash()

def restore_from_trash(item, timeout_seconds=6):
    """
    Restore an item (dict from list_trash_items()).
    Returns True on success, False on failure.
    On Windows tries several COM approaches and then verifies removal / file presence.
    """
    if PLATFORM == "windows":
        if not _WIN_COM_AVAILABLE:
            # programmatic restore not available
            return False
        com_item = item.get("com_item")
        if not com_item:
            return False

        # Try to invoke restore
        ok = _invoke_restore_on_com_item(com_item)
        _force_windows_recycle_refresh()
        start = time.time()
        orig = item.get("orig_path") or ""
        # poll for disappearance / file existence
        while time.time() - start < timeout_seconds:
            time.sleep(0.6)
            _force_windows_recycle_refresh()
            try:
                items = _list_windows_recycle() or []
                still_present = False
                for it in items:
                    if str(it.get("name","")).strip() == str(item.get("name","")).strip() and (not orig or str(it.get("orig_path","")).strip() == str(orig).strip()):
                        still_present = True
                        break
                if not still_present:
                    # likely restored
                    return True
            except Exception:
                pass
            try:
                # check common fallbacks: original path may be a folder or a file path
                if orig:
                    # orig could be like "C:\path\to\folder" or "C:\path\to\folder\file.ext"
                    candidate1 = Path(orig) / item.get("name", "")
                    cand2 = Path(item.get("orig_path") or "")
                    if candidate1.exists() or cand2.exists():
                        return True
            except Exception:
                pass
        # failed to confirm
        return False

    # macOS / Linux restore paths
    if PLATFORM == "darwin":
        moved = Path(item.get("moved"))
        orig = Path(item.get("orig_path") or moved.name)
        orig.parent.mkdir(parents=True, exist_ok=True)
        dest = orig
        if dest.exists():
            dest = dest.with_name(dest.name + ".restored")
        shutil.move(str(moved), str(dest))
        return True

    # linux
    moved = Path(item.get("moved"))
    info_path = Path(item.get("info_path"))
    orig = item.get("orig_path")
    if not orig:
        raise FileNotFoundError("Original path unknown.")
    orig_path = Path(orig)
    orig_path.parent.mkdir(parents=True, exist_ok=True)
    dest = orig_path
    if dest.exists():
        dest = dest.with_name(dest.name + ".restored")
    shutil.move(str(moved), str(dest))
    # remove info file
    try:
        if info_path.exists():
            info_path.unlink()
    except Exception:
        pass
    return True

def permanently_delete_from_trash(item):
    """
    Permanently delete the chosen trash item.
    Returns True on success, False on failure (raises only for unexpected fatal errors).
    For Windows attempts COM delete verbs; fallback deletes the moved file if path present.
    For Linux/mac removes the moved file and its .trashinfo.
    """
    # Windows: try COM verb 'delete' or verbs containing 'delete' / 'permanent'
    if PLATFORM == "windows":
        # prefer COM
        if _WIN_COM_AVAILABLE and item.get("com_item"):
            com_item = item.get("com_item")
            try:
                # try standard delete verb
                try:
                    com_item.InvokeVerb("DELETE")
                    _force_windows_recycle_refresh()
                    return True
                except Exception:
                    pass
                # try iterating verbs and invoking one with 'delete' in name
                try:
                    verbs = com_item.Verbs()
                    for i in range(verbs.Count):
                        v = verbs.Item(i)
                        vname = str(v.Name).lower()
                        if "delete" in vname or "perman" in vname:
                            try:
                                v.DoIt()
                                _force_windows_recycle_refresh()
                                return True
                            except Exception:
                                continue
                except Exception:
                    pass
            except Exception:
                pass
        # fallback: nothing exposed; inform caller that we cannot programmatically permanently delete via COM
        # but we can open OS recycle UI and ask user to delete manually
        return False

    # macOS / linux: delete the moved file and associated info file if present
    if PLATFORM == "darwin":
        moved = Path(item.get("moved") or "")
        try:
            if moved.exists():
                if moved.is_dir():
                    shutil.rmtree(moved)
                else:
                    moved.unlink()
            return True
        except Exception:
            return False

    # linux
    moved = Path(item.get("moved") or "")
    info_path = Path(item.get("info_path") or "")
    try:
        if moved.exists():
            if moved.is_dir():
                shutil.rmtree(moved)
            else:
                moved.unlink()
        if info_path.exists():
            info_path.unlink()
        return True
    except Exception:
        return False

# ---------- GUI window implementation ----------

def show_recycle_window(parent=None, current_theme=None):
    """
    Show Recycle/Trash manager window.
    On Windows lists Recycle Bin items and (if pywin32 present) attempts restore.
    """
    DEFAULT = {
        "bg": "#fffaf0", "fg": "#222",
        "tree_bg": "#fffaf0", "tree_fg": "#222",
        "accent": "#f5deb3",
        "button_bg": "#d1a06c", "button_fg": "#000",
        "select_bg": "#e5c79a", "select_fg": "#000"
    }
    th = DEFAULT.copy()
    if isinstance(current_theme, dict):
        th.update(current_theme)

    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title("Recycle / Trash")
    win.geometry("920x520")
    try:
        win.configure(bg=th["bg"])
    except Exception:
        pass

    top = tk.Frame(win, bg=th["bg"]); top.pack(fill="x", padx=8, pady=6)
    tk.Label(top, text="Filter:", bg=th["bg"], fg=th["fg"]).pack(side="left")
    filter_var = tk.StringVar(value="All")
    filter_cb = ttk.Combobox(top, textvariable=filter_var, values=("All", "Files", "Folders"), state="readonly", width=12)
    filter_cb.pack(side="left", padx=(6,8))
    search_var = tk.StringVar()
    se = tk.Entry(top, textvariable=search_var); se.pack(side="left", fill="x", expand=True, padx=(4,8))
    btn_open_os = tk.Button(top, text="Open OS Recycle UI", command=lambda: _open_os_recycle(th), bg=th["button_bg"], fg=th["button_fg"])
    btn_open_os.pack(side="right", padx=(6,0))
    btn_refresh = tk.Button(top, text="Refresh", command=lambda: _refresh(), bg=th["button_bg"], fg=th["button_fg"])
    btn_refresh.pack(side="right", padx=(6,6))

    cols = ("name", "type", "orig", "size", "deleted")
    tree = ttk.Treeview(win, columns=cols, show="headings", selectmode="extended")
    tree.heading("name", text="Name"); tree.column("name", width=260)
    tree.heading("type", text="Type"); tree.column("type", width=80, anchor="center")
    tree.heading("orig", text="Original Path"); tree.column("orig", width=360)
    tree.heading("size", text="Size"); tree.column("size", width=90, anchor="e")
    tree.heading("deleted", text="Deleted Time"); tree.column("deleted", width=120)
    tree.pack(fill="both", expand=True, padx=8, pady=6)

    bottom = tk.Frame(win, bg=th["bg"]); bottom.pack(fill="x", padx=8, pady=(2,8))
    restore_btn = tk.Button(bottom, text="Restore Selected", command=lambda: _restore_selected(), bg=th["button_bg"], fg=th["button_fg"])
    restore_btn.pack(side="left", padx=6)
    delete_perm_btn = tk.Button(bottom, text="Delete Permanently", command=lambda: _delete_selected_permanently(), bg=th["button_bg"], fg=th["button_fg"])
    delete_perm_btn.pack(side="left", padx=6)
    open_btn = tk.Button(bottom, text="Open in OS Recycle UI", command=lambda: _open_os_recycle(th), bg=th["button_bg"], fg=th["button_fg"])
    open_btn.pack(side="right", padx=6)

    status = tk.Label(win, text="", bg=th["bg"], fg=th["fg"]); status.pack(fill="x", padx=8, pady=(0,6))

    # cache: mapping iid -> item
    _cache = {}

    def _open_os_recycle(thm):
        try:
            if PLATFORM == "windows":
                try:
                    subprocess.run(["explorer", "shell:RecycleBinFolder"], check=False)
                except Exception:
                    try:
                        os.startfile("shell:RecycleBinFolder")
                    except Exception:
                        messagebox.showinfo("Open Recycle Bin", "Could not open Windows Recycle Bin programmatically.")
            elif PLATFORM == "darwin":
                t = _mac_trash_path()
                subprocess.run(["open", str(t)], check=False)
            else:
                files_dir, _ = _xdg_trash_paths()
                subprocess.run(["xdg-open", str(files_dir)], check=False)
        except Exception as e:
            messagebox.showwarning("Open", f"Failed to open OS Recycle UI: {e}")

    def _human_size(n):
        try:
            n = int(n or 0)
        except Exception:
            return str(n)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024.0:
                return f"{n:.1f} {unit}"
            n /= 1024.0
        return f"{n:.1f} PB"

    def _refresh():
        tree.delete(*tree.get_children())
        _cache.clear()
        items = list_trash_items()
        if items is None:
            status.config(text="Listing not available (pywin32 missing on Windows). Use 'Open OS Recycle UI'.")
            return
        q = (search_var.get() or "").lower()
        mode = filter_var.get()
        count = 0
        for it in items:
            name = it.get("name") or ""
            orig = it.get("orig_path") or it.get("moved") or ""
            typ = it.get("type") or ("Folder" if str(it.get("moved","")).endswith(os.sep) else "File")
            deleted = it.get("deleted") or ""
            size = it.get("size") or ""
            if mode == "Files" and typ.lower().startswith("folder"): continue
            if mode == "Folders" and not typ.lower().startswith("folder"): continue
            if q and q not in name.lower() and q not in orig.lower():
                continue
            iid = tree.insert("", "end", values=(name, typ, orig, _human_size(size), deleted))
            _cache[iid] = it
            count += 1
        status.config(text=f"{count} item(s) listed ({'Windows' if PLATFORM=='windows' else 'OS'} ).")

    def _get_selected_items():
        sels = tree.selection()
        chosen = []
        for s in sels:
            it = _cache.get(s)
            if it is not None:
                chosen.append(it)
        return chosen

    def _restore_selected():
        chosen = _get_selected_items()
        if not chosen:
            messagebox.showinfo("Select", "Select item(s) to restore.")
            return
        if PLATFORM == "windows" and not _WIN_COM_AVAILABLE:
            messagebox.showinfo("Restore", "Programmatic restore on Windows requires pywin32. Opening OS Recycle UI instead.")
            _open_os_recycle(th)
            return
        failed = []
        restored_count = 0
        for it in chosen:
            try:
                ok = restore_from_trash(it)
                if ok:
                    restored_count += 1
                else:
                    failed.append((it, "Could not confirm restore"))
            except Exception as e:
                failed.append((it, str(e)))
        _refresh()
        if restored_count:
            messagebox.showinfo("Restored", f"Restored {restored_count} item(s).")
        if failed:
            messagebox.showwarning("Some failed", "Some items could not be restored programmatically. Use 'Open in OS Recycle UI' to restore manually.")

    def _delete_selected_permanently():
        chosen = _get_selected_items()
        if not chosen:
            messagebox.showinfo("Select", "Select item(s) to delete permanently.")
            return
        if not messagebox.askyesno("Confirm", f"Permanently delete {len(chosen)} item(s)? This cannot be undone."):
            return
        failed = []
        deleted_count = 0
        for it in chosen:
            try:
                ok = permanently_delete_from_trash(it)
                if ok:
                    deleted_count += 1
                else:
                    # If Windows COM not available or could not execute COM delete, fallback to opening OS UI to let user delete manually
                    if PLATFORM == "windows" and not _WIN_COM_AVAILABLE:
                        failed.append((it, "pywin32 missing; cannot permanently delete programmatically on Windows."))
                    else:
                        failed.append((it, "Could not delete"))
            except Exception as e:
                failed.append((it, str(e)))
        _refresh()
        if deleted_count:
            messagebox.showinfo("Deleted", f"Permanently deleted {deleted_count} item(s).")
        if failed:
            messagebox.showwarning("Some failed", "Some items could not be permanently deleted programmatically. Use 'Open in OS Recycle UI' to manage them.")

    # initial populate
    _refresh()

    def _on_right(event):
        iid = tree.identify_row(event.y)
        if not iid:
            return
        tree.selection_set(iid)
        menu = Menu(win, tearoff=0)
        menu.add_command(label="Restore", command=_restore_selected)
        menu.add_command(label="Delete Permanently", command=_delete_selected_permanently)
        menu.add_command(label="Open in OS Recycle UI", command=lambda: _open_os_recycle(th))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    tree.bind("<Button-3>", _on_right)
    return win
