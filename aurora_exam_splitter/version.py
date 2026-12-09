"""The app's version, shown in the "Acerca de" dialog.

Releases are git-tag-driven: `build.yml` writes
the pushed tag into `_version.py` (gitignored) before PyInstaller runs, so a
frozen build reports exactly the tag it was built from -- betas and
experimental builds included (`v0.9.4-vision.1`). Running from source there
is no such file, and the version comes from the checkout's `pyproject.toml`
(which can lag behind the tags), marked as a development run so it's never
mistaken for a release. Not from the installed package metadata: an editable
install keeps the version it was installed with (a dev machine showed
`v0.8.0` at `0.9.3`).
"""

import re
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def app_version() -> str:
    try:
        from aurora_exam_splitter._version import VERSION  # type: ignore[import-not-found]  # build-only
    except ImportError:
        pass
    else:
        return VERSION
    try:
        with PYPROJECT.open("rb") as f:
            return f"v{tomllib.load(f)['project']['version']} (desarrollo)"
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "desarrollo"


def bundle_version() -> str:
    """The version as macOS wants it in the app bundle (Finder's "Get
    Info", and notarization): "1.4.1" from "v1.4.1-beta.3" -- numbers only,
    a beta carrying its stable version's. Read by the PyInstaller spec."""
    encontrada = re.search(r"\d+\.\d+\.\d+", app_version())
    return encontrada.group(0) if encontrada else "0.0.0"
