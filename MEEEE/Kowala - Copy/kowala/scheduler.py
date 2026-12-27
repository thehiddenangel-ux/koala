"""Date calculations, proposal normalization, verification, and history recording."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import ai_service, change_history

PREFS = Path(__file__).resolve().parent.parent / "preferences.json"
FORMAT = "%Y-%m-%d %H:%M"


def load_prefs():
    try:
        return json.loads(PREFS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def local(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


def to_utc(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def status_of(video):
    return ai_service.video_status(video)


def parse_iso_local(raw):
    if not raw:
        return None
    s = str(raw).strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:len(fmt)], fmt).astimezone()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def chat_workspace(history, videos, selected_ids, yt_client=None):
    by_id = {v["id"]: v for v in (videos or [])}
    reply, raw_proposals, prefs = ai_service.chat_agent(
        history,
        videos or [],
        list(selected_ids or []),
        yt_client=yt_client,
        saved_prefs=load_prefs(),
    )
    if prefs:
        PREFS.write_text(json.dumps(prefs, indent=2), encoding="utf-8")

    rows = []
    for item in raw_proposals or []:
        vid = (item.get("video_id") or "").strip()
        video = by_id.get(vid)
        if not video:
            continue
        action = item.get("action", "schedule")
        proposed_dt = None if action == "cancel" else parse_iso_local(item.get("proposed_iso"))
        prev_pub = video.get("status", {}).get("publishAt")
        rows.append({
            "video": video,
            "video_id": vid,
            "title": video.get("snippet", {}).get("title", vid),
            "status": status_of(video),
            "current_publish_at": prev_pub,
            "proposed_dt": proposed_dt,
            "action": action,
            "reason": item.get("reason", ""),
        })
    return reply, rows


def rows_to_text(rows):
    lines = ["Video ID | Title | Status | Current Schedule | Proposed Schedule | Action"]
    for r in rows:
        dt = r.get("proposed_dt")
        prop = dt.strftime(FORMAT) if dt else ("CANCEL" if r.get("action") == "cancel" else "-")
        curr = r.get("current_publish_at") or "-"
        lines.append(f"{r['video_id']} | {r['title']} | {r['status']} | {curr} | {prop} | {r.get('action', 'schedule')}")
    return "\n".join(lines)


def apply_and_verify(yt_client, rows):
    """Apply approved proposal rows one by one, verify with YouTube API, and log history."""
    ok, failed = 0, []
    verified_count = 0
    for r in rows:
        video = r["video"]
        vid = r["video_id"]
        title = video.get("snippet", {}).get("title", vid)
        prev_status = status_of(video)
        prev_pub = video.get("status", {}).get("publishAt")
        action = r.get("action", "schedule")
        dt = r.get("proposed_dt")

        if prev_status == "public" and action != "cancel":
            msg = "Skipped: public video (explicit override required)"
            failed.append(f"{vid}: {msg}")
            change_history.record_event(
                vid, title, action, prev_status, prev_status, prev_pub, prev_pub,
                verified=False, success=False, error=msg,
            )
            continue

        target_utc = None if action == "cancel" or not dt else to_utc(dt)
        try:
            updated_status = yt_client.set_schedule(vid, target_utc)
            video["status"].pop("publishAt", None)
            video["status"].update(updated_status)

            # Verify from YouTube API
            verified = False
            if getattr(yt_client, "api", None):
                check = yt_client.api.videos().list(part="status", id=vid).execute()
                items = check.get("items", [])
                if items:
                    video["status"].update(items[0].get("status", {}))
                    confirmed_pub = video["status"].get("publishAt")
                    verified = (confirmed_pub == target_utc)
            if verified:
                verified_count += 1

            new_status = status_of(video)
            new_pub = video.get("status", {}).get("publishAt")
            change_history.record_event(
                vid, title, "cancel_schedule" if action == "cancel" else "schedule",
                prev_status, new_status, prev_pub, new_pub,
                verified=verified, success=True, error=None,
            )
            ok += 1
        except Exception as exc:
            err = str(exc)
            failed.append(f"{vid}: {err}")
            change_history.record_event(
                vid, title, "cancel_schedule" if action == "cancel" else "schedule",
                prev_status, prev_status, prev_pub, prev_pub,
                verified=False, success=False, error=err,
            )
            if "quota" in err.lower():
                break
    return ok, failed, verified_count


def build(prefs, videos, taken):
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
        when = parse_iso_local(stamp)
        if not when:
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
