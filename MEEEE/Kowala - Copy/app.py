import io
import logging
import queue
import threading
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from . import ai_service, arrange, csv_tools, schedule_ui

from .youtube_service import YouTube

BURGUNDY, BROWN, OLIVE, DARK = "#421220", "#472F26", "#43473D", "#211B19"
PER_PAGE = 25


def status_of(v):
    s = v["status"]
    if s["privacyStatus"] == "private" and s.get("publishAt"):
        return "scheduled"
    return s["privacyStatus"]


class Kowala(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=DARK)
        ctk.set_appearance_mode("dark")
        self.title("Kowala")
        self.geometry("1100x700")
        self.yt, self.videos, self.page = YouTube(), [], 0
        self.jobs, self.busy, self.images = queue.Queue(), False, {}
        self.selected = set()

        side = ctk.CTkFrame(self, fg_color=BURGUNDY, corner_radius=0, width=200)
        side.pack(side="left", fill="y")
        ctk.CTkLabel(side, text="Kowala", font=("Segoe UI", 28, "bold")).pack(padx=40, pady=24)
        for text, cmd in (("Connect channel", self.connect), ("Refresh", self.refresh),
                          ("Disconnect", self.disconnect),
                          ("Select all shown", self.select_all), ("Deselect all", self.deselect),
                          ("Export CSV", lambda: self.export(False)),
                          ("CSV template", lambda: self.export(True)),
                          ("Import titles", self.import_csv),
                          ("Gemini settings", self.gemini_settings),
                          ("Arrange", lambda: arrange.open_window(self)),
                          ("Scheduler", lambda: schedule_ui.open_window(self))):
            self.button(side, text, cmd).pack(padx=16, pady=6, fill="x")

        main = ctk.CTkFrame(self, fg_color=DARK)
        main.pack(side="left", fill="both", expand=True, padx=16, pady=12)
        self.info = ctk.CTkLabel(main, text="Not connected", font=("Segoe UI", 16), anchor="w")
        self.info.pack(fill="x")
        bar = ctk.CTkFrame(main, fg_color=DARK)
        bar.pack(fill="x", pady=8)
        self.search = ctk.CTkEntry(bar, placeholder_text="Search title or video ID")
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", lambda e: self.show(0))
        self.filter = ctk.CTkOptionMenu(
            bar, values=["all", "public", "private", "scheduled", "unlisted"],
            fg_color=OLIVE, button_color=BROWN, command=lambda _: self.show(0))
        self.filter.pack(side="left", padx=8)
        self.list = ctk.CTkScrollableFrame(main, fg_color=DARK)
        self.list.pack(fill="both", expand=True)
        nav = ctk.CTkFrame(main, fg_color=DARK)
        nav.pack(pady=6)
        self.button(nav, "Previous", lambda: self.show(self.page - 1)).pack(side="left")
        self.page_label = ctk.CTkLabel(nav, text="", width=140)
        self.page_label.pack(side="left")
        self.button(nav, "Next", lambda: self.show(self.page + 1)).pack(side="left")
        self.after(100, self.poll)

    def button(self, parent, text, command):
        return ctk.CTkButton(parent, text=text, command=command,
                             fg_color=OLIVE, hover_color=BROWN, corner_radius=10, width=90)

    # Background work: only the main thread touches the window.
    def poll(self):
        while not self.jobs.empty():
            self.jobs.get()()
        self.after(100, self.poll)

    def run(self, message, work, done):
        if self.busy:
            return messagebox.showinfo("Kowala", "Please wait for the current task to finish.")
        self.busy = True
        before = self.info.cget("text")
        self.info.configure(text=message)

        def finish(result, error):
            self.busy = False
            self.info.configure(text=before)
            if error:
                messagebox.showerror("Kowala", f"{error}\n\nDetails are in kowala.log.")
            else:
                done(result)

        def worker():
            try:
                result = work()
                self.jobs.put(lambda: finish(result, None))
            except Exception as e:
                logging.exception("Task failed")
                self.jobs.put(lambda err=e: finish(None, err))

        threading.Thread(target=worker, daemon=True).start()

    def connect(self):
        def work():
            self.yt.connect()
            return self.yt.load()
        self.run("Connecting. Check your web browser...", work, self.loaded)

    def refresh(self):
        if not self.yt.api:
            return self.connect()
        self.run("Loading videos...", self.yt.load, self.loaded)

    def loaded(self, result):
        name, self.videos = result
        self.selected.clear()
        count = [status_of(v) for v in self.videos]
        self.info.configure(text=f"{name}  |  {len(count)} videos  |  " + "  ".join(
            f"{k}: {count.count(k)}" for k in ("public", "private", "scheduled", "unlisted")))
        self.show(0)

    def disconnect(self):
        if self.busy or not messagebox.askyesno("Kowala", "Disconnect this channel?"):
            return
        self.yt.disconnect()
        self.videos = []
        self.selected.clear()
        self.info.configure(text="Not connected")
        self.show(0)

    def show(self, page):
        term, kind = self.search.get().lower(), self.filter.get()
        found = [v for v in self.videos
                 if (term in v["snippet"]["title"].lower() or term in v["id"].lower())
                 and kind in ("all", status_of(v))]
        self.found = found
        pages = max(1, (len(found) + PER_PAGE - 1) // PER_PAGE)
        self.page = min(max(page, 0), pages - 1)
        self.page_label.configure(text=f"Page {self.page + 1} of {pages}")
        for widget in self.list.winfo_children():
            widget.destroy()
        for v in found[self.page * PER_PAGE:(self.page + 1) * PER_PAGE]:
            self.card(v)
        self.list._parent_canvas.yview_moveto(0)

    def card(self, v):
        frame = ctk.CTkFrame(self.list, fg_color=BROWN, corner_radius=12)
        frame.pack(fill="x", pady=4)
        tick = ctk.BooleanVar(value=v["id"] in self.selected)
        ctk.CTkCheckBox(frame, text="", width=24, variable=tick, fg_color=OLIVE,
                        command=lambda: self.selected.add(v["id"]) if tick.get()
                        else self.selected.discard(v["id"])).pack(side="left", padx=(8, 0))
        thumb = ctk.CTkLabel(frame, text="...", width=128, height=72)
        thumb.pack(side="left", padx=8, pady=8)
        self.thumbnail(v, thumb)
        self.button(frame, "Edit title", lambda: self.edit(v)).pack(side="right", padx=8)
        self.button(frame, "Thumbnail", lambda: self.upload(v)).pack(side="right", padx=(0, 8))
        self.button(frame, "AI titles", lambda: self.ai_titles(v)).pack(side="right", padx=(0, 8))
        self.button(frame, "Open", lambda: webbrowser.open(
            f"https://youtu.be/{v['id']}")).pack(side="right")
        date = v["status"].get("publishAt") or v["snippet"]["publishedAt"]
        length = v["contentDetails"].get("duration", "").replace("PT", "").lower()
        ctk.CTkLabel(frame, justify="left", anchor="w", wraplength=420,
                     text=f"{v['snippet']['title']}\n{status_of(v)} | {date[:16].replace('T', ' ')} UTC"
                          f" | {length} | {v['id']}").pack(side="left", fill="x", expand=True)

    def thumbnail(self, v, label):
        def put(image):
            self.images[v["id"]] = image
            if label.winfo_exists():
                label.configure(image=image, text="")

        if v["id"] in self.images:
            return put(self.images[v["id"]])

        def worker():
            try:
                url = v["snippet"]["thumbnails"]["medium"]["url"]
                with urllib.request.urlopen(url, timeout=10) as r:
                    img = Image.open(io.BytesIO(r.read()))
                    img.load()
                self.jobs.put(lambda: put(ctk.CTkImage(img, size=(128, 72))))
            except Exception:
                logging.warning("No thumbnail for %s", v["id"])

        threading.Thread(target=worker, daemon=True).start()

    def edit(self, v):
        old = v["snippet"]["title"]
        dialog = ctk.CTkInputDialog(title="Edit title", text=f"Current title:\n{old}\n\nNew title:")
        self.save_title(v, (dialog.get_input() or "").strip())

    def save_title(self, v, new):
        old = v["snippet"]["title"]
        if not new or new == old:
            return
        if len(new) > 100 or "<" in new or ">" in new:
            return messagebox.showerror("Kowala", "Use up to 100 characters, without < or >.")
        if not messagebox.askyesno("Confirm change", f"Video: {v['id']}\n\nOld: {old}\n\nNew: {new}"):
            return

        def done(snippet):
            v["snippet"].update(snippet)
            self.show(self.page)
            messagebox.showinfo("Kowala", "YouTube confirmed the new title.")

        self.run("Saving title...", lambda: self.yt.set_title(v["id"], new), done)

    def select_all(self):
        self.selected.update(v["id"] for v in getattr(self, "found", []))
        self.show(self.page)

    def deselect(self):
        self.selected.clear()
        self.show(self.page)

    def export(self, template):
        chosen = [v for v in self.videos if v["id"] in self.selected] or self.videos
        if not template and not chosen:
            return messagebox.showinfo("Kowala", "Connect your channel first.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            csv_tools.export(path, [] if template else chosen)
            messagebox.showinfo("Kowala", f"Saved {path}")
        except OSError as e:
            messagebox.showerror("Kowala", f"Could not save. Close the file in Excel.\n{e}")

    def import_csv(self):
        if not self.videos:
            return messagebox.showinfo("Kowala", "Connect your channel first.")
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            changes, problems = csv_tools.read_changes(path, self.videos)
        except Exception as e:
            return messagebox.showerror("Kowala", f"Cannot read CSV. Save it as CSV UTF-8.\n{e}")
        window = ctk.CTkToplevel(self, fg_color=DARK)
        window.title("Preview changes")
        window.geometry("720x500")
        box = ctk.CTkTextbox(window, fg_color=BROWN, wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        lines = [f"{len(changes)} title(s) will change. {len(problems)} row(s) skipped.", *problems]
        lines += [f"\n{v['id']}\n  Old: {v['snippet']['title']}\n  New: {t}" for v, t in changes]
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

        def apply():
            if self.busy:
                return messagebox.showinfo("Kowala", "Please wait.", parent=window)
            if messagebox.askyesno("Confirm", f"Change {len(changes)} title(s) on YouTube?", parent=window):
                window.destroy()
                self.run("Updating titles...", lambda: self.apply_titles(changes), self.report)

        if changes:
            self.button(window, "Apply changes", apply).pack(pady=(0, 12))
        window.after(100, window.grab_set)

    def apply_titles(self, changes):
        ok, failed = 0, []
        for v, title in changes:
            try:
                v["snippet"].update(self.yt.set_title(v["id"], title))
                ok += 1
            except Exception as e:
                logging.exception("Title update failed")
                failed.append(f"{v['id']}: {e}")
                if "quota" in str(e).lower():
                    failed.append("Stopped: YouTube quota reached.")
                    break
        return ok, failed

    def report(self, result):
        ok, failed = result
        self.show(self.page)
        messagebox.showinfo("Kowala", f"YouTube confirmed {ok} change(s).\n" + "\n".join(failed[:10]))

    def upload(self, v):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.jpg *.jpeg *.png")])
        if not path:
            return
        try:
            with Image.open(path) as img:
                img.load()
                kind, (width, height), picture = img.format, img.size, img.copy()
            if kind not in ("JPEG", "PNG") or width < 640:
                raise ValueError("Use a JPG or PNG at least 640 pixels wide (1280x720 is best).")
            if Path(path).stat().st_size > 2 * 1024 * 1024:
                raise ValueError("The file must be 2 MB or smaller.")
        except Exception as e:
            return messagebox.showerror("Kowala", str(e))
        window = ctk.CTkToplevel(self, fg_color=DARK)
        window.title("Preview thumbnail")
        scale = min(480 / width, 270 / height)
        preview = ctk.CTkImage(picture, size=(int(width * scale), int(height * scale)))
        ctk.CTkLabel(window, image=preview, text="").pack(padx=16, pady=16)
        ctk.CTkLabel(window, text=v["snippet"]["title"], wraplength=480).pack(padx=16)

        def done(_):
            self.images.pop(v["id"], None)
            messagebox.showinfo("Kowala", "YouTube accepted the thumbnail. It may take a few minutes to show.")

        def apply():
            if self.busy:
                return messagebox.showinfo("Kowala", "Please wait.", parent=window)
            window.destroy()
            self.run("Uploading thumbnail...", lambda: self.yt.set_thumbnail(v["id"], path), done)

        self.button(window, "Apply to this video", apply).pack(pady=12)
        window.after(100, window.grab_set)

    def popup(self, title):
        window = ctk.CTkToplevel(self, fg_color=DARK)
        window.title(title)
        window.after(100, window.grab_set)
        return window

    def field(self, window, hint, **options):
        entry = ctk.CTkEntry(window, width=480, placeholder_text=hint, **options)
        entry.pack(padx=16, pady=6)
        return entry

    def gemini_settings(self):
        window = self.popup("Gemini settings")
        saved, model = ai_service.settings()
        ctk.CTkLabel(window, text="A key is saved. Leave blank to keep it." if saved
                     else "Paste your Gemini API key.").pack(padx=16, pady=8)
        key = self.field(window, "API key", show="*")
        name = self.field(window, "Model")
        name.insert(0, model)

        def save():
            if self.busy:
                return
            ai_service.save(key.get().strip(), name.get().strip())
            window.destroy()
            self.run("Testing Gemini...", ai_service.test,
                     lambda _: messagebox.showinfo("Kowala", "Gemini connection works."))

        self.button(window, "Save and test", save).pack(pady=12)

    def ai_titles(self, v):
        window = self.popup("AI titles")
        ctk.CTkLabel(window, text=v["snippet"]["title"], wraplength=480).pack(padx=16, pady=8)
        notes = self.field(window, "Optional: topic, keywords, tone, language")

        def show(titles):
            results = self.popup("Choose a title (you can edit it)")
            for title in titles:
                row = ctk.CTkFrame(results, fg_color=BROWN)
                row.pack(padx=12, pady=4, fill="x")
                entry = ctk.CTkEntry(row, width=480)
                entry.insert(0, title)
                entry.pack(side="left", padx=8, pady=8)

                def use(e=entry):
                    new = e.get().strip()
                    results.destroy()
                    self.save_title(v, new)

                self.button(row, "Use", use).pack(side="right", padx=8)

        def generate():
            if self.busy:
                return
            text = notes.get()
            window.destroy()
            self.run("Asking Gemini...", lambda: ai_service.suggest_titles(
                v["snippet"]["title"], v["snippet"].get("description", ""), text), show)

        self.button(window, "Generate", generate).pack(pady=12)
