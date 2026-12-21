"""Mugabi Life Ministries — Bible Study Desk (Multi-Theme Offline-First CustomTkinter GUI).

Engineered for zero lag and smooth desktop UX:
- Off-screen initial build (withdraw -> build -> deiconify) & instant hide on close (zero render pop-in or teardown lag)
- In-place live theme recoloring across all 4 themes (zero widget destruction, fixing Tkinter focus_set TclError)
- Zero CTkScrollableFrame widgets (eliminates leaked global MouseWheel handlers)
- Styled word-wrapped list panes with hover states, keyboard Up/Down, and smooth 2-line wheel scrolling
- Full verse numbering, keyword highlighting, study note markers, selection, Copy, Bookmark, and local caching for BOTH offline KJV and online translations (WEB, ASV, BBE)
- Instant YouVersion-style Book & Chapter quick-picker grid (no 66-item dropdown overflowing off-screen)
"""

from __future__ import annotations

import os
import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable

import customtkinter as ctk

from bible_core import BibleCore, KEYWORDS, OT_BOOKS, TRANSLATIONS

THEMES: dict[str, dict[str, str]] = {
    "Warm Parchment & Olive": {
        "mode": "Light",
        "bg": "#F7F3EC",
        "sidebar": "#EDE6DA",
        "drawer": "#F2ECE2",
        "card": "#FFFFFF",
        "hover": "#EFE9DD",
        "border": "#DDD3C2",
        "text": "#24211D",
        "muted": "#665E53",
        "accent": "#3F523B",
        "accent_hover": "#31412E",
        "accent_text": "#F7F3EC",
        "highlight_bg": "#DDE6D9",
        "highlight_text": "#2A3B27",
        "badge_bg": "#E3E9E0",
        "badge_text": "#3F523B",
        "selected_bg": "#EAE2D3",
        "danger": "#A63D3D",
        "danger_hover": "#872F2F",
    },
    "Midnight Scholar": {
        "mode": "Dark",
        "bg": "#14171F",
        "sidebar": "#0F1218",
        "drawer": "#1A1F2A",
        "card": "#1E2431",
        "hover": "#252D3D",
        "border": "#2A3142",
        "text": "#EAE6DF",
        "muted": "#9CA3B4",
        "accent": "#D4A853",
        "accent_hover": "#BD9340",
        "accent_text": "#14171F",
        "highlight_bg": "#2E281B",
        "highlight_text": "#F2CE7E",
        "badge_bg": "#252B3B",
        "badge_text": "#D4A853",
        "selected_bg": "#1D2330",
        "danger": "#C25454",
        "danger_hover": "#9E3E3E",
    },
    "Paper & Ink Classic": {
        "mode": "Light",
        "bg": "#FCFCFA",
        "sidebar": "#F3F2EE",
        "drawer": "#F8F7F4",
        "card": "#FFFFFF",
        "hover": "#F1EFEA",
        "border": "#E2E0D8",
        "text": "#1F2328",
        "muted": "#5D636B",
        "accent": "#8C3B3B",
        "accent_hover": "#702D2D",
        "accent_text": "#FCFCFA",
        "highlight_bg": "#F4E3E3",
        "highlight_text": "#6F2929",
        "badge_bg": "#F2E7E7",
        "badge_text": "#8C3B3B",
        "selected_bg": "#F2EFE9",
        "danger": "#A63D3D",
        "danger_hover": "#872F2F",
    },
    "Nordic Calm": {
        "mode": "Light",
        "bg": "#F2F4F7",
        "sidebar": "#E5E9F0",
        "drawer": "#EAEFF5",
        "card": "#FFFFFF",
        "hover": "#E6ECF3",
        "border": "#D1D9E4",
        "text": "#1E242B",
        "muted": "#586472",
        "accent": "#3B5B78",
        "accent_hover": "#2D475F",
        "accent_text": "#F2F4F7",
        "highlight_bg": "#D8E5F2",
        "highlight_text": "#233D54",
        "badge_bg": "#DCE5EF",
        "badge_text": "#3B5B78",
        "selected_bg": "#E4EAF2",
        "danger": "#A63D3D",
        "danger_hover": "#872F2F",
    },
}

SERIF = "Georgia"
UI = "Segoe UI" if os.name == "nt" else "Helvetica"


def bind_smooth_scroll(text_widget: tk.Text, lines_per_notch: int = 2) -> None:
    """Smooth, consistent display-line mousewheel scrolling on Windows/macOS/Linux."""

    def _on_wheel(event: tk.Event) -> str:
        if not text_widget.winfo_exists():
            return "break"
        delta = getattr(event, "delta", 0)
        if delta:
            steps = -1 if delta > 0 else 1
            # Scale gently for high-precision touchpads vs notched wheels
            mag = max(1, round(abs(delta) / 120)) * lines_per_notch
            text_widget.yview_scroll(steps * mag, "units")
        return "break"

    text_widget.bind("<MouseWheel>", _on_wheel)
    text_widget.bind("<Button-4>", lambda _e: (text_widget.yview_scroll(-lines_per_notch, "units"), "break")[1])
    text_widget.bind("<Button-5>", lambda _e: (text_widget.yview_scroll(lines_per_notch, "units"), "break")[1])


