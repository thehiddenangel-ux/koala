import csv
from dataclasses import dataclass, field

COLUMNS = ["video_id", "current_title", "new_title"]


@dataclass
class ImportReport:
    changes: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    unchanged: int = 0
    reasons: dict = field(default_factory=lambda: {
        "missing_id": 0,
        "unknown_id": 0,
        "duplicate_id": 0,
        "empty_title": 0,
        "invalid_title": 0,
        "unchanged": 0,
    })

    def summary(self):
        if self.changes:
            return f"{len(self.changes)} title(s) will change; {len(self.problems)} row(s) skipped."
        parts = [f"{k}: {v}" for k, v in self.reasons.items() if v]
        detail = f" ({', '.join(parts)})" if parts else ""
        return f"0 titles will change; {len(self.problems)} row(s) skipped{detail}."


def export(path, videos):
    """Write videos to CSV. With no videos, this is a blank template."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for v in videos:
            w.writerow([v["id"], v["snippet"]["title"], ""])


def read_report(path, videos):
    known = {v["id"]: v for v in videos}
    report = ImportReport()
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        if not {"video_id", "new_title"} <= fields:
            raise ValueError("CSV must contain 'video_id' and 'new_title' columns.")
        rows = list(reader)

    counts = {}
    for row in rows:
        vid = (row.get("video_id") or "").strip()
        if vid:
            counts[vid] = counts.get(vid, 0) + 1

    for number, row in enumerate(rows, start=2):
        vid = (row.get("video_id") or "").strip()
        title = (row.get("new_title") or "").strip()
        if not vid:
            report.reasons["missing_id"] += 1
            report.problems.append(f"Row {number}: missing video_id")
        elif vid not in known:
            report.reasons["unknown_id"] += 1
            report.problems.append(f"Row {number}: video_id '{vid}' not in loaded channel")
        elif counts.get(vid, 0) > 1:
            report.reasons["duplicate_id"] += 1
            report.problems.append(f"Row {number}: duplicate video_id '{vid}' (skipped)")
        elif not title:
            report.reasons["empty_title"] += 1
            report.problems.append(f"Row {number}: empty new_title for '{vid}'")
        elif len(title) > 100 or "<" in title or ">" in title:
            report.reasons["invalid_title"] += 1
            report.problems.append(f"Row {number}: title >100 chars or contains < / >")
        elif title == known[vid]["snippet"]["title"]:
            report.reasons["unchanged"] += 1
            report.unchanged += 1
        else:
            report.changes.append((known[vid], title))
    return report


def read_changes(path, videos):
    report = read_report(path, videos)
    return report.changes, report.problems
