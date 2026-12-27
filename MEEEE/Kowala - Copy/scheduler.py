"""Date calculations and checks. Gemini never decides the final dates."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import ai_service

PREFS = Path(__file__).resolve().parent.parent / "preferences.json"
FORMAT = "%Y-%m-%d %H:%M"


def load_prefs():
    try:
        return json.loads(PREFS.read_text())
    except (OSError, ValueError):
        return None


def local(stamp):
    """YouTube UTC string to this computer's local time."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


def to_utc(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def chat(history):
    prompt = (
        "You help a creator plan YouTube publishing. Ask one short, simple question at a time. "
        "Learn: weekdays, publish times, minimum gap in hours, start date, dates to skip, "
        "special dates with their own times, and oldest or newest first. Videos that do not fit "
        "in one week simply continue later. Never assume an answer. Return only JSON: "
        '{"reply": "text", "prefs": null}. When all is known, summarise in reply and set prefs to '
        '{"days": [0-6, Monday is 0], "times": ["HH:MM"], "min_gap_hours": 0, '
        '"start": "YYYY-MM-DD", "skip": ["YYYY-MM-DD"], "special": {"YYYY-MM-DD": ["HH:MM"]}, '
        '"order": "oldest" or "newest"}. '
        f"Today is {date.today()}. Saved preferences: {json.dumps(load_prefs())}\n"
        f"Conversation: {json.dumps(history)}")
    data = json.loads(ai_service._ask(prompt, as_json=True))
    if data.get("prefs"):
        PREFS.write_text(json.dumps(data["prefs"], indent=2))
    return data["reply"]


def build(prefs, videos, taken):
    """Give each video the next free slot. Returns ([(video, time)], left_over)."""
    queue = sorted(videos, key=lambda v: v["snippet"]["publishedAt"],
                   reverse=prefs.get("order") == "newest")
    gap = timedelta(hours=float(prefs.get("min_gap_hours") or 0))
    used, plan = list(taken), []
    day = max(date.fromisoformat(prefs["start"]), date.today())
    for _ in range(3650):
        if not queue:
            break
        key = day.isoformat()
        special = (prefs.get("special") or {}).get(key)
        times = special or (prefs["times"] if day.weekday() in prefs["days"] else [])
        if key in (prefs.get("skip") or []):
            times = []
        for text in sorted(times):
            when = datetime.strptime(f"{key} {text}", FORMAT).astimezone()
            full = sum(t.date() == day for t in used) >= len(times)
            close = any(abs(when - t) < gap or when == t for t in used)
            if queue and not full and not close and when > datetime.now().astimezone():
                plan.append((queue.pop(0), when))
                used.append(when)
        day += timedelta(days=1)
    return plan, queue


def parse(text, videos, taken, prefs):
    """Check the edited lines. Returns ([(video, time or None)], errors)."""
    known = {v["id"]: v for v in videos}
    gap = timedelta(hours=float((prefs or {}).get("min_gap_hours") or 0))
    changes, errors, used, seen = [], [], list(taken), set()
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 2 or parts[0] not in known or parts[0] in seen:
            errors.append(f"Bad or repeated video ID: {line}")
            continue
        vid, stamp = parts[0], parts[1]
        seen.add(vid)
        if stamp == "-":
            if known[vid]["status"].get("publishAt"):
                changes.append((known[vid], None))
            continue
        if not stamp:
            continue
        try:
            when = datetime.strptime(stamp, FORMAT).astimezone()
        except ValueError:
            errors.append(f"{vid}: write the time as YYYY-MM-DD HH:MM")
            continue
        current = known[vid]["status"].get("publishAt")
        if current and local(current) == when:
            used.append(when)
            continue
        if when <= datetime.now().astimezone():
            errors.append(f"{vid}: time is in the past")
        elif any(abs(when - t) < gap or when == t for t in used):
            errors.append(f"{vid}: too close to another publication")
        used.append(when)
        changes.append((known[vid], when))
    return changes, errors
