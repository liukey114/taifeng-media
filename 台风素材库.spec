# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置（--onedir）。用法：pyinstaller 台风素材库.spec
# 打包后请把 ffmpeg.exe 拷到输出目录（与 exe 同级），否则无法抽帧生成缩略图。

block_cipher = None

a = Analysis(
    ['media_app3.py'],
    pathex=[],
    binaries=[],
    datas=[('taifeng.ico', '.')],
    hiddenimports=['PIL._tkinter_finder'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'scipy', 'pandas', 'matplotlib', 'pytest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='台风素材库',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='taifeng.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name='台风素材库',
)
