import logging
from tkinter import messagebox

import customtkinter as ctk

from . import scheduler


def open_window(app):
    if not app.videos:
        return messagebox.showinfo("Kowala", "Connect your channel first.")
    history = []
    window = app.popup("Scheduler")
    window.geometry("800x680")
    chat = ctk.CTkTextbox(window, height=200, wrap="word")
    chat.pack(fill="x", padx=12, pady=8)
    chat.insert("end", "Tell me how you want to publish, or edit the lines below by hand.\n")
    entry = ctk.CTkEntry(window, placeholder_text="Message to the AI, then press Enter")
    entry.pack(fill="x", padx=12)
    ctk.CTkLabel(window, text="video ID | YYYY-MM-DD HH:MM (your computer's time) | title.  "
                              "Empty time = no change. - = cancel schedule.").pack(pady=4)
    editor = ctk.CTkTextbox(window, wrap="none")
    editor.pack(fill="both", expand=True, padx=12)

    def targets():
        private = [v for v in app.videos if v["status"]["privacyStatus"] == "private"]
        chosen = [v for v in private if v["id"] in app.selected]
        return chosen or [v for v in private if not v["status"].get("publishAt")]

    def taken(moving):
        ids = {v["id"] for v in moving}
        return [scheduler.local(v["status"]["publishAt"]) for v in app.videos
                if v["status"].get("publishAt") and v["id"] not in ids]

    def fill(rows):
        editor.delete("1.0", "end")
        for v, when in rows:
            stamp = when.strftime(scheduler.FORMAT) if when else ""
            editor.insert("end", f"{v['id']} | {stamp} | {v['snippet']['title']}\n")

    def current(videos):
        return [(v, scheduler.local(v["status"]["publishAt"]) if v["status"].get("publishAt")
                 else None) for v in videos]

    def send(_):
        text = entry.get().strip()
        if not text or app.busy:
            return
        entry.delete(0, "end")
        history.append({"user": text})
        chat.insert("end", f"\nYou: {text}\n")

        def done(reply):
            history.append({"assistant": reply})
            if chat.winfo_exists():
                chat.insert("end", f"AI: {reply}\n")
                chat.see("end")

        app.run("Asking Gemini...", lambda: scheduler.chat(list(history)), done)

    def propose():
        prefs = scheduler.load_prefs()
        if not prefs:
            return messagebox.showinfo("Kowala", "Answer the AI's questions first.", parent=window)
        videos = targets()
        try:
            plan, left = scheduler.build(prefs, videos, taken(videos))
        except (KeyError, ValueError, TypeError) as e:
            return messagebox.showerror("Kowala", f"Preferences are incomplete: {e}", parent=window)
        fill(plan + [(v, None) for v in left])
        if left:
            messagebox.showwarning("Kowala", f"{len(left)} video(s) did not fit.", parent=window)

    def scheduled():
        rows = current([v for v in app.videos if v["status"].get("publishAt")])
        fill(sorted(rows, key=lambda r: r[1]))

    def apply():
        if app.busy:
            return
        listed = {line.split("|")[0].strip() for line in editor.get("1.0", "end").splitlines()}
        private = [v for v in app.videos if v["status"]["privacyStatus"] == "private"]
        moving = [v for v in private if v["id"] in listed]
        changes, errors = scheduler.parse(editor.get("1.0", "end"), private, taken(moving),
                                          scheduler.load_prefs())
        if errors or not changes:
            return messagebox.showerror("Kowala", "\n".join(errors[:12]) or "Nothing to change.",
                                        parent=window)
        review = app.popup("Final review")
        review.geometry("700x450")
        box = ctk.CTkTextbox(review, wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        for v, when in changes:
            new = when.strftime(scheduler.FORMAT) if when else "CANCEL schedule (stays private)"
            box.insert("end", f"{v['snippet']['title']} ({v['id']})\n  New: {new}\n\n")
        box.insert("end", "Schedule only videos that have never been published.")
        box.configure(state="disabled")

        def work():
            ok, failed = 0, []
            for v, when in changes:
                try:
                    status = app.yt.set_schedule(v["id"], scheduler.to_utc(when) if when else None)
                    v["status"].pop("publishAt", None)
                    v["status"].update(status)
                    ok += 1
                except Exception as e:
                    logging.exception("Schedule failed")
                    failed.append(f"{v['id']}: {e}")
                    if "quota" in str(e).lower():
                        break
            return ok, failed

        def approve():
            if app.busy:
                return
            review.destroy()
            window.destroy()
            app.run("Scheduling...", work, app.report)

        app.button(review, "Approve and apply", approve).pack(pady=(0, 12))

    bar = ctk.CTkFrame(window, fg_color="transparent")
    bar.pack(pady=8)
    for text, command in (("Propose", propose), ("Show scheduled", scheduled),
                          ("Review", apply)):
        app.button(bar, text, command).pack(side="left", padx=6)
    entry.bind("<Return>", send)
    fill(current(targets()))
