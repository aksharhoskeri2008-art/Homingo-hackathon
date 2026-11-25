import httpx, sqlite3
B = "http://localhost:8000/api/v1"
_sid = {}

def login(phone, otp="123456"):
    r = httpx.post(f"{B}/auth/login", json={"phone": phone, "otp": otp})
    print("login", r.status_code)
    return {"X-Citizen-Token": r.json()["token"]}, r.json()["citizen_id"]

def say(h, cid, msg, lang=None):
    r = httpx.post(f"{B}/assist", headers=h, timeout=60,
        json={"citizen_id": cid, "message": msg, "lang": lang, "session_id": _sid.get(cid)})
    j = r.json()
    if r.status_code == 200: _sid[cid] = j["session_id"]
    print(f"\n> {msg}\n{r.status_code}", j.get("reply", j)); return r

def db(sql):
    print(sqlite3.connect("gov_ai.db").execute(sql).fetchall())
