"""봄날 메모 — 화면과 상관없는 규칙(제목·첫 글자·미리보기·파일 이름). 테스트: test_notes.py"""
import os
import re
import unicodedata
from datetime import datetime

CONFLICT_MARK = ".sync-conflict-"


def title_of(text, filename=""):
    """첫 번째 빈 줄 아닌 줄이 제목. 마크다운 '# '는 뗀다. 비어 있으면 '새 메모'."""
    for line in text.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line
    stem = os.path.splitext(os.path.basename(filename))[0]
    if not stem or stem.startswith("메모-"):
        return "새 메모"
    return stem


def initial_of(title):
    """축소했을 때 가운데 크게 보일 글자. 기호·공백은 건너뛰고 첫 글자(영문은 대문자)."""
    for ch in title:
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N") or cat == "So":  # 글자·숫자·이모지
            return ch.upper()
    return "·"


def preview_of(text, limit=120):
    """툴팁용: 제목 줄 다음부터, 줄바꿈은 공백으로, limit 글자에서 자름."""
    lines = text.splitlines()
    body = []
    seen_title = False
    for line in lines:
        if not seen_title:
            if line.strip():
                seen_title = True
            continue
        body.append(line.strip())
    flat = re.sub(r"\s+", " ", " ".join(body)).strip()
    if len(flat) > limit:
        flat = flat[:limit].rstrip() + "…"
    return flat


def tooltip_of(text, filename=""):
    title = title_of(text, filename)
    prev = preview_of(text)
    return f"{title}\n{prev}" if prev else title


def is_note_file(name):
    """메모로 여는 파일: 숨김 아님, .md/.txt, 충돌 사본 아님."""
    if name.startswith(".") or CONFLICT_MARK in name:
        return False
    return name.lower().endswith((".md", ".txt"))


def conflict_original(name):
    """'장보기.sync-conflict-20261204-171500-ABCDEF.md' → '장보기.md'. 충돌 사본이 아니면 None."""
    if CONFLICT_MARK not in name:
        return None
    stem, ext = os.path.splitext(name)
    return stem.split(CONFLICT_MARK, 1)[0] + ext


def new_filename(existing, now=None):
    """새 메모 파일 이름: 메모-20261204-171500.md (겹치면 -2, -3 …)."""
    now = now or datetime.now()
    base = "메모-" + now.strftime("%Y%m%d-%H%M%S")
    name = base + ".md"
    n = 2
    while name in existing:
        name = f"{base}-{n}.md"
        n += 1
    return name


def matches(text, query):
    """검색: 공백으로 나눈 낱말이 모두 들어 있으면 맞음(대소문자 무시). 빈 검색어는 아무것도 안 맞음."""
    words = query.lower().split()
    if not words:
        return False
    low = text.lower()
    return all(w in low for w in words)


# ---- 제목 = 파일 이름(.md 뺀 것). 폰 Markor에 보이는 이름과 같다. ----
AUTO_PREFIX = "메모-"
BAD_CHARS = '/\\:*?"<>|'


def is_auto_name(filename):
    """아직 제목을 안 정한 새 메모(메모-20261204-171500.md)인가."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    return re.fullmatch(AUTO_PREFIX + r"\d{8}-\d{6}(-\d+)?", stem) is not None


def display_title(text, filename):
    """화면에 보일 제목: 제목을 정한 메모는 파일 이름, 아직 안 정했으면 첫 줄(없으면 '새 메모')."""
    if is_auto_name(filename):
        return title_of(text, filename)
    return os.path.splitext(os.path.basename(filename))[0]


def safe_stem(title, limit=60):
    """제목 → 파일 이름에 쓸 수 있는 글자. 폰·윈도우에서 못 쓰는 글자는 '-'로, 앞뒤 공백·점 제거."""
    s = re.sub(r"\s+", " ", title)
    s = "".join("-" if c in BAD_CHARS or ord(c) < 32 else c for c in s)
    s = s.strip().strip(".").strip()
    return s[:limit].rstrip()


def unique_name(stem, existing, ext=".md"):
    name = stem + ext
    n = 2
    while name in existing:
        name = f"{stem} ({n}){ext}"
        n += 1
    return name


def note_tooltip(text, filename):
    """툴팁: 제목 + 본문 앞부분. 첫 줄이 제목 노릇을 하는 새 메모는 첫 줄을 빼고 보여 준다."""
    title = display_title(text, filename)
    if is_auto_name(filename):
        prev = preview_of(text)
    else:
        prev = re.sub(r"\s+", " ", text).strip()
        if len(prev) > 120:
            prev = prev[:120].rstrip() + "…"
    return f"{title}\n{prev}" if prev else title
