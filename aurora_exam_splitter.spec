# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec. Run on EACH target OS separately:

    pyinstaller aurora_exam_splitter.spec

Produces a onedir build: a dist/AuroraExamSplitter/ folder (Linux/Windows)
or a real .app bundle (macOS), not a single packed file. This replaced an
earlier onefile build after a real corporate-managed Windows machine's
endpoint security (WDAC/EDR) silently blocked the app from loading its own
bundled python312.dll -- confirmed via dependency-by-dependency isolation
that the actual cause was `strip=True` (see below) invalidating the DLL's
Authenticode signature, not onedir vs. onefile itself, but onedir's lack of
a self-extraction-to-temp-dir step is also independently a smaller target
for this class of behavioral detection.
"""

import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

from aurora_exam_splitter.version import bundle_version

datas = [("aurora_exam_splitter/web/static", "aurora_exam_splitter/web/static")]
# rapidocr 3.x: its config/model lists and the downloaded PP-OCRv5 .onnx
# models (models/ -- fetched before packaging, see build.yml; the packaged
# app must find them there and never download). Its inference engine is
# imported by name at runtime, so all its submodules are listed too.
datas += [
    (fuente, destino)
    for fuente, destino in collect_data_files("rapidocr")
    # the wheel ships PP-OCRv6 models we don't use (~31 MB): leave them out
    if "PP-OCRv6" not in fuente
]
hidden_rapidocr = collect_submodules("rapidocr")

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_rapidocr,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

# Windows: the exe's version resource (Properties > Details, Task Manager,
# the name a code-signing service checks: it must carry the product's name
# and the release's version). From the pushed tag, like the macOS bundle.
version_windows = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numeros = tuple(int(n) for n in bundle_version().split(".")) + (0,)
    version_windows = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numeros, prodvers=numeros),
        kids=[
            StringFileInfo([
                StringTable("0C0A04B0", [  # Spanish (Spain), Unicode
                    StringStruct("ProductName", "Aurora Exam Splitter"),
                    StringStruct("FileDescription", "Aurora Exam Splitter"),
                    StringStruct("ProductVersion", bundle_version()),
                    StringStruct("FileVersion", bundle_version()),
                    StringStruct("InternalName", "AuroraExamSplitter"),
                    StringStruct("OriginalFilename", "AuroraExamSplitter.exe"),
                    StringStruct("LegalCopyright", "AGPL-3.0-or-later"),
                ])
            ]),
            VarFileInfo([VarStruct("Translation", [0x0C0A, 1200])]),
        ],
    )

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # onedir: binaries/datas are collected separately below, not packed into the exe
    name="AuroraExamSplitter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,  # PyInstaller discourages strip on Windows; it broke python312.dll's Authenticode signature
    upx=False,  # PyInstaller disables this on Linux/Mac anyway; on Windows it risks AV false-positives
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon="assets/icon.ico",  # Windows embeds this directly; ignored on Linux (no exe-icon convention there)
    version=version_windows,  # None elsewhere
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AuroraExamSplitter",
)

if sys.platform == "darwin":
    # A bare Mach-O executable (no .app bundle) has no metadata telling
    # Finder/Launch Services it's meant to run headless -- double-clicking
    # it opens Terminal.app to host the process. Wrapping it in a real .app
    # with LSUIElement=True fixes both: it launches silently with no Dock
    # icon/menu bar at all (a true background "daemon" -- quit only via the
    # web UI's Salir button, or the idle timeout; there is no Cmd+Q here).
    app = BUNDLE(
        coll,
        name="AuroraExamSplitter.app",
        icon="assets/icon.icns",
        bundle_identifier="com.auroraexamsplitter.app",
        info_plist={
            "LSUIElement": True,
            "NSHighResolutionCapable": True,
            # From the pushed tag (build.yml writes _version.py first), as
            # the "Acerca de" dialog: it said 0.1.0 for every release.
            "CFBundleShortVersionString": bundle_version(),
            "CFBundleVersion": bundle_version(),
        },
    )