class StyledListPane:
    """Fast, word-wrapped, themeable selectable list built on a single tk.Text + CTkScrollbar."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: dict[str, str],
        on_select: Callable[[int], None],
        width_px: int = 290,
    ) -> None:
        self.on_select = on_select
        self.items: list[tuple[str, str]] = []  # (title, subtitle)
        self.selected_index: int = -1
        self._hovered_index: int = -1

        self.frame = ctk.CTkFrame(
            parent, width=width_px, fg_color=theme["card"], corner_radius=10,
            border_width=1, border_color=theme["border"],
        )
        self.frame.pack_propagate(False)

        self.inner = tk.Frame(self.frame, bg=theme["card"], bd=0, highlightthickness=0)
        self.inner.pack(fill="both", expand=True, padx=3, pady=4)

        self.scrollbar = ctk.CTkScrollbar(
            self.inner, orientation="vertical",
            fg_color=theme["card"], button_color=theme["border"], button_hover_color=theme["accent"],
        )
        self.scrollbar.pack(side="right", fill="y", padx=(2, 0))

        self.text = tk.Text(
            self.inner,
            wrap="word",
            bg=theme["card"],
            fg=theme["text"],
            bd=0,
            padx=10,
            pady=4,
            highlightthickness=0,
            relief="flat",
            cursor="hand2",
            state="disabled",
            exportselection=False,
            yscrollcommand=self.scrollbar.set,
        )
        self.text.pack(side="left", fill="both", expand=True)
        self.scrollbar.configure(command=self.text.yview)

        bind_smooth_scroll(self.text, lines_per_notch=3)
        self.text.bind("<Button-1>", self._on_click)
        self.text.bind("<Motion>", self._on_motion)
        self.text.bind("<Leave>", self._on_leave)
        self.text.bind("<Up>", lambda _e: self._step_selection(-1))
        self.text.bind("<Down>", lambda _e: self._step_selection(1))
        self.apply_theme(theme)

    def apply_theme(self, t: dict[str, str]) -> None:
        self._theme = t
        self.frame.configure(fg_color=t["card"], border_color=t["border"])
        self.inner.configure(bg=t["card"])
        self.scrollbar.configure(fg_color=t["card"], button_color=t["border"], button_hover_color=t["accent"])
        self.text.configure(bg=t["card"], fg=t["text"], selectbackground=t["card"], selectforeground=t["text"])
        self.text.tag_config("title", foreground=t["text"], font=(UI, 11, "bold"), spacing1=7, lmargin1=8, lmargin2=8, rmargin=6)
        self.text.tag_config("title_only", foreground=t["text"], font=(UI, 11), spacing1=7, spacing3=7, lmargin1=8, lmargin2=8, rmargin=6)
        self.text.tag_config("sub", foreground=t["muted"], font=(UI, 10), spacing3=7, lmargin1=8, lmargin2=8, rmargin=6)
        self.text.tag_config("sel_title", foreground=t["accent_text"], background=t["accent"])
        self.text.tag_config("sel_sub", foreground=t["accent_text"], background=t["accent"])
        self.text.tag_config("hover_bg", background=t["hover"])
        self._update_highlight_tags()

    def set_items(self, items: list[str | tuple[str, str]], select_index: int = 0) -> None:
        self.items = [(it, "") if isinstance(it, str) else it for it in items]
        self.selected_index = -1
        self._hovered_index = -1

        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for tag in list(self.text.tag_names()):
            if tag.startswith("row_"):
                self.text.tag_delete(tag)

        if not self.items:
            self.text.tag_config("empty", foreground=self._theme["muted"], font=(UI, 11), spacing1=14, lmargin1=8)
            self.text.insert("end", "No matching items.", ("empty",))
            self.text.configure(state="disabled")
            return

        for idx, (title, sub) in enumerate(self.items):
            rtag = f"row_{idx}"
            if sub:
                self.text.insert("end", f"{title}\n", ("title", rtag))
                self.text.insert("end", f"{sub}\n", ("sub", rtag))
            else:
                self.text.insert("end", f"{title}\n", ("title_only", rtag))

        self.text.configure(state="disabled")
        self.text.yview_moveto(0.0)
        if 0 <= select_index < len(self.items):
            self.select(select_index, notify=False, focus=False)

    def _index_at_current(self) -> int:
        for t in self.text.tag_names("current"):
            if t.startswith("row_"):
                try:
                    return int(t[4:])
                except ValueError:
                    pass
        return -1

    def _on_click(self, _e: Any) -> str:
        idx = self._index_at_current()
        if idx >= 0:
            self.select(idx, notify=True, focus=True)
        return "break"

    def _on_motion(self, _e: Any) -> None:
        idx = self._index_at_current()
        if idx != self._hovered_index:
            self._hovered_index = idx
            self._update_highlight_tags()

    def select(self, index: int, notify: bool = True, focus: bool = True) -> None:
        if not (0 <= index < len(self.items)):
            return
        self.selected_index = index
        if focus and self.text.winfo_exists():
            self.text.focus_set()
        self._update_highlight_tags()
        ranges = self.text.tag_ranges(f"row_{index}")
        if ranges:
            self.text.see(ranges[0])
        if notify:
            self.on_select(index)

    def _step_selection(self, delta: int) -> str:
        if not self.items:
            return "break"
        nxt = max(0, min(len(self.items) - 1, self.selected_index + delta))
        if nxt != self.selected_index:
            self.select(nxt, notify=True)
        return "break"

    def _on_hover(self, index: int) -> None:
        if index == self._hovered_index:
            return
        self._hovered_index = index
        self._update_highlight_tags()

    def _on_leave(self, _e: Any) -> None:
        if self._hovered_index != -1:
            self._hovered_index = -1
            self._update_highlight_tags()

    def _update_highlight_tags(self) -> None:
        self.text.tag_remove("hover_bg", "1.0", "end")
        self.text.tag_remove("sel_title", "1.0", "end")
        self.text.tag_remove("sel_sub", "1.0", "end")
        if 0 <= self._hovered_index < len(self.items) and self._hovered_index != self.selected_index:
            r = self.text.tag_ranges(f"row_{self._hovered_index}")
            if len(r) >= 2:
                self.text.tag_add("hover_bg", r[0], r[1])
        if 0 <= self.selected_index < len(self.items):
            r = self.text.tag_ranges(f"row_{self.selected_index}")
            if len(r) >= 2:
                self.text.tag_add("sel_title", r[0], r[1])
        self.text.tag_raise("sel_title")


class StudyDeskApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.core = BibleCore()

        self.theme_name: str = self.core.settings.get("theme", "Warm Parchment & Olive")
        if self.theme_name not in THEMES:
            self.theme_name = "Warm Parchment & Olive"

        self.current_book: str = self.core.settings.get("last_book", "Mark")
        if self.current_book not in self.core.book_order and self.core.book_order:
            self.current_book = self.core.book_order[0]
        self.current_chapter: int = max(
            1,
            min(
                int(self.core.settings.get("last_chapter", 1)),
                max(1, self.core.get_chapter_count(self.current_book)),
            ),
        )
        self.selected_verse_num: int = max(1, int(self.core.settings.get("last_verse", 1)))
        saved_ver = str(self.core.settings.get("last_version", "kjv")).lower()
        self.current_version: str = saved_ver if saved_ver in TRANSLATIONS else "kjv"
        self.font_size: int = int(self.core.settings.get("font_size", 16))
        self.highlight_enabled: bool = bool(self.core.settings.get("highlight_keywords", True))
        self.active_view: str = "Read"
        self.drawer_visible: bool = True
        self.picker_visible: bool = False
        self._picker_book: str = self.current_book

        self.current_verses: list[dict[str, Any]] = []
        self._fetch_token: int = 0
        self._online_queue: queue.Queue[tuple[int, list[dict[str, Any]] | None, str, str, bool]] = queue.Queue()
        self._poll_after_id: str | None = None
        self._closing: bool = False

        self.views: dict[str, ctk.CTkFrame] = {}
        self._dirty_theme_views: set[str] = set()
        self.apol_filtered: list[dict[str, Any]] = []
        self.apol_selected: dict[str, Any] | None = None
        self.fathers_filtered: list[dict[str, Any]] = []
        self.father_selected: dict[str, Any] | None = None
        self.search_results_cache: list[dict[str, Any]] = []
        self.search_display_count: int = 60
        self.search_selected: dict[str, Any] | None = None
        self.selected_bookmark_ref: str | None = None
        self.daily_offset: int = 0
        self._filter_after_id: str | None = None
        self._status_after_id: str | None = None

        self.root.title("Bible Study Desk — Mugabi Life Ministries")
        self._restore_geometry()
        self.root.minsize(940, 620)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        ctk.set_appearance_mode(self.t["mode"])
        self.root.configure(fg_color=self.t["bg"])

        self._build_shell()
        self._bind_shortcuts()
        self.show_view("Read")

    @property
    def t(self) -> dict[str, str]:
        return THEMES[self.theme_name]

    def _restore_geometry(self) -> None:
        geom = str(self.core.settings.get("geometry", "1240x800"))
        m = re.match(r"^(\d+)x(\d+)(?:\+(-?\d+)\+(-?\d+))?$", geom)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        if m:
            w = max(940, min(int(m.group(1)), sw))
            h = max(620, min(int(m.group(2)), sh - 40))
            if m.group(3) is not None and m.group(4) is not None:
                x = max(0, min(int(m.group(3)), max(0, sw - w)))
                y = max(0, min(int(m.group(4)), max(0, sh - h - 40)))
                self.root.geometry(f"{w}x{h}+{x}+{y}")
                return
        else:
            w, h = 1240, 800
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            geom = self.root.geometry()
            # Hide window immediately so user sees zero widget-by-widget teardown lag
            self.root.withdraw()
            self.core.settings["geometry"] = geom
            self._persist_settings()
        except Exception:
            pass
        try:
            for aid in self.root.tk.eval("after info").split():
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def _persist_settings(self) -> None:
        self.core.settings["theme"] = self.theme_name
        self.core.settings["last_book"] = self.current_book
        self.core.settings["last_chapter"] = self.current_chapter
        self.core.settings["last_verse"] = self.selected_verse_num
        self.core.settings["last_version"] = self.current_version
        self.core.settings["font_size"] = self.font_size
        self.core.settings["highlight_keywords"] = self.highlight_enabled
        self.core.save_settings()

    def _set_status(self, message: str, accent: bool = False) -> None:
        if self._closing or not hasattr(self, "status_label") or not self.status_label.winfo_exists():
            return
        self.status_label.configure(
            text=message,
            text_color=self.t["accent"] if accent else self.t["muted"],
            font=(UI, 11, "bold" if accent else "normal"),
        )
        if self._status_after_id:
            try:
                self.root.after_cancel(self._status_after_id)
            except Exception:
                pass
        if accent:
            self._status_after_id = self.root.after(
                2400,
                lambda: (
                    not self._closing
                    and self.status_label.winfo_exists()
                    and self.status_label.configure(text_color=self.t["muted"], font=(UI, 11))
                ),
            )

    def _copy_text(self, text: str, label: str = "Copied to clipboard.") -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._set_status(f"✓ {label}", accent=True)

    def _debounce(self, fn: Callable[[], None], delay_ms: int = 90) -> None:
        if self._filter_after_id:
            try:
                self.root.after_cancel(self._filter_after_id)
            except Exception:
                pass
        self._filter_after_id = self.root.after(delay_ms, lambda: (not self._closing) and fn())

    def _insert_link(self, tb: tk.Text, label: str, tag_id: str, callback: Callable[[], None]) -> None:
        t = self.t
        tb.tag_config(
            tag_id,
            foreground=t["badge_text"],
            background=t["badge_bg"],
            font=(UI, 11, "bold"),
        )
        tb.insert("end", f" {label} ", (tag_id,))
        tb.insert("end", "  ")
        tb.tag_bind(tag_id, "<Button-1>", lambda _e, cb=callback: cb())
        tb.tag_bind(tag_id, "<Enter>", lambda _e: tb.configure(cursor="hand2"))
        tb.tag_bind(tag_id, "<Leave>", lambda _e: tb.configure(cursor=""))

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-f>", lambda _e: self._shortcut_search())
        self.root.bind("<Control-F>", lambda _e: self._shortcut_search())
        self.root.bind("<Control-g>", lambda _e: self._shortcut_jump())
        self.root.bind("<Control-G>", lambda _e: self._shortcut_jump())
        self.root.bind("<Control-l>", lambda _e: self._shortcut_jump())
        self.root.bind("<Control-L>", lambda _e: self._shortcut_jump())
        self.root.bind("<Control-b>", lambda _e: self._bookmark_selected_verse() if self.active_view == "Read" else None)
        self.root.bind("<Control-B>", lambda _e: self._bookmark_selected_verse() if self.active_view == "Read" else None)
        self.root.bind("<Alt-Left>", lambda _e: self._step_chapter(-1) if self.active_view == "Read" else None)
        self.root.bind("<Alt-Right>", lambda _e: self._step_chapter(1) if self.active_view == "Read" else None)
        self.root.bind("<Control-equal>", lambda _e: self.adjust_font_size(1))
        self.root.bind("<Control-plus>", lambda _e: self.adjust_font_size(1))
        self.root.bind("<Control-minus>", lambda _e: self.adjust_font_size(-1))

    def _shortcut_search(self) -> None:
        self.show_view("Search")
        if hasattr(self, "search_entry") and self.search_entry.winfo_exists():
            self.search_entry.focus_set()

    def _shortcut_jump(self) -> None:
        self.show_view("Read")
        if hasattr(self, "jump_entry") and self.jump_entry.winfo_exists():
            self.jump_entry.focus_set()

    # ------------------------------------------------------------------ #
    # Shell & In-Place Theme Engine (zero widget destruction!)
    # ------------------------------------------------------------------ #
    def _build_shell(self) -> None:
        t = self.t
        self.shell_frame = ctk.CTkFrame(self.root, fg_color=t["bg"], corner_radius=0)
        self.shell_frame.pack(fill="both", expand=True)

        self.sidebar = ctk.CTkFrame(
            self.shell_frame, width=224, fg_color=t["sidebar"], corner_radius=0,
            border_width=1, border_color=t["border"],
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(20, 12))
        self.brand_title = ctk.CTkLabel(brand, text="BIBLE STUDY DESK", font=(UI, 13, "bold"), text_color=t["accent"])
        self.brand_title.pack(anchor="w")
        self.brand_sub = ctk.CTkLabel(brand, text="Mugabi Life Ministries", font=(UI, 11), text_color=t["muted"])
        self.brand_sub.pack(anchor="w", pady=(2, 0))

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        nav_wrap = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_wrap.pack(fill="x", padx=12, pady=(4, 10))
        for key, label in [
            ("Read", "Read Scripture"),
            ("Apologetics", "Apologetics Q&A"),
            ("Church Fathers", "Church Fathers"),
            ("Search", "Search Bible"),
            ("Bookmarks", "Bookmarks"),
            ("Daily Verse", "Daily Verse"),
        ]:
            btn = ctk.CTkButton(
                nav_wrap, text=label, anchor="w", height=36, corner_radius=8,
                font=(UI, 13), fg_color="transparent", hover_color=t["badge_bg"],
                text_color=t["text"], command=lambda k=key: self.show_view(k),
            )
            btn.pack(fill="x", pady=2)
            self.nav_buttons[key] = btn

        self.sidebar_div = ctk.CTkFrame(self.sidebar, height=1, fg_color=t["border"])
        self.sidebar_div.pack(fill="x", padx=16, pady=8)

        ctrl = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        ctrl.pack(fill="x", padx=16, pady=4)
        self.lbl_theme = ctk.CTkLabel(ctrl, text="THEME", font=(UI, 10, "bold"), text_color=t["muted"])
        self.lbl_theme.pack(anchor="w", pady=(0, 4))

        self.theme_menu = ctk.CTkOptionMenu(
            ctrl, values=list(THEMES.keys()), command=self.change_theme,
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], corner_radius=8, font=(UI, 12),
        )
        self.theme_menu.set(self.theme_name)
        self.theme_menu.pack(fill="x", pady=(0, 10))

        self.lbl_size = ctk.CTkLabel(ctrl, text="READING SIZE", font=(UI, 10, "bold"), text_color=t["muted"])
        self.lbl_size.pack(anchor="w", pady=(0, 4))
        srow = ctk.CTkFrame(ctrl, fg_color="transparent")
        srow.pack(fill="x", pady=(0, 10))
        self.btn_font_dec = ctk.CTkButton(
            srow, text="A−", width=46, height=28, corner_radius=6,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], command=lambda: self.adjust_font_size(-1),
        )
        self.btn_font_dec.pack(side="left")
        self.font_size_label = ctk.CTkLabel(srow, text=f"{self.font_size}px", font=(UI, 12), text_color=t["muted"])
        self.font_size_label.pack(side="left", expand=True)
        self.btn_font_inc = ctk.CTkButton(
            srow, text="A+", width=46, height=28, corner_radius=6,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], command=lambda: self.adjust_font_size(1),
        )
        self.btn_font_inc.pack(side="right")

        self.kw_switch = ctk.CTkSwitch(
            ctrl, text="Highlight keywords", font=(UI, 12), text_color=t["text"],
            progress_color=t["accent"], command=self.toggle_keywords,
        )
        (self.kw_switch.select if self.highlight_enabled else self.kw_switch.deselect)()
        self.kw_switch.pack(anchor="w", pady=(2, 10))

        self.stats_box = ctk.CTkFrame(self.sidebar, fg_color=t["badge_bg"], corner_radius=8)
        self.stats_box.pack(side="bottom", fill="x", padx=14, pady=14)
        self.stats_l1 = ctk.CTkLabel(
            self.stats_box, text=f"{len(self.core.book_order)} books · {len(self.core.flat_verses):,} verses",
            font=(UI, 11, "bold"), text_color=t["badge_text"],
        )
        self.stats_l1.pack(anchor="w", padx=10, pady=(8, 1))
        self.stats_l2 = ctk.CTkLabel(
            self.stats_box,
            text=f"{len(self.core.commentary)} notes · {len(self.core.apologetics)} Q&A · {len(self.core.church_fathers)} quotes",
            font=(UI, 10), text_color=t["muted"],
        )
        self.stats_l2.pack(anchor="w", padx=10, pady=(0, 8))

        self.right_col = ctk.CTkFrame(self.shell_frame, fg_color=t["bg"], corner_radius=0)
        self.right_col.pack(side="left", fill="both", expand=True)

        self.content_area = ctk.CTkFrame(self.right_col, fg_color=t["bg"], corner_radius=0)
        self.content_area.pack(fill="both", expand=True)

        self.status_bar = ctk.CTkFrame(
            self.right_col, height=28, fg_color=t["sidebar"], corner_radius=0,
            border_width=1, border_color=t["border"],
        )
        self.status_bar.pack(side="bottom", fill="x")
        self.status_bar.pack_propagate(False)
        msg = (
            f"Loaded with {len(self.core.load_errors)} warning(s)."
            if self.core.load_errors
            else "Ready — Ctrl+G Jump · Ctrl+F Search · Alt+←/→ Chapter"
        )
        self.status_label = ctk.CTkLabel(self.status_bar, text=msg, font=(UI, 11), text_color=t["muted"])
        self.status_label.pack(side="left", padx=14)

    def change_theme(self, new_theme: str) -> None:
        if new_theme not in THEMES or new_theme == self.theme_name:
            return
        self.theme_name = new_theme
        self._persist_settings()
        # Defer by 1 idle tick so CTkOptionMenu's dropdown menu finishes unposting cleanly
        self.root.after_idle(self._apply_theme_in_place)

    def _apply_theme_in_place(self) -> None:
        if self._closing:
            return
        t = self.t
        if ctk.get_appearance_mode().lower() != t["mode"].lower():
            ctk.set_appearance_mode(t["mode"])
        self.root.configure(fg_color=t["bg"])
        self.shell_frame.configure(fg_color=t["bg"])
        self.sidebar.configure(fg_color=t["sidebar"], border_color=t["border"])
        self.brand_title.configure(text_color=t["accent"])
        self.brand_sub.configure(text_color=t["muted"])
        self.sidebar_div.configure(fg_color=t["border"])
        self.lbl_theme.configure(text_color=t["muted"])
        self.theme_menu.configure(
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"],
        )
        self.lbl_size.configure(text_color=t["muted"])
        for b in (self.btn_font_dec, self.btn_font_inc):
            b.configure(fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"], border_color=t["border"])
        self.font_size_label.configure(text_color=t["muted"])
        self.kw_switch.configure(text_color=t["text"], progress_color=t["accent"])
        self.stats_box.configure(fg_color=t["badge_bg"])
        self.stats_l1.configure(text_color=t["badge_text"])
        self.stats_l2.configure(text_color=t["muted"])
        self.right_col.configure(fg_color=t["bg"])
        self.content_area.configure(fg_color=t["bg"])
        self.status_bar.configure(fg_color=t["sidebar"], border_color=t["border"])
        self.status_label.configure(text_color=t["muted"])
        self._update_nav_highlight()

        # Only recolor the currently visible view immediately; defer inactive tabs until visited
        for vname in self.views:
            if vname == self.active_view:
                self._theme_single_view(vname)
                self._dirty_theme_views.discard(vname)
            else:
                self._dirty_theme_views.add(vname)

        self._set_status(f"Switched theme to {self.theme_name}.", accent=True)

    def _theme_single_view(self, vname: str) -> None:
        if vname not in self.views:
            return
        self.views[vname].configure(fg_color=self.t["bg"])
        if vname == "Read":
            self._theme_read_view()
        elif vname == "Apologetics":
            self._theme_apologetics_view()
        elif vname == "Church Fathers":
            self._theme_fathers_view()
        elif vname == "Search":
            self._theme_search_view()
        elif vname == "Bookmarks":
            self._theme_bookmarks_view()
        elif vname == "Daily Verse":
            self._theme_daily_view()

    def adjust_font_size(self, delta: int) -> None:
        self.font_size = max(12, min(26, self.font_size + delta))
        self.font_size_label.configure(text=f"{self.font_size}px")
        self._persist_settings()
        if "Read" in self.views and self.current_verses:
            y0 = self.reader_box._textbox.yview()[0]
            self._paint_verses(self.current_verses, preserve_scroll=y0)

    def toggle_keywords(self) -> None:
        self.highlight_enabled = bool(self.kw_switch.get())
        self._persist_settings()
        if "Read" in self.views and self.current_verses:
            y0 = self.reader_box._textbox.yview()[0]
            self._paint_verses(self.current_verses, preserve_scroll=y0)

    def _update_nav_highlight(self) -> None:
        t = self.t
        for key, btn in self.nav_buttons.items():
            if key == self.active_view:
                btn.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"], font=(UI, 13, "bold"))
            else:
                btn.configure(fg_color="transparent", hover_color=t["badge_bg"], text_color=t["text"], font=(UI, 13))

    def show_view(self, view_name: str) -> None:
        self.active_view = view_name
        self._update_nav_highlight()

        for name, frame in self.views.items():
            if name != view_name:
                frame.pack_forget()

        if view_name not in self.views:
            frame = ctk.CTkFrame(self.content_area, fg_color=self.t["bg"], corner_radius=0)
            self.views[view_name] = frame
            if view_name == "Read":
                self._build_read_view(frame)
            elif view_name == "Apologetics":
                self._build_apologetics_view(frame)
            elif view_name == "Church Fathers":
                self._build_fathers_view(frame)
            elif view_name == "Search":
                self._build_search_view(frame)
            elif view_name == "Bookmarks":
                self._build_bookmarks_view(frame)
            elif view_name == "Daily Verse":
                self._build_daily_view(frame)
        elif view_name == "Bookmarks":
            if view_name in self._dirty_theme_views:
                self._theme_single_view(view_name)
                self._dirty_theme_views.discard(view_name)
            self._refresh_bookmarks_list()
        elif view_name in self._dirty_theme_views:
            self._theme_single_view(view_name)
            self._dirty_theme_views.discard(view_name)

        self.views[view_name].pack(fill="both", expand=True)

    def jump_to_reference(self, ref_str: str) -> None:
        book, ch_num, v_start, _ = self.core.parse_reference(ref_str)
        if not book or ch_num is None:
            self._set_status(f"Could not parse reference '{ref_str}'.")
            return
        max_ch = self.core.get_chapter_count(book)
        if not (1 <= ch_num <= max_ch):
            self._set_status(f"{book} has {max_ch} chapter(s).")
            return
        self.current_book = book
        self.current_chapter = ch_num
        self.selected_verse_num = v_start or 1
        self._picker_book = book
        if self.picker_visible:
            self._toggle_picker()
        self._persist_settings()
        self.show_view("Read")
        self._update_book_button()
        self._load_current_chapter(scroll_to_selected=True)

    # ------------------------------------------------------------------ #
    # 1. Read Scripture View + Book/Chapter Grid Picker + Study Drawer
    # ------------------------------------------------------------------ #
    def _build_read_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t

        self.read_toolbar = ctk.CTkFrame(parent, fg_color=t["sidebar"], corner_radius=0, border_width=1, border_color=t["border"])
        self.read_toolbar.pack(fill="x")
        row = ctk.CTkFrame(self.read_toolbar, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=9)

        self.book_picker_btn = ctk.CTkButton(
            row,
            text=f"{self.current_book} {self.current_chapter}  ▾",
            height=32,
            width=185,
            corner_radius=8,
            fg_color=t["card"],
            hover_color=t["badge_bg"],
            text_color=t["text"],
            border_width=1,
            border_color=t["border"],
            font=(UI, 13, "bold"),
            command=self._toggle_picker,
        )
        self.book_picker_btn.pack(side="left", padx=(0, 6))

        self.btn_prev_ch = ctk.CTkButton(
            row, text="←", width=34, height=32, corner_radius=6,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], command=lambda: self._step_chapter(-1),
        )
        self.btn_prev_ch.pack(side="left", padx=2)
        self.btn_next_ch = ctk.CTkButton(
            row, text="→", width=34, height=32, corner_radius=6,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], command=lambda: self._step_chapter(1),
        )
        self.btn_next_ch.pack(side="left", padx=(2, 10))

        self.jump_entry = ctk.CTkEntry(
            row, placeholder_text="Jump (e.g. 1 Cor 13:4, Mal. 3:1)", width=210, height=32,
            fg_color=t["card"], border_color=t["border"], text_color=t["text"],
            placeholder_text_color=t["muted"], font=(UI, 12),
        )
        self.jump_entry.pack(side="left", padx=(0, 5))
        self.jump_entry.bind("<Return>", lambda _e: self._on_jump_submit())

        self.btn_jump_go = ctk.CTkButton(
            row, text="Go", width=46, height=32, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._on_jump_submit,
        )
        self.btn_jump_go.pack(side="left", padx=(0, 10))

        self.version_menu = ctk.CTkOptionMenu(
            row, values=[v.upper() for v in TRANSLATIONS], width=80, height=32,
            command=self._on_version_changed,
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], font=(UI, 12, "bold"),
        )
        self.version_menu.set(self.current_version.upper())
        self.version_menu.pack(side="right", padx=(6, 0))

        self.drawer_btn = ctk.CTkButton(
            row, text="Hide Study Notes" if self.drawer_visible else "Show Study Notes",
            width=128, height=32, corner_radius=6, fg_color=t["badge_bg"],
            hover_color=t["border"], text_color=t["badge_text"], font=(UI, 12, "bold"),
            command=self._toggle_drawer,
        )
        self.drawer_btn.pack(side="right")

        # Collapsible instant Book & Chapter Picker (single tk.Text tag grid: 2ms render!)
        self.picker_frame = ctk.CTkFrame(
            parent, height=235, fg_color=t["drawer"], corner_radius=0,
            border_width=1, border_color=t["border"],
        )
        self.picker_frame.pack_propagate(False)
        self.picker_box = ctk.CTkTextbox(
            self.picker_frame, wrap="word", fg_color=t["drawer"], text_color=t["text"],
            border_width=0, font=(UI, 11), padx=18, pady=10,
        )
        self.picker_box.pack(fill="both", expand=True)
        bind_smooth_scroll(self.picker_box._textbox, lines_per_notch=2)
        self._picker_actions: dict[str, Callable[[], None]] = {}
        self.picker_box._textbox.bind("<Button-1>", self._on_picker_click)
        self.picker_box._textbox.bind("<Motion>", self._on_picker_motion)
        self.picker_box._textbox.bind("<Leave>", lambda _e: self.picker_box._textbox.configure(cursor=""))

        self.read_split = ctk.CTkFrame(parent, fg_color=t["bg"], corner_radius=0)
        self.read_split.pack(fill="both", expand=True)

        self.reader_col = ctk.CTkFrame(self.read_split, fg_color=t["bg"], corner_radius=0)
        self.reader_col.pack(side="left", fill="both", expand=True)

        hdr = ctk.CTkFrame(self.reader_col, fg_color="transparent")
        hdr.pack(fill="x", padx=28, pady=(16, 4))
        self.chapter_heading = ctk.CTkLabel(hdr, text="", font=(SERIF, 24, "bold"), text_color=t["text"])
        self.chapter_heading.pack(side="left")
        self.version_badge = ctk.CTkLabel(
            hdr, text=" KJV · Offline ", font=(UI, 11, "bold"),
            fg_color=t["badge_bg"], text_color=t["badge_text"], corner_radius=10,
        )
        self.version_badge.pack(side="left", padx=12, pady=4)

        self.reader_box = ctk.CTkTextbox(
            self.reader_col, wrap="word", fg_color=t["bg"], text_color=t["text"],
            border_width=0, font=(SERIF, self.font_size), padx=28, pady=8,
        )
        self.reader_box.pack(fill="both", expand=True, pady=(0, 4))
        bind_smooth_scroll(self.reader_box._textbox, lines_per_notch=2)
        self.reader_box._textbox.bind("<Button-1>", self._on_reader_click)

        abar = ctk.CTkFrame(self.reader_col, fg_color="transparent")
        abar.pack(fill="x", padx=28, pady=(0, 12))
        self.selected_ref_label = ctk.CTkLabel(abar, text="", font=(UI, 12), text_color=t["muted"])
        self.selected_ref_label.pack(side="left")
        self.btn_bm_verse = ctk.CTkButton(
            abar, text="Bookmark Verse", height=30, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._bookmark_selected_verse,
        )
        self.btn_bm_verse.pack(side="right", padx=(6, 0))
        self.btn_cp_verse = ctk.CTkButton(
            abar, text="Copy Verse", height=30, corner_radius=6,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], font=(UI, 12),
            command=self._copy_selected_verse,
        )
        self.btn_cp_verse.pack(side="right")

        self.drawer = ctk.CTkFrame(
            self.read_split, width=340, fg_color=t["drawer"], corner_radius=0,
            border_width=1, border_color=t["border"],
        )
        self.drawer_box = ctk.CTkTextbox(
            self.drawer, wrap="word", fg_color=t["drawer"], text_color=t["text"],
            border_width=0, font=(UI, 12), padx=16, pady=14,
        )
        self.drawer_box.pack(fill="both", expand=True)
        bind_smooth_scroll(self.drawer_box._textbox, lines_per_notch=2)
        if self.drawer_visible:
            self.drawer.pack(side="right", fill="y")
            self.drawer.pack_propagate(False)

        self._load_current_chapter(scroll_to_selected=True)

    def _theme_read_view(self) -> None:
        t = self.t
        self.read_toolbar.configure(fg_color=t["sidebar"], border_color=t["border"])
        self.book_picker_btn.configure(
            fg_color=t["accent"] if self.picker_visible else t["card"],
            hover_color=t["accent_hover"] if self.picker_visible else t["badge_bg"],
            text_color=t["accent_text"] if self.picker_visible else t["text"],
            border_color=t["border"],
        )
        for b in (self.btn_prev_ch, self.btn_next_ch, self.btn_cp_verse):
            b.configure(fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"], border_color=t["border"])
        self.jump_entry.configure(fg_color=t["card"], border_color=t["border"], text_color=t["text"], placeholder_text_color=t["muted"])
        for b in (self.btn_jump_go, self.btn_bm_verse):
            b.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        self.version_menu.configure(
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"],
        )
        self.drawer_btn.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.picker_frame.configure(fg_color=t["drawer"], border_color=t["border"])
        self.picker_box.configure(fg_color=t["drawer"], text_color=t["text"])
        self.read_split.configure(fg_color=t["bg"])
        self.reader_col.configure(fg_color=t["bg"])
        self.chapter_heading.configure(text_color=t["text"])
        self.version_badge.configure(fg_color=t["badge_bg"], text_color=t["badge_text"])
        self.reader_box.configure(fg_color=t["bg"], text_color=t["text"])
        self.selected_ref_label.configure(text_color=t["muted"])
        self.drawer.configure(fg_color=t["drawer"], border_color=t["border"])
        self.drawer_box.configure(fg_color=t["drawer"], text_color=t["text"])
        if self.picker_visible:
            self._render_picker()
        if self.current_verses:
            y0 = self.reader_box._textbox.yview()[0]
            self._paint_verses(self.current_verses, preserve_scroll=y0)
        self._render_drawer()

    def _update_book_button(self) -> None:
        arrow = "▴" if self.picker_visible else "▾"
        self.book_picker_btn.configure(
            text=f"{self.current_book} {self.current_chapter}  {arrow}",
            fg_color=self.t["accent"] if self.picker_visible else self.t["card"],
            hover_color=self.t["accent_hover"] if self.picker_visible else self.t["badge_bg"],
            text_color=self.t["accent_text"] if self.picker_visible else self.t["text"],
        )

    def _toggle_picker(self) -> None:
        self.picker_visible = not self.picker_visible
        self._picker_book = self.current_book
        self._update_book_button()
        if self.picker_visible:
            self.picker_frame.pack(fill="x", before=self.read_split)
            self._render_picker()
        else:
            self.picker_frame.pack_forget()

    def _render_picker(self) -> None:
        t = self.t
        self._picker_actions.clear()
        self.picker_box.configure(state="normal")
        self.picker_box.delete("1.0", "end")
        tb = self.picker_box._textbox

        tb.tag_config("hdr", foreground=t["accent"], font=(UI, 10, "bold"), spacing1=4, spacing3=4)
        tb.tag_config("row_sp", spacing1=2, spacing2=6, spacing3=4)
        tb.tag_config("pill_norm", foreground=t["text"], background=t["card"], font=(UI, 11))
        tb.tag_config("pill_act", foreground=t["accent_text"], background=t["accent"], font=(UI, 11, "bold"))

        def add_pill(label: str, tag: str, active: bool, cb: Callable[[], None]) -> None:
            self._picker_actions[tag] = cb
            style = "pill_act" if active else "pill_norm"
            tb.insert("end", f" {label} ", (style, "row_sp", tag))
            tb.insert("end", " ", ("row_sp",))

        ch_count = self.core.get_chapter_count(self._picker_book)
        tb.insert("end", f"CHAPTERS IN {self._picker_book.upper()}  (click chapter to open)\n", ("hdr",))
        for ch in range(1, ch_count + 1):
            is_act = (self._picker_book == self.current_book and ch == self.current_chapter)
            add_pill(str(ch), f"pk_ch_{ch}", is_act, lambda c=ch: self._pick_book_chapter(self._picker_book, c))
        tb.insert("end", "\n")

        tb.insert("end", "NEW TESTAMENT\n", ("hdr",))
        for i, b in enumerate([bk for bk in self.core.book_order if bk not in OT_BOOKS]):
            add_pill(b, f"pk_nt_{i}", b == self._picker_book, lambda bk=b: self._select_picker_book(bk))
        tb.insert("end", "\n")

        tb.insert("end", "OLD TESTAMENT\n", ("hdr",))
        for i, b in enumerate([bk for bk in self.core.book_order if bk in OT_BOOKS]):
            add_pill(b, f"pk_ot_{i}", b == self._picker_book, lambda bk=b: self._select_picker_book(bk))

        self.picker_box.configure(state="disabled")
        tb.yview_moveto(0.0)

    def _on_picker_click(self, _e: Any) -> str:
        for t in self.picker_box._textbox.tag_names("current"):
            if t in self._picker_actions:
                self._picker_actions[t]()
                break
        return "break"

    def _on_picker_motion(self, _e: Any) -> None:
        tb = self.picker_box._textbox
        hit = any(t in self._picker_actions for t in tb.tag_names("current"))
        tb.configure(cursor="hand2" if hit else "")

    def _select_picker_book(self, book: str) -> None:
        self._picker_book = book
        if self.core.get_chapter_count(book) == 1:
            self._pick_book_chapter(book, 1)
        else:
            self._render_picker()

    def _pick_book_chapter(self, book: str, chapter: int) -> None:
        self.current_book = book
        self.current_chapter = chapter
        self.selected_verse_num = 1
        self.picker_visible = False
        self.picker_frame.pack_forget()
        self._update_book_button()
        self._persist_settings()
        self._load_current_chapter(scroll_to_selected=False)

    def _toggle_drawer(self) -> None:
        self.drawer_visible = not self.drawer_visible
        if self.drawer_visible:
            self.drawer.pack(side="right", fill="y")
            self.drawer.pack_propagate(False)
            self.drawer_btn.configure(text="Hide Study Notes")
            self._render_drawer()
        else:
            self.drawer.pack_forget()
            self.drawer_btn.configure(text="Show Study Notes")

    def _step_chapter(self, delta: int) -> None:
        new_ch = self.current_chapter + delta
        max_ch = self.core.get_chapter_count(self.current_book)
        if 1 <= new_ch <= max_ch:
            self.current_chapter = new_ch
        elif delta > 0:
            idx = self.core.book_order.index(self.current_book)
            if idx + 1 >= len(self.core.book_order):
                return
            self.current_book = self.core.book_order[idx + 1]
            self.current_chapter = 1
        else:
            idx = self.core.book_order.index(self.current_book)
            if idx <= 0:
                return
            self.current_book = self.core.book_order[idx - 1]
            self.current_chapter = self.core.get_chapter_count(self.current_book)

        self.selected_verse_num = 1
        self._picker_book = self.current_book
        self._update_book_button()
        if self.picker_visible:
            self._render_picker()
        self._persist_settings()
        self._load_current_chapter(scroll_to_selected=False)

    def _on_jump_submit(self) -> None:
        raw = self.jump_entry.get().strip()
        if raw:
            self.jump_to_reference(raw)

    def _on_version_changed(self, ver: str) -> None:
        self.current_version = ver.lower()
        if hasattr(self, "version_menu") and self.version_menu.winfo_exists():
            self.version_menu.set(self.current_version.upper())
        self._persist_settings()
        self._load_current_chapter(scroll_to_selected=True)

    def _load_current_chapter(self, scroll_to_selected: bool = False) -> None:
        self._fetch_token += 1
        token = self._fetch_token
        self.chapter_heading.configure(text=f"{self.current_book} {self.current_chapter}")

        if self.current_version == "kjv":
            self.version_badge.configure(text=" KJV · Offline ")
            verses = self.core.get_chapter_verses(self.current_book, self.current_chapter)
            if not (1 <= self.selected_verse_num <= max(1, len(verses))):
                self.selected_verse_num = 1
            self._paint_verses(verses, scroll_to_selected=scroll_to_selected)
            return

        ver = self.current_version
        book, ch = self.current_book, self.current_chapter
        cache_key = f"{ver}:{book}:{ch}"
        if cache_key in self.core.online_cache:
            self.version_badge.configure(text=f" {ver.upper()} · Cached ")
            verses = self.core.online_cache[cache_key]
            if not (1 <= self.selected_verse_num <= max(1, len(verses))):
                self.selected_verse_num = 1
            self._paint_verses(verses, scroll_to_selected=scroll_to_selected)
            return

        self.version_badge.configure(text=f" {ver.upper()} · Loading… ")
        self.current_verses = []
        self.reader_box.configure(state="normal", font=(SERIF, self.font_size))
        self.reader_box.delete("1.0", "end")
        self.reader_box.insert("end", f"Fetching {book} {ch} ({ver.upper()})…")
        self.reader_box.configure(state="disabled")
        self._set_status(f"Fetching {book} {ch} ({ver.upper()}) from bible-api.com…")
        self._render_drawer()

        def worker() -> None:
            verses, msg = self.core.get_chapter_online(book, ch, ver)
            self._online_queue.put((token, verses, msg, ver, scroll_to_selected))

        threading.Thread(target=worker, daemon=True).start()
        self._schedule_online_poll()

    def _schedule_online_poll(self) -> None:
        if self._closing:
            return
        if self._poll_after_id:
            try:
                self.root.after_cancel(self._poll_after_id)
            except Exception:
                pass
        self._poll_after_id = self.root.after(35, self._poll_online_queue)

    def _poll_online_queue(self) -> None:
        self._poll_after_id = None
        if self._closing:
            return
        latest: tuple[int, list[dict[str, Any]] | None, str, str, bool] | None = None
        while True:
            try:
                item = self._online_queue.get_nowait()
                if item[0] == self._fetch_token:
                    latest = item
            except queue.Empty:
                break
        if latest is not None:
            self._on_online_chapter_ready(*latest)
        elif self.current_version != "kjv" and not self.current_verses:
            self._schedule_online_poll()

    def _on_online_chapter_ready(
        self,
        token: int,
        verses: list[dict[str, Any]] | None,
        msg: str,
        ver: str,
        scroll_to_selected: bool,
    ) -> None:
        if self._closing or token != self._fetch_token or not hasattr(self, "reader_box") or not self.reader_box.winfo_exists():
            return
        if verses:
            self.version_badge.configure(text=f" {ver.upper()} · Online ")
            if not (1 <= self.selected_verse_num <= len(verses)):
                self.selected_verse_num = 1
            self._paint_verses(verses, scroll_to_selected=scroll_to_selected)
        else:
            self.version_badge.configure(text=f" {ver.upper()} · Offline Error ")
            self.reader_box.configure(state="normal", font=(SERIF, self.font_size))
            self.reader_box.delete("1.0", "end")
            self.reader_box.insert(
                "end",
                f"Could not fetch {self.current_book} {self.current_chapter} ({ver.upper()}).\n{msg}\n\n"
                "Switch back to KJV in the top-right dropdown for instant offline reading.",
            )
            self.reader_box.configure(state="disabled")
            self._set_status(f"Online fetch failed for {ver.upper()}.")

    def _paint_verses(
        self,
        verses: list[dict[str, Any]],
        preserve_scroll: float | None = None,
        scroll_to_selected: bool = False,
    ) -> None:
        t = self.t
        self.current_verses = verses
        note_nums = self.core.get_chapter_commentary_refs(self.current_book, self.current_chapter)
        self.selected_ref_label.configure(
            text=f"Selected: {self.current_book} {self.current_chapter}:{self.selected_verse_num} ({self.current_version.upper()})"
        )

        self.reader_box.configure(state="normal", font=(SERIF, self.font_size))
        self.reader_box.delete("1.0", "end")
        tb = self.reader_box._textbox

        tb.tag_config("p", spacing1=4, spacing2=6, spacing3=10)
        tb.tag_config("vnum", foreground=t["accent"], font=(UI, max(10, self.font_size - 3), "bold"))
        tb.tag_config("vnum_note", foreground=t["accent"], background=t["badge_bg"], font=(UI, max(10, self.font_size - 3), "bold"))
        tb.tag_config("kw", background=t["highlight_bg"], foreground=t["highlight_text"], font=(SERIF, self.font_size, "bold"))
        tb.tag_config("selected_line", background=t["selected_bg"])
        tb.tag_config("note_dot", foreground=t["accent"], font=(UI, max(9, self.font_size - 5)))

        kw_pat = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in KEYWORDS) + r")\b", re.IGNORECASE)

        for v in verses:
            v_num = int(v["verse"])
            start = tb.index("end-1c")
            tag = f"verse_{v_num}"
            tb.insert("end", f" {v_num} ", ("vnum_note" if v_num in note_nums else "vnum", "p", tag))
            tb.insert("end", "◆ " if v_num in note_nums else " ", ("note_dot" if v_num in note_nums else "p", "p", tag))

            text = v["text"]
            if self.highlight_enabled:
                pos = 0
                for m in kw_pat.finditer(text):
                    if m.start() > pos:
                        tb.insert("end", text[pos : m.start()], ("p", tag))
                    tb.insert("end", m.group(0), ("kw", "p", tag))
                    pos = m.end()
                if pos < len(text):
                    tb.insert("end", text[pos:], ("p", tag))
            else:
                tb.insert("end", text, ("p", tag))

            tb.insert("end", "\n", ("p", tag))
            end = tb.index("end-1c")
            if v_num == self.selected_verse_num:
                tb.tag_add("selected_line", start, end)

        tb.tag_lower("selected_line")
        self.reader_box.configure(state="disabled")

        if preserve_scroll is not None:
            tb.yview_moveto(preserve_scroll)
        elif scroll_to_selected and self.selected_verse_num > 1:
            ranges = tb.tag_ranges(f"verse_{self.selected_verse_num}")
            if ranges:
                tb.see(ranges[0])
        else:
            tb.yview_moveto(0.0)

        self._set_status(
            f"{self.current_book} {self.current_chapter} ({self.current_version.upper()}) · {len(verses)} verses"
            + (f" · {len(note_nums)} study note(s)" if note_nums else "")
        )
        self._render_drawer()

    def _on_reader_click(self, _e: Any) -> None:
        for t in self.reader_box._textbox.tag_names("current"):
            if t.startswith("verse_"):
                try:
                    self._select_verse(int(t[6:]), scroll=False)
                except ValueError:
                    pass
                break

    def _select_verse(self, v_num: int, scroll: bool = True) -> None:
        self.selected_verse_num = v_num
        self._persist_settings()
        self.selected_ref_label.configure(
            text=f"Selected: {self.current_book} {self.current_chapter}:{v_num} ({self.current_version.upper()})"
        )
        tb = self.reader_box._textbox
        tb.tag_remove("selected_line", "1.0", "end")
        ranges = tb.tag_ranges(f"verse_{v_num}")
        if len(ranges) >= 2:
            tb.tag_add("selected_line", ranges[0], ranges[1])
            tb.tag_lower("selected_line")
            if scroll:
                tb.see(ranges[0])
        self._render_drawer()

    def _get_active_selected_verse_text(self) -> tuple[str | None, str]:
        ref = f"{self.current_book} {self.current_chapter}:{self.selected_verse_num}"
        for v in self.current_verses:
            if int(v["verse"]) == self.selected_verse_num:
                return v["text"], ref
        return self.core.get_verse(ref)

    def _copy_selected_verse(self) -> None:
        text, formatted = self._get_active_selected_verse_text()
        if text:
            self._copy_text(f'"{text}" — {formatted} ({self.current_version.upper()})', f"Copied {formatted} ({self.current_version.upper()})")

    def _bookmark_selected_verse(self) -> None:
        text, formatted = self._get_active_selected_verse_text()
        if text:
            self.core.add_bookmark(formatted, text, version=self.current_version.upper())
            self._set_status(f"✓ Bookmarked {formatted} ({self.current_version.upper()})!", accent=True)

    def _render_drawer(self) -> None:
        if not self.drawer_visible or not hasattr(self, "drawer_box") or not self.drawer_box.winfo_exists():
            return
        t = self.t
        ref = f"{self.current_book} {self.current_chapter}:{self.selected_verse_num}"
        self.drawer_box.configure(state="normal")
        self.drawer_box.delete("1.0", "end")
        tb = self.drawer_box._textbox
        for tag in list(tb.tag_names()):
            if tag.startswith("lnk_"):
                tb.tag_delete(tag)

        tb.tag_config("sec", foreground=t["accent"], font=(UI, 10, "bold"), spacing1=4, spacing3=4)
        tb.tag_config("title", foreground=t["text"], font=(SERIF, 15, "bold"), spacing3=8)
        tb.tag_config("body", foreground=t["text"], font=(UI, 12), spacing2=4, spacing3=10)
        tb.tag_config("muted", foreground=t["muted"], font=(UI, 11), spacing2=3, spacing3=10)
        tb.tag_config("quote", foreground=t["text"], font=(SERIF, 12, "italic"), spacing2=4, spacing3=6)
        tb.tag_config("author", foreground=t["accent"], font=(UI, 11, "bold"), spacing3=8)

        tb.insert("end", "STUDY NOTES\n", ("sec",))
        tb.insert("end", f"{ref}\n", ("title",))

        note = self.core.get_commentary(ref)
        if note:
            tb.insert("end", f"{note.get('text', '')}\n", ("body",))
            xrefs = note.get("cross_refs", [])
            if xrefs:
                tb.insert("end", "CROSS-REFERENCES\n", ("sec",))
                for i, xr in enumerate(xrefs):
                    self._insert_link(tb, xr, f"lnk_xr_{i}", lambda r=xr: self.jump_to_reference(r))
                tb.insert("end", "\n\n")
        else:
            tb.insert(
                "end",
                f"No commentary entry for {ref} yet.\nClick any ◆ verse number in this chapter to read its study note.\n",
                ("muted",),
            )

        ch_notes = sorted(self.core.get_chapter_commentary_refs(self.current_book, self.current_chapter))
        if ch_notes:
            tb.insert("end", "NOTES IN THIS CHAPTER\n", ("sec",))
            for i, vn in enumerate(ch_notes):
                self._insert_link(tb, f"v.{vn}", f"lnk_vn_{i}", lambda n=vn: self._select_verse(n, scroll=True))
            tb.insert("end", "\n\n")

        gem = self.core.get_daily_father_gem(seed_offset=self.current_chapter)
        if gem:
            tb.insert("end", "CHURCH FATHER GEM\n", ("sec",))
            tb.insert("end", f"“{gem['quote']}”\n", ("quote",))
            tb.insert("end", f"— {gem['author']} ({gem['era']})\n", ("author",))
            if gem.get("verse"):
                self._insert_link(tb, f"Open {gem['verse']}", "lnk_gem_v", lambda r=gem["verse"]: self.jump_to_reference(r))

        self.drawer_box.configure(state="disabled")
        tb.yview_moveto(0.0)

    # ------------------------------------------------------------------ #
    # 2. Apologetics Q&A View
    # ------------------------------------------------------------------ #
    def _build_apologetics_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=24, pady=(18, 8))
        self.apol_title = ctk.CTkLabel(hdr, text="Christian Answers to Objections", font=(SERIF, 22, "bold"), text_color=t["text"])
        self.apol_title.pack(anchor="w")

        frow = ctk.CTkFrame(hdr, fg_color="transparent")
        frow.pack(fill="x", pady=(8, 0))
        cats = ["All"] + sorted({q.get("category", "General") for q in self.core.apologetics})
        self.apol_cat = ctk.CTkOptionMenu(
            frow, values=cats, width=180, command=lambda _v: self._refresh_apologetics(),
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], font=(UI, 12),
        )
        self.apol_cat.set("All")
        self.apol_cat.pack(side="left", padx=(0, 8))

        self.apol_search = ctk.CTkEntry(
            frow, placeholder_text="Filter questions (evil, trinity, slavery, resurrection)...",
            fg_color=t["card"], border_color=t["border"], text_color=t["text"],
            placeholder_text_color=t["muted"], font=(UI, 12),
        )
        self.apol_search.pack(side="left", fill="x", expand=True)
        self.apol_search.bind("<KeyRelease>", lambda _e: self._debounce(self._refresh_apologetics))

        self.apol_split = ctk.CTkFrame(parent, fg_color=t["bg"], corner_radius=0)
        self.apol_split.pack(fill="both", expand=True, padx=24, pady=(8, 16))

        self.apol_list = StyledListPane(self.apol_split, t, self._on_apol_index, width_px=315)
        self.apol_list.frame.pack(side="left", fill="y", padx=(0, 12))

        self.apol_detail = ctk.CTkFrame(self.apol_split, fg_color=t["card"], corner_radius=10, border_width=1, border_color=t["border"])
        self.apol_detail.pack(side="left", fill="both", expand=True)

        self.apol_box = ctk.CTkTextbox(
            self.apol_detail, wrap="word", fg_color=t["card"], text_color=t["text"],
            border_width=0, font=(UI, 13), padx=24, pady=18,
        )
        self.apol_box.pack(fill="both", expand=True)
        bind_smooth_scroll(self.apol_box._textbox, lines_per_notch=2)

        abar = ctk.CTkFrame(self.apol_detail, fg_color="transparent")
        abar.pack(fill="x", padx=20, pady=(0, 14))
        self.btn_apol_copy = ctk.CTkButton(
            abar, text="Copy Answer", height=30, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._copy_apol,
        )
        self.btn_apol_copy.pack(side="right")

        self._refresh_apologetics()

    def _theme_apologetics_view(self) -> None:
        t = self.t
        self.apol_title.configure(text_color=t["text"])
        self.apol_cat.configure(
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"],
        )
        self.apol_search.configure(fg_color=t["card"], border_color=t["border"], text_color=t["text"], placeholder_text_color=t["muted"])
        self.apol_split.configure(fg_color=t["bg"])
        self.apol_list.apply_theme(t)
        self.apol_detail.configure(fg_color=t["card"], border_color=t["border"])
        self.apol_box.configure(fg_color=t["card"], text_color=t["text"])
        self.btn_apol_copy.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        if self.apol_selected:
            self._show_apol(self.apol_selected)

    def _refresh_apologetics(self) -> None:
        cat = self.apol_cat.get()
        qstr = self.apol_search.get().strip().lower()
        self.apol_filtered = [
            q for q in self.core.apologetics
            if (cat == "All" or q.get("category") == cat)
            and (not qstr or qstr in f"{q['question']} {q['summary']} {q['answer']} {q.get('category','')}".lower())
        ]
        self.apol_list.set_items([(q["question"], q.get("category", "")) for q in self.apol_filtered], select_index=0)
        if self.apol_filtered:
            self._show_apol(self.apol_filtered[0])
        else:
            self.apol_selected = None
            self.apol_box.configure(state="normal")
            self.apol_box.delete("1.0", "end")
            self.apol_box.insert("end", "No matching questions found.")
            self.apol_box.configure(state="disabled")

    def _on_apol_index(self, idx: int) -> None:
        if 0 <= idx < len(self.apol_filtered):
            self._show_apol(self.apol_filtered[idx])

    def _show_apol(self, q: dict[str, Any]) -> None:
        self.apol_selected = q
        t = self.t
        self.apol_box.configure(state="normal")
        self.apol_box.delete("1.0", "end")
        tb = self.apol_box._textbox
        for tag in list(tb.tag_names()):
            if tag.startswith("lnk_"):
                tb.tag_delete(tag)

        tb.tag_config("cat", foreground=t["badge_text"], background=t["badge_bg"], font=(UI, 10, "bold"))
        tb.tag_config("q", foreground=t["text"], font=(SERIF, 18, "bold"), spacing1=10, spacing2=4, spacing3=10)
        tb.tag_config("sum", foreground=t["accent"], font=(UI, 13, "bold"), spacing2=4, spacing3=12)
        tb.tag_config("body", foreground=t["text"], font=(UI, 13), spacing2=6, spacing3=14)
        tb.tag_config("sec", foreground=t["muted"], font=(UI, 10, "bold"), spacing1=6, spacing3=4)
        tb.tag_config("father", foreground=t["muted"], font=(SERIF, 12, "italic"), spacing2=4, spacing3=14)

        tb.insert("end", f" {q.get('category', 'APOLOGETICS').upper()} \n", ("cat",))
        tb.insert("end", f"{q['question']}\n", ("q",))
        tb.insert("end", f"{q['summary']}\n", ("sum",))
        tb.insert("end", f"{q['answer']}\n", ("body",))
        if q.get("father_note"):
            tb.insert("end", "EARLY CHURCH WITNESS\n", ("sec",))
            tb.insert("end", f"{q['father_note']}\n", ("father",))
        if q.get("verses"):
            tb.insert("end", "KEY VERSES (CLICK TO OPEN)\n", ("sec",))
            for i, ref in enumerate(q["verses"]):
                self._insert_link(tb, ref, f"lnk_ap_{i}", lambda r=ref: self.jump_to_reference(r))
        self.apol_box.configure(state="disabled")
        tb.yview_moveto(0.0)

    def _copy_apol(self) -> None:
        if self.apol_selected:
            q = self.apol_selected
            self._copy_text(
                f"Q: {q['question']}\n\n{q['summary']}\n\n{q['answer']}\n\nVerses: {', '.join(q.get('verses', []))}",
                "Copied apologetics answer.",
            )

    # ------------------------------------------------------------------ #
    # 3. Early Church Fathers View
    # ------------------------------------------------------------------ #
    def _build_fathers_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=24, pady=(18, 8))
        self.fathers_title = ctk.CTkLabel(hdr, text="Gems from the Early Church Fathers", font=(SERIF, 22, "bold"), text_color=t["text"])
        self.fathers_title.pack(anchor="w")

        frow = ctk.CTkFrame(hdr, fg_color="transparent")
        frow.pack(fill="x", pady=(8, 0))
        authors = ["All Authors"] + sorted({g["author"] for g in self.core.church_fathers})
        self.father_author = ctk.CTkOptionMenu(
            frow, values=authors, width=205, command=lambda _v: self._refresh_fathers(),
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], font=(UI, 12),
        )
        self.father_author.set("All Authors")
        self.father_author.pack(side="left", padx=(0, 8))

        self.father_search = ctk.CTkEntry(
            frow, placeholder_text="Search by topic or keyword (prayer, grace, humility)...",
            fg_color=t["card"], border_color=t["border"], text_color=t["text"],
            placeholder_text_color=t["muted"], font=(UI, 12),
        )
        self.father_search.pack(side="left", fill="x", expand=True)
        self.father_search.bind("<KeyRelease>", lambda _e: self._debounce(self._refresh_fathers))

        self.fathers_split = ctk.CTkFrame(parent, fg_color=t["bg"], corner_radius=0)
        self.fathers_split.pack(fill="both", expand=True, padx=24, pady=(8, 16))

        self.fathers_list = StyledListPane(self.fathers_split, t, self._on_father_index, width_px=295)
        self.fathers_list.frame.pack(side="left", fill="y", padx=(0, 12))

        self.father_detail = ctk.CTkFrame(self.fathers_split, fg_color=t["card"], corner_radius=10, border_width=1, border_color=t["border"])
        self.father_detail.pack(side="left", fill="both", expand=True)

        self.father_box = ctk.CTkTextbox(
            self.father_detail, wrap="word", fg_color=t["card"], text_color=t["text"],
            border_width=0, font=(SERIF, 15), padx=26, pady=22,
        )
        self.father_box.pack(fill="both", expand=True)
        bind_smooth_scroll(self.father_box._textbox, lines_per_notch=2)

        abar = ctk.CTkFrame(self.father_detail, fg_color="transparent")
        abar.pack(fill="x", padx=20, pady=(0, 14))
        self.father_open_btn = ctk.CTkButton(
            abar, text="Open Linked Verse", height=30, corner_radius=6,
            fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"],
            font=(UI, 12, "bold"), command=self._open_father_verse,
        )
        self.father_open_btn.pack(side="left")
        self.btn_father_copy = ctk.CTkButton(
            abar, text="Copy Quote", height=30, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._copy_father,
        )
        self.btn_father_copy.pack(side="right")

        self._refresh_fathers()

    def _theme_fathers_view(self) -> None:
        t = self.t
        self.fathers_title.configure(text_color=t["text"])
        self.father_author.configure(
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"],
        )
        self.father_search.configure(fg_color=t["card"], border_color=t["border"], text_color=t["text"], placeholder_text_color=t["muted"])
        self.fathers_split.configure(fg_color=t["bg"])
        self.fathers_list.apply_theme(t)
        self.father_detail.configure(fg_color=t["card"], border_color=t["border"])
        self.father_box.configure(fg_color=t["card"], text_color=t["text"])
        self.father_open_btn.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.btn_father_copy.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        if self.father_selected:
            self._show_father(self.father_selected)

    def _refresh_fathers(self) -> None:
        auth = self.father_author.get()
        qstr = self.father_search.get().strip().lower()
        self.fathers_filtered = [
            g for g in self.core.church_fathers
            if (auth == "All Authors" or g["author"] == auth)
            and (not qstr or qstr in f"{g['author']} {g['topic']} {g['quote']} {g.get('source','')}".lower())
        ]
        self.fathers_list.set_items([(g["author"], f"{g['topic']} · {g.get('era','')}") for g in self.fathers_filtered], select_index=0)
        if self.fathers_filtered:
            self._show_father(self.fathers_filtered[0])
        else:
            self.father_selected = None
            self.father_box.configure(state="normal")
            self.father_box.delete("1.0", "end")
            self.father_box.insert("end", "No matching quotes found.")
            self.father_box.configure(state="disabled")

    def _on_father_index(self, idx: int) -> None:
        if 0 <= idx < len(self.fathers_filtered):
            self._show_father(self.fathers_filtered[idx])

    def _show_father(self, g: dict[str, Any]) -> None:
        self.father_selected = g
        t = self.t
        self.father_box.configure(state="normal")
        self.father_box.delete("1.0", "end")
        tb = self.father_box._textbox
        tb.tag_config("topic", foreground=t["badge_text"], background=t["badge_bg"], font=(UI, 10, "bold"))
        tb.tag_config("era", foreground=t["muted"], font=(UI, 11))
        tb.tag_config("quote", foreground=t["text"], font=(SERIF, 18, "italic"), spacing1=14, spacing2=6, spacing3=14)
        tb.tag_config("author", foreground=t["accent"], font=(UI, 13, "bold"), spacing3=2)
        tb.tag_config("src", foreground=t["muted"], font=(UI, 12), spacing3=16)
        tb.tag_config("vtext", foreground=t["text"], font=(SERIF, 14), spacing1=4, spacing2=5)

        tb.insert("end", f" {g.get('topic', 'WISDOM').upper()} ", ("topic",))
        tb.insert("end", f"   {g.get('era', '')}\n", ("era",))
        tb.insert("end", f"“{g['quote']}”\n", ("quote",))
        tb.insert("end", f"— {g['author']}\n", ("author",))
        tb.insert("end", f"{g.get('source', '')}\n", ("src",))

        if g.get("verse"):
            vtext, vref = self.core.get_verse(g["verse"])
            if vtext:
                tb.insert("end", f"Related Scripture ({vref}):\n", ("author",))
                tb.insert("end", f"{vtext}\n", ("vtext",))
            self.father_open_btn.configure(text=f"Open {g['verse']}", state="normal")
        else:
            self.father_open_btn.configure(text="Open Linked Verse", state="disabled")

        self.father_box.configure(state="disabled")
        tb.yview_moveto(0.0)

    def _open_father_verse(self) -> None:
        if self.father_selected and self.father_selected.get("verse"):
            self.jump_to_reference(self.father_selected["verse"])

    def _copy_father(self) -> None:
        if self.father_selected:
            g = self.father_selected
            self._copy_text(f'"{g["quote"]}" — {g["author"]} ({g.get("source", "")})', f"Copied quote by {g['author']}.")

    # ------------------------------------------------------------------ #
    # 4. Full-Bible Search View
    # ------------------------------------------------------------------ #
    def _build_search_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=24, pady=(18, 8))
        self.search_title = ctk.CTkLabel(hdr, text="Search the KJV Bible", font=(SERIF, 22, "bold"), text_color=t["text"])
        self.search_title.pack(anchor="w")

        row = ctk.CTkFrame(hdr, fg_color="transparent")
        row.pack(fill="x", pady=(8, 4))
        self.search_entry = ctk.CTkEntry(
            row, placeholder_text="Search word or phrase (e.g. peace, shepherd, love one another)...",
            fg_color=t["card"], border_color=t["border"], text_color=t["text"],
            placeholder_text_color=t["muted"], font=(UI, 13), height=34,
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<Return>", lambda _e: self._run_search())

        self.search_scope = ctk.CTkOptionMenu(
            row, values=["All", "Old Testament", "New Testament", "Book"], width=138, height=34,
            command=self._on_scope_change, fg_color=t["card"], button_color=t["accent"],
            button_hover_color=t["accent_hover"], text_color=t["text"],
            dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], font=(UI, 12),
        )
        self.search_scope.set("All")
        self.search_scope.pack(side="left", padx=(0, 8))

        self.search_book_menu = ctk.CTkOptionMenu(
            row, values=self.core.book_order, width=145, height=34,
            fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
            text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
            dropdown_hover_color=t["badge_bg"], font=(UI, 12),
        )
        self.search_book_menu.set(self.current_book)

        self.btn_search_go = ctk.CTkButton(
            row, text="Search", width=88, height=34, corner_radius=8,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 13, "bold"), command=self._run_search,
        )
        self.btn_search_go.pack(side="left")

        self.search_meta = ctk.CTkLabel(hdr, text="Type a keyword or phrase and press Enter.", font=(UI, 12), text_color=t["muted"])
        self.search_meta.pack(anchor="w", pady=(4, 0))

        self.search_split = ctk.CTkFrame(parent, fg_color=t["bg"], corner_radius=0)
        self.search_split.pack(fill="both", expand=True, padx=24, pady=(8, 16))

        left = ctk.CTkFrame(self.search_split, fg_color="transparent")
        left.pack(side="left", fill="y", padx=(0, 12))
        self.search_list = StyledListPane(left, t, self._on_search_index, width_px=285)
        self.search_list.frame.pack(fill="both", expand=True)

        self.load_more_btn = ctk.CTkButton(
            left, text="Load More", height=30, corner_radius=6,
            fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"],
            font=(UI, 12, "bold"), command=self._load_more_search,
        )

        self.search_detail = ctk.CTkFrame(self.search_split, fg_color=t["card"], corner_radius=10, border_width=1, border_color=t["border"])
        self.search_detail.pack(side="left", fill="both", expand=True)

        self.search_preview = ctk.CTkTextbox(
            self.search_detail, wrap="word", fg_color=t["card"], text_color=t["text"],
            border_width=0, font=(SERIF, 16), padx=24, pady=20,
        )
        self.search_preview.pack(fill="both", expand=True)
        self.search_preview.configure(state="disabled")
        bind_smooth_scroll(self.search_preview._textbox, lines_per_notch=2)

        abar = ctk.CTkFrame(self.search_detail, fg_color="transparent")
        abar.pack(fill="x", padx=20, pady=(0, 14))
        self.btn_search_open = ctk.CTkButton(
            abar, text="Open in Reader", height=30, corner_radius=6,
            fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"],
            font=(UI, 12, "bold"), command=self._open_search_selected,
        )
        self.btn_search_open.pack(side="left", padx=(0, 8))
        self.btn_search_bm = ctk.CTkButton(
            abar, text="Bookmark", height=30, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._bookmark_search_selected,
        )
        self.btn_search_bm.pack(side="left")

    def _theme_search_view(self) -> None:
        t = self.t
        self.search_title.configure(text_color=t["text"])
        self.search_entry.configure(fg_color=t["card"], border_color=t["border"], text_color=t["text"], placeholder_text_color=t["muted"])
        for m in (self.search_scope, self.search_book_menu):
            m.configure(
                fg_color=t["card"], button_color=t["accent"], button_hover_color=t["accent_hover"],
                text_color=t["text"], dropdown_fg_color=t["card"], dropdown_text_color=t["text"],
                dropdown_hover_color=t["badge_bg"],
            )
        self.btn_search_go.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        self.search_meta.configure(text_color=t["muted"])
        self.search_split.configure(fg_color=t["bg"])
        self.search_list.apply_theme(t)
        self.load_more_btn.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.search_detail.configure(fg_color=t["card"], border_color=t["border"])
        self.search_preview.configure(fg_color=t["card"], text_color=t["text"])
        self.btn_search_open.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.btn_search_bm.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        if self.search_selected:
            self._show_search_entry(self.search_selected)

    def _on_scope_change(self, scope: str) -> None:
        if scope == "Book":
            self.search_book_menu.pack(side="left", padx=(0, 8), before=self.btn_search_go)
        else:
            self.search_book_menu.pack_forget()

    def _run_search(self) -> None:
        q = self.search_entry.get().strip()
        if not q:
            self.search_meta.configure(text="Please enter a keyword or phrase.")
            return
        scope = self.search_scope.get()
        bf = self.search_book_menu.get() if scope == "Book" else None
        self.search_results_cache = self.core.search_bible(q, scope=scope, book_filter=bf)
        self.search_display_count = 60
        self._populate_search_list()

    def _populate_search_list(self) -> None:
        total = len(self.search_results_cache)
        q = self.search_entry.get().strip()
        if total == 0:
            self.search_list.set_items([], select_index=-1)
            self.search_meta.configure(text=f"No results found for '{q}'.")
            self.load_more_btn.pack_forget()
            self.search_selected = None
            return
        shown = self.search_results_cache[: self.search_display_count]
        self.search_list.set_items(
            [(e["reference"], e["text"][:68] + ("…" if len(e["text"]) > 68 else "")) for e in shown],
            select_index=0,
        )
        self.search_meta.configure(text=f"Found {total:,} result(s) for '{q}' — showing {len(shown)}.")
        if total > len(shown):
            self.load_more_btn.configure(text=f"Load More ({total - len(shown)} left)")
            self.load_more_btn.pack(fill="x", pady=(6, 0))
        else:
            self.load_more_btn.pack_forget()
        self._show_search_entry(shown[0])
        self._set_status(f"Search returned {total:,} matches.")

    def _load_more_search(self) -> None:
        self.search_display_count += 60
        self._populate_search_list()

    def _on_search_index(self, idx: int) -> None:
        if 0 <= idx < len(self.search_results_cache):
            self._show_search_entry(self.search_results_cache[idx])

    def _show_search_entry(self, entry: dict[str, Any]) -> None:
        self.search_selected = entry
        t = self.t
        q = self.search_entry.get().strip()
        self.search_preview.configure(state="normal")
        self.search_preview.delete("1.0", "end")
        tb = self.search_preview._textbox
        tb.tag_config("ref", foreground=t["accent"], font=(SERIF, 18, "bold"), spacing3=12)
        tb.tag_config("p", spacing2=6)
        tb.tag_config("kw", background=t["highlight_bg"], foreground=t["highlight_text"], font=(SERIF, 16, "bold"))

        tb.insert("end", f"{entry['reference']} (KJV)\n", ("ref",))
        text = entry["text"]
        if q:
            pat = re.compile(re.escape(q), re.IGNORECASE)
            pos = 0
            for m in pat.finditer(text):
                if m.start() > pos:
                    tb.insert("end", text[pos : m.start()], ("p",))
                tb.insert("end", m.group(0), ("kw", "p"))
                pos = m.end()
            if pos < len(text):
                tb.insert("end", text[pos:], ("p",))
        else:
            tb.insert("end", text, ("p",))
        self.search_preview.configure(state="disabled")

    def _open_search_selected(self) -> None:
        if self.search_selected:
            self.jump_to_reference(self.search_selected["reference"])

    def _bookmark_search_selected(self) -> None:
        if self.search_selected:
            self.core.add_bookmark(self.search_selected["reference"], self.search_selected["text"], "KJV")
            self._set_status(f"✓ Bookmarked {self.search_selected['reference']}!", accent=True)

    # ------------------------------------------------------------------ #
    # 5. Bookmarks View
    # ------------------------------------------------------------------ #
    def _build_bookmarks_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=24, pady=(18, 8))
        self.bm_title = ctk.CTkLabel(hdr, text="Saved Bookmarks & Study Notes", font=(SERIF, 22, "bold"), text_color=t["text"])
        self.bm_title.pack(anchor="w")

        self.bm_split = ctk.CTkFrame(parent, fg_color=t["bg"], corner_radius=0)
        self.bm_split.pack(fill="both", expand=True, padx=24, pady=(8, 16))

        self.bm_list = StyledListPane(self.bm_split, t, self._on_bm_index, width_px=265)
        self.bm_list.frame.pack(side="left", fill="y", padx=(0, 12))

        self.bm_detail = ctk.CTkFrame(self.bm_split, fg_color=t["card"], corner_radius=10, border_width=1, border_color=t["border"])
        self.bm_detail.pack(side="left", fill="both", expand=True)

        self.bm_heading = ctk.CTkLabel(self.bm_detail, text="", font=(SERIF, 19, "bold"), text_color=t["text"])
        self.bm_heading.pack(anchor="w", padx=20, pady=(16, 4))

        self.bm_verse_box = ctk.CTkTextbox(
            self.bm_detail, height=130, wrap="word", fg_color=t["card"], text_color=t["text"],
            border_width=0, font=(SERIF, 15), padx=18, pady=6,
        )
        self.bm_verse_box.pack(fill="x", padx=4)
        self.bm_verse_box.configure(state="disabled")
        bind_smooth_scroll(self.bm_verse_box._textbox, lines_per_notch=2)

        self.bm_note_lbl = ctk.CTkLabel(self.bm_detail, text="PERSONAL STUDY NOTE", font=(UI, 10, "bold"), text_color=t["muted"])
        self.bm_note_lbl.pack(anchor="w", padx=20, pady=(10, 4))
        self.bm_note_box = ctk.CTkTextbox(
            self.bm_detail, wrap="word", fg_color=t["bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], corner_radius=8, font=(UI, 13),
        )
        self.bm_note_box.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        bind_smooth_scroll(self.bm_note_box._textbox, lines_per_notch=2)

        btns = ctk.CTkFrame(self.bm_detail, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(0, 16))
        self.btn_bm_save = ctk.CTkButton(
            btns, text="Save Note", height=30, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._save_bookmark_note,
        )
        self.btn_bm_save.pack(side="left", padx=(0, 8))
        self.btn_bm_open = ctk.CTkButton(
            btns, text="Open in Reader", height=30, corner_radius=6,
            fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"],
            font=(UI, 12), command=self._open_bookmark,
        )
        self.btn_bm_open.pack(side="left", padx=(0, 8))
        self.btn_bm_copy = ctk.CTkButton(
            btns, text="Copy", height=30, width=64, corner_radius=6,
            fg_color=t["bg"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], font=(UI, 12), command=self._copy_bookmark,
        )
        self.btn_bm_copy.pack(side="left")
        self.btn_bm_del = ctk.CTkButton(
            btns, text="Delete", height=30, width=74, corner_radius=6,
            fg_color=t["danger"], hover_color=t["danger_hover"], text_color="#FFFFFF",
            font=(UI, 12), command=self._delete_bookmark,
        )
        self.btn_bm_del.pack(side="right")

        self._refresh_bookmarks_list()

    def _theme_bookmarks_view(self) -> None:
        t = self.t
        self.bm_title.configure(text_color=t["text"])
        self.bm_split.configure(fg_color=t["bg"])
        self.bm_list.apply_theme(t)
        self.bm_detail.configure(fg_color=t["card"], border_color=t["border"])
        self.bm_heading.configure(text_color=t["text"])
        self.bm_verse_box.configure(fg_color=t["card"], text_color=t["text"])
        self.bm_note_lbl.configure(text_color=t["muted"])
        self.bm_note_box.configure(fg_color=t["bg"], text_color=t["text"], border_color=t["border"])
        self.btn_bm_save.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        self.btn_bm_open.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.btn_bm_copy.configure(fg_color=t["bg"], hover_color=t["badge_bg"], text_color=t["text"], border_color=t["border"])
        self.btn_bm_del.configure(fg_color=t["danger"], hover_color=t["danger_hover"])

    def _refresh_bookmarks_list(self) -> None:
        if not hasattr(self, "bm_list"):
            return
        self._bm_refs = list(self.core.bookmarks.keys())
        if not self._bm_refs:
            self.bm_list.set_items([], select_index=-1)
            self.selected_bookmark_ref = None
            self.bm_heading.configure(text="No bookmarks yet")
            self.bm_verse_box.configure(state="normal")
            self.bm_verse_box.delete("1.0", "end")
            self.bm_verse_box.insert("end", "Bookmark verses from Read (Ctrl+B), Search, or Daily Verse to save them here.")
            self.bm_verse_box.configure(state="disabled")
            self.bm_note_box.delete("1.0", "end")
            return
        if self.selected_bookmark_ref not in self.core.bookmarks:
            self.selected_bookmark_ref = self._bm_refs[0]
        idx = self._bm_refs.index(self.selected_bookmark_ref)
        self.bm_list.set_items(
            [(r, f"{self.core.bookmarks[r].get('version','KJV')} · {self.core.bookmarks[r].get('saved_at','')}") for r in self._bm_refs],
            select_index=idx,
        )
        self._show_bookmark(self.selected_bookmark_ref)

    def _on_bm_index(self, idx: int) -> None:
        if 0 <= idx < len(self._bm_refs):
            self._show_bookmark(self._bm_refs[idx])

    def _show_bookmark(self, ref: str) -> None:
        self.selected_bookmark_ref = ref
        data = self.core.bookmarks[ref]
        saved = f" · {data['saved_at']}" if data.get("saved_at") else ""
        self.bm_heading.configure(text=f"{ref} ({data.get('version', 'KJV')}){saved}")
        self.bm_verse_box.configure(state="normal")
        self.bm_verse_box.delete("1.0", "end")
        self.bm_verse_box. _textbox.tag_config("p", spacing2=5)
        self.bm_verse_box._textbox.insert("end", data.get("text", ""), ("p",))
        self.bm_verse_box.configure(state="disabled")
        self.bm_note_box.delete("1.0", "end")
        self.bm_note_box.insert("1.0", data.get("note", ""))

    def _save_bookmark_note(self) -> None:
        if self.selected_bookmark_ref:
            self.core.update_bookmark_note(self.selected_bookmark_ref, self.bm_note_box.get("1.0", "end").strip())
            self._set_status(f"✓ Saved note for {self.selected_bookmark_ref}.", accent=True)

    def _open_bookmark(self) -> None:
        if self.selected_bookmark_ref:
            self.jump_to_reference(self.selected_bookmark_ref)

    def _copy_bookmark(self) -> None:
        if self.selected_bookmark_ref:
            d = self.core.bookmarks[self.selected_bookmark_ref]
            self._copy_text(f'"{d.get("text","")}" — {self.selected_bookmark_ref} ({d.get("version","KJV")})', f"Copied {self.selected_bookmark_ref}.")

    def _delete_bookmark(self) -> None:
        if not self.selected_bookmark_ref:
            return
        ref = self.selected_bookmark_ref
        if messagebox.askyesno("Delete Bookmark", f"Remove bookmark for {ref}?"):
            self.core.delete_bookmark(ref)
            self.selected_bookmark_ref = None
            self._refresh_bookmarks_list()
            self._set_status(f"Deleted bookmark {ref}.")

    # ------------------------------------------------------------------ #
    # 6. Daily Reflection View
    # ------------------------------------------------------------------ #
    def _build_daily_view(self, parent: ctk.CTkFrame) -> None:
        t = self.t
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=28, pady=(18, 10))
        self.daily_title = ctk.CTkLabel(hdr, text="Daily Reflection", font=(SERIF, 24, "bold"), text_color=t["text"])
        self.daily_title.pack(side="left")
        self.btn_daily_shuf = ctk.CTkButton(
            hdr, text="Shuffle Another", height=32, corner_radius=8,
            fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], font=(UI, 12), command=self._shuffle_daily,
        )
        self.btn_daily_shuf.pack(side="right")

        self.daily_card = ctk.CTkFrame(parent, fg_color=t["card"], corner_radius=12, border_width=1, border_color=t["border"])
        self.daily_card.pack(fill="both", expand=True, padx=28, pady=(0, 14))

        self.daily_box = ctk.CTkTextbox(
            self.daily_card, wrap="word", fg_color=t["card"], text_color=t["text"],
            border_width=0, font=(SERIF, 16), padx=28, pady=24,
        )
        self.daily_box.pack(fill="both", expand=True)
        bind_smooth_scroll(self.daily_box._textbox, lines_per_notch=2)

        abar = ctk.CTkFrame(self.daily_card, fg_color="transparent")
        abar.pack(fill="x", padx=24, pady=(0, 18))
        self.btn_daily_bm = ctk.CTkButton(
            abar, text="Bookmark Verse", height=32, corner_radius=6,
            fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"],
            font=(UI, 12, "bold"), command=self._bookmark_daily,
        )
        self.btn_daily_bm.pack(side="left", padx=(0, 8))
        self.btn_daily_open = ctk.CTkButton(
            abar, text="Open in Reader", height=32, corner_radius=6,
            fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"],
            font=(UI, 12), command=self._open_daily,
        )
        self.btn_daily_open.pack(side="left", padx=(0, 8))
        self.btn_daily_cp = ctk.CTkButton(
            abar, text="Copy", height=32, width=70, corner_radius=6,
            fg_color=t["bg"], hover_color=t["badge_bg"], text_color=t["text"],
            border_width=1, border_color=t["border"], font=(UI, 12), command=self._copy_daily,
        )
        self.btn_daily_cp.pack(side="left")

        self._render_daily()

    def _theme_daily_view(self) -> None:
        t = self.t
        self.daily_title.configure(text_color=t["text"])
        self.btn_daily_shuf.configure(fg_color=t["card"], hover_color=t["badge_bg"], text_color=t["text"], border_color=t["border"])
        self.daily_card.configure(fg_color=t["card"], border_color=t["border"])
        self.daily_box.configure(fg_color=t["card"], text_color=t["text"])
        self.btn_daily_bm.configure(fg_color=t["accent"], hover_color=t["accent_hover"], text_color=t["accent_text"])
        self.btn_daily_open.configure(fg_color=t["badge_bg"], hover_color=t["border"], text_color=t["badge_text"])
        self.btn_daily_cp.configure(fg_color=t["bg"], hover_color=t["badge_bg"], text_color=t["text"], border_color=t["border"])
        self._render_daily()

    def _render_daily(self) -> None:
        t = self.t
        self._current_daily = self.core.get_daily_verse(seed_offset=self.daily_offset)
        dv = self._current_daily
        gem = self.core.get_daily_father_gem(seed_offset=self.daily_offset)

        self.daily_box.configure(state="normal")
        self.daily_box.delete("1.0", "end")
        tb = self.daily_box._textbox
        tb.tag_config("badge", foreground=t["badge_text"], background=t["badge_bg"], font=(UI, 10, "bold"))
        tb.tag_config("ref", foreground=t["accent"], font=(SERIF, 19, "bold"), spacing1=10, spacing3=8)
        tb.tag_config("verse", foreground=t["text"], font=(SERIF, 18), spacing2=6, spacing3=16)
        tb.tag_config("note_hdr", foreground=t["accent"], font=(UI, 11, "bold"), spacing3=4)
        tb.tag_config("note", foreground=t["text"], font=(UI, 13), spacing2=5, spacing3=18)
        tb.tag_config("quote", foreground=t["text"], font=(SERIF, 16, "italic"), spacing1=10, spacing2=6, spacing3=8)
        tb.tag_config("author", foreground=t["accent"], font=(UI, 12, "bold"))

        label = "VERSE OF THE DAY" if self.daily_offset == 0 else "RANDOM VERSE"
        tb.insert("end", f" {label} \n", ("badge",))
        tb.insert("end", f"{dv['reference']} (KJV)\n", ("ref",))
        tb.insert("end", f"{dv['text']}\n", ("verse",))

        if dv.get("commentary"):
            tb.insert("end", "STUDY REFLECTION\n", ("note_hdr",))
            tb.insert("end", f"{dv['commentary']['text']}\n", ("note",))

        if gem:
            tb.insert("end", "\n EARLY CHURCH FATHER GEM \n", ("badge",))
            tb.insert("end", f"“{gem['quote']}”\n", ("quote",))
            tb.insert("end", f"— {gem['author']} ({gem['era']}) · {gem.get('source', '')}\n", ("author",))

        self.daily_box.configure(state="disabled")
        tb.yview_moveto(0.0)

    def _shuffle_daily(self) -> None:
        self.daily_offset += 1
        self._render_daily()

    def _bookmark_daily(self) -> None:
        dv = self._current_daily
        self.core.add_bookmark(dv["reference"], dv["text"], "KJV")
        self._set_status(f"✓ Bookmarked {dv['reference']}!", accent=True)

    def _open_daily(self) -> None:
        self.jump_to_reference(self._current_daily["reference"])

    def _copy_daily(self) -> None:
        dv = self._current_daily
        self._copy_text(f'"{dv["text"]}" — {dv["reference"]} (KJV)', f"Copied {dv['reference']}.")


def main() -> None:
    root = ctk.CTk()
    # Keep window transparent (not withdrawn) while building so CustomTkinter's
    # internal Windows titlebar hook doesn't leave the window stuck withdrawn.
    try:
        root.attributes("-alpha", 0.0)
    except Exception:
        pass
    StudyDeskApp(root)
    root.update_idletasks()
    try:
        root.attributes("-alpha", 1.0)
    except Exception:
        pass
    root.deiconify()
    root.lift()
    root.mainloop()


if __name__ == "__main__":
    main()
