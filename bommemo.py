#!/usr/bin/env python3
"""봄날 메모 — 리눅스 민트용 스티커 메모.

메모 한 장 = ~/메모 폴더의 글 파일(.md) 하나. 첫 줄이 제목.
이 폴더를 Syncthing으로 폰과 맞추면 폰 메모 앱(Markor 등)에서도 같은 메모를 본다.
창 위치·크기·색·핀·축소 상태는 기기마다 다르니 ~/.config/bommemo/state.json 에만 둔다.

조작
- 위쪽 띠를 끌면 이동, 더블클릭하면 정사각형으로 축소(다시 더블클릭하면 펼침)
- 축소된 정사각형: 끌어서 이동, 마우스를 올리면 내용 일부, 가운데 큰 글자 = 제목 첫 글자
- 위쪽 띠의 아이콘: 핀 = 항상 다른 창 위 / 자물쇠 = 마스터 암호로 내용 잠그기·열기 / 팔레트 = 색 바꾸기 / ＋ = 새 메모 / 휴지통 = 메모 버리기(휴지통 폴더로 옮김)
- 오른쪽 아래 ◢ 를 끌면 크기 조절
- 화면 오른쪽 아래 알림 영역의 '봄' 아이콘: 누르면 모두 보이기/숨기기, 우클릭하면 메뉴
- 띠나 정사각형을 우클릭하면 메뉴(새 메모·검색·모두 숨기기·폴더 열기·설정)
"""
import json
import os
import random
import shutil
import sys
from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keys  # noqa: E402
import lock  # noqa: E402
import notes  # noqa: E402

VERSION = "0.4.1"
BUG_MAIL = "contact@bomnalworks.com"

APP_ID = "com.bomnalworks.memo"
NOTES_DIR = os.path.expanduser(os.environ.get("BOMMEMO_DIR", "~/메모"))
CONF_DIR = os.path.join(GLib.get_user_config_dir(), "bommemo")
STATE_FILE = os.path.join(CONF_DIR, "state.json")
TRASH_DIR = os.path.join(GLib.get_user_data_dir(), "bommemo", "휴지통")
# 접힌 정사각형 크기: 이름 → (한 변, 격자 한 칸, 글자 px). 메모마다 따로 정한다.
# 끌어 놓을 때는 크기와 상관없이 40px 칸에 붙는다(작은 메모를 보통 메모 바로 옆에 붙일 수 있게).
# 크게 = 보통 4장(2x2) 자리. 두 번째 값(40·80·160)은 '모든 메모 크기 바꾸기'에서 모양을 유지할 때 쓰는 한 칸 간격이다.
SIZES = {"small": (36, 40, 17), "normal": (72, 80, 34), "large": (152, 160, 72)}
SIZE_LABELS = {"small": "작게", "normal": "보통", "large": "크게"}
SIZE_KEYS = ("small", "normal", "large")
SNAP = 40
LOCK_WARN = ("⚠ 암호를 잊으면 잠긴 메모를 열 수 없습니다. 되찾을 방법이 없습니다.\n"
             "⚠ 폰과 동기화한다면: 폰(Markor 등)에서 잠긴 메모를 고치면 내용이 깨져 다시 열 수 없습니다. "
             "잠긴 메모는 봄날 메모에서만 고치세요.")
LOCK_PX = {"small": 9, "normal": 14, "large": 26}  # 접힌 메모 오른쪽 위 자물쇠
# 투명도: (설정 값 = 불투명도, 메뉴 이름)
OPACITIES = [(1.0, "투명 안 함"), (0.9, "10%"), (0.7, "30%"), (0.5, "50%")]
SETTINGS_FILE = os.path.join(CONF_DIR, "settings.json")
DEFAULT_W, DEFAULT_H = 260, 240
SAVE_DELAY_MS = 700

# (이름, 바탕, 띠) — 아이보리는 봄날웍스 브랜드 색
COLORS = [
    ("yellow", "#FFF6A8", "#F2E27A"),
    ("pink", "#FFD9E2", "#F5B8C6"),
    ("blue", "#D6ECFF", "#B3D7F5"),
    ("green", "#DDF2CF", "#BFE0A8"),
    ("ivory", "#F7F4ED", "#D8C4A7"),
]
COLOR_NAMES = [c[0] for c in COLORS]
COLOR_LABELS = {"yellow": "노랑", "pink": "분홍", "blue": "하늘", "green": "연두", "ivory": "아이보리"}

WELCOME = """봄날 메모 사용법
위쪽 띠를 끌면 옮겨집니다.
띠를 더블클릭하면 작은 정사각형으로 접힙니다. 다시 더블클릭하면 펼쳐집니다.
접힌 상태에서 마우스를 올리면 내용 일부가 보입니다.
핀 아이콘을 누르면 항상 다른 창 위에 떠 있습니다.
팔레트 = 색 바꾸기 / ＋ = 새 메모 / 휴지통 = 버리기
자물쇠 = 마스터 암호로 내용 잠그기(열 때 암호를 묻습니다)
메모는 ~/메모 폴더에 글 파일로 저장됩니다.
"""


def regrid(points, new_grid):
    """접힌 메모들의 칸 배치(하트 같은 모양)를 그대로 두고 칸 간격만 바꾼다. 맨 왼쪽 위 메모가 기준.
    points: (x, y, 지금 격자) 목록 → (x, y) 목록"""
    if not points:
        return []
    bx, by = min(p[0] for p in points), min(p[1] for p in points)
    ax, ay = round(bx / new_grid) * new_grid, round(by / new_grid) * new_grid
    return [(ax + round((x - bx) / g) * new_grid, ay + round((y - by) / g) * new_grid) for x, y, g in points]

