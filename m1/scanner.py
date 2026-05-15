# scanner.py
import os
from tkinter import messagebox
from datetime import datetime

def format_timestamp(ts):
    """Convert timestamp (float) to human-readable string."""
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except:
        return ""

def scan_with_cpp(folder_path):
    """
    Scans a folder and returns list of dicts with:
    Name, Path, Type, Size (int bytes), Created, Modified, Extension
    """
    files = []

    try:
        # 1️⃣ First, scan all files and build folder tree
        folder_tree = {}
        for root, dirs, filenames in os.walk(folder_path):
            folder_tree[root] = {"files": [], "subfolders": dirs}
            for f in filenames:
                fp = os.path.join(root, f)
                try:
                    st = os.stat(fp)
                    size = st.st_size
                    folder_tree[root]["files"].append({
                        "Name": f,
                        "Path": fp,
                        "Type": "File",
                        "Size": size,
                        "Created": format_timestamp(st.st_ctime),
                        "Modified": format_timestamp(st.st_mtime),
                        "Extension": os.path.splitext(f)[1].lstrip(".")
                    })
                except Exception:
                    continue

        # 2️⃣ Compute folder sizes bottom-up
        folder_sizes = {}
        def compute_folder_size(path):
            total = sum(f["Size"] for f in folder_tree.get(path, {}).get("files", []))
            for sub in folder_tree.get(path, {}).get("subfolders", []):
                sub_path = os.path.join(path, sub)
                total += compute_folder_size(sub_path)
            folder_sizes[path] = total
            return total

        compute_folder_size(folder_path)

        # 3️⃣ Append files and folders to final list
        for root in folder_tree:
            # files first
            files.extend(folder_tree[root]["files"])
            # folder itself
            try:
                st = os.stat(root)
                files.append({
                    "Name": os.path.basename(root),
                    "Path": root,
                    "Type": "Folder",
                    "Size": folder_sizes.get(root, 0),
                    "Created": format_timestamp(st.st_ctime),
                    "Modified": format_timestamp(st.st_mtime),
                    "Extension": ""
                })
            except Exception:
                continue

        return files

    except Exception as e:
        messagebox.showerror("Error", f"Scanner failed:\n{e}")
        return []
