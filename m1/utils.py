import math
from datetime import datetime

def human_readable_size(size):
    """Backward-compatible small helper — uses bytes input (int or str)."""
    try:
        size = int(size)
    except Exception:
        return "0 B"
    for unit in ['B','KB','MB','GB','TB']:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"

def human_size(nbytes: int) -> str:
    """Shorter format used in some parts (keeps one decimal)."""
    if nbytes is None or nbytes == 0:
        return "0.0 B"
    suffixes = ['B','KB','MB','GB','TB']
    i = int(math.floor(math.log(max(nbytes,1),1024)))
    i = min(i, len(suffixes)-1)
    p = math.pow(1024, i)
    s = round(nbytes / p, 1)
    return f"{s} {suffixes[i]}"

def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

