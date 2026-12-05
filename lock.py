"""봄날 메모 — 잠긴 메모(마스터 암호). 화면과 상관없는 규칙만. 테스트: test_lock.py

- 마스터 암호는 저장하지 않는다. PBKDF2-HMAC-SHA256(소금 16바이트, 200,000회)으로 96바이트를 뽑아
  앞 32바이트(확인값)만 설정 파일에 둔다. 나머지 64바이트가 암호화 키·검증 키다.
- 메모 내용은 표준 라이브러리만으로 암호화한다(따로 설치할 것 없음):
  HMAC-SHA256 카운터 모드로 만든 키 흐름과 XOR(암호화) + HMAC-SHA256 태그(위·변조·틀린 암호 확인).
  메모마다 저장할 때마다 새 난수(nonce 16바이트)를 쓴다.
- 파일에는 소금도 같이 적는다. 그래서 Syncthing으로 다른 PC에 넘어가도 같은 암호면 열린다.
- 제목(파일 이름)은 암호화하지 않는다. 내용만.
"""
import base64
import hashlib
import hmac
import os

HEADER = "🔒 봄날 메모 잠금 v1"
NOTICE = "이 메모는 봄날 메모에서 마스터 암호로 잠갔습니다. 봄날 메모에서 자물쇠를 눌러 여세요."
ITERATIONS = 200_000
MIN_LEN = 4


class WrongPassword(Exception):
    pass


def _derive(password, salt, iterations=ITERATIONS):
    raw = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, 96)
    return raw[:32], raw[32:64], raw[64:]  # 확인값, 암호화 키, 검증 키


def new_master(password):
    """마스터 암호 설정 → 설정 파일에 둘 dict(암호 자체는 없음)와 키."""
    salt = os.urandom(16)
    check, enc, mac = _derive(password, salt)
    rec = {"salt": base64.b64encode(salt).decode(), "check": base64.b64encode(check).decode(),
           "iter": ITERATIONS}
    return rec, Key(salt, enc, mac, ITERATIONS)


def check_master(rec, password):
    """맞으면 Key, 틀리면 None."""
    try:
        salt = base64.b64decode(rec["salt"])
        it = int(rec.get("iter", ITERATIONS))
        want = base64.b64decode(rec["check"])
    except (KeyError, ValueError, TypeError):
        return None
    check, enc, mac = _derive(password, salt, it)
    if not hmac.compare_digest(check, want):
        return None
    return Key(salt, enc, mac, it)


class Key:
    def __init__(self, salt, enc, mac, iterations=ITERATIONS):
        self.salt, self.enc, self.mac, self.iterations = salt, enc, mac, iterations


def key_for(password, salt, iterations=ITERATIONS):
    _, enc, mac = _derive(password, salt, iterations)
    return Key(salt, enc, mac, iterations)


def _stream(enc, nonce, n):
    out = bytearray()
    counter = 0
    while len(out) < n:
        out += hmac.new(enc, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        counter += 1
    return bytes(out[:n])


def is_locked(text):
    return text.startswith(HEADER)


def encrypt(plain, key):
    data = plain.encode("utf-8")
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(data, _stream(key.enc, nonce, len(data))))
    tag = hmac.new(key.mac, b"v1" + nonce + ct, hashlib.sha256).digest()
    blob = base64.b64encode(nonce + ct + tag).decode()
    lines = [blob[i:i + 76] for i in range(0, len(blob), 76)] or [""]
    return "\n".join([HEADER, NOTICE, f"salt={base64.b64encode(key.salt).decode()} iter={key.iterations}", ""]
                     + lines) + "\n"


def file_params(text):
    """잠긴 파일의 (소금, 반복 횟수). 형식이 깨졌으면 ValueError."""
    lines = text.splitlines()
    if len(lines) < 3 or lines[0] != HEADER:
        raise ValueError("잠긴 메모 형식이 아닙니다")
    parts = dict(p.split("=", 1) for p in lines[2].split() if "=" in p)
    return base64.b64decode(parts["salt"]), int(parts.get("iter", ITERATIONS))


def decrypt(text, key):
    """틀린 암호·깨진 파일이면 WrongPassword."""
    try:
        salt, _ = file_params(text)
        raw = base64.b64decode("".join(text.splitlines()[4:]))
    except (ValueError, KeyError):
        raise WrongPassword("파일이 깨졌습니다")
    if salt != key.salt or len(raw) < 48:
        raise WrongPassword("다른 암호로 잠근 메모입니다")
    nonce, ct, tag = raw[:16], raw[16:-32], raw[-32:]
    if not hmac.compare_digest(tag, hmac.new(key.mac, b"v1" + nonce + ct, hashlib.sha256).digest()):
        raise WrongPassword("암호가 맞지 않습니다")
    return bytes(a ^ b for a, b in zip(ct, _stream(key.enc, nonce, len(ct)))).decode("utf-8")


def open_with(text, password, master=None, cache=None):
    """잠긴 파일을 암호로 연다 → (평문, Key). 마스터 확인값이 있고 소금이 같으면 그걸로 먼저 확인한다.
    cache: {소금: Key} — 같은 소금이면 키 유도(0.3초)를 다시 하지 않는다."""
    salt, it = file_params(text)
    key = None
    if master and master.get("salt") == base64.b64encode(salt).decode():
        key = check_master(master, password)
        if key is None:
            raise WrongPassword("암호가 맞지 않습니다")
    if key is None:
        key = key_for(password, salt, it)
    plain = decrypt(text, key)
    if cache is not None:
        cache[salt] = key
    return plain, key
