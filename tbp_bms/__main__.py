from __future__ import annotations

import os
import sqlite3
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from zipfile import ZipFile

from .db import connect, init_db
from .services import hash_password
from .ui import BusinessApp, LoginDialog


def app_data_dir() -> Path:
    override=os.environ.get("TBP_BMS_DATA_DIR")
    if override:return Path(override)
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return base / "TheBestProductTZ" / "Business Management System"


def configure_tk_runtime(data_dir: Path) -> None:
    """Locate Tcl/Tk scripts in normal Python installs and in frozen builds."""
    if (os.environ.get("TCL_LIBRARY") and Path(os.environ["TCL_LIBRARY"]).exists()
            and os.environ.get("TK_LIBRARY") and Path(os.environ["TK_LIBRARY"]).exists()):
        return
    roots=[]
    if getattr(sys,"frozen",False):
        roots.append(Path(sys._MEIPASS)/"tcl")
    roots.append(Path(sys.base_prefix)/"tcl")
    for root in roots:
        tcl_dirs=list(root.glob("tcl*/init.tcl"))
        tk_dirs=list(root.glob("tk*/tk.tcl"))
        if tcl_dirs and tk_dirs:
            os.environ["TCL_LIBRARY"]=str(tcl_dirs[0].parent)
            os.environ["TK_LIBRARY"]=str(tk_dirs[0].parent)
            return
        tcl_zip=next(iter(root.glob("libtcl*.zip")),None)
        tk_zip=next(iter(root.glob("libtk*.zip")),None)
        if tcl_zip and tk_zip:
            local=data_dir/"runtime_tcl"
            local.mkdir(parents=True,exist_ok=True)
            for archive,prefix in ((tcl_zip,"tcl_library"),(tk_zip,"tk_library")):
                target=local/prefix
                if not (target/("init.tcl" if prefix=="tcl_library" else "tk.tcl")).exists():
                    target.mkdir(parents=True,exist_ok=True)
                    with ZipFile(archive) as source:
                        for member in source.namelist():
                            if not member.startswith(prefix+"/") or ".." in Path(member).parts:continue
                            relative=Path(*Path(member).parts[1:])
                            if not relative.parts:continue
                            output=target/relative;output.parent.mkdir(parents=True,exist_ok=True)
                            with source.open(member) as input_file,output.open("wb") as output_file:
                                output_file.write(input_file.read())
            if (local/"tcl_library"/"init.tcl").exists() and (local/"tk_library"/"tk.tcl").exists():
                os.environ["TCL_LIBRARY"]=str(local/"tcl_library")
                os.environ["TK_LIBRARY"]=str(local/"tk_library")
                return


def main() -> None:
    data_dir = app_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    configure_tk_runtime(data_dir)
    try:
        con = connect(data_dir / "tbp_bms.sqlite3")
        init_db(con, hash_password("change-me-123"))
    except (OSError, sqlite3.Error) as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("TBP-BMS could not start", f"The local business database could not be opened.\n\n{exc}", parent=root)
        root.destroy()
        return
    root = tk.Tk()
    root.withdraw()
    login = LoginDialog(root, con)
    root.wait_window(login)
    if not login.user:
        con.close()
        root.destroy()
        return
    root.deiconify()
    app = BusinessApp(root, con, data_dir, login.user)
    root.mainloop()
    try:
        con.close()
    except sqlite3.Error:
        pass


if __name__ == "__main__":
    main()
