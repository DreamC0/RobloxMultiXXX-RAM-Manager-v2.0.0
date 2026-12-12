# roblox_manager/gui.py
"""Modern dark Windows UI for Roblox Multi-Client & Auto RAM Manager."""

from __future__ import annotations

import queue
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import List, Optional

from . import APP_AUTHOR, APP_NAME, APP_VERSION
from .engine import ManagedClient, MultiClientEngine
from .storage import SettingsStore
from .win32_utils import enable_dpi_awareness, enumerate_monitors, is_admin, relaunch_as_admin

BG_APP = "#0B0E14"
BG_CARD = "#131822"
BG_ELEVATED = "#1B2230"
BG_INPUT = "#0E121A"
BORDER_SUBTLE = "#232B3B"
FG_PRIMARY = "#F1F5F9"
FG_MUTED = "#94A3B8"
ACCENT_INDIGO = "#6366F1"
ACCENT_GREEN = "#10B981"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#EF4444"


def _format_uptime(created_ts: float) -> str:
    if not created_ts or created_ts <= 0:
        return "--"
    secs = max(0, int(time.time() - created_ts))
    hrs, rem = divmod(secs, 3600)
    mins, s = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    return f"{mins}m {s:02d}s"


class MultiManagerApp(tk.Tk):
    """Main Tkinter desktop dashboard."""

    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("1200x790")
        self.minsize(1020, 680)
        self.configure(bg=BG_APP)
        self._apply_window_icon()

        self._log_queue: queue.Queue[str] = queue.Queue()
        self.store = SettingsStore()
        self.engine = MultiClientEngine(self.store, on_log=self._enqueue_log)

        self._configure_styles()
        self._build_layout()
        self._load_settings_to_ui()
        self._refresh_table()

        self.bind("<F6>", lambda _e: self._on_trim_all())
        self.bind("<F7>", lambda _e: self._on_arrange_all())
        self.bind("<F9>", lambda _e: self._on_minimize_all())
        self.bind("<F10>", lambda _e: self._on_restore_all())

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(300, self._ui_tick)
        self._enqueue_log(
            "Ready. Watching RobloxPlayerBeta.exe clients & Auto RAM Saver active."
        )

    def _apply_window_icon(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico = base / "roblox_manager" / "app.ico"
        if ico.is_file():
            try:
                self.iconbitmap(default=str(ico))
            except Exception:
                pass

    def _enqueue_log(self, msg: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self._log_queue.put(f"[{stamp}] {msg}")

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(
            "Treeview",
            background=BG_CARD,
            foreground=FG_PRIMARY,
            fieldbackground=BG_CARD,
            borderwidth=0,
            rowheight=30,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=BG_ELEVATED,
            foreground=FG_MUTED,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
            padding=(6, 6),
        )
        style.map(
            "Treeview",
            background=[("selected", "#24304A")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.map("Treeview.Heading", background=[("active", BORDER_SUBTLE)])

        style.configure("TNotebook", background=BG_APP, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=BG_ELEVATED,
            foreground=FG_MUTED,
            padding=(14, 6),
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", BG_CARD)],
            foreground=[("selected", FG_PRIMARY)],
        )

        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_ELEVATED,
            foreground=FG_PRIMARY,
            bordercolor=BORDER_SUBTLE,
            arrowcolor=FG_PRIMARY,
        )

    def _make_btn(
        self,
        parent: tk.Widget,
        text: str,
        command,
        *,
        bg: str = BG_ELEVATED,
        fg: str = FG_PRIMARY,
        bold: bool = False,
        padx: int = 12,
        pady: int = 6,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=BORDER_SUBTLE if bg == BG_ELEVATED else bg,
            activeforeground=fg,
            relief="flat",
            padx=padx,
            pady=pady,
            font=("Segoe UI", 9, "bold" if bold else "normal"),
            cursor="hand2",
            bd=0,
        )

    def _make_entry(self, parent: tk.Widget, var: tk.StringVar, width: int = 6) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            width=width,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            highlightcolor=ACCENT_INDIGO,
            font=("Segoe UI", 9),
        )

    def _build_layout(self) -> None:
        # 1. Header
        hdr = tk.Frame(self, bg=BG_APP, padx=18, pady=12)
        hdr.pack(fill="x")

        left = tk.Frame(hdr, bg=BG_APP)
        left.pack(side="left")
        title_row = tk.Frame(left, bg=BG_APP)
        title_row.pack(anchor="w")
        tk.Label(
            title_row, text=APP_NAME, bg=BG_APP, fg=FG_PRIMARY, font=("Segoe UI", 16, "bold")
        ).pack(side="left")
        tk.Label(
            title_row,
            text=f"Made by {APP_AUTHOR}",
            bg=BG_ELEVATED,
            fg="#A5B4FC",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
        ).pack(side="left", padx=(10, 0), pady=(3, 0))

        sub = tk.Frame(left, bg=BG_APP)
        sub.pack(anchor="w", pady=(2, 0))
        self.lbl_singleton_hdr = tk.Label(
            sub, text="Multi-Instance: Active", bg=BG_APP, fg=ACCENT_GREEN, font=("Segoe UI", 9)
        )
        self.lbl_singleton_hdr.pack(side="left")

        priv_txt = "  |  Administrator" if is_admin() else "  |  Standard User"
        tk.Label(sub, text=priv_txt, bg=BG_APP, fg=FG_MUTED, font=("Segoe UI", 9)).pack(side="left")
        if not is_admin():
            self._make_btn(
                sub, "Run as Admin", self._on_relaunch_admin, fg=FG_MUTED, padx=8, pady=1
            ).pack(side="left", padx=(8, 0))

        right = tk.Frame(hdr, bg=BG_APP)
        right.pack(side="right")

        self._make_btn(
            right,
            "Tile All to One Screen (F7)",
            self._on_arrange_all,
            bg=ACCENT_INDIGO,
            fg="#FFFFFF",
            bold=True,
        ).pack(side="left", padx=4)

        self._make_btn(
            right,
            "Trim All RAM (F6)",
            self._on_trim_all,
            bg=ACCENT_GREEN,
            fg="#FFFFFF",
            bold=True,
        ).pack(side="left", padx=4)

        self._make_btn(right, "Minimize All (F9)", self._on_minimize_all).pack(side="left", padx=4)
        self._make_btn(right, "Restore All (F10)", self._on_restore_all).pack(side="left", padx=4)
        self._make_btn(
            right,
            "Close All",
            self._on_close_all,
            bg="#3B1821",
            fg="#FCA5A5",
            bold=True,
        ).pack(side="left", padx=(4, 0))

        # 2. KPI Summary Cards
        cards = tk.Frame(self, bg=BG_APP, padx=18)
        cards.pack(fill="x", pady=(0, 10))
        for col in range(4):
            cards.columnconfigure(col, weight=1, uniform="kpi")

        self.card_clients = self._create_kpi_card(
            cards, 0, "ACTIVE CLIENTS", "0 Clients", "0 selected"
        )
        self.card_ram = self._create_kpi_card(
            cards, 1, "TOTAL ROBLOX RAM", "0 MB", "Private: 0 MB | Avg: 0 MB"
        )
        self.card_saver = self._create_kpi_card(
            cards, 2, "AUTO RAM SAVER", "ON", "Saved: 0 MB | Next: --"
        )
        self.card_screen = self._create_kpi_card(
            cards, 3, "SCREEN & MULTI-INSTANCE", "Primary Monitor", "Singleton cleared: 0"
        )

        # 3. Client Manager Table
        tbl_card = tk.Frame(
            self,
            bg=BG_CARD,
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
        )
        tbl_card.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        bar = tk.Frame(tbl_card, bg=BG_CARD)
        bar.pack(fill="x", pady=(0, 8))

        tk.Label(
            bar, text="Running Roblox Clients", bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 10, "bold")
        ).pack(side="left", padx=(0, 10))

        for lbl, cmd in (
            ("Select All", self._on_select_all),
            ("Clear Sel", self._on_clear_sel),
            ("Focus", self._on_focus_row),
            ("Trim Selected", self._on_trim_selected),
            ("Arrange Selected", self._on_arrange_selected),
            ("Minimize Sel", self._on_minimize_selected),
            ("Restore Sel", self._on_restore_selected),
            ("Close Sel", self._on_close_selected),
        ):
            self._make_btn(bar, lbl, cmd, padx=9, pady=4).pack(side="left", padx=2)

        self.var_auto_select = tk.BooleanVar()
        tk.Checkbutton(
            bar,
            text="Auto-select new clients",
            variable=self.var_auto_select,
            command=self._save_settings_from_ui,
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
            font=("Segoe UI", 8),
        ).pack(side="right", padx=(8, 0))

        cols = ("sel", "idx", "pid", "state", "title", "ws", "priv", "trim", "uptime")
        wrap = tk.Frame(tbl_card, bg=BG_CARD)
        wrap.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        headings = [
            ("sel", "Sel", 42, "center"),
            ("idx", "#", 36, "center"),
            ("pid", "PID", 76, "center"),
            ("state", "State", 96, "center"),
            ("title", "Window Title", 240, "w"),
            ("ws", "Working RAM", 105, "e"),
            ("priv", "Private RAM", 105, "e"),
            ("trim", "Last Trim (Before -> After)", 215, "w"),
            ("uptime", "Uptime", 82, "center"),
        ]
        dpi = max(1.0, self.winfo_fpixels("1i") / 96.0)
        for cid, text, w, anchor in headings:
            sw = int(w * dpi)
            self.tree.heading(cid, text=text, anchor=anchor)
            self.tree.column(cid, width=sw, minwidth=sw, anchor=anchor, stretch=(cid in ("title", "trim")))

        self.tree.tag_configure("Normal", foreground=FG_PRIMARY)
        self.tree.tag_configure("Minimized", foreground=ACCENT_AMBER)
        self.tree.tag_configure("Maximized", foreground=ACCENT_GREEN)
        self.tree.tag_configure("Background", foreground=FG_MUTED)

        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Double-1>", self._on_tree_double_click)

        # 4. Bottom Tabs
        tabs = ttk.Notebook(self)
        tabs.pack(fill="x", padx=18, pady=(0, 14))

        tab_ram = tk.Frame(tabs, bg=BG_CARD, padx=14, pady=10)
        tab_screen = tk.Frame(tabs, bg=BG_CARD, padx=14, pady=10)
        tab_log = tk.Frame(tabs, bg=BG_CARD, padx=10, pady=8)

        tabs.add(tab_ram, text="Auto RAM Saver & Multi-Instance")
        tabs.add(tab_screen, text="One-Screen Layout & Maintenance")
        tabs.add(tab_log, text="Activity Log")

        self._build_ram_tab(tab_ram)
        self._build_screen_tab(tab_screen)
        self._build_log_tab(tab_log)

    def _create_kpi_card(
        self, parent: tk.Frame, col: int, title: str, val: str, sub: str
    ) -> tuple[tk.Label, tk.Label]:
        pad = (0, 6) if col == 0 else ((6, 0) if col == 3 else (6, 6))
        card = tk.Frame(
            parent,
            bg=BG_CARD,
            padx=14,
            pady=10,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
        )
        card.grid(row=0, column=col, sticky="nsew", padx=pad)
        tk.Label(card, text=title, bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 8, "bold")).pack(
            anchor="w"
        )
        lbl_v = tk.Label(card, text=val, bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 14, "bold"))
        lbl_v.pack(anchor="w", pady=(2, 2))
        lbl_s = tk.Label(card, text=sub, bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 8))
        lbl_s.pack(anchor="w")
        return lbl_v, lbl_s

    def _build_ram_tab(self, parent: tk.Frame) -> None:
        self.var_auto_trim = tk.BooleanVar()
        self.var_trim_interval = tk.StringVar()
        self.var_min_mb = tk.StringVar()
        self.var_grace_sec = tk.StringVar()
        self.var_cooldown_sec = tk.StringVar()
        self.var_skip_fg = tk.BooleanVar()
        self.var_auto_singleton = tk.BooleanVar()

        r1 = tk.Frame(parent, bg=BG_CARD)
        r1.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r1,
            text="Enable Auto RAM Saver every (sec):",
            variable=self.var_auto_trim,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self._make_entry(r1, self.var_trim_interval, 5).pack(side="left", padx=(4, 14), ipady=2)

        for lbl, var in (
            ("Min RAM (MB):", self.var_min_mb),
            ("Spawn Grace (s):", self.var_grace_sec),
            ("Cooldown (s):", self.var_cooldown_sec),
        ):
            tk.Label(r1, text=lbl, bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(side="left")
            self._make_entry(r1, var, 5).pack(side="left", padx=(4, 12), ipady=2)

        tk.Checkbutton(
            r1,
            text="Protect active foreground window",
            variable=self.var_skip_fg,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(4, 0))

        r2 = tk.Frame(parent, bg=BG_CARD)
        r2.pack(fill="x")

        tk.Checkbutton(
            r2,
            text="Auto-disable ROBLOX_singletonEvent (allows running multiple Roblox clients simultaneously)",
            variable=self.var_auto_singleton,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
            font=("Segoe UI", 9),
        ).pack(side="left")

        self._make_btn(
            r2, "Save & Apply", self._save_settings_from_ui, bg=ACCENT_INDIGO, fg="#FFFFFF", bold=True
        ).pack(side="right", padx=(6, 0))
        self._make_btn(
            r2, "Clear Singleton Now", self.engine.clear_singleton_now
        ).pack(side="right", padx=4)
        self._make_btn(
            r2, "Trim All Now", self._on_trim_all, bg=ACCENT_GREEN, fg="#FFFFFF", bold=True
        ).pack(side="right", padx=4)

    def _build_screen_tab(self, parent: tk.Frame) -> None:
        self.var_monitor_mode = tk.StringVar()
        self.var_layout_mode = tk.StringVar()
        self.var_win_w = tk.StringVar()
        self.var_win_h = tk.StringVar()
        self.var_scale_fit = tk.BooleanVar()
        self.var_restore_min = tk.BooleanVar()
        self.var_auto_arrange = tk.BooleanVar()
        self.var_off_l = tk.StringVar()
        self.var_off_r = tk.StringVar()
        self.var_off_t = tk.StringVar()
        self.var_off_b = tk.StringVar()
        self.var_auto_maint = tk.BooleanVar()
        self.var_maint_min = tk.StringVar()
        self.var_maint_trim = tk.BooleanVar()

        monitors = ["Primary Monitor", "Mouse Monitor"] + [
            m.label for m in enumerate_monitors()
        ] + ["All Monitors"]

        r1 = tk.Frame(parent, bg=BG_CARD)
        r1.pack(fill="x", pady=(0, 6))

        tk.Label(r1, text="Target Screen:", bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 9)).pack(
            side="left"
        )
        ttk.Combobox(
            r1,
            textvariable=self.var_monitor_mode,
            values=monitors,
            state="readonly",
            width=26,
            style="Dark.TCombobox",
        ).pack(side="left", padx=(6, 12))

        tk.Label(r1, text="Layout:", bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 9)).pack(side="left")
        ttk.Combobox(
            r1,
            textvariable=self.var_layout_mode,
            values=("Auto Grid", "Horizontal Row", "Vertical Stack", "Cascade"),
            state="readonly",
            width=15,
            style="Dark.TCombobox",
        ).pack(side="left", padx=(6, 12))

        tk.Label(r1, text="Max Size:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9)).pack(side="left")
        self._make_entry(r1, self.var_win_w, 5).pack(side="left", padx=(4, 2), ipady=2)
        tk.Label(r1, text="x", bg=BG_CARD, fg=FG_MUTED).pack(side="left")
        self._make_entry(r1, self.var_win_h, 5).pack(side="left", padx=(2, 12), ipady=2)

        tk.Checkbutton(
            r1,
            text="Scale to fit all on one screen",
            variable=self.var_scale_fit,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
        ).pack(side="left", padx=(0, 8))

        tk.Checkbutton(
            r1,
            text="Auto-arrange new clients",
            variable=self.var_auto_arrange,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
        ).pack(side="left")

        r2 = tk.Frame(parent, bg=BG_CARD)
        r2.pack(fill="x")

        tk.Label(r2, text="Offsets L/R/T/B:", bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 8)).pack(
            side="left"
        )
        for v in (self.var_off_l, self.var_off_r, self.var_off_t, self.var_off_b):
            self._make_entry(r2, v, 4).pack(side="left", padx=2, ipady=2)

        tk.Checkbutton(
            r2,
            text="Restore minimized",
            variable=self.var_restore_min,
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
        ).pack(side="left", padx=(8, 10))

        tk.Checkbutton(
            r2,
            text="Auto Anti-Idle (min):",
            variable=self.var_auto_maint,
            bg=BG_CARD,
            fg=FG_PRIMARY,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
        ).pack(side="left")
        self._make_entry(r2, self.var_maint_min, 4).pack(side="left", padx=(4, 8), ipady=2)

        tk.Checkbutton(
            r2,
            text="Trim after maintenance",
            variable=self.var_maint_trim,
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_CARD,
            activeforeground=FG_PRIMARY,
        ).pack(side="left")

        self._make_btn(
            r2, "Apply & Tile", self._on_apply_and_arrange, bg=ACCENT_INDIGO, fg="#FFFFFF", bold=True
        ).pack(side="right", padx=(6, 0))
        self._make_btn(
            r2, "Run Maintenance", lambda: self.engine.run_maintenance_cycle(selected_only=False)
        ).pack(side="right", padx=4)

    def _build_log_tab(self, parent: tk.Frame) -> None:
        self.txt_log = tk.Text(
            parent,
            height=5,
            bg=BG_INPUT,
            fg=FG_MUTED,
            relief="flat",
            font=("Consolas", 9),
            state="disabled",
            wrap="word",
        )
        scroll = ttk.Scrollbar(parent, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=scroll.set)
        self.txt_log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    # ------------------------------------------------------------------
    # Settings Sync
    # ------------------------------------------------------------------

    def _load_settings_to_ui(self) -> None:
        s = self.store.settings
        self.var_auto_select.set(s.auto_select_new)
        self.var_auto_trim.set(s.ram_auto_trim)
        self.var_trim_interval.set(str(s.ram_trim_interval_sec))
        self.var_min_mb.set(str(int(s.ram_min_mb)))
        self.var_grace_sec.set(str(int(s.ram_spawn_grace_sec)))
        self.var_cooldown_sec.set(str(int(s.ram_cooldown_sec)))
        self.var_skip_fg.set(s.ram_skip_foreground)
        self.var_auto_singleton.set(s.auto_disable_singleton)

        self.var_monitor_mode.set(s.monitor_mode)
        self.var_layout_mode.set(s.layout_mode)
        self.var_win_w.set(str(s.window_width))
        self.var_win_h.set(str(s.window_height))
        self.var_scale_fit.set(s.scale_to_fit)
        self.var_restore_min.set(s.restore_minimized_on_arrange)
        self.var_auto_arrange.set(s.auto_arrange_new_clients)
        self.var_off_l.set(str(s.offset_left))
        self.var_off_r.set(str(s.offset_right))
        self.var_off_t.set(str(s.offset_top))
        self.var_off_b.set(str(s.offset_bottom))
        self.var_auto_maint.set(s.auto_maintenance)
        self.var_maint_min.set(str(s.maintenance_interval_min))
        self.var_maint_trim.set(s.trim_after_maintenance)

    def _save_settings_from_ui(self) -> bool:
        s = self.store.settings
        try:
            s.auto_select_new = bool(self.var_auto_select.get())
            s.ram_auto_trim = bool(self.var_auto_trim.get())
            s.ram_trim_interval_sec = max(10, int(float(self.var_trim_interval.get().strip() or 45)))
            s.ram_min_mb = max(30.0, float(self.var_min_mb.get().strip() or 120))
            s.ram_spawn_grace_sec = max(0.0, float(self.var_grace_sec.get().strip() or 15))
            s.ram_cooldown_sec = max(5.0, float(self.var_cooldown_sec.get().strip() or 15))
            s.ram_skip_foreground = bool(self.var_skip_fg.get())
            s.auto_disable_singleton = bool(self.var_auto_singleton.get())

            s.monitor_mode = self.var_monitor_mode.get() or "Primary Monitor"
            s.layout_mode = self.var_layout_mode.get() or "Auto Grid"
            s.window_width = max(240, min(3840, int(float(self.var_win_w.get().strip() or 800))))
            s.window_height = max(180, min(2160, int(float(self.var_win_h.get().strip() or 600))))
            s.scale_to_fit = bool(self.var_scale_fit.get())
            s.restore_minimized_on_arrange = bool(self.var_restore_min.get())
            s.auto_arrange_new_clients = bool(self.var_auto_arrange.get())
            s.offset_left = int(float(self.var_off_l.get().strip() or 0))
            s.offset_right = int(float(self.var_off_r.get().strip() or 0))
            s.offset_top = int(float(self.var_off_t.get().strip() or 0))
            s.offset_bottom = int(float(self.var_off_b.get().strip() or 0))
            s.auto_maintenance = bool(self.var_auto_maint.get())
            s.maintenance_interval_min = max(1, int(float(self.var_maint_min.get().strip() or 10)))
            s.trim_after_maintenance = bool(self.var_maint_trim.get())

            self.store.save()
            self._enqueue_log("Settings saved.")
            return True
        except Exception as exc:
            messagebox.showerror("Invalid Settings", str(exc), parent=self)
            return False

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _selected_row_pid(self) -> Optional[int]:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    def _on_tree_click(self, event: tk.Event) -> None:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) == "#1":
            row_id = self.tree.identify_row(event.y)
            if row_id:
                try:
                    self.engine.toggle_selected(int(row_id))
                    self._refresh_table()
                except ValueError:
                    pass

    def _on_tree_double_click(self, event: tk.Event) -> None:
        row_id = self.tree.identify_row(event.y)
        if row_id:
            try:
                self.engine.focus_client(int(row_id))
            except ValueError:
                pass

    def _on_select_all(self) -> None:
        self.engine.set_all_selected(True)
        self._refresh_table()

    def _on_clear_sel(self) -> None:
        self.engine.set_all_selected(False)
        self._refresh_table()

    def _on_focus_row(self) -> None:
        pid = self._selected_row_pid()
        if pid:
            self.engine.focus_client(pid)

    def _on_trim_all(self) -> None:
        self._save_settings_from_ui()
        self.engine.trim_clients(selected_only=False, force=True)

    def _on_trim_selected(self) -> None:
        self._save_settings_from_ui()
        self.engine.trim_clients(selected_only=True, force=True)

    def _on_arrange_all(self) -> None:
        self._save_settings_from_ui()
        self.engine.arrange_windows(selected_only=False)

    def _on_arrange_selected(self) -> None:
        self._save_settings_from_ui()
        self.engine.arrange_windows(selected_only=True)

    def _on_apply_and_arrange(self) -> None:
        if self._save_settings_from_ui():
            self.engine.arrange_windows(selected_only=False)

    def _on_minimize_all(self) -> None:
        self.engine.minimize_clients(selected_only=False)

    def _on_minimize_selected(self) -> None:
        self.engine.minimize_clients(selected_only=True)

    def _on_restore_all(self) -> None:
        self.engine.restore_clients(selected_only=False)

    def _on_restore_selected(self) -> None:
        self.engine.restore_clients(selected_only=True)

    def _on_close_selected(self) -> None:
        pids = self.engine.get_selected_pids()
        if not pids:
            row_pid = self._selected_row_pid()
            if row_pid:
                pids = [row_pid]
        if not pids:
            messagebox.showinfo("No Selection", "Check or select at least one client first.", parent=self)
            return
        if messagebox.askyesno(
            "Close Selected", f"Close {len(pids)} selected Roblox client(s)?", parent=self
        ):
            self.engine.close_clients(pids=pids)

    def _on_close_all(self) -> None:
        clients = self.engine.get_ordered_clients()
        if not clients:
            return
        if messagebox.askyesno(
            "Close All Clients", f"Close all {len(clients)} running Roblox client(s)?", parent=self
        ):
            self.engine.close_clients(selected_only=False)

    def _on_relaunch_admin(self) -> None:
        if getattr(sys, "frozen", False):
            ok = relaunch_as_admin(sys.executable)
        else:
            ok = relaunch_as_admin(sys.executable, f'"{sys.argv[0]}"')
        if ok:
            self._on_close()

    def _on_close(self) -> None:
        self.engine.shutdown()
        self.destroy()

    # ------------------------------------------------------------------
    # Periodic Refresh
    # ------------------------------------------------------------------

    def _ui_tick(self) -> None:
        while not self._log_queue.empty():
            line = self._log_queue.get_nowait()
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", line + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")

        self._refresh_table()
        self._refresh_cards()
        self.after(500, self._ui_tick)

    def _refresh_table(self) -> None:
        prev_sel = self.tree.selection()
        clients = self.engine.get_ordered_clients()
        target_iids = [str(c.pid) for c in clients]
        existing_iids = list(self.tree.get_children())

        if existing_iids != target_iids:
            for item in existing_iids:
                self.tree.delete(item)
            for idx, c in enumerate(clients, start=1):
                self.tree.insert(
                    "", "end", iid=str(c.pid), values=self._row_values(idx, c), tags=(c.window_state,)
                )
        else:
            for idx, c in enumerate(clients, start=1):
                self.tree.item(str(c.pid), values=self._row_values(idx, c), tags=(c.window_state,))

        if prev_sel and prev_sel[0] in target_iids:
            self.tree.selection_set(prev_sel[0])

    def _row_values(self, idx: int, c: ManagedClient) -> tuple:
        sel = "[x]" if c.selected else "[ ]"
        title = c.window_title or "(untitled Roblox client)"
        return (
            sel,
            idx,
            c.pid,
            c.window_state,
            title,
            f"{c.working_set_mb:,.0f} MB",
            f"{c.private_mb:,.0f} MB",
            c.last_trim_text,
            _format_uptime(c.created_ts),
        )

    def _refresh_cards(self) -> None:
        clients = self.engine.get_ordered_clients()
        total_cnt = len(clients)
        sel_cnt = sum(1 for c in clients if c.selected)
        avg_ws = (self.engine.total_ws_mb / total_cnt) if total_cnt > 0 else 0.0

        self.card_clients[0].config(text=f"{total_cnt} Client" + ("" if total_cnt == 1 else "s"))
        auto_sel_txt = "ON" if self.store.settings.auto_select_new else "OFF"
        self.card_clients[1].config(text=f"{sel_cnt} selected  |  Auto-select: {auto_sel_txt}")

        self.card_ram[0].config(text=f"{self.engine.total_ws_mb:,.0f} MB")
        self.card_ram[1].config(
            text=f"Private: {self.engine.total_priv_mb:,.0f} MB  |  Avg: {avg_ws:,.0f} MB"
        )

        next_t = self.engine.next_trim_in_sec()
        if next_t >= 0:
            self.card_saver[0].config(
                text=f"ON ({self.store.settings.ram_trim_interval_sec}s)", fg=ACCENT_GREEN
            )
            self.card_saver[1].config(
                text=f"Saved: {self.engine.cumulative_saved_mb:,.0f} MB  |  Next trim: {next_t}s"
            )
        else:
            self.card_saver[0].config(text="PAUSED", fg=ACCENT_AMBER)
            self.card_saver[1].config(
                text=f"Session saved: {self.engine.cumulative_saved_mb:,.0f} MB"
            )

        s = self.store.settings
        self.card_screen[0].config(text=s.monitor_mode)
        self.card_screen[1].config(
            text=f"{s.layout_mode}  |  Singleton cleared: {self.engine.singleton_closed_total}"
        )

        if s.auto_disable_singleton:
            self.lbl_singleton_hdr.config(
                text="Multi-Instance (ROBLOX_singletonEvent): Active", fg=ACCENT_GREEN
            )
        else:
            self.lbl_singleton_hdr.config(
                text="Multi-Instance (ROBLOX_singletonEvent): Off", fg=FG_MUTED
            )


def main() -> int:
    enable_dpi_awareness()
    app = MultiManagerApp()
    app.mainloop()
    return 0