def fit_on_screen(moves, side, sw, sh):
    """바뀐 모양이 화면 밖으로 나가면 모양째 왼쪽·위로 옮긴다(창 관리자가 한 장씩 밀어 넣어 모양이 깨지지 않게)."""
    if not moves:
        return moves
    dx = max(0, max(x for x, _ in moves) + side - sw)
    dy = max(0, max(y for _, y in moves) + side - sh)
    dx = min(-(-dx // SNAP) * SNAP, min(x for x, _ in moves))
    dy = min(-(-dy // SNAP) * SNAP, min(y for _, y in moves))
    return [(x - dx, y - dy) for x, y in moves]



def build_css():
    css = """
    .note .bar { padding: 2px 4px; }
    .note .bar button { padding: 0 5px; min-height: 18px; min-width: 18px;
        border: none; box-shadow: none; background: none; color: #514238; }
    .note .bar button:hover { background-color: rgba(0,0,0,0.08); }
    .note .bar button:checked { background-color: rgba(0,0,0,0.18); }
    .note .title { font-weight: bold; color: #3A322C; }
    .note textview, .note textview text { color: #3A322C; }
    .note .warn { color: #B03A2E; font-weight: bold; }
    .note .big { font-weight: bold; color: #514238; }
    .note .big.small { font-size: 17px; } .note .big.normal { font-size: 34px; } .note .big.large { font-size: 72px; }
    .note .grip { color: rgba(0,0,0,0.35); }
    .note .lockpage { color: #6B5F55; }
    .note .lockbadge { color: #514238; }
    .note.flash, .note.flash textview, .note.flash textview text, .note.flash .square,
    .note.flash .bar { background-color: #FF9F43; }
    .search entry { font-size: 16px; padding: 6px; }
    """
    for name, bg, bar in COLORS:
        css += f"""
        .note.{name}, .note.{name} textview, .note.{name} textview text,
        .note.{name} .square {{ background-color: {bg}; }}
        .note.{name} .bar {{ background-color: {bar}; }}
        """
    provider = Gtk.CssProvider()
    provider.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def is_double_click(ev):
    t = getattr(Gdk.EventType, "DOUBLE_BUTTON_PRESS", None) or getattr(Gdk.EventType, "_2BUTTON_PRESS")
    return ev.type == t


class NoteWindow(Gtk.ApplicationWindow):
    def __init__(self, app, path, st):
        super().__init__(application=app)
        self.app = app
        self.path = path
        self.st = st  # 이 메모의 상태 dict (app.state 안의 객체 그대로)
        self._save_id = 0
        self._drag = None
        self._last_disk = ""   # 디스크에 있는 그대로(잠긴 메모면 암호문)
        self._last_plain = ""  # 그 평문(잠긴 메모를 아직 안 열었으면 "")
        self._loading = False
        self.locked = False    # 파일이 암호화돼 있음
        self.key = None        # 잠긴 메모를 암호로 연 동안만 들고 있는 키(접거나 숨기면 버림)

        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_default_size(st.get("w", DEFAULT_W), st.get("h", DEFAULT_H))
        if "x" in st:
            self.move(st["x"], st["y"])
        self.get_style_context().add_class("note")
        self._apply_color()
        self.connect("configure-event", self._on_configure)
        self.connect("delete-event", lambda *a: True)  # Alt+F4로 메모가 사라지지 않게

        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.add(self.stack)

        # 펼친 화면
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar_ev = Gtk.EventBox()
        bar = Gtk.Box(spacing=2)
        bar.get_style_context().add_class("bar")
        bar_ev.add(bar)
        self.title_label = Gtk.Label(xalign=0)
        self.title_label.set_line_wrap(True)  # 긴 제목도 잘리지 않고 다 보이게(줄을 늘림)
        self.title_label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.title_label.set_max_width_chars(18)
        self.title_label.get_style_context().add_class("title")
        bar.pack_start(self.title_label, True, True, 4)
        self.warn_label = Gtk.Label(label="⚠")
        self.warn_label.get_style_context().add_class("warn")
        self.warn_label.set_no_show_all(True)
        bar.pack_start(self.warn_label, False, False, 0)
        def icon(name):
            return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)

        self.pin_btn = Gtk.ToggleButton()
        self.pin_btn.set_image(icon("view-pin-symbolic"))
        self.pin_btn.set_tooltip_text("항상 위에 (다시 누르면 해제)")
        self.pin_btn.set_active(st.get("pinned", False))
        self.pin_btn.connect("toggled", self._on_pin)
        bar.pack_start(self.pin_btn, False, False, 0)
        self.lock_btn = Gtk.Button()
        self.lock_btn.connect("clicked", self._on_lock)
        bar.pack_start(self.lock_btn, False, False, 0)
        for name, tip, cb in (("applications-graphics-symbolic", "누르면 다음 색 · 우클릭하면 색 고르기", self._on_color),
                              ("list-add-symbolic", "새 메모", lambda b: app.new_note(self)),
                              ("user-trash-symbolic", "메모 버리기 (휴지통 폴더로)", self._on_delete)):
            b = Gtk.Button()
            b.set_image(icon(name))
            b.set_tooltip_text(tip)
            b.connect("clicked", cb)
            if cb == self._on_color:
                b.connect("button-press-event", self._on_color_press)
            bar.pack_start(b, False, False, 0)
        self._wire_drag(bar_ev)
        box.pack_start(bar_ev, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.view = Gtk.TextView()
        self.view.connect("populate-popup", self._on_text_menu)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        for side in ("left", "right", "top", "bottom"):
            getattr(self.view, f"set_{side}_margin")(8)
        self.buf = self.view.get_buffer()
        self.buf.connect("changed", self._on_changed)
        self.connect("key-press-event", self._on_key)
        self.connect("focus-out-event", lambda *a: GLib.idle_add(self.maybe_autotitle) and False)
        sw.add(self.view)
        self.body = Gtk.Stack()
        self.body.add_named(sw, "text")
        lp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER)
        lp.get_style_context().add_class("lockpage")
        img = Gtk.Image.new_from_icon_name("changes-prevent-symbolic", Gtk.IconSize.DIALOG)
        lp.pack_start(img, False, False, 0)
        lp.pack_start(Gtk.Label(label="잠긴 메모"), False, False, 0)
        ob = Gtk.Button(label="암호 넣고 열기", halign=Gtk.Align.CENTER)
        ob.connect("clicked", lambda b: self.ask_open())
        lp.pack_start(ob, False, False, 0)
        self.body.add_named(lp, "locked")
        box.pack_start(self.body, True, True, 0)

        grip_row = Gtk.Box()
        grip_ev = Gtk.EventBox()
        grip = Gtk.Label(label="◢")
        grip.get_style_context().add_class("grip")
        grip_ev.add(grip)
        grip_ev.connect("button-press-event", self._on_grip)
        grip_ev.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "se-resize")))
        grip_row.pack_end(grip_ev, False, False, 2)
        box.pack_start(grip_row, False, False, 0)
        self.stack.add_named(box, "open")

        # 접힌 화면(정사각형)
        sq_ev = Gtk.EventBox()
        sq_ev.get_style_context().add_class("square")
        self.big = Gtk.Label()
        self.big.get_style_context().add_class("big")
        self.big.get_style_context().add_class(self.size_name())
        ov = Gtk.Overlay()
        ov.add(self.big)
        self.lock_badge = Gtk.Image.new_from_icon_name("changes-prevent-symbolic", Gtk.IconSize.MENU)
        self.lock_badge.get_style_context().add_class("lockbadge")
        self.lock_badge.set_halign(Gtk.Align.END)
        self.lock_badge.set_valign(Gtk.Align.START)
        self.lock_badge.set_margin_top(2)
        self.lock_badge.set_margin_end(2)
        self.lock_badge.set_no_show_all(True)
        ov.add_overlay(self.lock_badge)
        sq_ev.add(ov)
        sq_ev.set_size_request(self.side(), self.side())
        self._wire_drag(sq_ev)
        self.square = sq_ev
        self.stack.add_named(sq_ev, "square")

        self.reload(force=True)
        self.show_all()
        self.set_keep_above(st.get("pinned", False))
        self.set_collapsed(st.get("collapsed", False), save=False)
        self.lock_badge.set_pixel_size(LOCK_PX[self.size_name()])
        self._refresh_lock_ui()
        self.apply_opacity()

    # ---- 파일 ----
    @property
    def name(self):
        return os.path.basename(self.path)

    def text(self):
        return self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), True)

    def reload(self, force=False):
        """디스크 내용이 바뀌었으면(폰에서 고쳤으면) 화면에 반영. 잠긴 메모는 열어 둔 동안만 평문을 보인다."""
        try:
            with open(self.path, encoding="utf-8") as f:
                disk = f.read()
        except FileNotFoundError:
            return
        if not force and disk == self._last_disk:
            return
        plain = disk
        self.locked = lock.is_locked(disk)
        if self.locked:
            plain = None
            if self.key:
                try:
                    plain = lock.decrypt(disk, self.key)
                except lock.WrongPassword:  # 다른 기기에서 다른 암호로 다시 잠금 → 닫는다
                    self.key = None
        if self._save_id and plain is not None and plain != self.text():
            # 이 PC에서 고치는 중에 폰에서도 바뀜 → 폰 쪽 내용을 사본으로 남기고 내 것을 저장
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            stem, ext = os.path.splitext(self.path)
            copy = f"{stem} (다른 기기 {stamp}){ext}"
            with open(copy, "w", encoding="utf-8") as f:
                f.write(disk)
            return
        self._last_disk = disk
        self._last_plain = plain if plain is not None else ""
        shown = plain if plain is not None else ""  # 안 연 잠긴 메모: 화면에 아무 내용도 두지 않는다
        if shown != self.text():
            self._loading = True
            off = self.buf.get_property("cursor-position")
            self.buf.set_text(shown)
            self.buf.place_cursor(self.buf.get_iter_at_offset(min(off, len(shown))))
            self._loading = False
        self._refresh_labels()
        self._refresh_lock_ui()

    def _write(self, data):
        os.makedirs(CONF_DIR, exist_ok=True)
        tmp = os.path.join(CONF_DIR, ".saving.tmp")  # 같은 디스크에서 바꿔치기 → 반쯤 쓴 파일이 동기화되지 않게
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, self.path)
        self._last_disk = data

    def save_now(self):
        if self._save_id:
            GLib.source_remove(self._save_id)
            self._save_id = 0
        if self.locked and not self.key:
            return False  # 안 연 잠긴 메모는 절대 덮어쓰지 않는다
        text = self.text()
        if text == self._last_plain:
            return False
        self._write(lock.encrypt(text, self.key) if self.locked else text)
        self._last_plain = text
        return False

    def _on_changed(self, buf):
        self._refresh_labels()
        if self._loading:
            return
        if self._save_id:
            GLib.source_remove(self._save_id)
        self._save_id = GLib.timeout_add(SAVE_DELAY_MS, self.save_now)

    def _refresh_labels(self):
        text = self.text()
        title = notes.display_title(text, self.name)
        self.title_label.set_text(title)
        self.title_label.set_tooltip_text("F2: 제목 바꾸기")
        self.big.set_text(notes.initial_of(title))
        if self.locked:
            self.square.set_tooltip_text(f"{title}\n(잠긴 메모 — 펼치면 암호를 묻습니다)")
        else:
            self.square.set_tooltip_text(notes.note_tooltip(text, self.name))

    def set_conflicts(self, names):
        if names:
            self.warn_label.set_tooltip_text(
                "다른 기기와 동시에 고쳐서 충돌 사본이 생겼습니다:\n" + "\n".join(names)
                + "\n\n~/메모 폴더에서 열어 내용을 합친 뒤 사본을 지우세요.")
            self.warn_label.show()
        else:
            self.warn_label.hide()

    # ---- 끌기·접기 ----
    def _wire_drag(self, w):
        w.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                     | Gdk.EventMask.POINTER_MOTION_MASK)
        w.connect("button-press-event", self._on_press)
        w.connect("motion-notify-event", self._on_motion)
        w.connect("button-release-event", lambda *a: setattr(self, "_drag", None))

    def _on_press(self, w, ev):
        if ev.button == 3:
            self.app.popup_menu(self, ev)
            return True
        if ev.button != 1:
            return False
        if is_double_click(ev):
            self._drag = None
            self.set_collapsed(not self.st.get("collapsed", False))
            return True
        if ev.type == Gdk.EventType.BUTTON_PRESS:
            self._drag = (ev.x_root, ev.y_root)
        return True

    def _on_motion(self, w, ev):
        # 조금 움직였을 때만 창 옮기기를 시작 → 더블클릭이 끌기에 먹히지 않는다
        if self._drag and ev.state & Gdk.ModifierType.BUTTON1_MASK:
            x0, y0 = self._drag
            if abs(ev.x_root - x0) + abs(ev.y_root - y0) > 4:
                self._drag = None
                self.begin_move_drag(1, int(x0), int(y0), ev.time)
        return False

    def _on_grip(self, w, ev):
        if ev.button == 1:
            self.begin_resize_drag(Gdk.WindowEdge.SOUTH_EAST, 1, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def set_collapsed(self, collapsed, save=True):
        self.st["collapsed"] = collapsed
        if collapsed:
            self.save_now()
            if save:  # 사용자가 접을 때만(창을 처음 만들 때는 아님)
                self.maybe_autotitle()
            self.close_lock()
            self.stack.set_visible_child_name("square")
            self.resize(self.side(), self.side())
        else:
            self.stack.set_visible_child_name("open")
            self.resize(self.st.get("w", DEFAULT_W), self.st.get("h", DEFAULT_H))
            self.view.grab_focus()
            if save and self.locked and not self.key:
                GLib.idle_add(lambda: self.ask_open() and False)
        if save:
            self.app.save_state()

    def _on_configure(self, w, ev):
        x, y = self.get_position()
        self.st["x"], self.st["y"] = x, y
        if self.app.settings.get("grid", True):
            # 끌기가 끝나 위치가 멈추면(0.25초 조용) 가장 가까운 격자로 붙인다
            if getattr(self, "_snap_id", 0):
                GLib.source_remove(self._snap_id)
            self._snap_id = GLib.timeout_add(400, self._snap)
        if not self.st.get("collapsed"):
            ww, hh = self.get_size()
            if ww > self.side() + 10:
                self.st["w"], self.st["h"] = ww, hh
        self.app.save_state()
        return False

    def _snap(self):
        self._snap_id = 0
        if not self.get_visible():
            return False
        x, y = self.get_position()
        gx, gy = round(x / SNAP) * SNAP, round(y / SNAP) * SNAP
        if (gx, gy) != (x, y):
            self.move(gx, gy)
        return False

    # ---- 투명도(메모마다, 없으면 전체 설정) ----
    def opacity(self):
        v = self.st.get("opacity", self.app.settings.get("opacity", 1.0))
        return v if isinstance(v, (int, float)) and 0.2 <= v <= 1.0 else 1.0

    def apply_opacity(self):
        self.set_opacity(self.opacity())

    def set_note_opacity(self, v):
        self.st["opacity"] = v
        self.apply_opacity()
        self.app.save_state()

    # ---- 접힌 크기(메모마다) ----
    def size_name(self):
        name = self.st.get("size") or self.app.settings.get("size", "normal")
        return name if name in SIZES else "normal"

    def side(self):
        return SIZES[self.size_name()][0]

    def grid(self):
        return SIZES[self.size_name()][1]

    def set_size(self, name, move_to=None):
        ctx = self.big.get_style_context()
        for k in SIZE_KEYS:
            ctx.remove_class(k)
        self.st["size"] = name
        ctx.add_class(name)
        self.square.set_size_request(self.side(), self.side())
        self.lock_badge.set_pixel_size(LOCK_PX[name])
        if self.st.get("collapsed"):
            self.resize(self.side(), self.side())
            if move_to:
                self.move(*move_to)
                self.st["x"], self.st["y"] = move_to
            elif self.app.settings.get("grid", True):
                GLib.timeout_add(100, self._snap)
        self.app.save_state()

    def _on_key(self, w, ev):
        if ev.keyval == Gdk.KEY_F2:
            self.ask_title()
            return True
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and ev.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.app.open_search()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_n, Gdk.KEY_N):
            self.app.new_note(self)
            return True
        return False

    def ask_title(self):
        """F2 / 우클릭 '제목 바꾸기': 파일 이름(=폰 Markor에 보이는 이름)을 바꾼다."""
        dlg = Gtk.Dialog(title="제목 바꾸기", transient_for=self, modal=True)
        dlg.add_buttons("취소", Gtk.ResponseType.CANCEL, "바꾸기", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_text(notes.display_title(self.text(), self.name))
        entry.set_activates_default(True)
        entry.set_width_chars(30)
        area = dlg.get_content_area()
        area.set_spacing(6)
        area.set_border_width(10)
        area.pack_start(Gtk.Label(label="폰(Markor)에서도 이 이름으로 보입니다.", xalign=0), False, False, 0)
        area.pack_start(entry, False, False, 0)
        dlg.show_all()
        entry.grab_focus()
        ok = dlg.run() == Gtk.ResponseType.OK
        new = entry.get_text()
        dlg.destroy()
        if ok:
            self.app.rename(self, new)

    def maybe_autotitle(self):
        """제목을 아직 안 정한 새 메모: 첫 줄을 제목(파일 이름)으로. 쓰는 도중엔 안 바꾸고 손을 뗄 때 한 번."""
        if not notes.is_auto_name(self.name) or self.locked:
            return
        first = notes.title_of(self.text(), self.name)
        if first != "새 메모" and notes.safe_stem(first):
            self.save_now()
            self.app.rename(self, first)

    def reveal(self):
        """숨겼다 다시 보일 때 마지막으로 옮겨 둔 자리에서 나오게."""
        if not self.get_visible() and "x" in self.st:
            self.move(self.st["x"], self.st["y"])
        self.show()
        self.present()

    def conceal(self):
        self.maybe_autotitle()
        if self.get_visible():
            self.st["x"], self.st["y"] = self.get_position()
        self.save_now()
        self.close_lock()
        self.hide()

    # ---- 잠금(마스터 암호) ----
    def _refresh_lock_ui(self):
        opened = self.locked and self.key is not None
        name, tip = (("changes-allow-symbolic", "다시 잠그기 (내용 가리기)") if opened else
                     ("changes-prevent-symbolic", "암호 넣고 열기") if self.locked else
                     ("changes-allow-symbolic", "잠그기 — 마스터 암호로 내용을 암호화"))
        self.lock_btn.set_image(Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU))
        self.lock_btn.set_tooltip_text(tip)
        self.lock_btn.set_opacity(1.0 if self.locked else 0.55)
        self.body.set_visible_child_name("locked" if self.locked and not opened else "text")
        self.lock_badge.set_visible(self.locked)

    def _on_lock(self, btn):
        if not self.locked:
            self.lock_note()
        elif self.key is None:
            self.ask_open()
        else:
            self.close_lock()

    def lock_note(self):
        key = self.app.get_key(self)
        if key is None:
            return
        self.maybe_autotitle()  # 첫 줄 제목은 잠그기 전에 파일 이름으로(잠근 뒤엔 내용이라 안 꺼낸다)
        self.save_now()
        self.locked, self.key = True, key
        self._write(lock.encrypt(self.text(), key))
        self._last_plain = self.text()
        self.close_lock()

    def ask_open(self):
        if not (self.locked and self.key is None):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                disk = f.read()
        except FileNotFoundError:
            return
        msg = "마스터 암호를 넣으세요."
        while True:
            got = self.app.ask_password(self, "잠긴 메모 열기", msg, ["암호"])
            if got is None:
                return
            try:
                plain, key = lock.open_with(disk, got[0], self.app.settings.get("master"), self.app.key_cache)
                break
            except lock.WrongPassword as e:
                msg = f"{e}. 다시 넣어 주세요."
            except ValueError:
                msg = "잠긴 메모 형식이 깨져서 열 수 없습니다."
        self.key = key
        if self.st.get("collapsed"):
            self.set_collapsed(False)
        self.reload(force=True)
        self.view.grab_focus()

    def close_lock(self):
        """잠긴 메모를 닫는다: 저장하고 키와 화면의 평문을 버린다."""
        if not self.locked or self.key is None:
            self._refresh_lock_ui()
            return
        self.save_now()
        self.key = None
        self._loading = True
        self.buf.set_text("")
        self._loading = False
        self._last_plain = ""
        self._refresh_labels()
        self._refresh_lock_ui()

    def unlock_note(self):
        """잠금 풀기: 암호를 확인하고 평문으로 다시 저장."""
        if not self.locked:
            return
        if self.key is None:
            self.ask_open()
            if self.key is None:
                return
        self.save_now()
        text = self.text()
        self.locked, self.key = False, None
        self._write(text)
        self._last_plain = text
        self._refresh_labels()
        self._refresh_lock_ui()

    def flash(self, times=6):
        """주황색으로 몇 번 깜빡여 눈에 띄게."""
        ctx = self.get_style_context()
        state = {"n": times * 2}

        def tick():
            if state["n"] <= 0:
                ctx.remove_class("flash")
                return False
            (ctx.add_class if state["n"] % 2 == 0 else ctx.remove_class)("flash")
            state["n"] -= 1
            return True
        GLib.timeout_add(250, tick)

    # ---- 버튼 ----
    def _on_pin(self, btn):
        self.st["pinned"] = btn.get_active()
        self.set_keep_above(self.st["pinned"])
        self.app.save_state()

    def _apply_color(self):
        ctx = self.get_style_context()
        for n in COLOR_NAMES:
            ctx.remove_class(n)
        c = self.st.get("color", "yellow")
        ctx.add_class(c if c in COLOR_NAMES else "yellow")

    def _on_color(self, btn):
        cur = self.st.get("color", "yellow")
        i = COLOR_NAMES.index(cur) if cur in COLOR_NAMES else 0
        self.st["color"] = COLOR_NAMES[(i + 1) % len(COLOR_NAMES)]
        self._apply_color()
        self.app.save_state()

    def _on_color_press(self, btn, ev):
        """팔레트 아이콘 우클릭: 색 목록에서 고르기(왼쪽 클릭은 다음 색)."""
        if ev.button != 3:
            return False
        menu = Gtk.Menu()
        for name in COLOR_NAMES:
            item = Gtk.MenuItem(label=COLOR_LABELS.get(name, name))
            item.connect("activate", lambda i, n=name: self._set_color(n))
            menu.append(item)
        menu.show_all()
        menu.attach_to_widget(btn, None)
        menu.popup_at_pointer(ev)
        return True

    def _set_color(self, name):
        self.st["color"] = name
        self._apply_color()
        self.app.save_state()

    def _on_text_menu(self, view, menu):
        """본문 우클릭 메뉴(복사·붙여넣기) 맨 아래에 '메모 버리기'를 더한다."""
        if not isinstance(menu, Gtk.Menu):
            return
        menu.append(Gtk.SeparatorMenuItem())
        item = Gtk.MenuItem(label="메모 버리기…")
        item.connect("activate", lambda i: GLib.idle_add(lambda: self._on_delete(None) and False))
        menu.append(item)
        menu.show_all()

    def _on_delete(self, btn):
        title = notes.display_title(self.text(), self.name)
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.YES_NO, text=f"'{title}' 메모를 버릴까요?")
        dlg.format_secondary_text("파일은 지우지 않고 휴지통 폴더로 옮깁니다:\n" + TRASH_DIR)
        ok = dlg.run() == Gtk.ResponseType.YES
        dlg.destroy()
        if ok:
            self.save_now()
            self.app.trash(self)


