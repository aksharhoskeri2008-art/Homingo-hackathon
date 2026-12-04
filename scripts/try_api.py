import base64
import json
import os
from pathlib import Path
import sqlite3
import time

import httpx
import scipy.io.wavfile as w
import sounddevice as sd

REPO_ROOT = Path(__file__).resolve().parent.parent
B = os.getenv("BASE", "http://localhost:8000").rstrip("/") + "/api/v1"
_sid = {}


def login(phone, otp="123456"):
    r = httpx.post(f"{B}/auth/login", json={"phone": phone, "otp": otp})
    print("login", r.status_code)
    return {"X-Citizen-Token": r.json()["token"]}, r.json()["citizen_id"]


def say(h, cid, msg, lang=None):
    r = httpx.post(
        f"{B}/assist",
        headers=h,
        timeout=60,
        json={"citizen_id": cid, "message": msg, "lang": lang, "session_id": _sid.get(cid)},
    )
    j = r.json()
    if r.status_code == 200:
        _sid[cid] = j["session_id"]
    print(f"\n> {msg}\n{r.status_code}", j.get("reply", j))
    return r


def db(sql):
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("sqlite+aiosqlite:///"):
        raw_path = db_url.replace("sqlite+aiosqlite:///", "", 1)
        db_path = Path(raw_path) if Path(raw_path).is_absolute() else (REPO_ROOT / raw_path)
    else:
        db_path = REPO_ROOT / "gov_ai.db"
    print(sqlite3.connect(str(db_path)).execute(sql).fetchall())


def record(path="my_voice.wav", seconds=5):
    fs = 16000
    print(f"Speak now for {seconds} seconds...")
    a = sd.rec(seconds * fs, samplerate=fs, channels=1, dtype="int16")
    sd.wait()
    w.write(path, fs, a)
    print("saved", path)


def voice_save(h, cid, path="my_voice.wav", mime="audio/wav", out="reply.wav", **form):
    t0 = time.perf_counter()
    with open(path, "rb") as f:
        r = httpx.post(
            f"{B}/voice/turn",
            headers=h,
            timeout=90,
            data={"citizen_id": cid, **form},
            files={"file": (path, f.read(), mime)},
        )
    dt = time.perf_counter() - t0
    try:
        j = r.json()
    except Exception:
        print(r.status_code, r.text[:500])
        return None
    shown = {k: v for k, v in j.items() if k not in ("audio_base64", "audio_chunks")}
    print(r.status_code, f"({dt:.1f}s)", json.dumps(shown, ensure_ascii=False, indent=2)[:2000])
    if j.get("audio_base64"):
        open(out, "wb").write(base64.b64decode(j["audio_base64"]))
        os.startfile(out)  # plays in your default audio player
    return j

