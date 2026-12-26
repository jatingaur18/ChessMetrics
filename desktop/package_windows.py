"""Assemble a relocatable Windows runtime and optionally build the Tauri shell."""
import argparse
import importlib.metadata as metadata
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".run" / "workbench"
TAURI = ROOT / "desktop" / "tauri"


def make_icon():
    # A small two-colour chessboard in the Windows ICO/DIB representation.
    size = 32
    pixels = bytearray()
    for y in range(size):
        for x in range(size):
            rgb = (34, 94, 83) if (x//8 + y//8) % 2 else (230, 237, 211)
            pixels.extend((*reversed(rgb), 255))
    dib = struct.pack("<IiiHHIIiiII", 40, size, size*2, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    data = dib + pixels + bytes(size*4)
    icon = struct.pack("<HHHBBBBHHII", 0, 1, 1, size, size, 0, 0, 1, 32, len(data), 22) + data
    target = TAURI / "icons/icon.ico"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(icon)


def stage():
    if sys.platform != "win32":
        raise SystemExit("Use a Windows build host")
    assets = ROOT / "client/dist-desktop"
    if not (assets / "index.html").is_file():
        raise SystemExit("Build the client with npm run build:desktop first")
    runtime = BUILD / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    base = Path(sys.base_prefix)
    for name in ["python.exe", "pythonw.exe", "LICENSE.txt", *[p.name for p in base.glob("*.dll")]]:
        shutil.copy2(base / name, runtime / name)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "test", "tests", "idlelib", "site-packages", "ensurepip")
    shutil.copytree(base / "Lib", runtime / "Lib", ignore=ignore, dirs_exist_ok=True)
    shutil.copytree(base / "DLLs", runtime / "DLLs", dirs_exist_ok=True)
    packages = runtime / "Lib/site-packages"
    packages.mkdir(parents=True, exist_ok=True)
    # Copy only installed runtime distributions, including their metadata and licences.
    for name in ("chess", "fsrs", "typing-extensions", "flask", "blinker", "click", "colorama", "itsdangerous", "jinja2",
                 "markupsafe", "werkzeug", "requests", "charset-normalizer", "certifi", "idna", "urllib3",
                 "mongomock","pymongo","packaging","pytz","sentinels","dnspython","python-dotenv","zstandard"):
        dist = metadata.distribution(name)
        for file in dist.files or []:
            if ".." in file.parts or file.suffix == ".pyc":
                continue
            target = packages / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dist.locate_file(file), target)
    shutil.copytree(ROOT / "desktop", packages / "desktop", ignore=shutil.ignore_patterns(
        "__pycache__", "tauri", "tests", "package_windows.py"), dirs_exist_ok=True)
    shutil.copytree(ROOT/"backend", packages/"backend",ignore=shutil.ignore_patterns(
        "__pycache__","tests","scripts","*.pyc"),dirs_exist_ok=True)
    (packages/"openings").mkdir(exist_ok=True)
    shutil.copy2(ROOT/"openings/Book.bin", packages/"openings/Book.bin")
    # The service locates offline resources relative to its installed package.
    bundled_assets = packages / "client/dist-desktop"
    for previous in (bundled_assets / "assets").glob("*"):
        if previous.is_file() and not (assets / "assets" / previous.name).exists():
            previous.unlink()
    shutil.copytree(assets, bundled_assets, dirs_exist_ok=True)
    if not list((ROOT/"engines").rglob("stockfish*.exe")):
        raise SystemExit("Install the native engine with python -m backend.scripts.get_stockfish")
    shutil.copytree(ROOT / "engines", packages / "engines", dirs_exist_ok=True)
    make_icon()
    (BUILD / "ChessMetrics.cmd").write_text('@echo off\r\n"%~dp0runtime\\python.exe" -I -B -m desktop.server\r\n', encoding="ascii")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tauri", action="store_true")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    stage()
    if args.tauri:
        subprocess.run(["cargo", "tauri", "build"], cwd=TAURI, check=True)
    if args.zip:
        shutil.make_archive(str(BUILD.parent/"ChessMetrics-Windows"), "zip", BUILD)
    print(BUILD)


if __name__ == "__main__":
    main()