class SearchWindow(Gtk.Window):
    """메모 검색 칸. 치는 대로 맞는 메모가 앞으로 나와 깜빡인다. 엔터 = 첫 메모 열기, Esc = 닫기."""

    def __init__(self, app):
        super().__init__(title="메모 검색")
        self.app = app
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(360, -1)
        self.set_skip_taskbar_hint(True)
        self.get_style_context().add_class("search")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=8)
        self.entry = Gtk.SearchEntry()
        self.entry.set_placeholder_text("찾을 말 (예: 우유) · 엔터 = 찾은 메모 모두 펼치기")
        self.info = Gtk.Label(xalign=0)
        box.pack_start(self.entry, False, False, 0)
        box.pack_start(self.info, False, False, 0)
        self.add(box)
        self._id = 0
        self.found = []
        self.entry.connect("search-changed", self._changed)
        self.entry.connect("activate", self._enter)
        self.connect("key-press-event", self._key)
        self.connect("delete-event", self._close)

    def _changed(self, e):
        q = e.get_text()
        self.found = [w for w in self.app.windows.values() if not w.locked and notes.matches(w.text(), q)]
        if not q.strip():
            self.info.set_text("")
            return
        self.info.set_text(f"{len(self.found)}개 메모에 있음" if self.found else "없음")
        for w in self.found:
            w.reveal()
            w.flash()
        self.present()  # 검색 칸은 계속 맨 앞에

    def _enter(self, e):
        """엔터: 찾은 메모를 모두 펼친다(접혀 있던 것도). 커서는 첫 메모에."""
        if self.found:
            for w in self.found:
                if w.st.get("collapsed"):
                    w.set_collapsed(False)
                w.reveal()
            self.found[0].present()
            self.found[0].view.grab_focus()
            self._close()

    def _key(self, w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self._close()
            return True
        return False

    def _close(self, *a):
        self.hide()
        self.entry.set_text("")
        return True


class SettingsWindow(Gtk.Window):
    """설정: 단축키 보기·바꾸기, 메모 폴더."""

    def __init__(self, app):
        super().__init__(title="봄날 메모 설정")
        self.app = app
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_resizable(False)
        self.capturing = None  # 지금 새 키를 기다리는 동작
        self.connect("key-press-event", self._on_key)
        self.connect("delete-event", lambda *a: self.hide() or True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)
        self.add(box)
        head = Gtk.Label(xalign=0)
        head.set_markup("<b>단축키</b>  <small>버튼을 누른 뒤 원하는 키를 누르세요. "
                        "Esc 취소 · Backspace 해제</small>")
        box.pack_start(head, False, False, 0)
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        box.pack_start(grid, False, False, 0)
        self.buttons = {}
        if not keys.available():
            grid.attach(Gtk.Label(label="이 바탕화면(시나몬이 아님)에서는 단축키를 여기서 바꿀 수 없습니다."), 0, 0, 2, 1)
        else:
            for i, (arg, name, _) in enumerate(keys.ACTIONS):
                grid.attach(Gtk.Label(label=name.replace("봄날 메모 ", ""), xalign=0), 0, i, 1, 1)
                b = Gtk.Button()
                b.set_size_request(170, -1)
                b.connect("clicked", self._start, arg)
                grid.attach(b, 1, i, 1, 1)
                self.buttons[arg] = b
        self.msg = Gtk.Label(xalign=0)
        self.msg.set_line_wrap(True)
        box.pack_start(self.msg, False, False, 0)
        tip = Gtk.Label(xalign=0)
        tip.set_markup("<small>민트 설정 → 키보드 → 단축키 → 사용자 지정 에서도 보입니다.\n"
                       "윈도우 로고 키 = Super 키</small>")
        box.pack_start(tip, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        fl = Gtk.Label(xalign=0)
        fl.set_markup("<b>메모 폴더</b>")
        box.pack_start(fl, False, False, 0)
        row = Gtk.Box(spacing=8)
        path = Gtk.Label(label=NOTES_DIR, xalign=0, selectable=True)
        ob = Gtk.Button(label="폴더 열기")
        ob.connect("clicked", lambda b: Gio.AppInfo.launch_default_for_uri(
            Gio.File.new_for_path(NOTES_DIR).get_uri(), None))
        row.pack_start(path, True, True, 0)
        row.pack_start(ob, False, False, 0)
        box.pack_start(row, False, False, 0)
        note = Gtk.Label(xalign=0)
        note.set_markup("<small>이 폴더를 Syncthing으로 폰과 맞추면 폰(Markor 등)에서도 같은 메모를 봅니다.\n"
                        "버린 메모: " + GLib.markup_escape_text(TRASH_DIR) + "</small>")
        box.pack_start(note, False, False, 0)

        box.pack_start(Gtk.Separator(), False, False, 4)
        ml = Gtk.Label(xalign=0)
        ml.set_markup("<b>마스터 암호</b>  <small>잠긴 메모(자물쇠)를 여는 암호 하나</small>")
        box.pack_start(ml, False, False, 0)
        mrow = Gtk.Box(spacing=8)
        self.master_info = Gtk.Label(xalign=0)
        self.master_btn = Gtk.Button()
        self.master_btn.connect("clicked", lambda b: (self.app.set_master(self), self.refresh()))
        mrow.pack_start(self.master_info, True, True, 0)
        mrow.pack_start(self.master_btn, False, False, 0)
        box.pack_start(mrow, False, False, 0)
        mnote = Gtk.Label(xalign=0)
        mnote.set_markup("<small>암호는 저장하지 않고 확인용 해시값만 둡니다.</small>\n"
                         '<span foreground="#B03A2E" weight="bold">' + GLib.markup_escape_text(LOCK_WARN) + "</span>")
        mnote.set_line_wrap(True)
        mnote.set_max_width_chars(60)
        box.pack_start(mnote, False, False, 0)
        self.refresh()

    def refresh(self):
        has = bool(self.app.settings.get("master"))
        self.master_info.set_text("설정됨" if has else "아직 없음")
        self.master_btn.set_label("바꾸기…" if has else "설정하기…")
        for arg, b in self.buttons.items():
            accel = keys.get(arg)
            if accel:
                k, m = Gtk.accelerator_parse(accel)
                b.set_label(Gtk.accelerator_get_label(k, m).replace("Super", "윈도우키"))
            else:
                b.set_label("(없음)")

    def _start(self, b, arg):
        self.capturing = arg
        b.set_label("키를 누르세요…")
        self.msg.set_text("")

    def _on_key(self, w, ev):
        if not self.capturing:
            return False
        arg = self.capturing
        if ev.keyval == Gdk.KEY_Escape:
            self.capturing = None
            self.refresh()
            return True
        if ev.keyval == Gdk.KEY_BackSpace:
            keys.set_binding(arg, "")
            self.capturing = None
            self.refresh()
            return True
        if ev.is_modifier:
            return True  # 조합 키를 기다림
        keymap = Gdk.Keymap.get_for_display(self.get_display())
        _, state = keymap.add_virtual_modifiers(ev.state)  # X의 Mod4 → Super
        mods = state & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.CONTROL_MASK
                        | Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.MOD1_MASK)
        if not mods & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            self.msg.set_text("윈도우키·Ctrl·Alt 중 하나와 같이 눌러 주세요. (글자 하나만으로는 메모를 쓸 때 겹칩니다)")
            return True
        keyval = Gdk.keyval_to_lower(ev.keyval)
        accel = Gtk.accelerator_name(keyval, mods)
        other = keys.owner_of(accel, except_arg=arg)
        if other:
            self.msg.set_text(f"이미 '{other}'에 쓰이는 키입니다. 다른 키를 골라 주세요.")
            return True
        keys.set_binding(arg, accel)
        self.capturing = None
        self.refresh()
        self.msg.set_text("바꿨습니다. 바로 적용됩니다.")
        return True


class MemoApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.windows = {}  # 파일 이름 → NoteWindow
        self.state = {}
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                self.settings = json.load(f)
        except (OSError, ValueError):
            self.settings = {}
        self._state_id = 0
        self._scan_id = 0
        self.monitor = None
        self.search = None
        self.key_cache = {}  # 소금 → 키. 이번 실행 동안만(잠그기를 누를 때마다 암호를 묻지 않게). 열 때는 늘 묻는다.

    def do_command_line(self, cl):
        """두 번째 실행부터는 이미 떠 있는 앱에 명령만 전달된다(단축키가 이걸 부른다).
        bommemo.py            모든 메모 보이기(처음이면 시작)
        bommemo.py --toggle   하나라도 보이면 모두 숨기기, 아니면 모두 보이기(Super+Q)
        bommemo.py --show     모든 메모 보이기
        bommemo.py --hide     모든 메모 숨기기
        bommemo.py --search   검색 칸 열기
        bommemo.py --new      새 메모
        bommemo.py --settings 설정 창
        """
        args = cl.get_arguments()[1:]
        started = bool(self.windows)
        self.activate()
        if "--toggle" in args:
            if started:  # 방금 켜진 거면 메모가 막 떴으니 그대로 둔다
                self.toggle_all()
        elif "--hide" in args:
            self.hide_all()
        elif "--search" in args:
            self.open_search()
        elif "--new" in args:
            self.new_note()
        elif "--settings" in args:
            self.open_settings()
        elif started:
            self.show_all()
        return 0

    def show_all(self):
        for w in self.windows.values():
            w.reveal()

    def hide_all(self):
        for w in self.windows.values():
            w.conceal()
        self.save_state()

    # ---- 알림 영역(트레이) 아이콘: 모두 숨겼을 때 다시 꺼내는 곳 ----
    def make_tray(self):
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bommemo.png")
        menu = Gtk.Menu()
        for label, cb in (("모두 보이기", lambda i: self.show_all()),
                          ("모두 숨기기", lambda i: self.hide_all()),
                          ("새 메모", lambda i: self.new_note()),
                          ("검색", lambda i: self.open_search()),
                          (None, None),
                          ("설정…", lambda i: self.open_settings()),
                          ("버그 알리기…", lambda i: self.report_bug()),
                          ("끝내기", lambda i: self.quit()),
                          (None, None),
                          ("프로그램 지우기…", lambda i: self.uninstall())):
            item = Gtk.SeparatorMenuItem() if label is None else Gtk.MenuItem(label=label)
            if cb:
                item.connect("activate", cb)
            menu.append(item)
        size_item = Gtk.MenuItem(label="모든 메모 접힌 크기")
        sub = Gtk.Menu()
        for key in SIZE_KEYS:
            it = Gtk.MenuItem(label=SIZE_LABELS[key])
            it.connect("activate", lambda i, k=key: self.set_size_all(k))
            sub.append(it)
        size_item.set_submenu(sub)
        menu.insert(size_item, 4)
        color_item = Gtk.MenuItem(label="새 메모 색")
        csub = Gtk.Menu()
        group = None
        cur = self.settings.get("new_color", "yellow")
        for key, label in [("random", "무작위")] + [(n, COLOR_LABELS[n]) for n in COLOR_NAMES]:
            r = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = r
            r.set_active(key == cur)
            r.connect("toggled", lambda i, k=key: i.get_active() and self.set_new_color(k))
            csub.append(r)
        color_item.set_submenu(csub)
        menu.insert(color_item, 5)
        op_item = Gtk.MenuItem(label="모든 메모 투명도")
        osub = Gtk.Menu()
        for v, label in OPACITIES:
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda i, v=v: self.set_opacity_all(v))
            osub.append(it)
        op_item.set_submenu(osub)
        menu.insert(op_item, 6)
        menu.show_all()
        try:
            gi.require_version("XApp", "1.0")
            from gi.repository import XApp  # 민트 기본 라이브러리
            t = XApp.StatusIcon()
            t.set_icon_name(icon)
            t.set_tooltip_text("봄날 메모 — 누르면 보이기/숨기기")
            t.set_secondary_menu(menu)
            t.connect("activate", lambda *a: self.toggle_all())
        except (ImportError, ValueError):
            t = Gtk.StatusIcon.new_from_file(icon)
            t.set_tooltip_text("봄날 메모")
            t.connect("activate", lambda *a: self.toggle_all())
            t.connect("popup-menu", lambda st, b, tm: menu.popup(None, None, None, None, b, tm))
        self.tray_menu = menu
        return t

    def toggle_all(self):
        if any(w.get_visible() for w in self.windows.values()):
            self.hide_all()
        else:
            self.show_all()

    def uninstall(self):
        """메뉴 등록·자동 시작·단축키를 풀고 끝낸다. 메모와 프로그램 폴더는 지우지 않는다(내용 보존)."""
        here = os.path.dirname(os.path.abspath(__file__))
        dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK_CANCEL,
                                text="봄날 메모를 이 PC에서 지울까요?")
        dlg.format_secondary_text(
            "메뉴의 '봄날 메모', 로그인할 때 자동 시작, 단축키(윈도우 키 + A·Q·F)를 지우고 앱을 끕니다.\n\n"
            f"메모는 지우지 않습니다: {NOTES_DIR}\n"
            f"버린 메모: {TRASH_DIR}\n"
            f"프로그램 파일: {here}\n"
            "필요 없으면 이 폴더들은 직접 지우세요.")
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        if not ok:
            return
        for path in (os.path.expanduser("~/.local/share/applications/bommemo.desktop"),
                     os.path.expanduser("~/.config/autostart/bommemo.desktop")):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
        if keys.available():
            for arg in [a for a, _, _ in keys.ACTIONS] + keys.RETIRED:
                keys.remove(arg)
        self.quit()

    def report_bug(self):
        """메일 앱으로 버그 신고 메일을 연다. 제목 머리 [봄날메모]로 받는 쪽 메일함에서 자동 분류한다.
        앱이 직접 보내지 않는다 — 사용자가 내용을 보고 보낼지 정한다."""
        from urllib.parse import quote
        import platform
        subject = "[봄날메모] 버그: "
        body = ("어떤 일이 있었나요?\n\n\n어떻게 하면 다시 생기나요?\n\n\n"
                f"---\n봄날 메모 {VERSION} / {platform.system()} {platform.release()}\n")
        uri = f"mailto:{BUG_MAIL}?subject={quote(subject)}&body={quote(body)}"
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK,
                                    text="메일 앱을 열지 못했습니다")
            dlg.format_secondary_text(f"{BUG_MAIL} 로 제목 앞에 [봄날메모]를 붙여 보내 주세요.")
            dlg.run(); dlg.destroy()

    def popup_menu(self, win, ev):
        menu = Gtk.Menu()
        for label, cb in (("제목 바꾸기 (F2)", lambda i: win.ask_title()),
                          ("새 메모", lambda i: self.new_note(win)),
                          ("검색", lambda i: self.open_search()),
                          ("모두 숨기기", lambda i: self.hide_all()),
                          (None, None),
                          ("메모 폴더 열기", lambda i: Gio.AppInfo.launch_default_for_uri(
                              Gio.File.new_for_path(NOTES_DIR).get_uri(), None)),
                          ("설정…", lambda i: self.open_settings()),
                          ("버그 알리기…", lambda i: self.report_bug()),
                          ("잠금 풀기 (암호화 해제)…" if win.locked else "잠그기 (마스터 암호)",
                           lambda i: win.unlock_note() if win.locked else win.lock_note()),
                          (None, None),
                          ("메모 버리기…", lambda i: win._on_delete(None))):
            item = Gtk.SeparatorMenuItem() if label is None else Gtk.MenuItem(label=label)
            if cb:
                item.connect("activate", cb)
            menu.append(item)
        grid = Gtk.CheckMenuItem(label="격자에 맞추기")
        grid.set_active(self.settings.get("grid", True))
        grid.connect("toggled", lambda i: self.set_grid(i.get_active()))
        menu.insert(grid, 4)
        op_item = Gtk.MenuItem(label="투명도 (이 메모)")
        osub = Gtk.Menu()
        group = None
        for v, label in OPACITIES:
            r = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = r
            r.set_active(abs(win.opacity() - v) < 0.01)
            r.connect("toggled", lambda i, v=v: i.get_active() and win.set_note_opacity(v))
            osub.append(r)
        op_item.set_submenu(osub)
        menu.insert(op_item, 6)
        size_item = Gtk.MenuItem(label="접힌 크기 (이 메모)")
        sub = Gtk.Menu()
        group = None
        cur = win.size_name()
        for key in SIZE_KEYS:
            r = Gtk.RadioMenuItem.new_with_label_from_widget(group, SIZE_LABELS[key])
            group = r
            r.set_active(key == cur)
            r.connect("toggled", lambda i, k=key: i.get_active() and win.set_size(k))
            sub.append(r)
        size_item.set_submenu(sub)
        menu.insert(size_item, 5)
        menu.show_all()
        menu.attach_to_widget(win, None)
        menu.popup_at_pointer(ev)

    def open_settings(self):
        if getattr(self, "settings_win", None) is None:
            self.settings_win = SettingsWindow(self)
        self.settings_win.refresh()
        self.settings_win.show_all()
        self.settings_win.present()

    def open_search(self):
        if self.search is None:
            self.search = SearchWindow(self)
        self.search.show_all()
        self.search.present()
        self.search.entry.grab_focus()

    def do_activate(self):
        if self.windows:
            return
        build_css()
        try:
            keys.ensure_defaults()
        except Exception as e:  # 단축키 등록이 안 돼도 메모는 써야 한다
            print("단축키 등록 실패:", e, file=sys.stderr)
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                self.state = json.load(f)
        except (FileNotFoundError, ValueError):
            self.state = {}
        first_run = not os.path.isdir(NOTES_DIR)
        os.makedirs(NOTES_DIR, exist_ok=True)
        if first_run or not any(notes.is_note_file(n) for n in os.listdir(NOTES_DIR)):
            with open(os.path.join(NOTES_DIR, "봄날 메모 사용법.md"), "w", encoding="utf-8") as f:
                f.write(WELCOME)
        self.hold()  # 메모를 모두 버려도 앱은 살아 있게(다시 실행하면 새 메모)
        self.tray = self.make_tray()
        self.rescan()
        self.monitor = Gio.File.new_for_path(NOTES_DIR).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", lambda *a: self._schedule_scan())

    # ---- 폴더 감시: 폰에서 만든·고친·지운 메모 반영 ----
    def _schedule_scan(self):
        if self._scan_id:
            GLib.source_remove(self._scan_id)
        self._scan_id = GLib.timeout_add(500, self.rescan)

    def rescan(self):
        self._scan_id = 0
        names = sorted(os.listdir(NOTES_DIR))
        live = [n for n in names if notes.is_note_file(n)]
        conflicts = {}
        for n in names:
            orig = notes.conflict_original(n)
            if orig:
                conflicts.setdefault(orig, []).append(n)
        for n in live:
            if n in self.windows:
                self.windows[n].reload()
            else:
                self.open_note(n)
        for n in list(self.windows):
            if n not in live:
                self.windows.pop(n).destroy()
        for n, w in self.windows.items():
            w.set_conflicts(conflicts.get(n, []))
        # 메모가 하나도 없어도 새로 만들지 않는다(마지막 메모를 버리면 빈 메모가 다시 뜨던 문제).
        # 새 메모는 트레이 '봄' 아이콘 메뉴나 단축키로.
        return False

    def open_note(self, name, near=None):
        st = self.state.setdefault(name, {})
        if "x" not in st:
            if near is not None:
                x, y = near.get_position()
                st["x"], st["y"] = x + 30, y + 30
            else:
                k = len(self.windows)
                st["x"], st["y"] = 80 + 30 * k, 80 + 30 * k
        self.windows[name] = NoteWindow(self, os.path.join(NOTES_DIR, name), st)
        return self.windows[name]

    # ---- 마스터 암호 ----
    def write_settings(self):
        os.makedirs(CONF_DIR, exist_ok=True)
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False)
        os.replace(tmp, SETTINGS_FILE)

    def ask_password(self, parent, title, message, fields, warn=""):
        """암호 입력 창. 칸마다 입력한 글자(가려서 보임) 목록, 취소하면 None."""
        dlg = Gtk.Dialog(title=title, transient_for=parent, modal=True)
        dlg.set_keep_above(True)
        dlg.add_buttons("취소", Gtk.ResponseType.CANCEL, "확인", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        area.set_spacing(6)
        area.set_border_width(12)
        msg = Gtk.Label(label=message, xalign=0)
        msg.set_line_wrap(True)
        msg.set_max_width_chars(40)
        area.pack_start(msg, False, False, 0)
        if warn:
            wl = Gtk.Label(xalign=0)
            wl.set_markup('<span foreground="#B03A2E" weight="bold">' + GLib.markup_escape_text(warn) + "</span>")
            wl.set_line_wrap(True)
            wl.set_max_width_chars(40)
            area.pack_start(wl, False, False, 4)
        entries = []
        for label in fields:
            area.pack_start(Gtk.Label(label=label, xalign=0), False, False, 0)
            e = Gtk.Entry(visibility=False, activates_default=True, width_chars=28)
            e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            area.pack_start(e, False, False, 0)
            entries.append(e)
        dlg.show_all()
        entries[0].grab_focus()
        ok = dlg.run() == Gtk.ResponseType.OK
        got = [e.get_text() for e in entries]
        dlg.destroy()
        return got if ok else None

    def tell(self, parent, text, detail=""):
        dlg = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=text)
        if detail:
            dlg.format_secondary_text(detail)
        dlg.set_keep_above(True)
        dlg.run()
        dlg.destroy()

    def set_master(self, parent=None):
        """마스터 암호 설정·바꾸기(두 번 입력). 바꾸면 이 PC의 잠긴 메모를 새 암호로 다시 잠근다."""
        import base64
        old = self.settings.get("master")
        fields = (["지금 암호"] if old else []) + ["새 암호", "새 암호 한 번 더"]
        msg = (("마스터 암호를 바꿉니다." if old else
                "마스터 암호를 정하세요. 잠긴 메모는 모두 이 암호 하나로 엽니다.")
               + f"\n{lock.MIN_LEN}글자 이상.")
        while True:
            got = self.ask_password(parent, "마스터 암호", msg, fields, LOCK_WARN)
            if got is None:
                return False
            cur, new, again = (got if old else [None] + got)
            if old and lock.check_master(old, cur) is None:
                msg = "지금 암호가 맞지 않습니다. 다시 넣어 주세요."
            elif len(new) < lock.MIN_LEN:
                msg = f"새 암호는 {lock.MIN_LEN}글자 이상으로 해 주세요."
            elif new != again:
                msg = "두 번 넣은 새 암호가 다릅니다. 다시 넣어 주세요."
            else:
                break
        rec, key = lock.new_master(new)
        moved, failed = 0, []
        if old:
            for w in self.windows.values():
                if not w.locked:
                    continue
                w.save_now()
                try:
                    with open(w.path, encoding="utf-8") as f:
                        plain, _ = lock.open_with(f.read(), cur, old)
                except (lock.WrongPassword, ValueError, OSError):
                    failed.append(w.name)
                    continue
                w._write(lock.encrypt(plain, key))
                if w.key is not None:
                    w.key = key
                moved += 1
        self.settings["master"] = rec
        self.write_settings()
        self.key_cache = {key.salt: key}
        if old:
            self.tell(parent, "마스터 암호를 바꿨습니다.",
                      f"잠긴 메모 {moved}개를 새 암호로 다시 잠갔습니다."
                      + (f"\n예전 암호로 열리지 않아 그대로 둔 메모: {', '.join(failed)}" if failed else ""))
        return True

    def get_key(self, parent):
        """잠글 때 쓸 키. 마스터 암호가 없으면 먼저 정하게 하고, 이번 실행에서 처음이면 암호를 한 번 묻는다."""
        import base64
        rec = self.settings.get("master")
        if not rec:
            self.tell(parent, "마스터 암호를 먼저 설정하세요.", "잠긴 메모는 모두 마스터 암호 하나로 엽니다.")
            if not self.set_master(parent):
                return None
            rec = self.settings["master"]
        salt = base64.b64decode(rec["salt"])
        if salt in self.key_cache:
            return self.key_cache[salt]
        msg = "메모를 잠그려면 마스터 암호를 넣으세요."
        while True:
            got = self.ask_password(parent, "메모 잠그기", msg, ["암호"])
            if got is None:
                return None
            key = lock.check_master(rec, got[0])
            if key:
                self.key_cache[salt] = key
                return key
            msg = "암호가 맞지 않습니다. 다시 넣어 주세요."

    def pick_new_color(self):
        """새 메모 색: 트레이 → 새 메모 색에서 고른 것. "random"이면 다섯 색 중 아무거나."""
        c = self.settings.get("new_color", "yellow")
        return random.choice(COLOR_NAMES) if c == "random" else (c if c in COLOR_NAMES else "yellow")

    def set_opacity_all(self, v):
        """모든 메모 투명도(트레이). 메모마다 따로 정한 값도 이 값으로 맞춘다."""
        self.settings["opacity"] = v
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False)
        for w in self.windows.values():
            w.st.pop("opacity", None)
            w.apply_opacity()
        self.save_state()

    def set_new_color(self, c):
        self.settings["new_color"] = c
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False)

    def new_note(self, near=None):
        name = notes.new_filename(set(os.listdir(NOTES_DIR)))
        open(os.path.join(NOTES_DIR, name), "w", encoding="utf-8").close()
        self.state.setdefault(name, {})["color"] = self.pick_new_color()
        w = self.open_note(name, near)
        w.present()
        w.view.grab_focus()

    def rename(self, win, title):
        stem = notes.safe_stem(title)
        if not stem or stem + os.path.splitext(win.name)[1] == win.name:
            return
        ext = os.path.splitext(win.name)[1] or ".md"
        others = set(os.listdir(NOTES_DIR)) - {win.name}
        new = notes.unique_name(stem, others, ext)
        old = win.name
        win.save_now()
        os.rename(win.path, os.path.join(NOTES_DIR, new))
        win.path = os.path.join(NOTES_DIR, new)
        self.windows[new] = self.windows.pop(old, win)
        self.state[new] = self.state.pop(old, win.st)
        win._refresh_labels()
        self.save_state()

    def trash(self, win):
        os.makedirs(TRASH_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        stem, ext = os.path.splitext(win.name)
        shutil.move(win.path, os.path.join(TRASH_DIR, f"{stem} ({stamp}){ext}"))
        self.windows.pop(win.name, None)
        self.state.pop(win.name, None)
        win.destroy()
        self.save_state()

    # ---- 상태 저장 ----
    def set_size_all(self, name):
        """모든 메모의 접힌 크기를 한꺼번에(트레이 메뉴). 접힌 메모들이 만든 모양은 유지하고 칸 간격만 바꾼다.
        새로 만드는 메모도 이 크기로 접힌다."""
        # 지금 크기의 칸 간격을 먼저 읽는다(설정을 먼저 바꾸면 크기를 따로 안 정한 메모가 새 크기로 읽힌다)
        folded = [w for w in self.windows.values() if w.st.get("collapsed")]
        moves = regrid([(w.st.get("x", 0), w.st.get("y", 0), w.grid()) for w in folded], SIZES[name][1])
        scr = Gdk.Screen.get_default()
        moves = fit_on_screen(moves, SIZES[name][0], scr.get_width(), scr.get_height())
        self.settings["size"] = name
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False)
        for w in self.windows.values():
            if not w.st.get("collapsed"):
                w.set_size(name)
        for w, xy in zip(folded, moves):
            w.set_size(name, move_to=xy)

    def set_grid(self, on):
        self.settings["grid"] = on
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False)
        if on:
            for w in self.windows.values():
                w._snap()

    def save_state(self):
        if self._state_id:
            GLib.source_remove(self._state_id)
        self._state_id = GLib.timeout_add(500, self._write_state)

    def _write_state(self):
        self._state_id = 0
        os.makedirs(CONF_DIR, exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STATE_FILE)
        return False

    def do_shutdown(self):
        for w in list(self.windows.values()):
            w.save_now()
            w.maybe_autotitle()
        self._write_state()
        Gtk.Application.do_shutdown(self)


if __name__ == "__main__":
    sys.exit(MemoApp().run(sys.argv))
