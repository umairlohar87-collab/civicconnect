"""Packages only the Python + Streamlit + Report files into a clean submission ZIP."""

from __future__ import annotations

import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ZIP = BASE_DIR / "CivicConnect_IS_Submission.zip"

INCLUDE_FILES = [
    "app.py",
    "requirements.txt",
    "run_app.bat",
    "package_submission.py",
    "README.md",
]

INCLUDE_DIRS = [
    "civicconnect",
    "views",
    "py_tests",
    "reports",
]


def build_submission_zip(output_zip: Path = DEFAULT_ZIP) -> tuple[Path, int]:
    """Creates a clean university submission archive excluding cache/runtime artifacts."""
    count = 0
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in INCLUDE_FILES:
            fpath = BASE_DIR / fname
            if fpath.exists():
                zf.write(fpath, arcname=f"civicconnect_python/{fname}")
                count += 1
        for dname in INCLUDE_DIRS:
            dpath = BASE_DIR / dname
            if not dpath.exists():
                continue
            for item in sorted(dpath.rglob("*")):
                if not item.is_file():
                    continue
                if "__pycache__" in item.parts or item.suffix == ".pyc":
                    continue
                rel = item.relative_to(BASE_DIR)
                zf.write(item, arcname=f"civicconnect_python/{rel.as_posix()}")
                count += 1
    return output_zip, count


if __name__ == "__main__":
    zip_path, file_count = build_submission_zip()
    size_kb = zip_path.stat().st_size / 1024.0
    print(f"Created {zip_path.name} ({file_count} files, {size_kb:.1f} KB)")
