"""Build the MockupForge ZIP and SHA256SUMS.txt under releases/. The version comes from the package."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "mockupforge" / "__init__.py").read_text("utf-8")).group(1)
RELEASE_DIR = ROOT / "releases" / f"v{VERSION}"
ZIP_PATH = RELEASE_DIR / f"MockupForge-v{VERSION}.zip"

INCLUDE_DIRS = ["mockupforge", "docs"]
SUFFIXES = {".py", ".js", ".css", ".html", ".json", ".svg", ".md", ".png"}
INCLUDE_FILES = [
    "pyproject.toml",
    "requirements.txt",
    "start-mockupforge.cmd",
    "LICENSE",
    "README.md",
    "README.tr.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "THIRD_PARTY_NOTICES.md",
]


def package_files() -> list[Path]:
    files = [f for d in INCLUDE_DIRS for f in (ROOT / d).rglob("*") if f.is_file() and f.suffix in SUFFIXES]
    return sorted(files) + [ROOT / name for name in INCLUDE_FILES]


def main() -> None:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in package_files():
            zf.write(file, arcname=file.relative_to(ROOT).as_posix())

    data = ZIP_PATH.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    (RELEASE_DIR / "SHA256SUMS.txt").write_text(f"{sha}  {ZIP_PATH.name}\n", encoding="utf-8", newline="\n")
    print(f"Created {ZIP_PATH.relative_to(ROOT)} ({len(data) / 1024:.1f} KB)")
    print(f"SHA-256: {sha}")


if __name__ == "__main__":
    main()
