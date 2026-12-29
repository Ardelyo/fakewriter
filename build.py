"""Makes dist/FakeWriter-<cpu>.zip, which runs without Python installed.

    python -m pip install -r requirements.txt -r requirements-dev.txt
    python build.py

The result only fits computers with the same kind of processor (x64 or ARM64)."""
import platform
import shutil

import PyInstaller.__main__

PyInstaller.__main__.run([
    "main.py", "--name", "FakeWriter", "--windowed", "--noconfirm", "--clean",
    "--icon", "assets/icon.ico", "--add-data", "assets;assets", "--collect-data", "customtkinter",
])
name = f"dist/FakeWriter-{platform.machine().lower()}"
print("Built", shutil.make_archive(name, "zip", "dist", "FakeWriter"))
