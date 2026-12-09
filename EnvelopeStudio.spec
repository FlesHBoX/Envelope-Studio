# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources', 'resources'),
        ('VERSION', '.'),
        ('LICENSE', '.'),
        ('THIRD_PARTY_NOTICES.md', '.'),
        ('THIRD_PARTY_LICENSES.txt', '.'),
        ('LIBRARY_REPLACEMENT.md', '.'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQuickControls2",
        "PySide6.QtVirtualKeyboard",
    ],
    noarchive=False,
    optimize=0,
)
# Remove unused Qt plugins and their native dependencies.
# These are automatically collected by the QtGui hook,
# but are not required by Envelope Studio.

excluded_qt_binaries = {
    "qpdf.dll",
    "qtvirtualkeyboardplugin.dll",
    "qt6pdf.dll",
    "qt6virtualkeyboard.dll",
    "qt6qml.dll",
    "qt6qmlmeta.dll",
    "qt6qmlmodels.dll",
    "qt6qmlworkerscript.dll",
    "qt6quick.dll",
}

def binary_basename(path):
    return path.replace("\\", "/").rsplit("/", 1)[-1].lower()

retained_binaries = []

for entry in a.binaries:
    if binary_basename(entry[0]) in excluded_qt_binaries:
        print(f"Excluding unused Qt binary: {entry[0]}")
    else:
        retained_binaries.append(entry)

a.binaries = retained_binaries

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EnvelopeStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    version='version_info.generated.txt',
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['resources/app.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EnvelopeStudio',
)
