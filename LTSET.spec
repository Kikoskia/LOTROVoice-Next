# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['LTSET.py'],
    pathex=[],
    binaries=[],
    datas=[('Resources', 'Resources'), ('Voices', 'Voices'), ('Configs', 'Configs'), ('Audios', 'Audios'), ('Detection', 'Detection'), ('LOTROToSpeech', 'LOTROToSpeech'), ('assets', 'assets'), ('Helpful Stuffs', 'Helpful Stuffs'), ('Tutorial', 'Tutorial')],
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name='LTSET',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['Resources\\lotrotospeech.ico'],
)
