"""Download the official Stockfish release for this OS into ./engines.

    python -m backend.scripts.get_stockfish

config.STOCKFISH_PATH finds it there automatically.
"""
import io
import os
import platform
import stat
import sys
import tarfile
import zipfile

import requests

from ..config import ENGINES_DIR

API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"


def asset_suffix():
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if sys.platform == "win32":
        return "windows-arm64" if arm else "windows-x86-64"
    if sys.platform == "darwin":
        return "macos"
    return "linux-arm64" if arm else "linux-x86-64"


def main():
    release = requests.get(API, timeout=30).json()
    want = asset_suffix()
    asset = next((a for a in release["assets"] if want in a["name"]), None)
    if asset is None:
        sys.exit(f"no Stockfish asset for {want} in {release.get('tag_name')}")
    print(f"downloading {asset['name']} ({release['tag_name']}) ...")
    data = requests.get(asset["browser_download_url"], timeout=300).content
    os.makedirs(ENGINES_DIR, exist_ok=True)
    if asset["name"].endswith(".zip"):
        zipfile.ZipFile(io.BytesIO(data)).extractall(ENGINES_DIR)
    else:
        tarfile.open(fileobj=io.BytesIO(data)).extractall(ENGINES_DIR, filter="data")
    from .. import config
    path = config._find_stockfish()
    if path and not path.endswith(".exe"):
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    print(f"Stockfish ready: {path}")


if __name__ == "__main__":
    main()
