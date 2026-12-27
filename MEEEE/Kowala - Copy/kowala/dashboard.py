"""Dashboard page and small thumbnails."""
import io
import threading
import tkinter as tk
import urllib.request

import customtkinter as ctk
from PIL import Image

CARD, LINE, TEXT, MUTED = "#2A1718", "#4A2A2C", "#F6E9D8", "#C0A99C"
WINE, OLIVE, RUST = "#4A1022", "#33321C", "#4E2A1C"
SERIF = "Georgia"


def thumb(app, v, label, size=(92, 52)):
    cache = app.__dict__.setdefault("small_thumbs", {})

    def put(img):
        cache[v["id"]] = img
        if label.winfo_exists():
            label.configure(image=ctk.CTkImage(img, size=size), text="")

    if v["id"] in cache:
        return put(cache[v["id"]])

    def worker():
        try:
            with urllib.request.urlopen(v["snippet"]["thumbnails"]["medium"]["url"], timeout=10) as r:
                img = Image.open(io.BytesIO(r.read()))
                img.load()
            app.jobs.put(lambda: put(img))
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def text(parent, value, size=13, color=TEXT, **kw):
    return ctk.CTkLabel(parent, text=value, text_color=color, anchor="w", justify="left",
                        font=(SERIF, size), **kw)


def box(parent, title=None, color=CARD):
    frame = ctk.CTkFrame(parent, fg_color=color, corner_radius=14, border_width=1, border_color=LINE)
    if title:
        text(frame, title, 17).pack(fill="x", padx=18, pady=(12, 6))
    return frame


def short(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.1f}K" if n >= 1e3 else str(n)


def draw(app, page):
    body = ctk.CTkScrollableFrame(page, fg_color="transparent")
    body.pack(fill="both", expand=True)
    text(body, "Assalamu Alaikum!", 32).pack(fill="x")
    text(body, "May Allah accept your efforts.", 15, MUTED).pack(fill="x", pady=(0, 12))

    states = [app.state_of(v) for v in app.videos]
    total = len(states)
    views = sum(int(v.get("statistics", {}).get("viewCount", 0)) for v in app.videos)
    row = ctk.CTkFrame(body, fg_color="transparent")
    row.pack(fill="x")
    for i, (name, value, color) in enumerate((
            ("▶  Total videos", total, WINE), ("▦  Scheduled", states.count("scheduled"), OLIVE),
            ("◷  Private", states.count("private"), RUST), ("◉  Total views", short(views), OLIVE))):
        row.grid_columnconfigure(i, weight=1, uniform="s")
        card = box(row, color=color)
        card.grid(row=0, column=i, sticky="nsew", padx=4)
        text(card, str(value), 30).pack(fill="x", padx=18, pady=(14, 0))
        text(card, name, 13).pack(fill="x", padx=18, pady=(0, 14))

    mid = ctk.CTkFrame(body, fg_color="transparent")
    mid.pack(fill="x", pady=8)
    mid.grid_columnconfigure(0, weight=2)
    mid.grid_columnconfigure(1, weight=1)
    over = box(mid, "Your content overview")
    over.grid(row=0, column=0, sticky="nsew", padx=4)
    inner = ctk.CTkFrame(over, fg_color="transparent")
    inner.pack(fill="x", padx=18, pady=(0, 12))
    scale = ctk.ScalingTracker.get_widget_scaling(app)
    s = int(130 * scale)
    ring = tk.Canvas(inner, width=s, height=s, bg=CARD, highlightthickness=0)
    ring.pack(side="left")
    parts = (("Public", "public", "#8E1F3D"), ("Scheduled", "scheduled", "#7D8250"),
             ("Private", "private", "#9A5134"), ("Unlisted", "unlisted", "#8C8580"))
    pad, start = int(12 * scale), 90
    for _, key, color in parts:
        extent = -min(359.9, 360 * states.count(key) / max(total, 1))
        if extent:
            ring.create_arc(pad, pad, s - pad, s - pad, start=start, extent=extent,
                            style="arc", outline=color, width=int(18 * scale))
            start += extent
    ring.create_text(s / 2, s / 2, fill=TEXT, font=(SERIF, 14), justify="center",
                     text=f"{round(100 * states.count('public') / max(total, 1))}%\npublic")
    legend = ctk.CTkFrame(inner, fg_color="transparent")
    legend.pack(side="left", padx=24)
    for name, key, color in parts:
        text(legend, f"●  {name}:  {states.count(key)}", color=TEXT).pack(fill="x")

    quick = box(mid, "Quick actions")
    quick.grid(row=0, column=1, sticky="nsew", padx=4)
    grid = ctk.CTkFrame(quick, fg_color="transparent")
    grid.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    for i, (name, target, color) in enumerate((
            ("Open\nScheduler", "AI Scheduler", WINE), ("Get AI\ntitles", "Video Manager", OLIVE),
            ("Manage\nvideos", "Video Manager", RUST), ("Bulk\neditor", "Bulk Editor", OLIVE))):
        grid.grid_columnconfigure(i % 2, weight=1)
        ctk.CTkButton(grid, text=name, width=90, height=56, fg_color=color, hover_color=LINE,
                      text_color=TEXT, font=(SERIF, 13), command=lambda t=target: app.go(t)
                      ).grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)

    up = box(body, "Upcoming uploads")
    up.pack(fill="x", padx=4)
    upcoming = sorted((v for v in app.videos if app.state_of(v) == "scheduled"),
                      key=lambda v: v["status"]["publishAt"])[:3]
    for v in upcoming:
        line = ctk.CTkFrame(up, fg_color="transparent")
        line.pack(fill="x", padx=18, pady=4)
        pic = ctk.CTkLabel(line, text="", width=92, height=52, fg_color=WINE, corner_radius=6)
        pic.pack(side="left")
        thumb(app, v, pic)
        when = scheduler.local(v["status"]["publishAt"]).strftime("%b %d, %Y  •  %I:%M %p")
        text(line, f"{v['snippet']['title'][:70]}\n{when}").pack(side="left", padx=12)
        ctk.CTkLabel(line, text="Scheduled", fg_color=OLIVE, corner_radius=12,
                     text_color=TEXT, width=90).pack(side="right")
    if not upcoming:
        text(up, "Nothing scheduled yet. Open the AI Scheduler to plan uploads.",
             color=MUTED).pack(fill="x", padx=18, pady=(0, 12))

    recent = box(body, "Recent activity")
    recent.pack(fill="x", padx=4, pady=8)
    text(recent, "\n".join(app.activity[:4]) or "Nothing yet this session.",
         color=MUTED).pack(fill="x", padx=18, pady=(0, 12))


from . import scheduler  # noqa: E402
