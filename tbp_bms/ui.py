from __future__ import annotations

import csv
import os
import shutil
import sqlite3
import tempfile
import tkinter as tk
import zipfile
from datetime import date, timedelta
from pathlib import Path
from pathlib import PurePosixPath
from pathlib import PureWindowsPath
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import APP_NAME
from . import services as svc
from .db import setting, write_audit
from .exports import export_pdf, export_xlsx


BG = "#f4f7f5"
CARD = "#ffffff"
INK = "#18342d"
MUTED = "#6c8079"
GREEN = "#13795b"
GREEN_DARK = "#0b5a43"
PALE = "#e8f3ed"
SIDEBAR = "#102d25"
LINE = "#e3ebe6"
ORANGE = "#c47a1b"
RED = "#bd4a42"


def money(value) -> str:
    return f"{setting(value[0], 'currency', 'TSh')} {int(value[1]):,}" if isinstance(value, tuple) else f"TSh {int(value or 0):,}"


class LoginDialog(tk.Toplevel):
    def __init__(self, master, con):
        super().__init__(master)
        self.con = con
        self.user = None
        self.title("Sign in · TBP-BMS")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", master.destroy)
        if master.state()!="withdrawn":self.transient(master)
        self.grab_set()
        box = tk.Frame(self, bg=CARD, padx=34, pady=30, highlightthickness=1, highlightbackground=LINE)
        box.pack(padx=22, pady=22)
        tk.Label(box, text="TBP", bg=PALE, fg=GREEN_DARK, font=("Segoe UI", 18, "bold"), width=5, height=2).pack(anchor="w")
        tk.Label(box, text="Welcome back", bg=CARD, fg=INK, font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(20, 3))
        tk.Label(box, text="Sign in to your local business workspace.", bg=CARD, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 18))
        self.user_var = tk.StringVar(value="admin")
        self.pass_var = tk.StringVar()
        for label, var, show in (("Username", self.user_var, ""), ("Password", self.pass_var, "●")):
            tk.Label(box, text=label, bg=CARD, fg=INK, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(9, 5))
            entry = ttk.Entry(box, textvariable=var, width=35, show=show)
            entry.pack(fill="x", ipady=6)
        ttk.Button(box, text="Sign in", style="Primary.TButton", command=self.login).pack(fill="x", pady=(22, 6), ipady=6)
        tk.Label(box, text="First sign-in: admin  ·  change-me-123", bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(7, 0))
        self.bind("<Return>", lambda _e: self.login())
        self.update_idletasks()
        self.geometry(f"+{master.winfo_screenwidth()//2-self.winfo_width()//2}+{master.winfo_screenheight()//2-self.winfo_height()//2}")
        self.lift()

    def login(self):
        user = svc.authenticate(self.con, self.user_var.get(), self.pass_var.get())
        if not user:
            messagebox.showerror("Sign-in failed", "The username or password is incorrect.", parent=self)
            return
        self.user = user
        self.grab_release()
        self.destroy()


class FormDialog(tk.Toplevel):
    def __init__(self, master, title, fields, initial=None, width=520, on_save=None):
        super().__init__(master)
        self.title(title)
        self.configure(bg=CARD)
        self.resizable(True, False)
        self.transient(master)
        self.grab_set()
        self.values = None
        self.on_save = on_save
        self.vars = {}
        initial = initial or {}
        frame = tk.Frame(self, bg=CARD, padx=24, pady=20)
        frame.pack(fill="both", expand=True)
        for row, spec in enumerate(fields):
            key, label = spec[0], spec[1]
            kind = spec[2] if len(spec) > 2 else "text"
            options = spec[3] if len(spec) > 3 else None
            tk.Label(frame, text=label, bg=CARD, fg=INK, font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 18))
            var = tk.StringVar(value=str(initial.get(key, "")))
            self.vars[key] = var
            if kind == "combo":
                widget = ttk.Combobox(frame, textvariable=var, values=options or (), state="readonly", width=38)
            elif kind == "image":
                widget = tk.Frame(frame, bg=CARD)
                entry = ttk.Entry(widget, textvariable=var, width=27)
                entry.pack(side="left", fill="x", expand=True)
                preview = tk.Label(widget, text="No image", bg=BG, fg=MUTED, width=12, height=4, anchor="center")
                preview.pack(side="right", padx=(8, 0))
                def refresh_preview(path=var.get(), target=preview):
                    try:
                        picture = Image.open(path)
                        picture.thumbnail((76, 58))
                        photo = ImageTk.PhotoImage(picture)
                        target.configure(image=photo, text="")
                        target.image = photo
                    except Exception:
                        target.configure(image="", text="No image")
                def choose_image(target_var=var, target_preview=preview):
                    path = filedialog.askopenfilename(parent=self, title="Choose a product picture", filetypes=[("Product images", "*.jpg *.jpeg *.png *.webp")])
                    if path:
                        target_var.set(path)
                        refresh_preview(path, target_preview)
                ttk.Button(widget, text="Browse…", command=choose_image).pack(side="left", padx=(5, 0))
                refresh_preview()
            elif kind == "check":
                var.set("1" if initial.get(key) else "0")
                widget = ttk.Checkbutton(frame, text="", variable=var, onvalue="1", offvalue="0")
                widget.grid(row=row, column=1, sticky="w", pady=6)
                continue
            elif kind == "multiline":
                widget = tk.Text(frame, width=40, height=4, wrap="word", font=("Segoe UI", 10), bd=1, relief="solid", highlightthickness=0)
                widget.insert("1.0", str(initial.get(key, "")))
                self.vars[key] = widget
            else:
                show = "●" if kind == "password" else ""
                widget = ttk.Entry(frame, textvariable=var, width=40, show=show)
            widget.grid(row=row, column=1, sticky="ew", pady=5)
        frame.grid_columnconfigure(1, weight=1)
        actions = tk.Frame(frame, bg=CARD)
        actions.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(20, 0))
        ttk.Button(actions, text="Cancel", command=self.destroy).pack(side="left", padx=6)
        ttk.Button(actions, text="Save", style="Primary.TButton", command=self.save).pack(side="left", padx=6)
        self.update_idletasks()
        self.geometry(f"{max(width,self.winfo_width())}x{self.winfo_height()}+{master.winfo_rootx()+65}+{master.winfo_rooty()+55}")

    def save(self):
        values = {}
        for key, widget in self.vars.items():
            if isinstance(widget, tk.Text):
                values[key] = widget.get("1.0", "end").strip()
            else:
                values[key] = widget.get()
        if self.on_save:
            try:
                values = self.on_save(values)
            except Exception as exc:
                messagebox.showerror("Check the information", str(exc), parent=self)
                return
        self.values = values
        self.destroy()


