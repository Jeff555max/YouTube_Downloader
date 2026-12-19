# -*- mode: python ; coding: utf-8 -*-

import shutil

from PyInstaller.utils.hooks import collect_data_files


# FFmpeg нужен для склейки видео+аудио и конвертации в MP3.
# Берём его из PATH (например, после `winget install Gyan.FFmpeg`) и кладём в сборку.
_ffmpeg = shutil.which('ffmpeg')
binaries = [(_ffmpeg, '.')] if _ffmpeg else []
if not _ffmpeg:
    print('WARNING: ffmpeg не найден в PATH — положите ffmpeg.exe рядом с VideoDownloader.exe вручную')

# JS-скрипты для обхода защиты YouTube (EJS) должны попасть в сборку как данные.
datas = (
    [('downloader.py', '.')]
    + collect_data_files('yt_dlp', includes=['**/*.js'])
    + collect_data_files('yt_dlp_ejs', includes=['**/*.js'])
)

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=['yt_dlp_ejs.yt.solver'],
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
    name='VideoDownloader',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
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
    name='VideoDownloader',
)
