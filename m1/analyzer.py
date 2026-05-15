# analyzer.py
import os
import hashlib
from collections import defaultdict

def compute_file_hash(path, chunk_size=65536):
    """
    Compute SHA1 hash of a file.
    Returns None if file cannot be read.
    """
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(chunk_size), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def analyze_files(files, compute_hashes_for_duplicates=False, progress_callback=None):
    """
    Analyze a list of file/folder dicts.

    files: list of dicts with keys:
        - Name, Path, Type ('file'/'folder'), Size (int or str), Created, Modified, Extension
    compute_hashes_for_duplicates: compute SHA1 hashes to detect duplicates
    progress_callback: function(percent:int, message:str)

    Returns dict:
        - total_size: int
        - file_sizes: {path: int}
        - duplicate_groups: [{"hash": str, "paths": [...], "size": int}]
        - empty_folders: list of folder paths
    """
    total_size = 0
    file_sizes = {}
    duplicates = defaultdict(list)
    empty_folders = []

    for idx, f in enumerate(files, start=1):
        if progress_callback:
            pct = int(idx * 100 / max(1, len(files)))
            progress_callback(pct, f"Analyzing {f.get('Name','')}...")

        typ = f.get('Type', '').lower()
        path = f.get('Path', '')

        if typ == 'file':
            sz = f.get('Size', 0)
            try:
                sz = int(sz)
            except Exception:
                sz = 0
            total_size += sz
            file_sizes[path] = sz

            if compute_hashes_for_duplicates:
                h = compute_file_hash(path)
                if h:
                    duplicates[h].append(path)

        elif typ == 'folder':
            # check if empty: no other path starts with folder + os.sep
            if not any(c.get('Path','').startswith(path + os.sep) for c in files):
                empty_folders.append(path)

    # Prepare duplicate groups
    duplicate_groups = []
    if compute_hashes_for_duplicates:
        for h, paths in duplicates.items():
            if len(paths) > 1:
                duplicate_groups.append({
                    "hash": h,
                    "paths": paths,
                    "size": file_sizes.get(paths[0], 0)
                })

    if progress_callback:
        progress_callback(100, "Analysis complete.")

    return {
        "total_size": total_size,
        "file_sizes": file_sizes,
        "duplicate_groups": duplicate_groups,
        "empty_folders": empty_folders
    }