class BusinessApp:
    NAV = [
        ("OVERVIEW", ["Dashboard", "Business Analytics", "Smart Business Advisor"]),
        ("OPERATIONS", ["Products", "Inventory", "Juice Production", "Sales / POS", "Sales History", "Expenses"]),
        ("DIRECTORY", ["Suppliers", "Customers"]),
        ("INSIGHTS", ["Reports", "Product Image Gallery"]),
        ("ADMINISTRATION", ["User Management", "Settings", "Backup and Restore"]),
    ]

    def __init__(self, root: tk.Tk, con: sqlite3.Connection, data_dir: Path, user):
        self.root, self.con, self.data_dir, self.user = root, con, data_dir, user
        global GREEN, GREEN_DARK
        GREEN, GREEN_DARK = {"Green":("#13795b", "#0b5a43"), "Ocean":("#206a86", "#15475b"), "Olive":("#657b3f", "#485c2b")}.get(setting(con,"theme","Green"), ("#13795b", "#0b5a43"))
        self.image_dir = data_dir / "product_images"
        self.image_dir.mkdir(parents=True, exist_ok=True)
        self.root.title(f"{setting(con,'company_name','THE BEST PRODUCT TZ')} · TBP-BMS")
        self.root.geometry("1440x900")
        self.root.minsize(1100, 720)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.active_page = None
        self.cart = []
        self.image_refs = []
        self._style()
        self._layout()
        self.show_page("Dashboard")
        if user["must_change_password"]:
            self.root.after(200, self.first_password_change)
        else:
            self._automatic_backup()

    def _style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=INK, font=("Segoe UI", 10))
        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK, rowheight=34, borderwidth=0, font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background="#eef3ef", foreground=INK, font=("Segoe UI", 9, "bold"), relief="flat")
        s.map("Treeview", background=[("selected", PALE)], foreground=[("selected", INK)])
        s.configure("Primary.TButton", background=GREEN, foreground="white", padding=(15, 9), font=("Segoe UI", 9, "bold"), borderwidth=0)
        s.map("Primary.TButton", background=[("active", GREEN_DARK)])
        s.configure("TButton", padding=(12, 7), font=("Segoe UI", 9))
        s.configure("TEntry", padding=6)
        s.configure("TCombobox", padding=6)
        s.configure("TLabelframe", background=CARD, bordercolor=LINE)
        s.configure("TLabelframe.Label", background=CARD, foreground=INK, font=("Segoe UI", 10, "bold"))

    def _layout(self):
        self.sidebar = tk.Frame(self.root, bg=SIDEBAR, width=238)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=24)
        brand.pack(fill="x")
        logo_path=setting(self.con,"logo_path","")
        try:
            im=Image.open(logo_path);im.thumbnail((52,52));photo=ImageTk.PhotoImage(im);self.image_refs.append(photo)
            tk.Label(brand,image=photo,bg=SIDEBAR,width=52,height=52).pack(side="left")
        except Exception:
            tk.Label(brand, text="TBP", bg=GREEN, fg="white", font=("Segoe UI", 14, "bold"), width=5, height=2).pack(side="left")
        tk.Label(brand, text="THE BEST\nPRODUCT TZ", bg=SIDEBAR, fg="white", justify="left", font=("Segoe UI", 10, "bold")).pack(side="left", padx=10)
        nav_canvas = tk.Canvas(self.sidebar, bg=SIDEBAR, highlightthickness=0, width=238)
        scroll = ttk.Scrollbar(self.sidebar, orient="vertical", command=nav_canvas.yview)
        nav_inner = tk.Frame(nav_canvas, bg=SIDEBAR)
        nav_inner.bind("<Configure>", lambda _e: nav_canvas.configure(scrollregion=nav_canvas.bbox("all")))
        nav_canvas.create_window((0, 0), window=nav_inner, anchor="nw", width=238)
        nav_canvas.configure(yscrollcommand=scroll.set)
        nav_canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        role = self.user["role"]
        for heading, entries in self.NAV:
            tk.Label(nav_inner, text=heading, bg=SIDEBAR, fg="#84a99b", font=("Segoe UI", 8, "bold"), anchor="w", padx=18).pack(fill="x", pady=(14, 4))
            for page in entries:
                if role == "cashier" and page in {"Business Analytics", "Smart Business Advisor", "Expenses", "Suppliers", "Customers", "Reports", "Product Image Gallery", "User Management", "Settings", "Backup and Restore", "Inventory", "Juice Production"}:
                    continue
                if role != "admin" and page in {"User Management", "Settings", "Backup and Restore"}:
                    continue
                button = tk.Button(nav_inner, text=f"  {page}", bg=SIDEBAR, fg="#e2eee8", activebackground="#24473d", activeforeground="white", bd=0, anchor="w", padx=16, pady=9, font=("Segoe UI", 9), command=lambda p=page: self.show_page(p))
                button.pack(fill="x")
        footer = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=15)
        footer.pack(side="bottom", fill="x")
        tk.Label(footer, text=f"{self.user['full_name']}\n{self.user['role'].title()} account", bg=SIDEBAR, fg="#b5c9c0", justify="left", font=("Segoe UI", 9)).pack(anchor="w")
        tk.Button(footer, text="Lock / sign out", bg=SIDEBAR, fg="#dce9e3", activebackground="#24473d", bd=0, anchor="w", command=self.sign_out).pack(anchor="w", pady=(9, 0))
        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)

    def close(self):
        try:
            self._automatic_backup(force=True)
            self.con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:
            pass
        self.root.destroy()

    def first_password_change(self):
        dlg = FormDialog(self.root, "Set a new administrator password", [("password", "New password", "password"), ("confirm", "Confirm password", "password")], width=520)
        self.root.wait_window(dlg)
        if not dlg.values:
            self.root.destroy()
            return
        if dlg.values["password"] != dlg.values["confirm"]:
            messagebox.showerror("Passwords do not match", "Please sign in again to set the new password.", parent=self.root)
            self.sign_out()
            return
        try:
            svc.change_password(self.con, self.user["id"], dlg.values["password"])
            self._automatic_backup()
            messagebox.showinfo("Password updated", "Your administrator password has been changed.", parent=self.root)
        except Exception as exc:
            messagebox.showerror("Password not changed", str(exc), parent=self.root)
            self.root.after(100, self.first_password_change)

    def sign_out(self):
        self.root.withdraw()
        dlg = LoginDialog(self.root, self.con)
        self.root.wait_window(dlg)
        if not dlg.user:
            self.root.destroy()
            return
        self.user = dlg.user
        self.root.deiconify()
        for child in self.root.winfo_children():
            if child is self.sidebar:
                child.destroy()
            elif child is self.main:
                child.destroy()
        self._layout()
        self.show_page("Dashboard")
        if self.user["must_change_password"]:
            self.first_password_change()

    def show_page(self, name):
        if self.user["role"] == "cashier" and name in {"Business Analytics", "Smart Business Advisor", "Expenses", "Suppliers", "Customers", "Reports", "Product Image Gallery", "User Management", "Settings", "Backup and Restore", "Inventory", "Juice Production"}:
            messagebox.showwarning("Access restricted", "Your account does not have access to this section.", parent=self.root)
            return
        if self.user["role"]!="admin" and name in {"User Management","Settings","Backup and Restore"}:
            messagebox.showwarning("Administrator access required","Only an administrator can open this section.",parent=self.root);return
        for child in self.main.winfo_children():
            child.destroy()
        self.active_page = name
        head = tk.Frame(self.main, bg=BG, padx=28, pady=18)
        head.pack(fill="x")
        tk.Label(head, text=name, bg=BG, fg=INK, font=("Segoe UI", 21, "bold")).pack(side="left")
        tk.Label(head, text=f"{date.today():%A, %d %B %Y}   ·   Local workspace", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="right", pady=9)
        body_outer = tk.Frame(self.main, bg=BG)
        body_outer.pack(fill="both", expand=True)
        body_canvas = tk.Canvas(body_outer, bg=BG, highlightthickness=0)
        body_scroll = ttk.Scrollbar(body_outer, orient="vertical", command=body_canvas.yview)
        body_canvas.configure(yscrollcommand=body_scroll.set)
        body_canvas.pack(side="left", fill="both", expand=True)
        body_scroll.pack(side="right", fill="y")
        body = tk.Frame(body_canvas, bg=BG, padx=28, pady=4)
        body_id = body_canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _e: body_canvas.configure(scrollregion=body_canvas.bbox("all")))
        body_canvas.bind("<Configure>", lambda e: body_canvas.itemconfigure(body_id, width=e.width))
        body_canvas.bind("<MouseWheel>", lambda e: body_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        method = {
            "Dashboard": self.page_dashboard, "Products": self.page_products, "Inventory": self.page_inventory,
            "Juice Production": self.page_production, "Sales / POS": self.page_pos, "Sales History": self.page_sales,
            "Expenses": self.page_expenses, "Suppliers": lambda f: self.page_contacts(f, "suppliers"),
            "Customers": lambda f: self.page_contacts(f, "customers"), "Business Analytics": self.page_analytics,
            "Smart Business Advisor": self.page_advisor, "Reports": self.page_reports,
            "Product Image Gallery": self.page_gallery, "User Management": self.page_users,
            "Settings": self.page_settings, "Backup and Restore": self.page_backup,
        }.get(name)
        if method:
            method(body)

    def section_toolbar(self, parent, text, buttons):
        top = tk.Frame(parent, bg=BG)
        top.pack(fill="x", pady=(4, 14))
        tk.Label(top, text=text, bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        for label, command, primary in reversed(buttons):
            ttk.Button(top, text=label, command=command, style="Primary.TButton" if primary else "TButton").pack(side="right", padx=(8, 0))
        return top

    def make_table(self, parent, columns, rows, height=15, widths=None):
        wrap = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings", height=height, selectmode="browse")
        yscroll = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        yscroll.grid(row=0, column=1, sticky="ns", pady=6)
        xscroll.grid(row=1, column=0, sticky="ew", padx=(6, 0))
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        for idx, (key, label) in enumerate(columns):
            tree.heading(key, text=label)
            tree.column(key, width=(widths[idx] if widths and idx < len(widths) else 130), minwidth=70, anchor="w")
        for row in rows:
            tree.insert("", "end", iid=str(row[0]), values=row[1:])
        return tree

    def selected_id(self, tree, what="item"):
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("Select a row", f"Select a {what} first.", parent=self.root)
            return None
        return int(selected[0])

    def card(self, parent, label, value, color=INK, hint=""):
        f = tk.Frame(parent, bg=CARD, padx=18, pady=15, highlightthickness=1, highlightbackground=LINE)
        tk.Label(f, text=label.upper(), bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(f, text=value, bg=CARD, fg=color, font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(7, 0))
        if hint:
            tk.Label(f, text=hint, bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(3, 0))
        return f

    def chart(self, parent, title, values, color=GREEN, labels=None, horizontal=False):
        box = tk.Frame(parent, bg=CARD, padx=18, pady=14, highlightthickness=1, highlightbackground=LINE)
        tk.Label(box, text=title, bg=CARD, fg=INK, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        canvas = tk.Canvas(box, bg=CARD, height=190, highlightthickness=0)
        canvas.pack(fill="both", expand=True, pady=(12, 0))
        canvas.bind("<Configure>", lambda _e: self._draw_chart(canvas, values, color, labels, horizontal))
        self._draw_chart(canvas, values, color, labels, horizontal)
        return box

    def _draw_chart(self, canvas, values, color, labels, horizontal):
        canvas.delete("all")
        w, h = max(canvas.winfo_width(), 220), max(canvas.winfo_height(), 150)
        vals = [int(v or 0) for v in values]
        maxval = max(vals, default=0) or 1
        if horizontal:
            line_h = max(25, (h - 8) / max(len(vals), 1))
            for i, value in enumerate(vals):
                y = i * line_h + 5
                label = labels[i] if labels else ""
                canvas.create_text(0, y + 8, anchor="w", text=label[:20], fill=MUTED, font=("Segoe UI", 8))
                x0 = min(132, w * .42)
                width = max(0, (w-x0-55) * value / maxval)
                canvas.create_rectangle(x0, y, x0 + width, y + 17, fill=color, width=0)
                canvas.create_text(min(w-35, x0+width+22), y+8, text=f"{value/1000:,.1f}k" if value >= 1000 else str(value), fill=INK, font=("Segoe UI", 8))
        else:
            base = h - 27
            count = max(len(vals), 1)
            slot = (w - 20) / count
            for i, value in enumerate(vals):
                bh = (h - 58) * value / maxval
                x = 10 + i * slot + slot * .18
                canvas.create_rectangle(x, base - bh, x + slot * .64, base, fill=color, width=0)
                if labels:
                    canvas.create_text(x+slot*.32, h-12, text=str(labels[i]), fill=MUTED, font=("Segoe UI", 8))
                if value:
                    label = f"{value/1000:.0f}k" if value >= 1000 else str(value)
                    canvas.create_text(x+slot*.32, base-bh-8, text=label, fill=INK, font=("Segoe UI", 8))

    def comparison_chart(self, parent, title, labels, first, second):
        box=tk.Frame(parent,bg=CARD,padx=18,pady=14,highlightthickness=1,highlightbackground=LINE)
        tk.Label(box,text=title,bg=CARD,fg=INK,font=("Segoe UI",10,"bold")).pack(anchor="w")
        canvas=tk.Canvas(box,bg=CARD,height=190,highlightthickness=0)
        canvas.pack(fill="both",expand=True,pady=(12,0))
        def draw(_event=None):
            canvas.delete("all")
            w=max(canvas.winfo_width(),220);h=max(canvas.winfo_height(),150);base=h-27
            slot=(w-20)/max(len(labels),1);maxval=max([*first,*second],default=0) or 1
            for i,label in enumerate(labels):
                x=10+i*slot+slot*.18
                for value,color,offset in ((first[i],GREEN,0),(second[i],ORANGE,slot*.32)):
                    bh=(h-58)*value/maxval
                    canvas.create_rectangle(x+offset,base-bh,x+offset+slot*.25,base,fill=color,width=0)
                canvas.create_text(x+slot*.3,h-12,text=label,fill=MUTED,font=("Segoe UI",8))
            canvas.create_rectangle(w-190,2,w-178,12,fill=GREEN,width=0)
            canvas.create_text(w-172,8,text="Revenue",anchor="w",fill=MUTED,font=("Segoe UI",8))
            canvas.create_rectangle(w-105,2,w-93,12,fill=ORANGE,width=0)
            canvas.create_text(w-87,8,text="Expenses",anchor="w",fill=MUTED,font=("Segoe UI",8))
        canvas.bind("<Configure>",draw);draw()
        return box

    def page_dashboard(self, parent):
        d = svc.dashboard_data(self.con)
        cards = tk.Frame(parent, bg=BG)
        cards.pack(fill="x")
        metrics = [("Sales today", d["today"], GREEN, "Recorded completed sales"), ("This week", d["week"], INK, "Monday to today"),
                   ("This month", d["month"], INK, "Month to date"), ("Total revenue", d["revenue"], INK, "All recorded sales")]
        for i, (label, value, color, hint) in enumerate(metrics):
            c = self.card(cards, label, f"{setting(self.con,'currency','TSh')} {value:,}", color, hint)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i==0 else 9, 0), pady=(0, 12))
            cards.grid_columnconfigure(i, weight=1)
        metrics2 = [("Gross profit · est.", d["gross"], INK, "Recorded cost at sale"), ("Operating expenses", d["expenses"], ORANGE, "All recorded expenses"),
                    ("Net profit · est.", d["net"], GREEN if d["net"]>=0 else RED, "Gross profit less expenses"), ("Active products", d["products"], INK, "Catalog variants")]
        for i, (label, value, color, hint) in enumerate(metrics2):
            c = self.card(cards, label, f"{setting(self.con,'currency','TSh')} {value:,}" if i < 3 else str(value), color, hint)
            c.grid(row=1, column=i, sticky="nsew", padx=(0 if i==0 else 9, 0), pady=(0, 15))
        alerts = tk.Frame(parent, bg=BG)
        alerts.pack(fill="x", pady=(0, 14))
        for i, (label, value, color) in enumerate([("Low stock", d["low"], ORANGE), ("Out of stock", d["out"], RED), ("Expiring within 30 days", d["expiring"], ORANGE)]):
            c = self.card(alerts, label, str(value), color)
            c.pack(side="left", fill="x", expand=True, padx=(0 if i == 0 else 9, 0))
        charts = tk.Frame(parent, bg=BG)
        charts.pack(fill="x", pady=(0, 14))
        self.chart(charts, "Daily sales · last 7 days", [v for _, v in d["daily"]], labels=[k for k, _ in d["daily"]]).pack(side="left", fill="both", expand=True, padx=(0, 7))
        self.chart(charts, "Revenue · last 6 months", [r[1] for r in d["monthly"]], color="#4c9c7e", labels=[r[0] for r in d["monthly"]]).pack(side="left", fill="both", expand=True, padx=7)
        self.chart(charts, "Sales by category", [r["amount"] for r in d["categories"]], color="#9c7a45", labels=[r["name"] for r in d["categories"]], horizontal=True).pack(side="left", fill="both", expand=True, padx=(7, 0))
        charts2=tk.Frame(parent,bg=BG);charts2.pack(fill="x",pady=(0,14))
        self.comparison_chart(charts2,"Revenue vs expenses · last 6 months",[r[0] for r in d["monthly"]],[r[1] for r in d["monthly"]],[r[2] for r in d["monthly"]]).pack(side="left",fill="both",expand=True,padx=(0,8))
        self.chart(charts2,"Inventory status",[d["products"]-d["low"]-d["out"],d["low"],d["out"]],color="#6a9f7d",labels=["Sufficient","Low","Out of stock"],horizontal=True).pack(side="left",fill="both",expand=True,padx=(8,0))
        bottom = tk.Frame(parent, bg=BG)
        bottom.pack(fill="both", expand=True)
        recent=tk.Frame(bottom,bg=BG);recent.pack(side="left",fill="both",expand=True,padx=(0,8))
        best=tk.Frame(bottom,bg=BG);best.pack(side="left",fill="both",expand=True,padx=(8,0))
        tk.Label(recent, text="Recent transactions", bg=BG, fg=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        rows = [(r["id"], r["receipt_no"], f"{setting(self.con,'currency','TSh')} {r['total']:,}", r["payment_method"], r["created_at"][:16]) for r in d["recent"]]
        self.make_table(recent, [("receipt", "Receipt"), ("amount", "Total"), ("payment", "Payment"), ("created", "Date")], rows, height=5, widths=[220,150,120,180])
        tk.Label(best,text="Best selling products",bg=BG,fg=INK,font=("Segoe UI",11,"bold")).pack(anchor="w",pady=(0,6))
        self.make_table(best,[("product","Product"),("qty","Units sold")],[(i,r["product_name"],r["qty"]) for i,r in enumerate(d["best"],1)],height=5,widths=[280,110])

    def page_products(self, parent):
        if self.user["role"]!="cashier":
            self.section_toolbar(parent, "Manage product variants, prices and images.", [("Add product", lambda: self.product_form(), True), ("Edit selected", lambda: self.product_form(self.selected_id(self.products_tree, "product")), False), ("Deactivate", self.deactivate_selected_product, False)])
        else:
            tk.Label(parent,text="Product catalog · view only",bg=BG,fg=MUTED).pack(anchor="w",pady=(4,14))
        rows = []
        for p in svc.stock_rows(self.con):
            status = "OUT OF STOCK" if p["quantity"] <= 0 else "LOW STOCK" if p["quantity"] <= p["minimum_stock"] else "SUFFICIENT"
            rows.append((p["id"],p["name"],p["sku"],p["category"],p["packaging_size"],f"{p['quantity']} {p['unit']}",status,
                         f"{setting(self.con,'currency','TSh')} {p['selling_price']:,}",p["supplier"] or "—",p["image_path"]))
        wrap=tk.Frame(parent,bg=CARD,highlightthickness=1,highlightbackground=LINE);wrap.pack(fill="both",expand=True)
        self.products_tree=ttk.Treeview(wrap,columns=["name","sku","category","pack","stock","status","price","supplier"],show="tree headings",height=18,style="Product.Treeview")
        ttk.Style().configure("Product.Treeview",rowheight=62)
        yscroll=ttk.Scrollbar(wrap,orient="vertical",command=self.products_tree.yview);xscroll=ttk.Scrollbar(wrap,orient="horizontal",command=self.products_tree.xview)
        self.products_tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set)
        self.products_tree.grid(row=0,column=0,sticky="nsew",padx=(6,0),pady=6);yscroll.grid(row=0,column=1,sticky="ns",pady=6);xscroll.grid(row=1,column=0,sticky="ew",padx=(6,0))
        wrap.grid_rowconfigure(0,weight=1);wrap.grid_columnconfigure(0,weight=1)
        self.products_tree.heading("#0",text="Photo");self.products_tree.column("#0",width=68,minwidth=60,anchor="center")
        for key,label,width in (("name","Product",180),("sku","SKU",120),("category","Category",140),("pack","Packaging",130),("stock","On hand",110),("status","Stock status",125),("price","Selling price",130),("supplier","Supplier",145)):
            self.products_tree.heading(key,text=label);self.products_tree.column(key,width=width,minwidth=70,anchor="w")
        self.product_photos={}
        for row in rows:
            photo=None
            try:
                if row[9]:
                    im=Image.open(row[9]);im.thumbnail((48,48));photo=ImageTk.PhotoImage(im);self.product_photos[row[0]]=photo
            except Exception:pass
            options={"text":"" if photo else "No photo","values":row[1:9],"tags":(row[6],)}
            if photo is not None:options["image"]=photo
            self.products_tree.insert("","end",iid=str(row[0]),**options)
        self.products_tree.tag_configure("LOW STOCK", foreground=ORANGE)
        self.products_tree.tag_configure("OUT OF STOCK", foreground=RED)
        self.products_tree.bind("<Double-1>", lambda _e: self.product_form(self.selected_id(self.products_tree, "product"), warn=False))

    def _product_options(self):
        categories = self.con.execute("SELECT id,name FROM categories WHERE active=1 ORDER BY name").fetchall()
        suppliers = self.con.execute("SELECT id,name FROM suppliers WHERE active=1 ORDER BY name").fetchall()
        return categories, suppliers

    def product_form(self, product_id=None, warn=True):
        categories, suppliers = self._product_options()
        p = self.con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone() if product_id else None
        category_map = {r["name"]: r["id"] for r in categories}
        supplier_map = {r["name"]: r["id"] for r in suppliers}
        initial = dict(p) if p else {"unit": "bottle", "perishable": 1, "active": 1}
        initial["category_name"] = next((r["name"] for r in categories if r["id"] == initial.get("category_id")), categories[0]["name"] if categories else "")
        initial["supplier_name"] = next((r["name"] for r in suppliers if r["id"] == initial.get("supplier_id")), "")
        initial["image_path"] = initial.get("image_path", "")
        initial["quantity"] = initial.get("quantity", 0)
        fields = [("name","Product name"),("sku","Product code / SKU"),("category_name","Category","combo",list(category_map)),
                  ("description","Description","multiline"),("packaging_size","Packaging / size"),
                  ("unit","Base unit","combo",["bottle","jar","packet","kilogram","gram","piece"]),
                  ("cost_price","Unit cost · TSh"),("selling_price","Selling price · TSh"),
                  ("quantity","Opening stock"),("minimum_stock","Minimum stock"),
                  ("supplier_name","Supplier","combo",[""]+list(supplier_map)),
                  ("perishable","Perishable product","check"),("active","Active","check"),
                  ("image_path","Product image","image")]
        dlg = FormDialog(self.root, "Edit product" if p else "Add a product", fields, initial=initial, width=650)
        def save_product(values):
            if values["image_path"]:
                src = Path(values["image_path"])
                if not src.exists():raise ValueError("The selected image file could not be found.")
                if src.parent != self.image_dir:
                    ext = src.suffix.lower()
                    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                        raise ValueError("Choose a JPG, JPEG, PNG or WEBP image.")
                    dest = self.image_dir / f"product-{product_id or 'new'}-{abs(hash(values['sku']))}-{os.urandom(3).hex()}{ext}"
                    shutil.copy2(src, dest)
                    values["image_path"] = str(dest)
            values["category_id"] = category_map[values.pop("category_name")]
            values["supplier_id"] = supplier_map.get(values.pop("supplier_name"), None)
            values["perishable"] = values["perishable"] == "1"
            values["active"] = values["active"] == "1"
            values["user_id"] = self.user["id"]
            svc.save_product(self.con, values, product_id)
            self.root.after(50, lambda: self.show_page("Products"))
            return values
        dlg.on_save = save_product

    def deactivate_selected_product(self):
        product_id = self.selected_id(self.products_tree, "product")
        if product_id and messagebox.askyesno("Deactivate product", "This product will be hidden from sales and new stock entries. Its history stays in the database.", parent=self.root):
            svc.deactivate_product(self.con, product_id, self.user["id"])
            self.show_page("Products")

    def product_choices(self, active=True):
        rows = self.con.execute("SELECT id,name,sku,quantity,unit FROM products WHERE active=? ORDER BY name", (int(active),)).fetchall()
        labels = [f"{r['sku']} · {r['name']} ({r['quantity']} {r['unit']})" for r in rows]
        return rows, labels

    def page_inventory(self, parent):
        self.section_toolbar(parent, "Stock history is recorded for each receipt, sale, adjustment and production batch.",
                             [("Receive stock", self.receive_stock_dialog, True), ("Adjust / damage", self.adjust_stock_dialog, False), ("Movement history", self.stock_history, False)])
        rows = []
        for p in svc.stock_rows(self.con):
            state = "OUT OF STOCK" if p["quantity"] <= 0 else "LOW STOCK" if p["quantity"] <= p["minimum_stock"] else "SUFFICIENT"
            lot = self.con.execute("SELECT MIN(expires_on) FROM stock_lots WHERE product_id=? AND quantity_remaining>0 AND expires_on IS NOT NULL", (p["id"],)).fetchone()[0]
            rows.append((p["id"],p["name"],p["sku"],p["packaging_size"],f"{p['quantity']} {p['unit']}",p["minimum_stock"],state,lot or "—"))
        tree = self.make_table(parent, [("name","Product"),("sku","SKU"),("pack","Packaging"),("stock","Available"),("minimum","Minimum"),("status","Indicator"),("expiry","Next expiry")], rows, widths=[200,130,150,120,90,120,120])
        for iid in tree.get_children():
            state = tree.item(iid,"values")[5]
            tree.item(iid,tags=(state,))
        tree.tag_configure("LOW STOCK", foreground=ORANGE)
        tree.tag_configure("OUT OF STOCK", foreground=RED)

    def receive_stock_dialog(self):
        products, labels = self.product_choices()
        if not products:
            messagebox.showinfo("No products", "Add a product before receiving stock.", parent=self.root)
            return
        id_by_label = {label: row["id"] for label, row in zip(labels, products)}
        suppliers=self.con.execute("SELECT id,name FROM suppliers WHERE active=1 ORDER BY name").fetchall()
        supplier_labels=["- Unspecified -"]+[r["name"] for r in suppliers];supplier_ids={r["name"]:r["id"] for r in suppliers}
        dlg = FormDialog(self.root, "Receive stock", [("product","Product","combo",labels),("quantity","Quantity"),
            ("unit_cost","Unit cost · TSh"),("expires_on","Expiry date · YYYY-MM-DD (optional)"),("supplier","Supplier","combo",supplier_labels),("reason","Source / reference")],
            initial={"product":labels[0],"quantity":"1","unit_cost":"0","expires_on":"","supplier":supplier_labels[0],"reason":"Supplier receipt"}, width=600)
        self.root.wait_window(dlg)
        if not dlg.values:
            return
        v = dlg.values
        try:
            svc.receive_stock(self.con, id_by_label[v["product"]], int(v["quantity"]), int(v["unit_cost"]), v["reason"], v["expires_on"], self.user["id"], supplier_ids.get(v["supplier"]))
            self.show_page("Inventory")
        except Exception as exc:
            messagebox.showerror("Stock not received", str(exc), parent=self.root)

    def adjust_stock_dialog(self):
        products, labels = self.product_choices()
        if not products:
            return
        id_by_label = {label: row["id"] for label, row in zip(labels, products)}
        dlg = FormDialog(self.root, "Adjust stock", [("product","Product","combo",labels),
            ("delta","Change in stock · use + or -"),("movement_type","Reason type","combo",["Adjustment","Damaged","Expired","Write-off"]),
            ("reason","Notes / reason")], initial={"product":labels[0],"delta":"-1","movement_type":"Adjustment"}, width=580)
        self.root.wait_window(dlg)
        if not dlg.values:
            return
        v = dlg.values
        try:
            svc.adjust_stock(self.con, id_by_label[v["product"]], int(v["delta"]), v["reason"], self.user["id"], v["movement_type"])
            self.show_page("Inventory")
        except Exception as exc:
            messagebox.showerror("Stock not adjusted", str(exc), parent=self.root)

    def stock_history(self):
        rows_db = self.con.execute(
            "SELECT m.id,p.name,p.sku,m.movement_type,m.quantity_delta,m.reason,m.reference,m.occurred_at,u.full_name "
            "FROM stock_movements m JOIN products p ON p.id=m.product_id LEFT JOIN users u ON u.id=m.user_id "
            "ORDER BY m.id DESC LIMIT 500"
        ).fetchall()
        win = tk.Toplevel(self.root)
        win.title("Stock movement history")
        win.geometry("1000x650")
        rows = [(r["id"],r["name"],r["sku"],r["movement_type"],r["quantity_delta"],r["reason"],r["reference"],r["occurred_at"][:16],r["full_name"] or "—") for r in rows_db]
        self.make_table(win, [("product","Product"),("sku","SKU"),("type","Movement"),("qty","Change"),("reason","Reason"),("ref","Reference"),("date","Date"),("user","Recorded by")], rows, height=25, widths=[170,110,125,70,175,140,145,120])

    def page_production(self, parent):
        self.section_toolbar(parent, "Record juice batches. Finished stock is added automatically; optional SKU:quantity ingredients consume stock.",
                             [("Record production batch", self.production_dialog, True)])
        rows = self.con.execute(
            "SELECT b.id,b.batch_code,p.name,b.produced_on,b.expires_on,b.quantity,b.unit_cost,b.ingredient_notes,u.full_name "
            "FROM production_batches b JOIN products p ON p.id=b.product_id LEFT JOIN users u ON u.id=b.created_by ORDER BY b.id DESC"
        ).fetchall()
        data = [(r["id"],r["batch_code"],r["name"],r["produced_on"],r["expires_on"] or "—",r["quantity"],
                 f"{setting(self.con,'currency','TSh')} {r['unit_cost']:,}",r["full_name"] or "—") for r in rows]
        tree = self.make_table(parent, [("batch","Batch number"),("product","Juice"),("made","Produced on"),("expiry","Expiry date"),("qty","Bottles"),("cost","Unit cost"),("by","Recorded by")], data, widths=[190,190,110,105,80,120,140])
        tree.bind("<Double-1>", lambda _e: self.show_production_inputs(tree))

    def show_production_inputs(self, tree):
        batch_id = self.selected_id(tree, "production batch")
        if not batch_id:
            return
        batch = self.con.execute("SELECT * FROM production_batches WHERE id=?", (batch_id,)).fetchone()
        inputs = self.con.execute("SELECT p.name,p.sku,i.quantity_used,p.unit FROM production_inputs i JOIN products p ON p.id=i.ingredient_product_id WHERE i.batch_id=?", (batch_id,)).fetchall()
        message = batch["ingredient_notes"] or "No ingredient notes recorded."
        if inputs:
            message += "\n\nStock consumed:\n" + "\n".join(f"{r['name']} ({r['sku']}): {r['quantity_used']} {r['unit']}" for r in inputs)
        messagebox.showinfo(f"Batch {batch['batch_code']}", message, parent=self.root)

    def production_dialog(self):
        products = self.con.execute("SELECT p.id,p.name,p.sku,p.packaging_size FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1 AND c.is_juice=1 ORDER BY p.name").fetchall()
        if not products:
            messagebox.showinfo("No juice products", "Add an active Homemade Juices product first.", parent=self.root)
            return
        labels = [f"{p['sku']} · {p['name']} · {p['packaging_size']}" for p in products]
        id_by_label = {label: p["id"] for label, p in zip(labels, products)}
        fields = [("product","Juice product","combo",labels),("batch_code","Batch number"),("produced_on","Production date · YYYY-MM-DD"),
                  ("quantity","Quantity produced"),("unit_cost","Production cost per unit · TSh"),
                  ("expires_on","Expiry date · YYYY-MM-DD (optional)"),
                  ("ingredient_notes","Ingredients · one SKU:quantity per line","multiline")]
        dlg = FormDialog(self.root, "Record juice production", fields, initial={"product":labels[0],"batch_code":"",
            "produced_on":date.today().isoformat(),"quantity":"1","unit_cost":"0","expires_on":"","ingredient_notes":""}, width=680)
        self.root.wait_window(dlg)
        if not dlg.values:
            return
        v = dlg.values
        v["product_id"] = id_by_label[v.pop("product")]
        v["user_id"] = self.user["id"]
        try:
            svc.record_production(self.con, v)
            self.show_page("Juice Production")
        except Exception as exc:
            messagebox.showerror("Batch not recorded", str(exc), parent=self.root)

    def page_pos(self, parent):
        tk.Label(parent, text="Build a sale, choose the payment method, then complete it to create a receipt and reduce stock.", bg=BG, fg=MUTED).pack(anchor="w", pady=(0, 12))
        split = tk.Frame(parent, bg=BG)
        split.pack(fill="both", expand=True)
        left = tk.Frame(split, bg=CARD, padx=20, pady=20, highlightthickness=1, highlightbackground=LINE)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        right = tk.Frame(split, bg=CARD, padx=20, pady=20, width=370, highlightthickness=1, highlightbackground=LINE)
        right.pack(side="right", fill="y")
        tk.Label(left, text="Select product", bg=CARD, fg=INK, font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(0, 12))
        products = self.con.execute("SELECT * FROM products WHERE active=1 AND quantity>0 ORDER BY name").fetchall()
        labels = [f"{p['sku']} · {p['name']} · {p['packaging_size']} · {p['quantity']} in stock · {setting(self.con,'currency','TSh')} {p['selling_price']:,}" for p in products]
        by_label = {label: p for label, p in zip(labels, products)}
        selected = tk.StringVar(value=labels[0] if labels else "")
        ttk.Combobox(left, textvariable=selected, values=labels, state="readonly").pack(fill="x", pady=(0, 12))
        qty = tk.StringVar(value="1")
        row = tk.Frame(left, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Quantity", bg=CARD, fg=INK).pack(side="left")
        ttk.Spinbox(row, from_=1, to=10000, textvariable=qty, width=8).pack(side="left", padx=10)
        ttk.Button(row, text="Add to sale", style="Primary.TButton", command=lambda: add_line()).pack(side="left", padx=7)
        tk.Label(left, text="Items in this sale", bg=CARD, fg=INK, font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(25, 10))
        cart_tree = self.make_table(left, [("product","Product"),("size","Packaging"),("qty","Qty"),("price","Unit price"),("total","Line total")], [], height=12, widths=[190,125,55,110,115])
        self.cart = []
        def render_cart():
            for item in cart_tree.get_children():
                cart_tree.delete(item)
            for i, line in enumerate(self.cart):
                p = line["product"]
                cart_tree.insert("","end",iid=str(i),values=(p["name"],p["packaging_size"],line["quantity"],f"{setting(self.con,'currency','TSh')} {p['selling_price']:,}",f"{setting(self.con,'currency','TSh')} {p['selling_price']*line['quantity']:,}"))
            subtotal.set(str(sum(x["quantity"]*x["product"]["selling_price"] for x in self.cart)))
            update_due()
        def add_line():
            if selected.get() not in by_label:
                return
            p = by_label[selected.get()]
            try:
                n = int(qty.get())
                already = sum(x["quantity"] for x in self.cart if x["product"]["id"]==p["id"])
                if n <= 0 or already+n > p["quantity"]:
                    raise ValueError(f"Only {p['quantity']-already} more {p['unit']} available.")
                existing = next((x for x in self.cart if x["product"]["id"]==p["id"]), None)
                if existing:
                    existing["quantity"] += n
                else:
                    self.cart.append({"product":p,"product_id":p["id"],"quantity":n})
                render_cart()
            except Exception as exc:
                messagebox.showerror("Quantity not added", str(exc), parent=self.root)
        ttk.Button(left, text="Remove selected line", command=lambda: remove_line()).pack(anchor="w", pady=(8,0))
        def remove_line():
            if cart_tree.selection():
                self.cart.pop(int(cart_tree.selection()[0]))
                render_cart()
        tk.Label(right, text="Payment summary", bg=CARD, fg=INK, font=("Segoe UI", 13, "bold")).pack(anchor="w")
        tk.Label(right, text="Subtotal · TSh", bg=CARD, fg=MUTED).pack(anchor="w", pady=(20, 4))
        subtotal = tk.StringVar(value="0")
        tk.Label(right, textvariable=subtotal, bg=CARD, fg=INK, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(right, text="Authorized discount · TSh", bg=CARD, fg=MUTED).pack(anchor="w", pady=(18,4))
        discount = tk.StringVar(value="0")
        discount_entry=ttk.Entry(right,textvariable=discount,state="disabled" if self.user["role"]=="cashier" else "normal")
        discount_entry.pack(fill="x")
        tk.Label(right,text="Total due · TSh",bg=CARD,fg=MUTED).pack(anchor="w",pady=(18,4))
        due=tk.StringVar(value="0")
        tk.Label(right,textvariable=due,bg=CARD,fg=GREEN,font=("Segoe UI",20,"bold")).pack(anchor="w")
        def update_due(*_args):
            try:due.set(f"{max(0,int(subtotal.get())-int(discount.get())):,}")
            except ValueError:due.set("Check discount")
        discount.trace_add("write",update_due)
        tk.Label(right, text="Payment method", bg=CARD, fg=MUTED).pack(anchor="w", pady=(18,4))
        payment = tk.StringVar(value="Cash")
        ttk.Combobox(right, textvariable=payment, values=["Cash","Mobile money","Bank","Other"], state="readonly").pack(fill="x")
        tk.Label(right, text="Customer (optional)", bg=CARD, fg=MUTED).pack(anchor="w", pady=(18,4))
        customers = self.con.execute("SELECT id,name,phone FROM customers ORDER BY name").fetchall()
        customer_labels = ["Walk-in customer"] + [f"{c['name']} · {c['phone']}" for c in customers]
        customer_var = tk.StringVar(value=customer_labels[0])
        ttk.Combobox(right, textvariable=customer_var, values=customer_labels, state="readonly").pack(fill="x")
        customer_ids = {label:c["id"] for label,c in zip(customer_labels[1:],customers)}
        ttk.Button(right, text="Complete sale", style="Primary.TButton", command=lambda: complete()).pack(fill="x", pady=(25,8), ipady=5)
        tk.Label(right, text="Cash, mobile money, bank and other payments are recorded locally.", bg=CARD, fg=MUTED, wraplength=300, justify="left", font=("Segoe UI", 8)).pack(anchor="w")
        def complete():
            try:
                sale_id, receipt, total = svc.complete_sale(self.con,self.cart,int(discount.get()),payment.get(),self.user["id"],customer_ids.get(customer_var.get()))
                receipt_text = self.receipt_text(sale_id)
                receipt_dir = self.data_dir / "receipts"
                receipt_dir.mkdir(parents=True,exist_ok=True)
                (receipt_dir / f"{receipt}.txt").write_text(receipt_text,encoding="utf-8")
                self.cart = []
                messagebox.showinfo("Sale completed", f"Receipt {receipt}\nTotal: {setting(self.con,'currency','TSh')} {total:,}\nA local receipt copy is saved under Business Management System/receipts.", parent=self.root)
                self.show_receipt(sale_id)
            except Exception as exc:
                messagebox.showerror("Sale not completed",str(exc),parent=self.root)

    def receipt_text(self, sale_id):
        sale = self.con.execute("SELECT s.*,c.name customer FROM sales s LEFT JOIN customers c ON c.id=s.customer_id WHERE s.id=?", (sale_id,)).fetchone()
        items = self.con.execute("SELECT * FROM sale_items WHERE sale_id=? ORDER BY id", (sale_id,)).fetchall()
        cur = setting(self.con,"currency","TSh")
        lines = [setting(self.con,"company_name","THE BEST PRODUCT TZ"), setting(self.con,"phone",""), setting(self.con,"address",""),
                 "="*38, f"Receipt: {sale['receipt_no']}", f"Date: {sale['created_at']}", f"Customer: {sale['customer'] or 'Walk-in customer'}", f"Payment: {sale['payment_method']}", "="*38]
        for item in items:
            lines.extend([item["product_name"], f"  {item['quantity']} x {cur} {item['unit_price']:,}  =  {cur} {item['line_total']:,}"])
        lines.extend(["="*38, f"Subtotal: {cur} {sale['subtotal']:,}", f"Discount: {cur} {sale['discount']:,}", f"TOTAL: {cur} {sale['total']:,}", "="*38, setting(self.con,"receipt_footer","Thank you.")])
        return "\n".join(line for line in lines if line is not None)

    def show_receipt(self, sale_id):
        win = tk.Toplevel(self.root)
        win.title("Sales receipt")
        win.geometry("470x610")
        win.configure(bg=BG)
        text = tk.Text(win, wrap="none", bg=CARD, fg=INK, padx=24, pady=22, font=("Consolas", 10), relief="flat")
        text.pack(fill="both", expand=True, padx=15, pady=15)
        text.insert("1.0", self.receipt_text(sale_id))
        text.configure(state="disabled")
        ttk.Button(win, text="Save a copy…", command=lambda: self.save_receipt_copy(sale_id)).pack(pady=(0,14))

    def save_receipt_copy(self, sale_id):
        sale = self.con.execute("SELECT receipt_no FROM sales WHERE id=?", (sale_id,)).fetchone()
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".txt", initialfile=f"{sale['receipt_no']}.txt", filetypes=[("Text receipt","*.txt")])
        if path:
            Path(path).write_text(self.receipt_text(sale_id),encoding="utf-8")

    def page_sales(self, parent):
        self.section_toolbar(parent, "Review completed sales and open a receipt by selecting a transaction.", [("Open receipt", lambda: self.open_selected_receipt(tree), False)])
        rows_db = self.con.execute("SELECT id,receipt_no,created_at,subtotal,discount,total,payment_method,status FROM sales ORDER BY id DESC LIMIT 1000").fetchall()
        rows = [(r["id"],r["receipt_no"],r["created_at"][:16],f"{setting(self.con,'currency','TSh')} {r['subtotal']:,}",f"{setting(self.con,'currency','TSh')} {r['discount']:,}",f"{setting(self.con,'currency','TSh')} {r['total']:,}",r["payment_method"],r["status"].title()) for r in rows_db]
        tree = self.make_table(parent, [("receipt","Receipt"),("date","Date"),("subtotal","Subtotal"),("discount","Discount"),("total","Total"),("payment","Payment"),("status","Status")], rows, height=22, widths=[220,150,135,120,135,130,110])
        tree.bind("<Double-1>", lambda _e: self.open_selected_receipt(tree))

    def open_selected_receipt(self, tree):
        sale_id = self.selected_id(tree, "sale")
        if sale_id:
            self.show_receipt(sale_id)

    def page_expenses(self, parent):
        self.section_toolbar(parent, "Record operating costs. Profit estimates use these recorded costs and sale cost snapshots.", [("Add expense", self.expense_dialog, True)])
        today = date.today()
        start_week = today - timedelta(days=today.weekday())
        start_month = today.replace(day=1)
        totals = [self.con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE occurred_on>=?",(d.isoformat(),)).fetchone()[0] for d in (today,start_week,start_month)]
        cards = tk.Frame(parent,bg=BG)
        cards.pack(fill="x",pady=(0,14))
        for i,(label,total) in enumerate(zip(("Today","This week","This month"),totals)):
            self.card(cards,label,f"{setting(self.con,'currency','TSh')} {total:,}").pack(side="left",fill="x",expand=True,padx=(0 if i==0 else 9,0))
        rows_db = self.con.execute("SELECT e.id,e.occurred_on,e.category,e.description,e.amount,e.payment_method,s.name supplier FROM expenses e LEFT JOIN suppliers s ON s.id=e.supplier_id ORDER BY e.occurred_on DESC,e.id DESC LIMIT 1000").fetchall()
        rows = [(r["id"],r["occurred_on"],r["category"],r["description"],f"{setting(self.con,'currency','TSh')} {r['amount']:,}",r["payment_method"],r["supplier"] or "—") for r in rows_db]
        self.make_table(parent, [("date","Date"),("category","Category"),("description","Description"),("amount","Amount"),("payment","Payment"),("supplier","Supplier")], rows, height=18, widths=[110,150,260,145,140,170])

    def expense_dialog(self):
        suppliers = self.con.execute("SELECT id,name FROM suppliers WHERE active=1 ORDER BY name").fetchall()
        labels = ["— no supplier —"]+[r["name"] for r in suppliers]
        supplier_ids = {r["name"]:r["id"] for r in suppliers}
        dlg = FormDialog(self.root,"Record an expense",[("category","Expense category","combo",["Raw materials","Fruit purchases","Honey purchases","Chia seed purchases","Packaging materials","Bottles and containers","Transportation","Electricity","Salaries","Marketing","Other"]),
            ("description","Description"),("amount","Amount · TSh"),("occurred_on","Date · YYYY-MM-DD"),
            ("payment_method","Payment method","combo",["Cash","Mobile money","Bank","Other"]),("supplier","Supplier","combo",labels)],
            initial={"category":"Other","amount":"0","occurred_on":date.today().isoformat(),"payment_method":"Cash","supplier":labels[0]},width=620)
        self.root.wait_window(dlg)
        if not dlg.values:return
        v=dlg.values
        try:
            svc.add_expense(self.con,{**v,"supplier_id":supplier_ids.get(v["supplier"]),"user_id":self.user["id"]})
            self.show_page("Expenses")
        except Exception as exc:messagebox.showerror("Expense not saved",str(exc),parent=self.root)

    def page_contacts(self,parent,table):
        noun=table[:-1].title()
        self.section_toolbar(parent,f"Manage {table} details for purchasing and customer sales.",[(f"Add {noun.lower()}",lambda:self.contact_form(table),True),("Edit selected",lambda:self.contact_form(table,self.selected_id(tree,noun.lower())),False)])
        rows_db=self.con.execute(f"SELECT id,name,phone,email,address FROM {table} ORDER BY name").fetchall()
        rows=[(r["id"],r["name"],r["phone"],r["email"],r["address"]) for r in rows_db]
        tree=self.make_table(parent,[("name","Name"),("phone","Phone"),("email","Email"),("address","Address")],rows,height=20,widths=[220,150,220,350])
        tree.bind("<Double-1>",lambda _e:self.contact_form(table,self.selected_id(tree,noun.lower())))

    def contact_form(self,table,contact_id=None):
        row=self.con.execute(f"SELECT * FROM {table} WHERE id=?",(contact_id,)).fetchone() if contact_id else None
        fields=[("name","Name"),("phone","Phone"),("email","Email"),("address","Address"),("notes","Notes","multiline")]
        dlg=FormDialog(self.root,f"{'Edit' if row else 'Add'} {table[:-1]}",fields,initial=dict(row) if row else {},width=600)
        self.root.wait_window(dlg)
        if not dlg.values:return
        try:
            svc.save_contact(self.con,table,{**dlg.values,"user_id":self.user["id"]},contact_id)
            self.show_page("Suppliers" if table=="suppliers" else "Customers")
        except Exception as exc:messagebox.showerror("Details not saved",str(exc),parent=self.root)

    def page_analytics(self,parent):
        d=svc.dashboard_data(self.con)
        tk.Label(parent,text="Recorded performance only · profitability is an estimate based on saved product costs and expenses.",bg=BG,fg=MUTED).pack(anchor="w",pady=(0,12))
        monthly=[]
        today=date.today()
        for offset in range(5,-1,-1):
            idx=today.year*12+today.month-1-offset
            year,month=divmod(idx,12);month+=1
            first=date(year,month,1)
            last=date(year+int(month==12),1 if month==12 else month+1,1)
            revenue=self.con.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE status='completed' AND date(created_at)>=? AND date(created_at)<?",(first.isoformat(),last.isoformat())).fetchone()[0]
            expense=self.con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE occurred_on>=? AND occurred_on<?",(first.isoformat(),last.isoformat())).fetchone()[0]
            monthly.append((first.strftime("%b %y"),revenue,expense))
        first_chart=self.chart(parent,"Revenue by month · last 6 calendar months",[r[1] for r in monthly],labels=[r[0] for r in monthly])
        first_chart.pack(fill="x",pady=(0,12))
        second=tk.Frame(parent,bg=BG);second.pack(fill="both",expand=True)
        self.chart(second,"Sales vs recorded expenses · monthly revenue",[r[1] for r in monthly],color=GREEN,labels=[r[0] for r in monthly]).pack(side="left",fill="both",expand=True,padx=(0,8))
        self.chart(second,"Inventory status · active products",[d["products"]-d["low"]-d["out"],d["low"],d["out"]],color="#4c9c7e",labels=["Sufficient","Low","Out"],horizontal=True).pack(side="left",fill="both",expand=True,padx=(8,0))
        categories=self.con.execute("SELECT c.name,COALESCE(SUM(si.line_total),0) amount FROM sale_items si JOIN sales s ON s.id=si.sale_id JOIN products p ON p.id=si.product_id JOIN categories c ON c.id=p.category_id WHERE s.status='completed' GROUP BY c.id ORDER BY amount DESC").fetchall()
        self.chart(parent,"Category performance · recorded sales",[r["amount"] for r in categories],color="#9c7a45",labels=[r["name"] for r in categories],horizontal=True).pack(fill="x",pady=(12,0))

    def page_advisor(self,parent):
        tk.Label(parent,text="Offline rules based on your recorded stock, expiry dates and transactions. These are prompts for review, not guaranteed forecasts.",bg=BG,fg=MUTED,wraplength=1000,justify="left").pack(anchor="w",pady=(0,18))
        messages=svc.advisor_messages(self.con)
        for i,message in enumerate(messages):
            tone=ORANGE if any(word in message.lower() for word in ("low","out of stock","expires","below")) else GREEN
            card=tk.Frame(parent,bg=CARD,padx=18,pady=14,highlightthickness=1,highlightbackground=LINE)
            card.pack(fill="x",pady=5)
            tk.Label(card,text=f"{i+1:02d}",bg=PALE,fg=tone,font=("Segoe UI",10,"bold"),width=4,pady=6).pack(side="left",anchor="n",padx=(0,14))
            tk.Label(card,text=message,bg=CARD,fg=INK,font=("Segoe UI",10),wraplength=930,justify="left").pack(side="left",fill="x",expand=True,pady=7)
        tk.Label(parent,text="Rules refresh when this page opens. No external service or internet connection is used.",bg=BG,fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",pady=12)

    def page_reports(self,parent):
        tk.Label(parent,text="Choose a report and date range, preview the recorded rows, then export a local PDF or Excel workbook.",bg=BG,fg=MUTED).pack(anchor="w",pady=(0,10))
        filters=tk.Frame(parent,bg=CARD,padx=15,pady=12,highlightthickness=1,highlightbackground=LINE)
        filters.pack(fill="x",pady=(0,12))
        kind=tk.StringVar(value="Sales")
        start=tk.StringVar(value=date.today().replace(day=1).isoformat())
        end=tk.StringVar(value=date.today().isoformat())
        cat=tk.StringVar(value="All categories")
        categories=self.con.execute("SELECT id,name FROM categories WHERE active=1 ORDER BY name").fetchall()
        cat_ids={r["name"]:r["id"] for r in categories}
        for label,var,values,width in (("Report",kind,["Sales","Inventory","Production","Product performance","Expenses","Profit and loss","Stock movements","Expiry"],22),
                                       ("From",start,None,12),("To",end,None,12),("Category",cat,["All categories"]+[r["name"] for r in categories],20)):
            tk.Label(filters,text=label,bg=CARD,fg=MUTED,font=("Segoe UI",8,"bold")).pack(side="left",padx=(0,5))
            if values is not None:
                ttk.Combobox(filters,textvariable=var,values=values,state="readonly",width=width).pack(side="left",padx=(0,15))
            else:
                ttk.Entry(filters,textvariable=var,width=width).pack(side="left",padx=(0,15))
        current={"headers":[],"rows":[],"title":"Report"}
        table_box=tk.Frame(parent,bg=BG)
        table_box.pack(fill="both",expand=True)
        def build_report():
            try:
                s=date.fromisoformat(start.get());e=date.fromisoformat(end.get())
                if s>e:raise ValueError("The From date must be on or before the To date.")
                category_id=cat_ids.get(cat.get())
                title=kind.get();headers=[];rows=[]
                if title=="Sales":
                    headers=["Receipt","Date","Payment","Product","SKU","Packaging","Qty","Unit price","Unit cost","Sales","Discount share","Net sales","Cost of goods"]
                    for r in svc.sales_report_rows(self.con,start.get(),end.get(),category_id):
                        rows.append([r["receipt_no"],r["created_at"][:16],r["payment_method"],r["product_name"],r["sku"],r["packaging_size"],r["quantity"],r["unit_price"],r["unit_cost"],r["line_total"],r["line_discount"],r["line_total"]-r["line_discount"],r["line_cost"] or r["unit_cost"]*r["quantity"]])
                elif title=="Inventory":
                    headers=["Product","SKU","Category","Packaging","Unit","On hand","Minimum","Cost","Price","Stock state"]
                    for p in svc.stock_rows(self.con):
                        if category_id and p["category_id"]!=category_id:continue
                        state="Out of stock" if p["quantity"]<=0 else "Low stock" if p["quantity"]<=p["minimum_stock"] else "Sufficient"
                        rows.append([p["name"],p["sku"],p["category"],p["packaging_size"],p["unit"],p["quantity"],p["minimum_stock"],p["cost_price"],p["selling_price"],state])
                elif title=="Production":
                    headers=["Batch","Product","Produced on","Expiry","Quantity","Unit cost","Ingredients"]
                    q="SELECT b.*,p.name,p.category_id FROM production_batches b JOIN products p ON p.id=b.product_id WHERE date(b.produced_on) BETWEEN ? AND ?";args=[start.get(),end.get()]
                    if category_id:q+=" AND p.category_id=?";args.append(category_id)
                    for r in self.con.execute(q+" ORDER BY b.produced_on DESC",args):rows.append([r["batch_code"],r["name"],r["produced_on"],r["expires_on"] or "",r["quantity"],r["unit_cost"],r["ingredient_notes"]])
                elif title=="Product performance":
                    headers=["Product","SKU","Category","Units sold","Sales","Estimated gross profit"]
                    q="SELECT si.product_name,si.sku,p.category_id,c.name,SUM(si.quantity) qty,SUM(si.line_total-si.line_discount) sales,SUM(si.line_total-si.line_discount-CASE WHEN si.line_cost>0 THEN si.line_cost ELSE si.quantity*si.unit_cost END) gross FROM sale_items si JOIN sales s ON s.id=si.sale_id LEFT JOIN products p ON p.id=si.product_id LEFT JOIN categories c ON c.id=p.category_id WHERE date(s.created_at) BETWEEN ? AND ? AND s.status='completed'";args=[start.get(),end.get()]
                    if category_id:q+=" AND p.category_id=?";args.append(category_id)
                    q+=" GROUP BY si.product_name,si.sku,p.category_id ORDER BY sales DESC"
                    for r in self.con.execute(q,args):rows.append([r["product_name"],r["sku"],r["name"] or "Archived",r["qty"],r["sales"],r["gross"]])
                elif title=="Expenses":
                    headers=["Date","Category","Description","Payment","Supplier","Amount"]
                    q="SELECT e.*,s.name supplier FROM expenses e LEFT JOIN suppliers s ON s.id=e.supplier_id WHERE e.occurred_on BETWEEN ? AND ?";args=[start.get(),end.get()]
                    for r in self.con.execute(q+" ORDER BY e.occurred_on DESC",args):rows.append([r["occurred_on"],r["category"],r["description"],r["payment_method"],r["supplier"] or "",r["amount"]])
                elif title=="Profit and loss":
                    headers=["From","To","Sales revenue","Discounts","Cost of goods sold","Gross profit","Operating expenses","Estimated net profit"]
                    q="SELECT COALESCE(SUM(total),0),COALESCE(SUM(discount),0) FROM sales WHERE status='completed' AND date(created_at) BETWEEN ? AND ?";revenue,discounts=self.con.execute(q,(start.get(),end.get())).fetchone()
                    cogs=self.con.execute("SELECT COALESCE(SUM(CASE WHEN si.line_cost>0 THEN si.line_cost ELSE si.quantity*si.unit_cost END),0) FROM sale_items si JOIN sales s ON s.id=si.sale_id WHERE s.status='completed' AND date(s.created_at) BETWEEN ? AND ?",(start.get(),end.get())).fetchone()[0]
                    expenses=self.con.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE occurred_on BETWEEN ? AND ?",(start.get(),end.get())).fetchone()[0]
                    rows=[[start.get(),end.get(),revenue,discounts,cogs,revenue-cogs,expenses,revenue-cogs-expenses]]
                elif title=="Stock movements":
                    headers=["Date","Product","SKU","Movement","Change","Reason","Reference","Unit cost"]
                    q="SELECT m.*,p.name,p.sku,p.category_id FROM stock_movements m JOIN products p ON p.id=m.product_id WHERE date(m.occurred_at) BETWEEN ? AND ?";args=[start.get(),end.get()]
                    if category_id:q+=" AND p.category_id=?";args.append(category_id)
                    for r in self.con.execute(q+" ORDER BY m.occurred_at DESC",args):rows.append([r["occurred_at"],r["name"],r["sku"],r["movement_type"],r["quantity_delta"],r["reason"],r["reference"],r["unit_cost"]])
                else:
                    headers=["Expiry date","Product","SKU","Batch / lot","Remaining","Unit"]
                    q="SELECT l.*,p.name,p.sku,p.unit,p.category_id FROM stock_lots l JOIN products p ON p.id=l.product_id WHERE l.quantity_remaining>0 AND l.expires_on BETWEEN ? AND ?";args=[start.get(),end.get()]
                    if category_id:q+=" AND p.category_id=?";args.append(category_id)
                    for r in self.con.execute(q+" ORDER BY l.expires_on",args):rows.append([r["expires_on"],r["name"],r["sku"],r["lot_code"],r["quantity_remaining"],r["unit"]])
                current.update(headers=headers,rows=rows,title=title)
                for child in table_box.winfo_children():child.destroy()
                cols=[(f"c{i}",head) for i,head in enumerate(headers)]
                data=[(idx,*row) for idx,row in enumerate(rows,1)]
                table=self.make_table(table_box,cols,data,height=18,widths=[150]*len(headers))
                status=f"{len(rows)} rows · {title} · {s.isoformat()} to {e.isoformat()}"
                footer.configure(text=status)
            except Exception as exc:
                messagebox.showerror("Report not generated",str(exc),parent=self.root)
        controls=tk.Frame(parent,bg=BG)
        controls.pack(fill="x",pady=(10,0))
        footer=tk.Label(controls,text="Choose filters and select Preview report.",bg=BG,fg=MUTED)
        footer.pack(side="left")
        def export(fmt):
            if not current["headers"]:
                messagebox.showinfo("Preview first","Preview a report before exporting it.",parent=self.root);return
            ext=".pdf" if fmt=="PDF" else ".xlsx"
            path=filedialog.asksaveasfilename(parent=self.root,defaultextension=ext,initialfile=f"TBP-{current['title'].lower().replace(' ','-')}-{date.today().isoformat()}{ext}",filetypes=[(f"{fmt} report",f"*{ext}")])
            if not path:return
            try:
                if fmt=="PDF":export_pdf(path,current["title"],current["headers"],current["rows"])
                else:export_xlsx(path,current["title"],current["headers"],current["rows"])
                messagebox.showinfo("Report exported",f"Saved report to:\n{path}",parent=self.root)
            except Exception as exc:messagebox.showerror("Export failed",str(exc),parent=self.root)
        ttk.Button(controls,text="Export Excel",command=lambda:export("Excel")).pack(side="right",padx=(8,0))
        ttk.Button(controls,text="Export PDF",command=lambda:export("PDF")).pack(side="right",padx=(8,0))
        ttk.Button(controls,text="Preview report",style="Primary.TButton",command=build_report).pack(side="right",padx=(8,0))

    def page_gallery(self,parent):
        self.section_toolbar(parent,"Product photos are copied into the local application folder and work without internet.",[("Open Products",lambda:self.show_page("Products"),False)])
        canvas=tk.Canvas(parent,bg=BG,highlightthickness=0)
        scroll=ttk.Scrollbar(parent,orient="vertical",command=canvas.yview)
        inner=tk.Frame(canvas,bg=BG)
        inner.bind("<Configure>",lambda _e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0),window=inner,anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y")
        products=self.con.execute("SELECT p.id,p.name,p.sku,p.packaging_size,p.image_path,c.name category FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1 ORDER BY p.name").fetchall()
        for idx,p in enumerate(products):
            card=tk.Frame(inner,bg=CARD,padx=14,pady=14,width=235,height=230,highlightthickness=1,highlightbackground=LINE)
            card.grid(row=idx//4,column=idx%4,sticky="nsew",padx=7,pady=7);card.grid_propagate(False)
            img_label=tk.Label(card,bg="#f0f4f1",width=180,height=125,text="No product photo",fg=MUTED)
            img_label.pack(fill="x")
            try:
                im=Image.open(p["image_path"]);im.thumbnail((180,125));photo=ImageTk.PhotoImage(im);self.image_refs.append(photo);img_label.configure(image=photo,text="")
            except Exception:pass
            tk.Label(card,text=p["name"],bg=CARD,fg=INK,font=("Segoe UI",10,"bold"),anchor="w").pack(fill="x",pady=(10,2))
            tk.Label(card,text=f"{p['sku']}  ·  {p['packaging_size']}\n{p['category']}",bg=CARD,fg=MUTED,font=("Segoe UI",8),justify="left",anchor="w").pack(fill="x")
        for col in range(4):inner.grid_columnconfigure(col,weight=1)
        if not products:tk.Label(inner,text="No active products yet.",bg=BG,fg=MUTED).pack(padx=20,pady=20)

    def page_users(self,parent):
        if self.user["role"]!="admin":
            tk.Label(parent,text="Only an administrator can manage user accounts.",bg=BG,fg=RED).pack(anchor="w");return
        self.section_toolbar(parent,"Passwords are stored as PBKDF2 hashes. New or reset passwords must be changed at sign-in.",[("Add user",lambda:self.user_form(),True),("Edit selected",lambda:self.user_form(self.selected_id(tree,"user")),False)])
        db_rows=self.con.execute("SELECT id,username,full_name,role,active,created_at FROM users ORDER BY username").fetchall()
        rows=[(r["id"],r["username"],r["full_name"],r["role"].title(),"Active" if r["active"] else "Disabled",r["created_at"][:10]) for r in db_rows]
        tree=self.make_table(parent,[("user","Username"),("name","Full name"),("role","Role"),("active","Status"),("created","Created")],rows,height=18,widths=[150,220,130,120,150])
        tree.bind("<Double-1>",lambda _e:self.user_form(self.selected_id(tree,"user")))

    def user_form(self,user_id=None):
        row=self.con.execute("SELECT * FROM users WHERE id=?",(user_id,)).fetchone() if user_id else None
        if row and row["id"]==self.user["id"] and row["username"]=="admin" and row["role"]!="admin":
            messagebox.showerror("Administrator required","The last administrator account must retain the administrator role.",parent=self.root);return
        fields=[("username","Username"),("full_name","Full name"),("role","Role","combo",["admin","manager","cashier"]),("active","Account active","check"),("password","New password · blank to keep","password")]
        initial=dict(row) if row else {"role":"cashier","active":1}
        dlg=FormDialog(self.root,"Edit user" if row else "Add user",fields,initial=initial,width=600)
        self.root.wait_window(dlg)
        if not dlg.values:return
        try:
            svc.save_user(self.con,{**dlg.values,"user_id":self.user["id"]},user_id)
            self.show_page("User Management")
        except sqlite3.IntegrityError as exc:messagebox.showerror("Username already used","Choose a different username.",parent=self.root)
        except Exception as exc:messagebox.showerror("User not saved",str(exc),parent=self.root)

    def page_settings(self,parent):
        if self.user["role"]!="admin":
            tk.Label(parent,text="Only an administrator can change business settings.",bg=BG,fg=RED).pack(anchor="w");return
        tk.Label(parent,text="These values appear in receipts and business summaries. Product categories can be added below.",bg=BG,fg=MUTED,wraplength=900,justify="left").pack(anchor="w",pady=(0,14))
        values={k:setting(self.con,k,d) for k,d in {"company_name":"THE BEST PRODUCT TZ","phone":"","email":"","address":"","currency":"TSh","receipt_footer":"Thank you for choosing local and natural.","low_stock_days":"30","theme":"Green","logo_path":""}.items()}
        form=tk.Frame(parent,bg=CARD,padx=20,pady=18,highlightthickness=1,highlightbackground=LINE)
        form.pack(fill="x")
        vars={}
        row=0
        for key,label in (("company_name","Company name"),("phone","Business phone"),("email","Business email"),("currency","Currency code (for example TSh)"),("receipt_footer","Receipt footer"),("low_stock_days","Expiry alert window in days")):
            tk.Label(form,text=label,bg=CARD,fg=INK,font=("Segoe UI",9,"bold")).grid(row=row,column=0,sticky="w",padx=(0,18),pady=7)
            var=tk.StringVar(value=values[key]);vars[key]=var
            ttk.Entry(form,textvariable=var,width=52).grid(row=row,column=1,sticky="ew",pady=6)
            row+=1
        tk.Label(form,text="Business address",bg=CARD,fg=INK,font=("Segoe UI",9,"bold")).grid(row=row,column=0,sticky="nw",padx=(0,18),pady=7)
        address=tk.Text(form,width=50,height=3,wrap="word",font=("Segoe UI",10));address.insert("1.0",values["address"]);address.grid(row=row,column=1,sticky="ew",pady=6);row+=1
        tk.Label(form,text="Accent colour",bg=CARD,fg=INK,font=("Segoe UI",9,"bold")).grid(row=row,column=0,sticky="w",padx=(0,18),pady=7)
        theme=tk.StringVar(value=values["theme"]);vars["theme"]=theme
        ttk.Combobox(form,textvariable=theme,values=["Green","Ocean","Olive"],state="readonly",width=48).grid(row=row,column=1,sticky="w",pady=6);row+=1
        tk.Label(form,text="Company logo",bg=CARD,fg=INK,font=("Segoe UI",9,"bold")).grid(row=row,column=0,sticky="w",padx=(0,18),pady=7)
        logo_var=tk.StringVar(value=values["logo_path"]);vars["logo_path"]=logo_var
        logo_row=tk.Frame(form,bg=CARD);logo_row.grid(row=row,column=1,sticky="ew",pady=6)
        ttk.Entry(logo_row,textvariable=logo_var,width=38).pack(side="left",fill="x",expand=True)
        def browse_logo():
            path=filedialog.askopenfilename(parent=self.root,title="Choose a company logo",filetypes=[("Image files","*.jpg *.jpeg *.png *.webp")])
            if path:logo_var.set(path)
        ttk.Button(logo_row,text="Browse...",command=browse_logo).pack(side="left",padx=(8,0));row+=1
        form.grid_columnconfigure(1,weight=1)
        def save_settings():
            try:
                vals={key:var.get() for key,var in vars.items()};vals["address"]=address.get("1.0","end").strip()
                if not vals["company_name"].strip():raise ValueError("Company name is required.")
                if vals["low_stock_days"] and int(vals["low_stock_days"])<0:raise ValueError("Expiry alert days cannot be negative.")
                if vals["logo_path"]:
                    src=Path(vals["logo_path"])
                    if src.exists() and src.parent!=self.image_dir:
                        ext=src.suffix.lower()
                        if ext not in {".jpg",".jpeg",".png",".webp"}:raise ValueError("Choose a JPG, JPEG, PNG or WEBP logo.")
                        dest=self.image_dir/f"business-logo{ext}";shutil.copy2(src,dest);vals["logo_path"]=str(dest)
                svc.save_settings(self.con,vals,self.user["id"])
                global GREEN,GREEN_DARK
                GREEN,GREEN_DARK={"Green":("#13795b","#0b5a43"),"Ocean":("#206a86","#15475b"),"Olive":("#657b3f","#485c2b")}.get(vals["theme"],("#13795b","#0b5a43"))
                self.root.title(f"{vals['company_name']} - TBP-BMS");self._style();self.show_page("Settings")
                messagebox.showinfo("Settings saved","Business settings have been saved locally.",parent=self.root)
            except Exception as exc:messagebox.showerror("Settings not saved",str(exc),parent=self.root)
        ttk.Button(form,text="Save settings",style="Primary.TButton",command=save_settings).grid(row=row,column=1,sticky="w",pady=(15,4))
        category_box=tk.Frame(parent,bg=CARD,padx=18,pady=14,highlightthickness=1,highlightbackground=LINE)
        category_box.pack(fill="x",pady=(14,0))
        top=tk.Frame(category_box,bg=CARD);top.pack(fill="x")
        tk.Label(top,text="Product categories",bg=CARD,fg=INK,font=("Segoe UI",10,"bold")).pack(side="left")
        ttk.Button(top,text="Add category",command=self.add_category).pack(side="right")
        for category in self.con.execute("SELECT id,name,active FROM categories ORDER BY active DESC,name"):
            line=tk.Frame(category_box,bg=CARD);line.pack(fill="x",pady=2)
            tk.Label(line,text=f"- {category['name']}"+("" if category["active"] else " (inactive)"),bg=CARD,fg=MUTED,anchor="w").pack(side="left",fill="x",expand=True)
            ttk.Button(line,text="Edit",command=lambda c=category:self.edit_category(c["id"],c["name"])).pack(side="right",padx=3)
            ttk.Button(line,text="Deactivate" if category["active"] else "Reactivate",command=lambda c=category:self.toggle_category(c["id"],c["active"])).pack(side="right",padx=3)

    def add_category(self):
        dlg=FormDialog(self.root,"Add a product category",[("name","Category name")],width=480)
        self.root.wait_window(dlg)
        if not dlg.values:return
        name=dlg.values["name"].strip()
        if not name:return
        try:
            self.con.execute("INSERT INTO categories(name) VALUES(?)",(name,));write_audit(self.con,self.user["id"],"Category added",name);self.con.commit();self.show_page("Settings")
        except sqlite3.IntegrityError:messagebox.showerror("Category already exists","Enter a different category name.",parent=self.root)

    def edit_category(self,category_id,name):
        dlg=FormDialog(self.root,"Edit product category",[("name","Category name")],initial={"name":name},width=480)
        self.root.wait_window(dlg)
        if not dlg.values:return
        try:
            updated=dlg.values["name"].strip()
            if not updated:raise ValueError("Category name is required.")
            self.con.execute("UPDATE categories SET name=? WHERE id=?",(updated,category_id));write_audit(self.con,self.user["id"],"Category renamed",f"{name} -> {updated}");self.con.commit();self.show_page("Settings")
        except sqlite3.IntegrityError:messagebox.showerror("Category already exists","Choose a different category name.",parent=self.root)
        except Exception as exc:messagebox.showerror("Category not updated",str(exc),parent=self.root)

    def toggle_category(self,category_id,active):
        if active:
            active_count=self.con.execute("SELECT COUNT(*) FROM categories WHERE active=1").fetchone()[0]
            if active_count<=1:
                messagebox.showerror("Keep one category active","At least one product category must remain active.",parent=self.root);return
            products=self.con.execute("SELECT COUNT(*) FROM products WHERE category_id=? AND active=1",(category_id,)).fetchone()[0]
            if products:
                messagebox.showerror("Category is in use",f"Move or deactivate its {products} active product(s) first.",parent=self.root);return
        self.con.execute("UPDATE categories SET active=? WHERE id=?",(0 if active else 1,category_id));write_audit(self.con,self.user["id"],"Category status changed",str(category_id));self.con.commit();self.show_page("Settings")

    def _make_backup(self,path):
        path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="tbp-backup-") as tmp:
            db_copy=Path(tmp)/"database.sqlite3"
            dst=sqlite3.connect(db_copy)
            try:self.con.backup(dst);dst.commit()
            finally:dst.close()
            with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as archive:
                archive.write(db_copy,"database.sqlite3")
                for image in self.image_dir.rglob("*"):
                    if image.is_file():archive.write(image,f"images/{image.relative_to(self.image_dir).as_posix()}")
                archive.writestr("README.txt","TBP-BMS local backup. Keep this file and its images folder together.\n")
        return path

    def _automatic_backup(self,force=False):
        folder=self.data_dir/"backups"/"automatic"
        path=folder/f"TBP-auto-{date.today().isoformat()}.tbpbackup"
        if force or not path.exists():
            try:
                self._make_backup(path)
                backups=sorted(folder.glob("TBP-auto-*.tbpbackup"),key=lambda p:p.stat().st_mtime,reverse=True)
                for old in backups[14:]:old.unlink(missing_ok=True)
            except (OSError,sqlite3.Error):pass

    def page_backup(self,parent):
        if self.user["role"]!="admin":
            tk.Label(parent,text="Only an administrator can back up or restore business records.",bg=BG,fg=RED).pack(anchor="w");return
        box=tk.Frame(parent,bg=CARD,padx=22,pady=22,highlightthickness=1,highlightbackground=LINE)
        box.pack(fill="x",pady=(0,14))
        tk.Label(box,text="Protect your business records",bg=CARD,fg=INK,font=("Segoe UI",13,"bold")).pack(anchor="w")
        tk.Label(box,text="Backups contain the local SQLite database and copied product pictures. Save a copy to a flash drive and keep it in a safe place.",bg=CARD,fg=MUTED,wraplength=850,justify="left").pack(anchor="w",pady=(7,15))
        actions=tk.Frame(box,bg=CARD);actions.pack(anchor="w")
        ttk.Button(actions,text="Create a backup…",style="Primary.TButton",command=self.create_backup_dialog).pack(side="left",padx=(0,8))
        ttk.Button(actions,text="Restore from backup…",command=self.restore_backup_dialog).pack(side="left",padx=8)
        ttk.Button(actions,text="Check database integrity",command=self.run_integrity_check).pack(side="left",padx=8)
        label=tk.Label(parent,text=f"Automatic local copies are kept for up to 14 days under: {self.data_dir / 'backups' / 'automatic'}",bg=BG,fg=MUTED,wraplength=950,justify="left")
        label.pack(anchor="w",pady=6)

    def create_backup_dialog(self):
        target=filedialog.asksaveasfilename(parent=self.root,defaultextension=".tbpbackup",initialfile=f"TBP-backup-{date.today().isoformat()}.tbpbackup",filetypes=[("TBP backup","*.tbpbackup")])
        if not target:return
        try:
            self._make_backup(target)
            messagebox.showinfo("Backup created",f"Database and product pictures saved to:\n{target}",parent=self.root)
        except Exception as exc:messagebox.showerror("Backup failed",str(exc),parent=self.root)

    def restore_backup_dialog(self):
        source=filedialog.askopenfilename(parent=self.root,title="Choose a TBP-BMS backup",filetypes=[("TBP backup","*.tbpbackup *.zip")])
        if not source:return
        if not messagebox.askyesno("Restore business data?","This replaces the current database contents with the selected backup. Create a backup of current data first if you need to keep it.",parent=self.root):return
        try:
            with tempfile.TemporaryDirectory(prefix="tbp-restore-") as tmp:
                tmp_path=Path(tmp)
                with zipfile.ZipFile(source) as archive:
                    names=archive.namelist()
                    for name in names:
                        member=PurePosixPath(name);windows_member=PureWindowsPath(name)
                        if member.is_absolute() or windows_member.is_absolute() or windows_member.drive or ".." in member.parts or ".." in windows_member.parts or "\\" in name or ":" in name:
                            raise ValueError("The backup contains an unsafe file path.")
                        if name!="database.sqlite3" and not name.startswith("images/") and name!="README.txt":
                            raise ValueError("The selected file is not a recognized TBP-BMS backup.")
                    if "database.sqlite3" not in names:raise ValueError("This backup does not contain a database.")
                    for info in archive.infolist():
                        if info.is_dir():continue
                        target=tmp_path.joinpath(*PurePosixPath(info.filename).parts)
                        target.parent.mkdir(parents=True,exist_ok=True)
                        with archive.open(info) as incoming,target.open("wb") as outgoing:
                            shutil.copyfileobj(incoming,outgoing)
                check=sqlite3.connect(tmp_path/"database.sqlite3")
                try:
                    check.row_factory=sqlite3.Row
                    result=[r[0] for r in check.execute("PRAGMA integrity_check")]
                    if result!=["ok"]:raise ValueError("The backup database failed its integrity check: "+"; ".join(result))
                    if not check.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='products'").fetchone():raise ValueError("The backup is not a TBP-BMS database.")
                    if check.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]<1:raise ValueError("The backup contains no active administrator account.")
                    check.backup(self.con)
                    self.con.commit()
                finally:check.close()
                image_root=tmp_path/"images"
                if image_root.exists():
                    self.image_dir.mkdir(parents=True,exist_ok=True)
                    for image in image_root.rglob("*"):
                        if image.is_file():
                            dest=self.image_dir/image.relative_to(image_root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(image,dest)
            write_audit(self.con,self.user["id"],"Backup restored",Path(source).name)
            self.con.commit()
            messagebox.showinfo("Restore complete","The backup has been restored. The dashboard will refresh using the restored data.",parent=self.root)
            self.user=self.con.execute("SELECT * FROM users WHERE id=?",(self.user["id"],)).fetchone() or self.con.execute("SELECT * FROM users WHERE active=1 AND role='admin' ORDER BY id LIMIT 1").fetchone()
            self.show_page("Dashboard")
        except Exception as exc:messagebox.showerror("Restore failed",str(exc),parent=self.root)

    def run_integrity_check(self):
        try:
            report=svc.integrity_report(self.con)
            if report==["ok"]:messagebox.showinfo("Database integrity","SQLite integrity check passed. Product quantities also match the remaining quantities in their stock lots.",parent=self.root)
            else:messagebox.showwarning("Database integrity", "\n".join(report),parent=self.root)
        except Exception as exc:messagebox.showerror("Integrity check failed",str(exc),parent=self.root)
