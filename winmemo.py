"""봄날 메모 — 윈도우판 (tkinter). 규칙은 리눅스판과 같은 notes.py 를 쓴다.

리눅스판(bommemo.py, GTK)과 같은 것: 메모 = ~/메모 의 .md 파일, 띠 끌어 옮기기, 더블클릭 접기(정사각형+첫 글자+툴팁),
핀(항상 위)·색·＋·휴지통 아이콘, 검색 깜빡임, 트레이 아이콘, 전역 단축키, F2 제목 바꾸기, 버그 알리기.
윈도우는 윈도우 키 조합을 시스템이 많이 쓰므로 기본 단축키는 Ctrl+Alt 조합이다.

python winmemo.py              실행
python winmemo.py --selftest   창을 만들고 기능을 한 번씩 돌린 뒤 끝냄(빌드 확인용)
"""
import json
import os
import random
import platform
import queue
import shutil
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, simpledialog
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lock  # noqa: E402
import notes  # noqa: E402

VERSION = "0.4.1"
BUG_MAIL = "contact@bomnalworks.com"
IS_WIN = sys.platform == "win32"

HOME = os.path.expanduser("~")
NOTES_DIR = os.environ.get("BOMMEMO_DIR") or os.path.join(HOME, "메모")
if IS_WIN:
    _base = os.environ.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
    CONF_DIR = os.path.join(_base, "bommemo")
    TRASH_DIR = os.path.join(CONF_DIR, "휴지통")
else:
    CONF_DIR = os.path.join(HOME, ".config", "bommemo-tk")
    TRASH_DIR = os.path.join(HOME, ".local", "share", "bommemo-tk", "휴지통")
STATE_FILE = os.path.join(CONF_DIR, "state.json")
SETTINGS_FILE = os.path.join(CONF_DIR, "settings.json")

# 접힌 정사각형 크기: 이름 → (한 변, 격자 한 칸, 글자 pt). 메모마다 따로 정한다.
# 끌어 놓을 때는 크기와 상관없이 40px 칸에 붙는다(작은 메모를 보통 메모 바로 옆에 붙일 수 있게).
# 크게 = 보통 4장(2x2) 자리. 두 번째 값(40·80·160)은 '모든 메모 크기 바꾸기'에서 모양을 유지할 때 쓰는 한 칸 간격이다.
SIZES = {"small": (36, 40, 13), "normal": (72, 80, 26), "large": (152, 160, 54)}
SIZE_LABELS = {"small": "작게", "normal": "보통", "large": "크게"}
SIZE_KEYS = ("small", "normal", "large")
SNAP = 40
LOCK_WARN = ("⚠ 암호를 잊으면 잠긴 메모를 열 수 없습니다. 되찾을 방법이 없습니다.\n"
             "⚠ 폰과 동기화한다면: 폰(Markor 등)에서 잠긴 메모를 고치면 내용이 깨져 다시 열 수 없습니다. "
             "잠긴 메모는 봄날 메모에서만 고치세요.")
LOCK_PT = {"small": 6, "normal": 9, "large": 16}  # 접힌 메모 오른쪽 위 자물쇠 크기
# 투명도: (설정 값 = 불투명도, 메뉴 이름)
OPACITIES = [(1.0, "투명 안 함"), (0.9, "10%"), (0.7, "30%"), (0.5, "50%")]


def regrid(points, new_grid):
    """접힌 메모들의 칸 배치(하트 같은 모양)를 그대로 두고 칸 간격만 바꾼다. 맨 왼쪽 위 메모가 기준.
    points: (x, y, 지금 격자) 목록 → (x, y) 목록"""
    if not points:
        return []
    bx, by = min(p[0] for p in points), min(p[1] for p in points)
    ax, ay = round(bx / new_grid) * new_grid, round(by / new_grid) * new_grid
    return [(ax + round((x - bx) / g) * new_grid, ay + round((y - by) / g) * new_grid) for x, y, g in points]
DEFAULT_W, DEFAULT_H = 260, 240
COLORS = [  # (이름, 바탕, 띠)
    ("노랑", "#FFF6A8", "#F2E27A"),
    ("분홍", "#FFD9E2", "#F5B8C6"),
    ("하늘", "#D6ECFF", "#B3D7F5"),
    ("연두", "#DDF2CF", "#BFE0A8"),
    ("아이보리", "#F7F4ED", "#D8C4A7"),
]
FLASH = "#FF9F43"
INK = "#3A322C"
BROWN = "#514238"
FONT = "맑은 고딕" if IS_WIN else "Noto Sans CJK KR"
ICON_FONT = "Segoe MDL2 Assets"

# 동작 이름, 기본 단축키 (윈도우 키 조합은 시스템 몫이 많아 Alt·Ctrl+Alt.
# Alt+Q·Alt+A 는 전역으로 잡으므로 다른 프로그램에서는 그 키가 안 먹는다 — 설정에서 바꿀 수 있음)
ACTIONS = [
    ("toggle", "메모 모두 보이기/숨기기", "Alt+Q"),
    ("new", "새 메모", "Alt+A"),
    ("search", "검색", "Ctrl+Alt+F"),
]

WELCOME = """봄날 메모 사용법
위쪽 띠를 끌면 옮겨집니다.
띠를 더블클릭하면 작은 정사각형으로 접힙니다. 다시 더블클릭하면 펼쳐집니다.
접힌 상태에서 마우스를 올리면 내용 일부가 보입니다.
핀 아이콘을 누르면 항상 다른 창 위에 떠 있습니다.
팔레트 = 색 바꾸기 / ＋ = 새 메모 / 휴지통 = 버리기 / F2 제목 바꾸기
자물쇠 = 마스터 암호로 내용 잠그기(열 때 암호를 묻습니다)
단축키: Alt+A 새 메모, Alt+Q 모두 보이기/숨기기(누를 때마다 번갈아), Ctrl+Alt+F 검색
메모는 내 문서가 아니라 사용자 폴더의 '메모' 폴더에 글 파일로 저장됩니다.
"""

