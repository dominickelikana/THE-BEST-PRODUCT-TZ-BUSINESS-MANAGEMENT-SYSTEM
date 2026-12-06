# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys
import zipfile

hiddenimports = ["tkinter", "PIL.Image", "PIL.ImageTk", "PIL.JpegImagePlugin",
                 "PIL.PngImagePlugin", "PIL.WebPImagePlugin"]
datas = []
python_tcl = Path(sys.base_prefix) / "tcl"
tcl_dir = next(iter(python_tcl.glob("tcl*/init.tcl")), None)
tk_dir = next(iter(python_tcl.glob("tk*/tk.tcl")), None)
if tcl_dir and tk_dir:
    datas.extend([(str(tcl_dir.parent), "tcl/tcl_library"), (str(tk_dir.parent), "tcl/tk_library")])
else:
    tcl_zip = next(iter(python_tcl.glob("libtcl*.zip")), None)
    tk_zip = next(iter(python_tcl.glob("libtk*.zip")), None)
    if tcl_zip and tk_zip:
        staged = Path("work") / "pyinstaller-tcl"
        for archive, prefix in ((tcl_zip, "tcl_library"), (tk_zip, "tk_library")):
            target = staged / prefix
            if not (target / ("init.tcl" if prefix == "tcl_library" else "tk.tcl")).exists():
                target.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(archive) as source:
                    for member in source.namelist():
                        parts = Path(member).parts
                        if not member.startswith(prefix + "/") or ".." in parts:
                            continue
                        relative = Path(*parts[1:])
                        if not relative.parts:
                            continue
                        output = target / relative
                        output.parent.mkdir(parents=True, exist_ok=True)
                        with source.open(member) as incoming, output.open("wb") as outgoing:
                            outgoing.write(incoming.read())
        datas.extend([(str(staged / "tcl_library"), "tcl/tcl_library"),
                      (str(staged / "tk_library"), "tcl/tk_library")])

a = Analysis(
    ["run_tbp_bms.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "openpyxl", "reportlab", "numpy"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TBP-BMS",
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
