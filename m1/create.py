import os
import subprocess
import platform


def create_folder(parent, name):
    full = os.path.join(parent, name)
    os.makedirs(full, exist_ok=True)
    return full


def create_file(path, kind="txt"):
    ext_map = {"txt": ".txt", "docx": ".docx", "csv": ".csv", "pdf": ".pdf"}
    path = path if path.endswith(ext_map.get(kind, "")) else path + ext_map.get(kind, "")

    # Create the file
    if kind == "txt":
        with open(path, "w", encoding="utf-8") as f:
            f.write("")
    else:
        with open(path, "wb") as f:
            pass

    # Open the file for editing
    open_file(path)

    return path


def open_file(path):
    """Open the file in the system's default editor."""
    system = platform.system()

    try:
        if system == "Windows":
            os.startfile(path)  # Opens in default app (e.g., Notepad for .txt)
        elif system == "Darwin":  # macOS
            subprocess.run(["open", path])
        else:  # Linux
            subprocess.run(["xdg-open", path])
    except Exception as e:
        print(f"Could not open file: {e}")
