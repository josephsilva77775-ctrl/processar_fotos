# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['processar_fotos 2.0.py'],
    pathex=[],
    binaries=[('vendor/ffmpeg/bin/ffmpeg.exe', 'ffmpeg/bin')],
    datas=[],
    hiddenimports=['tkcalendar','PIL','piexif'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    [],
    [],
    [],
    name='EditorMetadados',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EditorMetadados'
)
