"""Persistent per-video and global change history for AI Scheduler."""
import json
from datetime import datetime, timezone
from pathlib import Path

HISTORY_FILE = Path(__file__).resolve().parent.parent / "scheduler_history.json"


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def load_history():
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("events", [])
            data.setdefault("by_video", {})
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"events": [], "by_video": {}}


def save_history(data):
    try:
        HISTORY_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def record_event(
    video_id,
    video_title,
    operation,
    prev_status=None,
    new_status=None,
    prev_publish_at=None,
    new_publish_at=None,
    verified=False,
    success=False,
    error=None,
):
    data = load_history()
    event = {
        "id": f"evt_{int(datetime.now(timezone.utc).timestamp() * 1000)}_{video_id}",
        "timestamp": _now_iso(),
        "video_id": video_id,
        "video_title": video_title or "",
        "operation": operation,
        "prev_status": prev_status,
        "new_status": new_status,
        "prev_publish_at": prev_publish_at,
        "new_publish_at": new_publish_at,
        "verified": bool(verified),
        "success": bool(success),
        "error": error,
    }
    data["events"].insert(0, event)
    data["events"] = data["events"][:500]

    by_vid = data["by_video"].setdefault(video_id, [])
    by_vid.insert(0, event)
    data["by_video"][video_id] = by_vid[:100]

    save_history(data)
    return event


def get_video_history(video_id):
    data = load_history()
    return list(data.get("by_video", {}).get(video_id, []))


def get_all_history(limit=100):
    data = load_history()
    return list(data.get("events", []))[:limit]
