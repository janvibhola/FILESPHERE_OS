# Open.py
import os
import platform
import subprocess
from tkinter import messagebox

def open_file(path):
    """Open a file using the system's default application."""
    try:
        if not os.path.exists(path):
            messagebox.showerror("Open File Error", f"File does not exist:\n{path}")
            return

        if platform.system() == "Windows":
            os.startfile(path)
        elif platform.system() == "Darwin":  # macOS
            subprocess.run(["open", path])
        else:  # Linux and others
            subprocess.run(["xdg-open", path])
    except Exception as e:
        messagebox.showerror("Open File Error", f"Could not open file:\n{path}\n\n{str(e)}")
