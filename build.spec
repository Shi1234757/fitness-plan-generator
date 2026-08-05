# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置文件

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'tkinter',
        'tkinter.ttk',
        'tkinter.messagebox',
        'sqlite3',
        'hashlib',
        'json',
        'datetime',
        'os',
        'sys',
        'config',
        'db',
        'db.database',
        'auth',
        'auth.auth',
        'views',
        'views.login_view',
        'views.register_view',
        'views.main_view',
        'views.body_info_view',
        'views.plan_view',
        'views.diet_view',
        'views.exercise_view',
        'views.history_view',
        'engine',
        'engine.plan_generator',
        'engine.diet_generator',
        'engine.exporter',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'numpy',
        'pandas',
        'PIL',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='健身计划生成器',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,                # 不显示命令行窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,                    # 可替换为自定义图标路径
)
