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

from . import ai_service, csv_tools

from .ui import Layout
from .youtube_service import YouTube

BURGUNDY, BROWN, OLIVE, DARK = "#4A1022", "#4E2A1C", "#33321C", "#1D0F10"
PER_PAGE = 24


def status_of(v):
    s = v["status"]
    if s["privacyStatus"] == "private" and s.get("publishAt"):
        return "scheduled"
    return s["privacyStatus"]


class Kowala(Layout, ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=DARK)
        self.title("Kowala")
        self.geometry("1280x760")
        self.minsize(1100, 680)
        self.yt, self.videos, self.page = YouTube(), [], 0
        self.jobs, self.busy, self.images = queue.Queue(), False, {}
        self.selected, self.activity, self.scheduler_ready = set(), [], False
        self.current = "Dashboard"
        self.build_layout()
        self.after(100, self.poll)

    state_of = staticmethod(status_of)

    # Background work: only the main thread touches the window.
    def poll(self):
        while not self.jobs.empty():
            self.jobs.get()()
        self.after(100, self.poll)

    def run(self, message, work, done):
        if self.busy:
            return messagebox.showinfo("Kowala", "Please wait for the current task to finish.")
        self.busy = True
        self.progress.configure(progress_color=OLIVE)
        self.progress.start()
        before = self.info.cget("text")
        self.info.configure(text=message)

        def finish(result, error):
            self.busy = False
            self.progress.stop()
            self.progress.configure(progress_color=DARK)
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
        self.channel.configure(text=name[:24])
        self.show(0)
        self.data_changed()
        self.toast(f"Loaded {len(self.videos)} videos.")

    def disconnect(self):
        if self.busy or not messagebox.askyesno("Kowala", "Disconnect this channel?"):
            return
        self.yt.disconnect()
        self.channel.configure(text="No channel")
        self.videos = []
        self.selected.clear()
        self.info.configure(text="Not connected")
        self.show(0)
        self.data_changed()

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
        for i, v in enumerate(found[self.page * PER_PAGE:(self.page + 1) * PER_PAGE]):
            self.card(v, i)
        self.list._parent_canvas.yview_moveto(0)

    def card(self, v, index):
        frame = ctk.CTkFrame(self.list, fg_color="#2A1718", corner_radius=14,
                             border_width=1, border_color=OLIVE)
        frame.grid(row=index // 3, column=index % 3, sticky="nsew", padx=5, pady=5)
        thumb = ctk.CTkLabel(frame, text="No preview", width=272, height=153,
                             fg_color=DARK, corner_radius=8)
        thumb.pack(padx=10, pady=(10, 6))
        self.thumbnail(v, thumb)
        title = v["snippet"]["title"]
        ctk.CTkLabel(frame, text=title[:62] + ("..." if len(title) > 62 else ""), height=40,
                     wraplength=270, justify="left", anchor="nw",
                     font=("Segoe UI", 13, "bold")).pack(fill="x", padx=12)
        date = v["status"].get("publishAt") or v["snippet"]["publishedAt"]
        length = v["contentDetails"].get("duration", "").replace("PT", "").lower()
        meta = ctk.CTkFrame(frame, fg_color="transparent")
        meta.pack(fill="x", padx=12)
        tick = ctk.BooleanVar(value=v["id"] in self.selected)
        ctk.CTkCheckBox(meta, text="", width=24, variable=tick, fg_color=BURGUNDY,
                        command=lambda: self.selected.add(v["id"]) if tick.get()
                        else self.selected.discard(v["id"])).pack(side="right")
        ctk.CTkLabel(meta, text=f"{status_of(v).title()}  •  {date[:10]}  •  {length}",
                     text_color="#B5A79E", font=("Segoe UI", 11)).pack(side="left")
        bar = ctk.CTkFrame(frame, fg_color="transparent")
        bar.pack(pady=(4, 10))
        for text, command in (("Edit", lambda: self.edit(v)), ("AI title", lambda: self.ai_titles(v)),
                              ("Image", lambda: self.upload(v)),
                              ("Open", lambda: webbrowser.open(f"https://youtu.be/{v['id']}"))):
            button = self.button(bar, text, command)
            button.configure(width=62, height=28)
            button.pack(side="left", padx=2)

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
                self.jobs.put(lambda: put(ctk.CTkImage(img, size=(272, 153))))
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
            self.toast("YouTube confirmed the new title.")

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
