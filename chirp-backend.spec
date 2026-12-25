# -*- mode: python ; coding: utf-8 -*-


from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files, copy_metadata

a = Analysis(
    ['run_backend.py'],
    pathex=[],
    binaries=sum((collect_dynamic_libs(pkg) for pkg in ("ctranslate2","onnxruntime","av")),[]),
    datas=collect_data_files("faster_whisper", includes=["assets/*"]) + copy_metadata("tqdm"),
    hiddenimports=["tokenizers","onnxruntime","av","ctranslate2","faster_whisper.vad"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='chirp-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='chirp-backend',
)
