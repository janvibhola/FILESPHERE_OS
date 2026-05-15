# search.py
def search_files(files, keyword, extension=None):
    """
    Progressive substring search:
    - Case-insensitive
    - Treat everything literally, no normalization
    """
    if not keyword:  # empty keyword returns all files
        return files

    keyword = keyword.lower()
    ext = (extension or "all").lower()
    filtered = []

    for f in files:
        name = f.get('Name', '').lower()
        path = f.get('Path', '').lower()
        size = str(f.get('Size', ''))

        # Substring match anywhere in name, path, or size
        name_match = keyword in name or keyword in path or keyword in size

        # Extension filter
        ext_match = (ext == "all") or (f.get('Extension', '').lower() == ext)

        if name_match and ext_match:
            filtered.append(f)

    return filtered



