"""Send web-push notifications based on docs/data.json.

Runs after scrape.py on every GitHub Actions tick. State lives in ./state (kept between
runs with the Actions cache, never committed):
  subs.json  – phone subscriptions
  sent.json  – keys of notifications already sent
  last.json  – previous data.json, to spot schedule changes

New phone subscriptions arrive through a private ntfy.sh topic the app posts to.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
DATA = ROOT / "docs" / "data.json"
STATE = ROOT / "state"
TZ = ZoneInfo("Europe/Kyiv")
TOPIC = "svitlo-subs-46538c278a6971a1"
LEAD_MIN = 60          # warn about outages starting within this many minutes
VAPID_SUB = "mailto:svitlo-app@users.noreply.github.com"

HALVES = {
    "yes": ("on", "on"), "no": ("off", "off"), "maybe": ("maybe", "maybe"),
    "first": ("off", "on"), "second": ("on", "off"),
    "mfirst": ("maybe", "on"), "msecond": ("on", "maybe"),
}


def load(name, default):
    p = STATE / name
    return json.loads(p.read_text()) if p.exists() else default


def save(name, obj):
    STATE.mkdir(exist_ok=True)
    (STATE / name).write_text(json.dumps(obj, ensure_ascii=False))


def hhmm(m):
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def outages(hours):
    """[(state, start_min, end_min)] for non-'on' stretches of one day."""
    slots = []
    for h in range(1, 25):
        slots += HALVES.get(hours.get(str(h)), ("on", "on"))
    res = []
    for i, s in enumerate(slots):
        if res and res[-1][0] == s and res[-1][2] == i * 30:
            res[-1][2] = (i + 1) * 30
        else:
            res.append([s, i * 30, (i + 1) * 30])
    return [tuple(x) for x in res if x[0] != "on"]


def summary(hours):
    o = outages(hours)
    if not o:
        return "відключень не заплановано"
    return ", ".join(f"{hhmm(a)}–{hhmm(b)}" + (" (можливо)" if s == "maybe" else "") for s, a, b in o)


def day_label(ts):
    return datetime.fromtimestamp(int(ts), TZ).strftime("%d.%m")


def fetch_new_subs(subs):
    url = f"https://ntfy.sh/{TOPIC}/json?poll=1&since=24h"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            lines = r.read().decode().splitlines()
    except Exception as e:  # relay down: keep going with known subs
        print("ntfy poll failed:", e)
        return []
    known = {s["endpoint"] for s in subs}
    new = []
    for line in lines:
        msg = json.loads(line)
        if msg.get("event") != "message":
            continue
        try:
            sub = json.loads(msg["message"])
        except Exception:
            continue
        if isinstance(sub, dict) and sub.get("endpoint", "").startswith("https://") and "keys" in sub:
            if sub["endpoint"] not in known:
                known.add(sub["endpoint"])
                new.append(sub)
    return new


def push(subs, title, body, tag, dry):
    print(f"PUSH [{tag}] {title} — {body}")
    if dry:
        return subs
    from pywebpush import WebPushException, webpush

    alive = []
    for s in subs:
        try:
            webpush(
                subscription_info=s,
                data=json.dumps({"title": title, "body": body, "tag": tag}, ensure_ascii=False),
                vapid_private_key=os.environ["VAPID_PRIVATE"],
                vapid_claims={"sub": VAPID_SUB},
                ttl=3600,
            )
            alive.append(s)
        except WebPushException as e:
            code = e.response.status_code if e.response is not None else None
            print("push failed", code, s["endpoint"][:60])
            if code not in (404, 410):  # 404/410 = phone unsubscribed; drop it
                alive.append(s)
    return alive


def main(dry=False, now=None):
    d = json.loads(DATA.read_text())
    now = now or datetime.now(TZ)
    subs = load("subs.json", [])
    sent = load("sent.json", {})
    last = load("last.json", None)

    for sub in fetch_new_subs(subs):
        subs.append(sub)
        subs_one = push([sub], "Сповіщення увімкнено", "Попереджатиму приблизно за годину до відключення.", "welcome", dry)
        if not subs_one:
            subs.remove(sub)

    group = d.get("groupName") or d.get("group") or ""
    days = d.get("days", {})

    # 1. Upcoming outage (scheduled or possible) within LEAD_MIN.
    for ts, hours in days.items():
        midnight = datetime.fromtimestamp(int(ts), TZ)
        for state, a, b in outages(hours):
            start = midnight + timedelta(minutes=a)
            mins = (start - now).total_seconds() / 60
            key = f"soon:{ts}:{a}:{b}:{state}"
            if 0 < mins <= LEAD_MIN and key not in sent:
                verb = "можливе відключення" if state == "maybe" else "вимкнуть світло"
                subs = push(subs, f"О {hhmm(a)} {verb}",
                            f"Через {round(mins)} хв, до {hhmm(b)}. {group}", "soon", dry)
                sent[key] = now.isoformat()

    # 2. Emergency outage at the house.
    h = d.get("home") or {}
    # DTEK also fills these fields during ordinary scheduled outages; section 1 covers those.
    planned = "графік" in (h.get("sub_type") or "").lower()
    if not planned and (h.get("type") or h.get("sub_type") or h.get("start_date")):
        key = f"emergency:{h.get('start_date')}:{h.get('end_date')}"
        if key not in sent:
            body = " ".join(x for x in [
                f"з {h['start_date']}" if h.get("start_date") else "",
                f"орієнтовно до {h['end_date']}" if h.get("end_date") else "",
            ] if x) or "Деталі в апці"
            subs = push(subs, h.get("sub_type") or h.get("type") or "Аварійне відключення", body, "emergency", dry)
            sent[key] = now.isoformat()

    # 3. Schedule published or changed.
    if last is not None:
        old_days = last.get("days", {})
        today_ts = d.get("today")
        for ts, hours in sorted(days.items()):
            if ts not in old_days:
                when = "завтра" if today_ts and int(ts) > int(today_ts) else "сьогодні"
                subs = push(subs, f"Графік на {when} ({day_label(ts)})", summary(hours), f"sched{ts}", dry)
            elif old_days[ts] != hours and outages(old_days[ts]) != outages(hours):
                when = "завтра" if today_ts and int(ts) > int(today_ts) else "сьогодні"
                subs = push(subs, f"Графік на {when} змінився", summary(hours), f"sched{ts}", dry)

    # Forget sent keys older than 3 days.
    cutoff = (now - timedelta(days=3)).isoformat()
    sent = {k: v for k, v in sent.items() if v >= cutoff}

    save("subs.json", subs)
    save("sent.json", sent)
    save("last.json", d)
    print(f"{len(subs)} subscriber(s)")


if __name__ == "__main__":
    main(dry="--dry" in sys.argv)