def fit_on_screen(moves, side, sw, sh):
    """바뀐 모양이 화면 밖으로 나가면 모양째 왼쪽·위로 옮긴다(창 관리자가 한 장씩 밀어 넣어 모양이 깨지지 않게)."""
    if not moves:
        return moves
    dx = max(0, max(x for x, _ in moves) + side - sw)
    dy = max(0, max(y for _, y in moves) + side - sh)
    dx = min(-(-dx // SNAP) * SNAP, min(x for x, _ in moves))
    dy = min(-(-dy // SNAP) * SNAP, min(y for _, y in moves))
    return [(x - dx, y - dy) for x, y in moves]



def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def write_atomic(path, text):
    """메모 폴더에 임시 파일을 남기지 않게(폰으로 동기화되지 않게) 설정 폴더에서 쓰고 옮긴다."""
    os.makedirs(CONF_DIR, exist_ok=True)
    tmp = os.path.join(CONF_DIR, "writing.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    try:
        os.replace(tmp, path)
    except OSError:  # 드라이브가 다르면 replace 가 안 된다
        shutil.copyfile(tmp, path)
        os.remove(tmp)


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_get():
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "BomnalMemo")
            return True
    except OSError:
        return False


def autostart_set(on):
    """윈도우에 로그인할 때 자동 실행(현재 사용자만, 관리자 권한 필요 없음)."""
    if not IS_WIN or not getattr(sys, "frozen", False):
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "BomnalMemo", 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(k, "BomnalMemo")
            except OSError:
                pass


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().replace("\r\n", "\n")
    except OSError:
        return None


# ---------------------------------------------------------------- 전역 단축키 (윈도우)
class Hotkeys:
    """RegisterHotKey 로 전역 단축키를 잡는다. 메시지 루프는 따로 도는 스레드에 둔다."""
    MODS = {"CTRL": 0x2, "ALT": 0x1, "SHIFT": 0x4, "WIN": 0x8}
    NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_APP_RELOAD = 0x8001

    def __init__(self, post):
        self.post = post  # post(action) — tk 쪽 큐에 넣는다
        self.wanted = {}  # action -> "Ctrl+Alt+N"
        self.failed = []
        self.thread_id = None
        self.ready = threading.Event()

    @staticmethod
    def parse(text):
        mods, key = 0, None
        for part in [p.strip().upper() for p in text.split("+") if p.strip()]:
            if part in ("CTRL", "CONTROL"):
                mods |= Hotkeys.MODS["CTRL"]
            elif part in Hotkeys.MODS:
                mods |= Hotkeys.MODS[part]
            elif len(part) == 1 and part.isalnum():
                key = ord(part)
            elif part.startswith("F") and part[1:].isdigit():
                key = 0x70 + int(part[1:]) - 1
            else:
                return None
        if key is None or not (mods & (Hotkeys.MODS["CTRL"] | Hotkeys.MODS["ALT"] | Hotkeys.MODS["WIN"])):
            return None
        return mods, key

    def start(self, wanted):
        self.wanted = dict(wanted)
        if not IS_WIN:
            return
        threading.Thread(target=self._loop, daemon=True).start()
        self.ready.wait(2)

    def reload(self, wanted):
        self.wanted = dict(wanted)
        if IS_WIN and self.thread_id:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, self.WM_APP_RELOAD, 0, 0)
            time.sleep(0.2)

    def _register_all(self, user32, ids):
        for i in list(ids):
            user32.UnregisterHotKey(None, i)
        ids.clear()
        self.failed = []
        for n, (action, text) in enumerate(self.wanted.items(), start=1):
            parsed = self.parse(text) if text else None
            if not parsed:
                continue
            if user32.RegisterHotKey(None, n, parsed[0] | self.NOREPEAT, parsed[1]):
                ids[n] = action
            else:
                self.failed.append(text)

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self.thread_id = kernel32.GetCurrentThreadId()
        ids = {}
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # 스레드 메시지 큐 만들기
        self._register_all(user32, ids)
        self.ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY and msg.wParam in ids:
                self.post(ids[msg.wParam])
            elif msg.message == self.WM_APP_RELOAD:
                self._register_all(user32, ids)


# ---------------------------------------------------------------- 메모 창
class Note:
    def __init__(self, app, name, st):
        self.app = app
        self.name = name
        self.st = st
        self.dirty = False
        self.save_job = None
        self.last_disk = None
        self.conflicts = []
        self.drag = None
        self.press_xy = None
        self.last_plain = ""   # last_disk 의 평문(잠긴 메모를 안 열었으면 "")
        self.locked = False    # 파일이 암호화돼 있음
        self.key = None        # 잠긴 메모를 암호로 연 동안만(접거나 숨기면 버림)

        self.win = tk.Toplevel(app.root)
        self.win.withdraw()
        self.win.overrideredirect(True)  # 테두리·작업 표시줄 없이
        self.win.attributes("-topmost", bool(st.get("pinned")))

        self.frame = tk.Frame(self.win, bd=1, relief="solid", highlightthickness=0)
        self.frame.pack(fill="both", expand=True)

        # 위쪽 띠
        self.bar = tk.Frame(self.frame)
        self.bar.pack(side="top", fill="x")
        self.title = tk.Label(self.bar, anchor="w", justify="left", font=(FONT, 9, "bold"), fg=INK,
                              wraplength=150)
        self.title.pack(side="left", fill="x", expand=True, padx=(4, 0))
        self.warn = tk.Label(self.bar, text="⚠", fg="#B03A2E", font=(FONT, 9, "bold"))
        self.btns = []
        # 윈도우 10·11 기본 아이콘 글꼴(Segoe MDL2 Assets): 휴지통 E74D, 더하기 E710, 색 E790, 자물쇠 E72E, 핀 E718
        for (icon, text), cmd, tip in ((("\uE74D", "✕"), self.ask_delete, "버리기 (휴지통 폴더로)"),
                                       (("\uE710", "＋"), lambda: self.app.new_note(self), "새 메모"),
                                       (("\uE790", "색"), self.next_color, "누르면 다음 색 · 우클릭하면 색 고르기"),
                                       (("\uE72E", "잠금"), self.on_lock, self.lock_tip),
                                       (("\uE718", "핀"), self.toggle_pin, "항상 위 (다시 누르면 해제)")):
            b = tk.Label(self.bar, text=icon if IS_WIN else text, fg=BROWN, cursor="hand2", padx=4,
                         font=(ICON_FONT, 9) if IS_WIN else (FONT, 9))
            b.pack(side="right")
            b.bind("<Button-1>", lambda e, c=cmd: c())
            Tip(b, tip if callable(tip) else (lambda t=tip: t))
            self.btns.append(b)
        self.pin_btn = self.btns[-1]
        self.lock_btn = self.btns[3]
        self.btns[2].bind("<Button-3>", lambda e: (self.color_menu(), "break")[1])  # 팔레트 우클릭 = 색 목록

        # 본문
        self.body = tk.Frame(self.frame)
        self.body.pack(side="top", fill="both", expand=True)
        self.text = tk.Text(self.body, wrap="word", bd=0, highlightthickness=0, padx=6, pady=4,
                            font=(FONT, 10), fg=INK, insertbackground=INK, undo=True)
        self.text.pack(fill="both", expand=True)
        self.lockpage = tk.Frame(self.body)
        self.lock_icon = tk.Label(self.lockpage, text="\uE72E" if IS_WIN else "🔒", fg=BROWN,
                                  font=(ICON_FONT, 22) if IS_WIN else (FONT, 22))
        self.lock_icon.pack(pady=(18, 4))
        self.lock_label = tk.Label(self.lockpage, text="잠긴 메모", fg="#6B5F55", font=(FONT, 10))
        self.lock_label.pack()
        tk.Button(self.lockpage, text="암호 넣고 열기", font=(FONT, 9), command=self.ask_open).pack(pady=6)
        self.grip = tk.Label(self.body, text="◢", fg="#999", cursor="size_nw_se" if not IS_WIN else "size_nw_se")
        self.grip.place(relx=1.0, rely=1.0, anchor="se")

        # 접힌 모양
        self.square = tk.Label(self.frame, font=(FONT, SIZES[self.size_name()][2], "bold"), fg=BROWN)
        self.square_tip = Tip(self.square, lambda: (
            notes.display_title("", self.name) + "\n(잠긴 메모 — 펼치면 암호를 묻습니다)" if self.locked
            else notes.note_tooltip(self.get_text(), self.name)))
        self.badge = tk.Label(self.square, text="\uE72E" if IS_WIN else "🔒", fg=BROWN,
                              font=(ICON_FONT if IS_WIN else FONT, LOCK_PT[self.size_name()]))

        for w in (self.bar, self.title, self.square):
            w.bind("<ButtonPress-1>", self._press)
            w.bind("<B1-Motion>", self._motion)
            w.bind("<ButtonRelease-1>", self._release)
            w.bind("<Double-Button-1>", lambda e: self.set_collapsed(not self.st.get("collapsed")))
            w.bind("<Button-3>", lambda e: self.app.popup(self, e))
        self.grip.bind("<ButtonPress-1>", self._grip_press)
        self.grip.bind("<B1-Motion>", self._grip_motion)
        self.text.bind("<<Modified>>", self._modified)
        self.text.bind("<F2>", lambda e: (self.ask_title(), "break")[1])
        self.text.bind("<Control-f>", lambda e: (self.app.open_search(), "break")[1])
        self.text.bind("<Control-n>", lambda e: (self.app.new_note(self), "break")[1])
        self.text.bind("<FocusOut>", lambda e: self.win.after(300, self.maybe_autotitle))
        self.win.bind("<Button-3>", lambda e: self.app.popup(self, e))

        self.load()
        self.apply_color()
        self.apply_pin()
        self.apply_opacity()
        self.set_collapsed(bool(st.get("collapsed")), user=False)
        x, y = st.get("x"), st.get("y")
        if x is None:
            n = len(app.notes)
            x, y = 80 + 30 * (n % 10), 80 + 30 * (n % 10)
            st["x"], st["y"] = x, y
        self.place()
        if not st.get("hidden"):
            self.win.deiconify()

    # ---- 파일 ----
    @property
    def path(self):
        return os.path.join(NOTES_DIR, self.name)

    def get_text(self):
        return self.text.get("1.0", "end-1c")

    def _plain_of(self, t):
        """디스크 내용 → 화면에 보일 평문. 안 연 잠긴 메모면 None."""
        self.locked = lock.is_locked(t)
        if not self.locked:
            return t
        if self.key:
            try:
                return lock.decrypt(t, self.key)
            except lock.WrongPassword:  # 다른 기기에서 다른 암호로 다시 잠금 → 닫는다
                self.key = None
        return None

    def load(self, t=None):
        t = read_text(self.path) if t is None else t
        if t is None:
            return
        plain = self._plain_of(t)
        self.last_disk = t
        self.last_plain = plain or ""
        self.text.delete("1.0", "end")
        self.text.insert("1.0", plain or "")  # 안 연 잠긴 메모: 화면에 아무 내용도 두지 않는다
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.dirty = False
        self.refresh()
        self.refresh_lock()

    def reload_from_disk(self):
        t = read_text(self.path)
        if t is None or t == self.last_disk:
            return
        was_key = self.key
        plain = self._plain_of(t)
        if self.dirty and plain is not None and plain != self.get_text():
            # 여기서 고치는 중에 다른 기기에서도 바뀜 → 저쪽 내용을 사본으로 남긴다
            stem, ext = os.path.splitext(self.name)
            copy = notes.unique_name(f"{stem} (다른 기기 {time.strftime('%m%d-%H%M')})",
                                     set(os.listdir(NOTES_DIR)), ext or ".md")
            write_atomic(os.path.join(NOTES_DIR, copy), t)
            self.last_disk = t
            self.save_now()
            return
        if (plain or "") != self.get_text() or was_key != self.key:
            pos = self.text.index("insert")
            self.load(t)
            self.text.mark_set("insert", pos)
        else:
            self.last_disk = t
            self.refresh_lock()

    def write(self, data):
        write_atomic(self.path, data)
        self.last_disk = data

    def _modified(self, e=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self.dirty = True
        self.refresh()
        if self.save_job:
            self.win.after_cancel(self.save_job)
        self.save_job = self.win.after(700, self.save_now)

    def save_now(self):
        if self.save_job:
            self.win.after_cancel(self.save_job)
            self.save_job = None
        if not self.dirty:
            return
        self.dirty = False
        if self.locked and not self.key:
            return  # 안 연 잠긴 메모는 절대 덮어쓰지 않는다
        t = self.get_text()
        if t == self.last_plain:
            return
        self.write(lock.encrypt(t, self.key) if self.locked else t)
        self.last_plain = t

    # ---- 제목 ----
    def refresh(self):
        t = self.get_text()
        title = notes.display_title(t, self.name)
        self.title.config(text=title + ("" if not self.conflicts else ""))
        self.square.config(text=notes.initial_of(title))

    def set_conflicts(self, names):
        self.conflicts = names
        if names:
            self.warn.pack(side="left", before=self.title)
            Tip(self.warn, lambda: "다른 기기와 동시에 고친 사본이 있습니다:\n" + "\n".join(self.conflicts)
                + "\n폴더를 열어 내용을 합친 뒤 사본을 지우세요.")
        else:
            self.warn.pack_forget()

    def ask_title(self):
        cur = notes.display_title(self.get_text(), self.name)
        new = simpledialog.askstring("제목 바꾸기", "폰(Markor)에서도 이 이름으로 보입니다.",
                                     initialvalue=cur, parent=self.win)
        if new is not None:
            self.app.rename(self, new)

    def maybe_autotitle(self):
        if not notes.is_auto_name(self.name) or self.locked:  # 잠긴 메모의 첫 줄(내용)을 파일 이름으로 꺼내지 않는다
            return
        first = notes.title_of(self.get_text(), self.name)
        if first != "새 메모" and notes.safe_stem(first):
            self.save_now()
            self.app.rename(self, first)

    # ---- 모양 ----
    def colors(self):
        for name, bg, bar in COLORS:
            if name == self.st.get("color"):
                return bg, bar
        return COLORS[0][1], COLORS[0][2]

    def apply_color(self, flash=False):
        bg, bar = self.colors()
        if flash:
            bg = bar = FLASH
        self.frame.config(bg=bar, highlightbackground=bar)
        for w in (self.bar, self.title, self.warn, *self.btns):
            w.config(bg=bar)
        for w in (self.body, self.text, self.grip, self.square, self.badge, self.lockpage,
                  self.lock_icon, self.lock_label):
            w.config(bg=bg)
        self.pin_btn.config(bg="#C9B98F" if self.st.get("pinned") and not flash else bar)

    def color_menu(self):
        m = tk.Menu(self.win, tearoff=0)
        for name, _, _ in COLORS:
            m.add_command(label=name, command=lambda n=name: self.set_color(n))
        m.tk_popup(self.win.winfo_pointerx(), self.win.winfo_pointery())

    def next_color(self):
        names = [c[0] for c in COLORS]
        cur = self.st.get("color")
        i = names.index(cur) if cur in names else 0
        self.set_color(names[(i + 1) % len(names)])

    def set_color(self, name):
        self.st["color"] = name
        self.apply_color()
        self.app.save_state()

    def toggle_pin(self):
        self.st["pinned"] = not self.st.get("pinned")
        self.apply_pin()
        self.app.save_state()

    def apply_pin(self):
        self.win.attributes("-topmost", bool(self.st.get("pinned")))
        self.apply_color()

    def place(self):
        if self.st.get("collapsed"):
            w = h = self.side()
        else:
            w, h = self.st.get("w", DEFAULT_W), self.st.get("h", DEFAULT_H)
        self.win.geometry(f"{w}x{h}+{self.st.get('x', 80)}+{self.st.get('y', 80)}")

    def set_collapsed(self, collapsed, user=True):
        if user and collapsed:
            self.save_now()
            self.maybe_autotitle()
        self.st["collapsed"] = collapsed
        if collapsed:
            self.close_lock()
            self.bar.pack_forget()
            self.body.pack_forget()
            self.square.pack(fill="both", expand=True)
        else:
            self.square.pack_forget()
            self.bar.pack(side="top", fill="x")
            self.body.pack(side="top", fill="both", expand=True)
        self.place()
        if user:
            self.app.save_state()
            if not collapsed and self.locked and not self.key:
                self.win.after(50, self.ask_open)

    # ---- 끌기·크기 ----
    def _press(self, e):
        self.drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _motion(self, e):
        if not self.drag:
            return
        x, y = e.x_root - self.drag[0], e.y_root - self.drag[1]
        self.st["x"], self.st["y"] = x, y
        self.win.geometry(f"+{x}+{y}")
        self.app.save_state()

    def _release(self, e):
        if self.drag and self.app.settings.get("grid", True):
            self.snap()
        self.drag = None

    def snap(self):
        """가장 가까운 격자로 붙인다."""
        x, y = self.st.get("x", 80), self.st.get("y", 80)
        gx, gy = round(x / SNAP) * SNAP, round(y / SNAP) * SNAP
        if (gx, gy) != (x, y):
            self.st["x"], self.st["y"] = gx, gy
            self.win.geometry(f"+{gx}+{gy}")
            self.app.save_state()

    # ---- 투명도(메모마다, 없으면 전체 설정) ----
    def opacity(self):
        v = self.st.get("opacity", self.app.settings.get("opacity", 1.0))
        return v if isinstance(v, (int, float)) and 0.2 <= v <= 1.0 else 1.0

    def apply_opacity(self):
        self.win.attributes("-alpha", self.opacity())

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
        self.st["size"] = name
        self.square.config(font=(FONT, SIZES[name][2], "bold"))
        self.badge.config(font=(ICON_FONT if IS_WIN else FONT, LOCK_PT[name]))
        if move_to:
            self.st["x"], self.st["y"] = move_to
        if self.st.get("collapsed"):
            self.place()
            if not move_to and self.app.settings.get("grid", True):
                self.snap()
        self.app.save_state()

    def _grip_press(self, e):
        self.press_xy = (e.x_root, e.y_root, self.win.winfo_width(), self.win.winfo_height())

    def _grip_motion(self, e):
        x0, y0, w0, h0 = self.press_xy
        w, h = max(140, w0 + e.x_root - x0), max(90, h0 + e.y_root - y0)
        self.st["w"], self.st["h"] = w, h
        self.win.geometry(f"{w}x{h}")
        self.app.save_state()

    # ---- 보이기·숨기기 ----
    def reveal(self, focus=False):
        self.st["hidden"] = False
        self.place()
        self.win.deiconify()
        self.win.lift()
        if focus:
            self.win.focus_force()
            self.text.focus_set()

    def conceal(self):
        self.maybe_autotitle()
        self.save_now()
        self.close_lock()
        self.st["hidden"] = True
        self.win.withdraw()

    # ---- 잠금(마스터 암호) ----
    def lock_tip(self):
        if self.locked:
            return "다시 잠그기 (내용 가리기)" if self.key else "암호 넣고 열기"
        return "잠그기 — 마스터 암호로 내용을 암호화"

    def refresh_lock(self):
        opened = self.locked and self.key is not None
        if IS_WIN:
            self.lock_btn.config(text="\uE785" if (opened or not self.locked) else "\uE72E")
        self.lock_btn.config(fg=BROWN if self.locked else "#A89A88")
        if self.locked and not opened:
            self.text.pack_forget()
            self.lockpage.pack(fill="both", expand=True)
        else:
            self.lockpage.pack_forget()
            self.text.pack(fill="both", expand=True)
        if self.locked:
            self.badge.place(relx=1.0, x=-1, y=1, anchor="ne")
        else:
            self.badge.place_forget()

    def on_lock(self):
        if not self.locked:
            self.lock_note()
        elif self.key is None:
            self.ask_open()
        else:
            self.close_lock()

    def lock_note(self):
        key = self.app.get_key(self.win)
        if key is None:
            return
        self.maybe_autotitle()  # 첫 줄 제목은 잠그기 전에 파일 이름으로
        self.save_now()
        t = self.get_text()
        self.locked, self.key = True, key
        self.write(lock.encrypt(t, key))
        self.last_plain = t
        self.close_lock()

    def ask_open(self):
        if not (self.locked and self.key is None):
            return
        disk = read_text(self.path)
        if disk is None:
            return
        msg = "마스터 암호를 넣으세요."
        while True:
            got = self.app.ask_password(self.win, "잠긴 메모 열기", msg, ["암호"])
            if got is None:
                return
            try:
                _, key = lock.open_with(disk, got[0], self.app.settings.get("master"), self.app.key_cache)
                break
            except lock.WrongPassword as e:
                msg = f"{e}. 다시 넣어 주세요."
            except ValueError:
                msg = "잠긴 메모 형식이 깨져서 열 수 없습니다."
        self.key = key
        if self.st.get("collapsed"):
            self.set_collapsed(False, user=False)
            self.app.save_state()
        self.load(disk)
        self.text.focus_set()

    def close_lock(self):
        """잠긴 메모를 닫는다: 저장하고 키와 화면의 평문을 버린다."""
        if self.locked and self.key is not None:
            self.save_now()
            self.key = None
            self.text.delete("1.0", "end")
            self.text.edit_reset()
            self.text.edit_modified(False)
            self.dirty = False
            self.last_plain = ""
            self.refresh()
        self.refresh_lock()

    def unlock_note(self):
        """잠금 풀기: 암호를 확인하고 평문으로 다시 저장."""
        if not self.locked:
            return
        if self.key is None:
            self.ask_open()
            if self.key is None:
                return
        self.save_now()
        t = self.get_text()
        self.locked, self.key = False, None
        self.write(t)
        self.last_plain = t
        self.refresh()
        self.refresh_lock()

    def flash(self, times=6):
        """주황색으로 몇 번 깜빡인 뒤 반드시 원래 색으로 돌아온다.
        검색어를 칠 때마다 다시 불리므로, 앞서 돌던 깜빡임은 멈추고 새로 시작한다."""
        if getattr(self, "flash_job", None):
            self.win.after_cancel(self.flash_job)
            self.flash_job = None

        def step(n):
            self.flash_job = None
            if not self.win.winfo_exists():
                return
            self.apply_color(flash=(n > 0 and n % 2 == 0))  # n=0(마지막)은 항상 원래 색
            if n > 0:
                self.flash_job = self.win.after(250, step, n - 1)
        step(times)

    def ask_delete(self):
        title = notes.display_title(self.get_text(), self.name)
        if messagebox.askyesno("메모 버리기", f"'{title}' 메모를 버릴까요?\n휴지통 폴더로 옮겨지고, 폰에서도 사라집니다.",
                               parent=self.win):
            self.app.trash(self)

    def destroy(self):
        self.win.destroy()


class Tip:
    """마우스를 올리면 뜨는 작은 설명."""
    def __init__(self, widget, text_fn):
        self.widget, self.text_fn, self.tw, self.job = widget, text_fn, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, e):
        self.job = self.widget.after(500, self._show)

    def _show(self):
        text = self.text_fn()
        if not text:
            return
        self.tw = tk.Toplevel(self.widget)
        self.tw.overrideredirect(True)
        self.tw.attributes("-topmost", True)
        tk.Label(self.tw, text=text, justify="left", bg="#FFFFF0", fg=INK, bd=1, relief="solid",
                 wraplength=280, font=(FONT, 9), padx=6, pady=4).pack()
        x = self.widget.winfo_rootx() + 10
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tw.geometry(f"+{x}+{y}")

    def _leave(self, e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tw:
            self.tw.destroy()
            self.tw = None


# ---------------------------------------------------------------- 앱
class App:
    def __init__(self, selftest=False):
        self.selftest = selftest
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("봄날 메모")
        self.queue = queue.Queue()
        self.notes = {}  # 파일 이름 -> Note
        self.state = load_json(STATE_FILE, {})
        self.settings = load_json(SETTINGS_FILE, {})
        self.keys = {a: self.settings.get("keys", {}).get(a, d) for a, _, d in ACTIONS}
        self.save_job = None
        self.search_win = None
        self.tray = None
        self.mtimes = {}
        self.key_cache = {}  # 소금 → 키. 이번 실행 동안만(잠그기를 누를 때마다 묻지 않게). 열 때는 늘 묻는다.

        first = not os.path.isdir(NOTES_DIR)
        os.makedirs(NOTES_DIR, exist_ok=True)
        if first or not any(notes.is_note_file(n) for n in os.listdir(NOTES_DIR)):
            write_atomic(os.path.join(NOTES_DIR, "봄날 메모 사용법.md"), WELCOME)

        if not self.settings.get("autostart_asked") and not selftest:
            autostart_set(True)  # 처음 한 번은 켜 둔다(설정에서 끌 수 있음)
            self.settings["autostart_asked"] = True
            save_json(SETTINGS_FILE, self.settings)
        SELFTEST_STEP[0] = "단축키"
        self.hotkeys = Hotkeys(self.queue.put)
        self.hotkeys.start(self.keys)
        if self.hotkeys.failed and not selftest:
            self.root.after(1500, lambda: messagebox.showwarning(
                "봄날 메모", "다른 프로그램이 쓰고 있어 등록하지 못한 단축키:\n" + "\n".join(self.hotkeys.failed)
                + "\n\n트레이 아이콘 → 설정에서 바꿔 주세요."))
        SELFTEST_STEP[0] = "트레이"
        self.make_tray()
        SELFTEST_STEP[0] = "메모 읽기"
        self.rescan()
        self.root.after(100, self._drain)
        self.root.after(2000, self._poll)

    # ---- 다른 스레드(단축키·트레이)에서 온 일 ----
    def _drain(self):
        try:
            while True:
                action = self.queue.get_nowait()
                {"new": self.new_note, "show": self.show_all, "hide": self.hide_all, "search": self.open_search,
                 "toggle": self.toggle_all, "settings": self.open_settings, "bug": self.report_bug,
                 "folder": self.open_folder, "quit": self.quit,
                 "size-small": lambda: self.set_size_all("small"),
                 "size-normal": lambda: self.set_size_all("normal"),
                 "size-large": lambda: self.set_size_all("large"),
                 **{"opacity-%s" % v: (lambda v: lambda: self.set_opacity_all(v))(v) for v, _ in OPACITIES},
                 **{"newcolor-" + k: (lambda k: lambda: self.set_new_color(k))(k)
                    for k in ("random", "yellow", "pink", "blue", "green", "ivory")},
                 "uninstall": self.uninstall}.get(action, lambda: None)()
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    # ---- 폴더 ----
    def _poll(self):
        try:
            sig = {n: os.path.getmtime(os.path.join(NOTES_DIR, n)) for n in os.listdir(NOTES_DIR)}
        except OSError:
            sig = self.mtimes
        if sig != self.mtimes:
            self.mtimes = sig
            self.rescan()
        self.root.after(2000, self._poll)

    def rescan(self):
        try:
            names = os.listdir(NOTES_DIR)
        except OSError:
            return
        files = sorted(n for n in names if notes.is_note_file(n))
        conflicts = {}
        for n in names:
            orig = notes.conflict_original(n)
            if orig:
                conflicts.setdefault(orig, []).append(n)
        for n in files:
            if n in self.notes:
                self.notes[n].reload_from_disk()
            else:
                st = self.state.setdefault(n, {})
                if "x" not in st:  # 처음 보는 메모(첫 실행의 사용법 메모, 폰에서 만든 메모): 겹치지 않게 비스듬히
                    k = len(self.notes)
                    st["x"], st["y"] = 80 + 30 * k, 80 + 30 * k
                self.notes[n] = Note(self, n, st)
            self.notes[n].set_conflicts(conflicts.get(n, []))
        for n in list(self.notes):
            if n not in files and not self.notes[n].dirty:
                self.notes.pop(n).destroy()
                self.state.pop(n, None)
        self.save_state()

    def open_folder(self):
        if IS_WIN:
            os.startfile(NOTES_DIR)
        else:
            webbrowser.open("file://" + NOTES_DIR)

    # ---- 메모 ----
    def new_note(self, near=None):
        name = notes.new_filename(set(os.listdir(NOTES_DIR)))
        write_atomic(os.path.join(NOTES_DIR, name), "")
        st = self.state.setdefault(name, {})
        st["color"] = self.pick_new_color()
        if near is not None:
            st["x"], st["y"] = near.st.get("x", 80) + 30, near.st.get("y", 80) + 30
        else:
            x = self.root.winfo_pointerx() - 40
            y = self.root.winfo_pointery() - 10
            st["x"], st["y"] = max(0, x), max(0, y)
        note = Note(self, name, st)
        self.notes[name] = note
        self.mtimes[name] = os.path.getmtime(note.path)
        note.reveal(focus=True)
        self.save_state()
        return note

    def rename(self, note, title):
        stem = notes.safe_stem(title)
        ext = os.path.splitext(note.name)[1] or ".md"
        if not stem or stem + ext == note.name:
            return
        new = notes.unique_name(stem, set(os.listdir(NOTES_DIR)) - {note.name}, ext)
        note.save_now()
        os.replace(note.path, os.path.join(NOTES_DIR, new))
        old = note.name
        note.name = new
        self.notes[new] = self.notes.pop(old, note)
        self.state[new] = self.state.pop(old, note.st)
        self.mtimes.pop(old, None)
        self.mtimes[new] = os.path.getmtime(note.path)
        note.refresh()
        self.save_state()

    def trash(self, note):
        note.save_now()
        os.makedirs(TRASH_DIR, exist_ok=True)
        dest = os.path.join(TRASH_DIR, time.strftime("%Y%m%d-%H%M%S-") + note.name)
        shutil.move(note.path, dest)
        self.notes.pop(note.name, None)
        self.state.pop(note.name, None)
        note.destroy()
        self.save_state()

    def visible_notes(self):
        return [n for n in self.notes.values() if not n.st.get("hidden")]

    def show_all(self):
        for n in self.notes.values():
            n.reveal()
        self.save_state()

    def hide_all(self):
        for n in self.notes.values():
            n.conceal()
        self.save_state()

    def toggle_all(self):
        (self.hide_all if self.visible_notes() else self.show_all)()

    def save_state(self):
        if self.save_job:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(500, lambda: save_json(STATE_FILE, self.state))

    # ---- 검색 ----
    def open_search(self):
        if self.search_win and self.search_win.winfo_exists():
            self.search_win.deiconify()
            self.search_win.lift()
            self.search_win.focus_force()
            return
        w = tk.Toplevel(self.root)
        w.title("봄날 메모 검색")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        var = tk.StringVar()
        e = tk.Entry(w, textvariable=var, font=(FONT, 14), width=28)
        e.pack(padx=10, pady=(10, 4))
        info = tk.Label(w, text="찾을 말 · 엔터 = 찾은 메모 모두 펼치기 · Esc = 닫기", font=(FONT, 9), fg="#777")
        info.pack(padx=10, pady=(0, 10))
        found = []
        job = [None]

        def run():
            found.clear()
            q = var.get()
            for n in self.notes.values():
                if n.locked:  # 잠긴 메모는 찾지 않는다
                    continue
                if notes.matches(n.get_text() + "\n" + notes.display_title(n.get_text(), n.name), q):
                    found.append(n)
                    n.reveal()
                    n.flash()
            info.config(text=f"{len(found)}개 찾음 · 엔터 = 모두 펼치기 · Esc = 닫기" if q.strip()
                        else "찾을 말 · 엔터 = 찾은 메모 모두 펼치기 · Esc = 닫기")
            w.lift()

        def changed(*a):
            if job[0]:
                w.after_cancel(job[0])
            job[0] = w.after(300, run)

        def enter(e=None):
            run()
            for n in found:
                if n.st.get("collapsed"):
                    n.set_collapsed(False)
            if found:
                w.destroy()
                found[0].reveal(focus=True)

        var.trace_add("write", changed)
        e.bind("<Return>", enter)
        w.bind("<Escape>", lambda ev: w.destroy())
        w.update_idletasks()
        x = (w.winfo_screenwidth() - w.winfo_width()) // 2
        w.geometry(f"+{x}+{w.winfo_screenheight() // 4}")
        w.focus_force()
        e.focus_set()
        self.search_win = w

    # ---- 설정 ----
    def open_settings(self):
        w = tk.Toplevel(self.root)
        w.title("봄날 메모 설정")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        tk.Label(w, text="단축키", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w",
                                                                padx=12, pady=(12, 4))
        tk.Label(w, text="버튼을 누른 뒤 원하는 키 조합을 누르세요. Esc = 취소, Backspace = 지우기.\n"
                         "Ctrl 이나 Alt 가 들어가야 합니다. 윈도우 키 조합은 시스템이 많이 써서 막힐 수 있습니다.",
                 justify="left", fg="#666", font=(FONT, 9)).grid(row=1, column=0, columnspan=2, sticky="w", padx=12)
        btns = {}

        def capture(action):
            b = btns[action]
            b.config(text="키를 누르세요…")
            b.focus_set()

            def on_key(e):
                if e.keysym in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
                                "Win_L", "Win_R", "Super_L", "Super_R"):
                    return "break"
                if e.keysym == "Escape":
                    done(self.keys[action])
                    return "break"
                if e.keysym == "BackSpace":
                    done("")
                    return "break"
                parts = []
                if e.state & 0x4:
                    parts.append("Ctrl")
                if e.state & 0x20000 or e.state & 0x8:
                    parts.append("Alt")
                if e.state & 0x1:
                    parts.append("Shift")
                key = e.keysym.upper() if len(e.keysym) == 1 else e.keysym
                text = "+".join(parts + [key])
                if Hotkeys.parse(text) is None:
                    b.config(text="Ctrl/Alt 를 같이 누르세요")
                    return "break"
                other = [n for a, n, _ in ACTIONS if a != action and self.keys.get(a) == text]
                if other:
                    b.config(text=f"'{other[0]}'과 겹칩니다")
                    return "break"
                done(text)
                return "break"

            def done(text):
                b.unbind("<KeyPress>")
                self.keys[action] = text
                b.config(text=text or "(없음)")
                self.settings.setdefault("keys", {})[action] = text
                save_json(SETTINGS_FILE, self.settings)
                self.hotkeys.reload(self.keys)
                if text and text in self.hotkeys.failed:
                    messagebox.showwarning("봄날 메모", f"{text} 는 다른 프로그램이 쓰고 있어 등록하지 못했습니다.",
                                           parent=w)

            b.bind("<KeyPress>", on_key)

        for i, (action, label, _) in enumerate(ACTIONS, start=2):
            tk.Label(w, text=label, font=(FONT, 10)).grid(row=i, column=0, sticky="w", padx=12, pady=3)
            b = tk.Button(w, text=self.keys.get(action) or "(없음)", width=18, font=(FONT, 10),
                          command=lambda a=action: capture(a))
            b.grid(row=i, column=1, sticky="e", padx=12, pady=3)
            btns[action] = b
        r = len(ACTIONS) + 2
        tk.Label(w, text="메모 폴더", font=(FONT, 11, "bold")).grid(row=r, column=0, columnspan=2, sticky="w",
                                                                   padx=12, pady=(12, 2))
        tk.Label(w, text=NOTES_DIR, font=(FONT, 9)).grid(row=r + 1, column=0, sticky="w", padx=12)
        tk.Button(w, text="폴더 열기", command=self.open_folder).grid(row=r + 1, column=1, sticky="e", padx=12)
        tk.Label(w, text=f"버린 메모: {TRASH_DIR}", fg="#666", font=(FONT, 9)).grid(
            row=r + 2, column=0, columnspan=2, sticky="w", padx=12, pady=(2, 0))
        auto = tk.BooleanVar(value=autostart_get())
        tk.Checkbutton(w, text="윈도우에 로그인하면 자동으로 켜기", variable=auto, font=(FONT, 10),
                       command=lambda: autostart_set(auto.get()),
                       state="normal" if IS_WIN else "disabled").grid(row=r + 3, column=0, columnspan=2,
                                                                      sticky="w", padx=8, pady=(8, 0))
        r += 1
        tk.Label(w, text="마스터 암호", font=(FONT, 11, "bold")).grid(row=r + 3, column=0, columnspan=2, sticky="w",
                                                                    padx=12, pady=(12, 2))
        minfo = tk.Label(w, font=(FONT, 9))
        minfo.grid(row=r + 4, column=0, sticky="w", padx=12)
        mbtn = tk.Button(w)
        mbtn.grid(row=r + 4, column=1, sticky="e", padx=12)

        def mrefresh():
            has = bool(self.settings.get("master"))
            minfo.config(text="잠긴 메모(자물쇠)를 여는 암호 · " + ("설정됨" if has else "아직 없음"))
            mbtn.config(text="바꾸기…" if has else "설정하기…")
        mbtn.config(command=lambda: (self.set_master(w), mrefresh()))
        mrefresh()
        tk.Label(w, text="암호는 저장하지 않고 확인용 해시값만 둡니다.",
                 justify="left", fg="#666", font=(FONT, 9)).grid(row=r + 5, column=0, columnspan=2, sticky="w", padx=12)
        tk.Label(w, text=LOCK_WARN, justify="left", wraplength=380, fg="#B03A2E", font=(FONT, 9, "bold")).grid(
            row=r + 6, column=0, columnspan=2, sticky="w", padx=12, pady=(2, 0))
        r += 4
        tk.Label(w, text=f"봄날 메모 {VERSION} · bomnalworks.com", fg="#888", font=(FONT, 9)).grid(
            row=r + 3, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 12))

    # ---- 메뉴 ----
    def popup(self, note, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="제목 바꾸기 (F2)", command=note.ask_title)
        m.add_command(label="새 메모", command=lambda: self.new_note(note))
        m.add_command(label="검색", command=self.open_search)
        m.add_command(label="모두 숨기기", command=self.hide_all)
        m.add_command(label="메모 폴더 열기", command=self.open_folder)
        grid = tk.BooleanVar(value=self.settings.get("grid", True))
        m.add_checkbutton(label="격자에 맞추기", variable=grid, command=lambda: self.set_grid(grid.get()))
        sub = tk.Menu(m, tearoff=0)
        size = tk.StringVar(value=note.size_name())
        for key in SIZE_KEYS:
            sub.add_radiobutton(label=SIZE_LABELS[key], value=key, variable=size,
                                command=lambda: note.set_size(size.get()))
        m.add_cascade(label="접힌 크기 (이 메모)", menu=sub)
        osub = tk.Menu(m, tearoff=0)
        op = tk.DoubleVar(value=note.opacity())
        for v, label in OPACITIES:
            osub.add_radiobutton(label=label, value=v, variable=op, command=lambda: note.set_note_opacity(op.get()))
        m.add_cascade(label="투명도 (이 메모)", menu=osub)
        m.add_separator()
        m.add_command(label="설정…", command=self.open_settings)
        m.add_command(label="버그 알리기…", command=self.report_bug)
        m.add_command(label="잠금 풀기 (암호화 해제)…" if note.locked else "잠그기 (마스터 암호)",
                      command=note.unlock_note if note.locked else note.lock_note)
        m.add_separator()
        m.add_command(label="메모 버리기…", command=note.ask_delete)
        m.tk_popup(e.x_root, e.y_root)

    def make_tray(self):
        try:
            import pystray
            from PIL import Image
        except ImportError:
            return
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        try:
            img = Image.open(os.path.join(here, "bommemo.png"))
        except OSError:
            img = Image.new("RGB", (64, 64), "#FFF6A8")
        P = self.queue.put
        menu = pystray.Menu(
            pystray.MenuItem("모두 보이기/숨기기", lambda: P("toggle"), default=True, visible=False),
            pystray.MenuItem("모두 보이기", lambda: P("show")),
            pystray.MenuItem("모두 숨기기", lambda: P("hide")),
            pystray.MenuItem("새 메모", lambda: P("new")),
            pystray.MenuItem("검색", lambda: P("search")),
            pystray.MenuItem("메모 폴더 열기", lambda: P("folder")),
            pystray.MenuItem("모든 메모 접힌 크기", pystray.Menu(
                pystray.MenuItem("작게", lambda: P("size-small")),
                pystray.MenuItem("보통", lambda: P("size-normal")),
                pystray.MenuItem("크게", lambda: P("size-large")))),
            pystray.MenuItem("모든 메모 투명도", pystray.Menu(*[
                pystray.MenuItem(label, (lambda v: lambda: P("opacity-%s" % v))(v)) for v, label in OPACITIES])),
            pystray.MenuItem("새 메모 색", pystray.Menu(*[
                pystray.MenuItem(label, (lambda k: lambda: P("newcolor-" + k))(key),
                                 checked=(lambda k: lambda item: self.settings.get("new_color", "yellow") == k)(key),
                                 radio=True)
                for key, label in [("random", "무작위"), ("yellow", "노랑"), ("pink", "분홍"),
                                   ("blue", "하늘"), ("green", "연두"), ("ivory", "아이보리")]])),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("설정…", lambda: P("settings")),
            pystray.MenuItem("버그 알리기…", lambda: P("bug")),
            pystray.MenuItem("끝내기", lambda: P("quit")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("프로그램 지우기…", lambda: P("uninstall")),
        )
        self.tray = pystray.Icon("bommemo", img, "봄날 메모", menu)
        self.tray.run_detached()

    def report_bug(self):
        subject = "[봄날메모] 버그: "
        body = ("어떤 일이 있었나요?\n\n\n어떻게 하면 다시 생기나요?\n\n\n"
                f"---\n봄날 메모 {VERSION} / {platform.system()} {platform.release()}\n")
        webbrowser.open(f"mailto:{BUG_MAIL}?subject={quote(subject)}&body={quote(body)}")

    # ---- 마스터 암호 ----
    def ask_password(self, parent, title, message, fields, warn=""):
        """암호 입력 창(가려서 보임). 칸마다 입력한 글자 목록, 취소하면 None."""
        d = tk.Toplevel(parent)
        d.title(title)
        d.attributes("-topmost", True)
        d.resizable(False, False)
        tk.Label(d, text=message, justify="left", wraplength=300, font=(FONT, 10)).pack(anchor="w", padx=12,
                                                                                      pady=(12, 6))
        if warn:
            tk.Label(d, text=warn, justify="left", wraplength=300, fg="#B03A2E",
                     font=(FONT, 9, "bold")).pack(anchor="w", padx=12, pady=(0, 6))
        entries = []
        for label in fields:
            tk.Label(d, text=label, font=(FONT, 9)).pack(anchor="w", padx=12)
            e = tk.Entry(d, show="●", width=30, font=(FONT, 11))
            e.pack(padx=12, pady=(0, 6))
            entries.append(e)
        result = [None]

        def ok(ev=None):
            result[0] = [e.get() for e in entries]
            d.destroy()
        row = tk.Frame(d)
        row.pack(pady=(4, 12))
        tk.Button(row, text="확인", width=8, command=ok).pack(side="left", padx=4)
        tk.Button(row, text="취소", width=8, command=d.destroy).pack(side="left", padx=4)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda ev: d.destroy())
        d.update_idletasks()
        d.geometry(f"+{(d.winfo_screenwidth() - d.winfo_width()) // 2}+{d.winfo_screenheight() // 3}")
        d.focus_force()
        entries[0].focus_set()
        d.grab_set()
        d.wait_window()
        return result[0]

    def tell(self, parent, text, detail=""):
        messagebox.showinfo("봄날 메모", text + ("\n\n" + detail if detail else ""), parent=parent)

    def set_master(self, parent=None):
        """마스터 암호 설정·바꾸기(두 번 입력). 바꾸면 잠긴 메모를 새 암호로 다시 잠근다."""
        old = self.settings.get("master")
        fields = (["지금 암호"] if old else []) + ["새 암호", "새 암호 한 번 더"]
        msg = (("마스터 암호를 바꿉니다." if old else
                "마스터 암호를 정하세요. 잠긴 메모는 모두 이 암호 하나로 엽니다.")
               + f"\n{lock.MIN_LEN}글자 이상.")
        while True:
            got = self.ask_password(parent or self.root, "마스터 암호", msg, fields, LOCK_WARN)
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
            for n in self.notes.values():
                if not n.locked:
                    continue
                n.save_now()
                try:
                    plain, _ = lock.open_with(read_text(n.path) or "", cur, old)
                except (lock.WrongPassword, ValueError):
                    failed.append(n.name)
                    continue
                n.write(lock.encrypt(plain, key))
                if n.key is not None:
                    n.key = key
                moved += 1
        self.settings["master"] = rec
        save_json(SETTINGS_FILE, self.settings)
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
        names = [x[0] for x in COLORS]  # 윈도우판 색 이름은 한글(노랑·분홍…)
        c = self.settings.get("new_color", "yellow")  # 설정 값은 리눅스판과 같은 영어 키
        if c == "random":
            return random.choice(names)
        return dict(zip(("yellow", "pink", "blue", "green", "ivory"), names)).get(c, names[0])

    def set_opacity_all(self, v):
        """모든 메모 투명도(트레이). 메모마다 따로 정한 값도 이 값으로 맞춘다."""
        self.settings["opacity"] = v
        save_json(SETTINGS_FILE, self.settings)
        for n in self.notes.values():
            n.st.pop("opacity", None)
            n.apply_opacity()
        self.save_state()

    def set_new_color(self, c):
        self.settings["new_color"] = c
        save_json(SETTINGS_FILE, self.settings)

    def set_size_all(self, name):
        """모든 메모의 접힌 크기를 한꺼번에(트레이 메뉴). 접힌 메모들이 만든 모양은 유지하고 칸 간격만 바꾼다.
        새로 만드는 메모도 이 크기로 접힌다."""
        # 지금 크기의 칸 간격을 먼저 읽는다(설정을 먼저 바꾸면 크기를 따로 안 정한 메모가 새 크기로 읽힌다)
        folded = [n for n in self.notes.values() if n.st.get("collapsed")]
        moves = regrid([(n.st.get("x", 80), n.st.get("y", 80), n.grid()) for n in folded], SIZES[name][1])
        moves = fit_on_screen(moves, SIZES[name][0], self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.settings["size"] = name
        save_json(SETTINGS_FILE, self.settings)
        for n in self.notes.values():
            if not n.st.get("collapsed"):
                n.set_size(name)
        for n, xy in zip(folded, moves):
            n.set_size(name, move_to=xy)

    def set_grid(self, on):
        self.settings["grid"] = on
        save_json(SETTINGS_FILE, self.settings)
        if on:
            for n in self.notes.values():
                n.snap()

    def uninstall(self):
        """자동 시작을 끄고, 프로그램 파일(exe)을 지우고 끝낸다. 메모·설정 폴더는 남긴다(내용 보존).
        실행 중인 exe는 스스로 못 지우므로, 끝난 뒤 몇 초 있다 지우는 명령을 따로 띄운다."""
        exe = sys.executable if getattr(sys, "frozen", False) else None
        msg = ("봄날 메모를 이 PC에서 지울까요?\n\n"
               "· 윈도우를 시작할 때 켜기를 끕니다\n· 단축키를 풉니다\n"
               + (f"· 프로그램 파일을 지웁니다\n  {exe}\n" if exe else "")
               + f"\n메모는 지우지 않습니다: {NOTES_DIR}\n"
               f"설정·버린 메모: {CONF_DIR}\n필요 없으면 이 두 폴더는 직접 지우세요.")
        if not messagebox.askyesno("프로그램 지우기", msg, icon="warning"):
            return
        autostart_set(False)
        if exe and IS_WIN:
            import subprocess
            subprocess.Popen(f'cmd /c ping -n 6 127.0.0.1 >nul & del /f /q "{exe}"',
                             creationflags=0x08000000)  # CREATE_NO_WINDOW
        self.quit()

    def quit(self):
        for n in list(self.notes.values()):
            n.save_now()
            n.maybe_autotitle()
        save_json(STATE_FILE, self.state)
        if self.tray:
            self.tray.stop()
        self.root.destroy()

    def run(self):
        if self.selftest:
            self.root.after(500, self._selftest)
        self.root.mainloop()

    def _selftest(self):
        """빌드 확인: 창 만들기·쓰기·접기·제목·검색·숨기기·버리기를 한 번씩 돌린다."""
        log = []
        step = SELFTEST_STEP
        path = SELFTEST_FILE
        try:
            step[0] = "새 메모"
            n = self.new_note()
            n.text.insert("1.0", "자체 시험 메모\n둘째 줄")
            n._modified()
            n.save_now()
            assert read_text(n.path) == "자체 시험 메모\n둘째 줄"
            step[0] = "접기"
            n.set_collapsed(True)
            assert n.name == "자체 시험 메모.md", n.name
            step[0] = "접힌 크기"
            n.set_size("small")
            self.root.update()
            assert n.side() == 36 and n.win.geometry().startswith("36x36"), n.win.geometry()
            self.set_size_all("large")
            self.root.update()
            assert n.side() == 152 and self.settings.get("size") == "large"
            self.set_size_all("normal")
            self.root.update()
            step[0] = "투명도"
            n.set_note_opacity(0.5)
            self.root.update()
            assert abs(float(n.win.attributes("-alpha")) - 0.5) < 0.02, n.win.attributes("-alpha")
            self.set_opacity_all(1.0)
            self.root.update()
            assert "opacity" not in n.st and n.opacity() == 1.0
            step[0] = "새 메모 색"
            self.set_new_color("pink")
            assert self.pick_new_color() == "분홍", self.pick_new_color()
            self.set_new_color("random")
            assert self.pick_new_color() in [c[0] for c in COLORS]
            self.set_new_color("yellow")
            n.set_collapsed(False)
            step[0] = "잠금"
            real_ask, real_tell = self.ask_password, self.tell
            answers = [["1234", "1234"], ["9999"], ["1234"]]
            self.ask_password = lambda *a: answers.pop(0)
            self.tell = lambda *a: None
            n.lock_note()
            disk = read_text(n.path)
            assert lock.is_locked(disk) and "둘째 줄" not in disk and n.key is None and n.get_text() == ""
            assert "1234" not in open(SETTINGS_FILE, encoding="utf-8").read()
            n.ask_open()  # 틀린 암호 한 번 → 맞는 암호
            assert n.key is not None and n.get_text().endswith("둘째 줄"), n.get_text()
            n.text.insert("end", "\n셋째 줄")
            n._modified()
            n.save_now()
            assert "셋째" not in read_text(n.path)
            n.set_collapsed(True)
            assert n.key is None
            n.set_collapsed(False, user=False)
            answers.append(["1234"])
            n.unlock_note()
            assert not n.locked and read_text(n.path).endswith("셋째 줄"), read_text(n.path)
            self.ask_password, self.tell = real_ask, real_tell
            step[0] = "제목"
            self.rename(n, "시험/이름?")
            assert n.name == "시험-이름-.md", n.name
            step[0] = "다음 색"
            before = n.colors()
            n.next_color()
            assert n.colors() != before, "팔레트를 눌러도 색이 안 바뀜"
            step[0] = "깜빡임"
            n.flash(4)
            n.flash(4)  # 검색어를 칠 때처럼 겹쳐 불러도
            t0 = time.time()
            while time.time() - t0 < 2.0:  # 4번 x 0.25초가 끝날 때까지 화면을 돌린다
                self.root.update()
                time.sleep(0.05)
            assert n.frame.cget("bg") == n.colors()[1], "깜빡임 뒤 색이 안 돌아옴: " + n.frame.cget("bg")
            step[0] = "검색"
            self.open_search()
            step[0] = "숨기기"
            self.hide_all()
            assert not self.visible_notes()
            self.show_all()
            assert self.visible_notes()
            step[0] = "설정"
            self.open_settings()
            step[0] = "버리기"
            self.trash(n)
            assert not os.path.exists(os.path.join(NOTES_DIR, "시험-이름-.md"))
            log.append("SELFTEST OK")
        except Exception as ex:  # noqa: BLE001
            import traceback
            log.append("SELFTEST FAIL " + repr(ex))
            log.append(traceback.format_exc())
        print("\n".join(log), flush=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(log))
        step[0] = "끝내기"
        self.quit()


def single_instance():
    """두 번 실행되지 않게(윈도우: 이름 있는 뮤텍스). 이미 떠 있으면 그쪽 메모를 모두 보이게 할 방법이 없으니 안내만."""
    if not IS_WIN:
        return True
    import ctypes
    ctypes.windll.kernel32.CreateMutexW(None, False, "bomnalworks.bommemo")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


SELFTEST_FILE = os.path.join(CONF_DIR, "selftest.txt")
SELFTEST_STEP = ["시작 전"]


def selftest_guard():
    """자체 시험: 어디서 멈추거나 죽든 selftest.txt 에 남기고 끝낸다(빌드가 끝없이 기다리지 않게)."""
    os.makedirs(CONF_DIR, exist_ok=True)

    def note(text):
        with open(SELFTEST_FILE, "w", encoding="utf-8") as f:
            f.write(text)

    def watchdog():
        time.sleep(90)
        note("SELFTEST TIMEOUT at " + SELFTEST_STEP[0])
        os._exit(1)

    def crashed(kind, value, tb):
        import traceback
        note(f"SELFTEST CRASH at {SELFTEST_STEP[0]}\n" + "".join(traceback.format_exception(kind, value, tb)))
        os._exit(1)

    note("SELFTEST RUNNING")
    sys.excepthook = crashed
    threading.excepthook = lambda a: crashed(a.exc_type, a.exc_value, a.exc_traceback)
    threading.Thread(target=watchdog, daemon=True).start()


def main():
    selftest = "--selftest" in sys.argv
    if selftest:
        selftest_guard()
        os.environ.setdefault("BOMMEMO_DIR", NOTES_DIR)
    if not selftest and not single_instance():
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("봄날 메모", "이미 켜져 있습니다. 화면 오른쪽 아래 트레이의 '봄' 아이콘을 눌러 보세요.")
        return
    if IS_WIN:
        try:  # 고해상도 화면에서 글자가 흐리지 않게
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    SELFTEST_STEP[0] = "앱 만들기"
    app = App(selftest=selftest)
    SELFTEST_STEP[0] = "창 돌리기"
    app.run()
    # 메모는 quit() 에서 다 저장했다. 트레이·단축키 스레드가 남아 프로세스가 안 끝나는 일이 없게 바로 끝낸다.
    os._exit(0)


if __name__ == "__main__":
    main()
