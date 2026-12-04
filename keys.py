"""봄날 메모 단축키 — 민트(시나몬) '사용자 지정 단축키'에 등록한다.

앱 안의 전역 단축키는 시나몬에서 첫 Super 조합을 놓치는 일이 있어서(CopyQ에서 겪음)
시나몬 자체 단축키로 둔다. 설정 → 키보드 → 단축키 → 사용자 지정 에서도 보이고 고칠 수 있다.
"""
import os
import sys

from gi.repository import Gio

LIST_SCHEMA = "org.cinnamon.desktop.keybindings"
ITEM_SCHEMA = "org.cinnamon.desktop.keybindings.custom-keybinding"
BASE = "/org/cinnamon/desktop/keybindings/custom-keybindings/"

# (명령 인자, 이름, 기본 단축키)
ACTIONS = [
    ("--toggle", "봄날 메모 모두 보이기/숨기기", "<Super>q"),
    ("--new", "봄날 메모 새 메모", "<Super>a"),
    ("--search", "봄날 메모 검색", "<Super>f"),
]
# 예전 판(v0.3.0까지)이 따로 등록하던 단축키 — 보이기/숨기기를 한 키로 합치면서 지운다
RETIRED = ["--show", "--hide"]


def available():
    src = Gio.SettingsSchemaSource.get_default()
    return src.lookup(LIST_SCHEMA, True) is not None and src.lookup(ITEM_SCHEMA, True) is not None


def _item(cid):
    return Gio.Settings.new_with_path(ITEM_SCHEMA, f"{BASE}{cid}/")


def _list():
    return Gio.Settings.new(LIST_SCHEMA)


def app_command(arg):
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bommemo.py")
    return f'python3 "{script}" {arg}'


def _find(arg):
    """이 동작(--show 등)을 부르는 사용자 지정 단축키 id. 없으면 None."""
    for cid in _list().get_strv("custom-list"):
        cmd = _item(cid).get_string("command")
        if "bommemo.py" in cmd and cmd.rstrip().endswith(arg):
            return cid
    return None


def get(arg):
    cid = _find(arg)
    if not cid:
        return ""
    b = _item(cid).get_strv("binding")
    return b[0] if b else ""


def owner_of(accel, except_arg=None):
    """다른 사용자 지정 단축키가 이미 이 키를 쓰면 그 이름."""
    if not accel:
        return None
    mine = _find(except_arg) if except_arg else None
    for cid in _list().get_strv("custom-list"):
        if cid == mine:
            continue
        s = _item(cid)
        if accel in s.get_strv("binding"):
            return s.get_string("name") or cid
    return None


def set_binding(arg, accel):
    """단축키를 정한다(빈 문자열이면 해제). 항목이 없으면 새로 만든다."""
    name = next(n for a, n, _ in ACTIONS if a == arg)
    lst = _list()
    ids = lst.get_strv("custom-list")
    cid = _find(arg)
    if cid is None:
        n = 0
        while f"custom{n}" in ids:
            n += 1
        cid = f"custom{n}"
        ids.append(cid)
    s = _item(cid)
    s.set_string("name", name)
    s.set_string("command", app_command(arg))
    s.set_strv("binding", [accel] if accel else [])
    lst.set_strv("custom-list", ids)  # 목록을 다시 써야 시나몬이 새 단축키를 읽는다
    Gio.Settings.sync()


def remove(arg):
    """이 동작의 사용자 지정 단축키 항목을 통째로 지운다."""
    cid = _find(arg)
    if cid is None:
        return
    lst = _list()
    _item(cid).reset("name")
    _item(cid).reset("command")
    _item(cid).reset("binding")
    lst.set_strv("custom-list", [c for c in lst.get_strv("custom-list") if c != cid])
    Gio.Settings.sync()


def ensure_defaults():
    """실행할 때마다: 없는 동작은 기본 단축키로 등록(사용자가 바꾼 키는 그대로),
    앱 폴더를 옮겼으면 단축키가 부르는 명령 경로를 새 위치로 고친다."""
    if not available():
        return
    for arg in RETIRED:
        remove(arg)
    for arg, _, default in ACTIONS:
        cid = _find(arg)
        if cid is None:
            if default and not owner_of(default):
                set_binding(arg, default)
        elif _item(cid).get_string("command") != app_command(arg):
            _item(cid).set_string("command", app_command(arg))
    Gio.Settings.sync()


if __name__ == "__main__":
    for arg, name, _ in ACTIONS:
        print(name, get(arg) or "(없음)", file=sys.stdout)
