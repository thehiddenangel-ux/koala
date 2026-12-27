"""Layout and pages only. Actions live in app.py."""
import customtkinter as ctk

from . import ai_service, arrange, dashboard, schedule_ui

BURGUNDY, BROWN, OLIVE, DARK = "#4A1022", "#4E2A1C", "#33321C", "#1D0F10"
TEXT, MUTED = "#F3ECE6", "#B5A79E"
SURFACE, SIDE = "#2A1718", "#231214"
ICONS = ("⌂", "▦", "◷", "☰", "✎", "⚙")
PAGES = ("Dashboard", "Video Manager", "AI Scheduler", "Sequence Organizer",
         "Bulk Editor", "Settings")


def font(size, bold=False):
    return ("Segoe UI", size, "bold" if bold else "normal")


class Layout:
    def button(self, parent, text, command, primary=False):
        return ctk.CTkButton(parent, text=text, command=command, width=90, height=34,
                             corner_radius=8, font=font(13), text_color=TEXT,
                             fg_color=BURGUNDY if primary else OLIVE, hover_color=BROWN)

    def label(self, parent, text, size=13, muted=False, bold=False):
        return ctk.CTkLabel(parent, text=text, font=font(size, bold), justify="left",
                            anchor="w", text_color=MUTED if muted else TEXT)

    def card_box(self, parent, title):
        box = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=14, border_width=1,
                           border_color=OLIVE)
        self.label(box, title, 15, bold=True).pack(fill="x", padx=18, pady=(14, 6))
        return box

    def build_layout(self):
        side = ctk.CTkFrame(self, fg_color=SIDE, corner_radius=0, width=230)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=16, pady=(20, 14))
        ctk.CTkLabel(brand, text="K", width=38, height=38, corner_radius=10, fg_color=BURGUNDY,
                     text_color=TEXT, font=font(20, True)).pack(side="left")
        self.label(brand, "  Kowala", 20, bold=True).pack(side="left")
        self.nav = {}
        for name, icon in zip(PAGES, ICONS):
            group = {"Dashboard": "MAIN MENU", "AI Scheduler": "TOOLS", "Settings": "ACCOUNT"}.get(name)
            if group:
                self.label(side, group, 11, muted=True, bold=True).pack(fill="x", padx=22, pady=(14, 2))
            item = ctk.CTkButton(side, text=f"{icon}   {name}", anchor="w", height=40,
                                 corner_radius=10, font=font(14), fg_color="transparent",
                                 hover_color=BROWN, text_color=TEXT, border_color=BROWN,
                                 command=lambda n=name: self.go(n))
            item.pack(fill="x", padx=12, pady=2)
            self.nav[name] = item
        chip = ctk.CTkFrame(side, fg_color=SURFACE, corner_radius=12)
        chip.pack(side="bottom", fill="x", padx=12, pady=16)
        self.channel = self.label(chip, "No channel", 13, bold=True)
        self.channel.pack(fill="x", padx=12, pady=(10, 4))
        self.button(chip, "Connect / refresh", self.refresh).pack(fill="x", padx=12, pady=(0, 12))

        main = ctk.CTkFrame(self, fg_color=DARK)
        main.pack(side="left", fill="both", expand=True, padx=24, pady=16)
        self.heading = self.label(main, "", 24, bold=True)
        self.heading.pack(fill="x")
        self.info = self.label(main, "Not connected", muted=True)
        self.info.pack(fill="x")
        self.progress = ctk.CTkProgressBar(main, height=3, mode="indeterminate",
                                           fg_color=DARK, progress_color=DARK)
        self.progress.pack(fill="x", pady=(4, 10))
        holder = ctk.CTkFrame(main, fg_color=DARK)
        holder.pack(fill="both", expand=True)
        holder.grid_rowconfigure(0, weight=1)
        holder.grid_columnconfigure(0, weight=1)
        self.pages = {}
        for name in PAGES:
            self.pages[name] = ctk.CTkFrame(holder, fg_color=DARK)
            self.pages[name].grid(row=0, column=0, sticky="nsew")
        self.notice = ctk.CTkLabel(self, text="", fg_color=OLIVE, corner_radius=10,
                                   text_color=TEXT, font=font(13), height=38)
        self.build_videos()
        self.build_bulk()
        self.go("Dashboard")

    def toast(self, message):
        self.activity.insert(0, message)
        self.notice.configure(text=f"  ✓  {message}  ")
        self.notice.place(relx=0.98, rely=0.97, anchor="se")
        self.notice.lift()
        self.after(4000, self.notice.place_forget)

    def clear(self, frame):
        for child in frame.winfo_children():
            child.destroy()

    def empty(self, parent, title, text, action=None):
        box = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=14, border_width=1,
                           border_color=OLIVE)
        box.pack(pady=60, ipadx=40, ipady=20)
        self.label(box, title, 18, bold=True).pack(padx=20, pady=(20, 4))
        self.label(box, text, muted=True).pack(padx=20)
        if action:
            self.button(box, action[0], action[1], True).pack(pady=14)

    def go(self, name):
        self.heading.configure(text=name)
        for key, item in self.nav.items():
            item.configure(fg_color=BURGUNDY if key == name else "transparent",
                           border_width=1 if key == name else 0)
        page = self.pages[name]
        if name == "Dashboard":
            self.draw_dashboard(page)
        elif name == "Settings":
            self.draw_settings(page)
        elif name == "Bulk Editor":
            self.picked.configure(text=f"{len(self.selected)} video(s) selected in Video Manager.")
        elif name in ("AI Scheduler", "Sequence Organizer"):
            if name == "Sequence Organizer" or not self.scheduler_ready:
                self.clear(page)
                if not self.videos:
                    self.empty(page, "Connect your channel", "Your videos are needed here.",
                               ("Connect channel", self.connect))
                elif name == "AI Scheduler":
                    schedule_ui.open_window(self, page)
                    self.scheduler_ready = True
                else:
                    arrange.open_window(self, page)
        page.tkraise()
        self.current = name

    def data_changed(self):
        self.scheduler_ready = False
        self.go(self.current)

    def build_videos(self):
        page = self.pages["Video Manager"]
        bar = ctk.CTkFrame(page, fg_color=DARK)
        bar.pack(fill="x")
        self.search = ctk.CTkEntry(bar, placeholder_text="Search title or video ID",
                                   height=34, fg_color=BROWN, border_width=0)
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", lambda e: self.show(0))
        self.filter = ctk.CTkOptionMenu(
            bar, values=["all", "public", "private", "scheduled", "unlisted"], height=34,
            fg_color=OLIVE, button_color=OLIVE, command=lambda _: self.show(0))
        self.filter.pack(side="left", padx=8)
        for text, command in (("Select all", self.select_all), ("Deselect", self.deselect),
                              ("Refresh", self.refresh)):
            self.button(bar, text, command).pack(side="left", padx=3)
        self.list = ctk.CTkScrollableFrame(page, fg_color=DARK)
        self.list.pack(fill="both", expand=True, pady=8)
        self.list.grid_columnconfigure((0, 1, 2), weight=1, uniform="v")
        nav = ctk.CTkFrame(page, fg_color=DARK)
        nav.pack()
        self.button(nav, "Previous", lambda: self.show(self.page - 1)).pack(side="left")
        self.page_label = ctk.CTkLabel(nav, text="", width=140)
        self.page_label.pack(side="left")
        self.button(nav, "Next", lambda: self.show(self.page + 1)).pack(side="left")

    def build_bulk(self):
        page = self.pages["Bulk Editor"]
        self.picked = self.label(page, "", muted=True)
        self.picked.pack(fill="x", pady=(0, 10))
        for title, text, action, command in (
                ("1. Export", "Selected videos, or all if none are selected.",
                 "Export CSV", lambda: self.export(False)),
                ("Blank template", "An empty CSV with the right columns.",
                 "Save template", lambda: self.export(True)),
                ("2. Import titles", "Preview every change before it is applied.",
                 "Import CSV", self.import_csv),
                ("Thumbnails", "Match filenames to videos, review, then upload.",
                 "Open organizer", lambda: self.go("Sequence Organizer"))):
            box = self.card_box(page, title)
            box.pack(fill="x", pady=6)
            self.label(box, text, muted=True).pack(side="left", padx=18, pady=(0, 14))
            self.button(box, action, command, True).pack(side="right", padx=18, pady=(0, 14))

        self.label(page, "Coming soon: bulk description and tag updates.", muted=True).pack(
            fill="x", pady=10)

    def draw_dashboard(self, page):
        self.clear(page)
        if not self.videos:
            return self.empty(page, "No videos loaded",
                              "Connect your YouTube channel to see your dashboard.",
                              ("Connect channel", self.connect))
        dashboard.draw(self, page)

    def draw_settings(self, page, tab=None):
        self.clear(page)
        self.tab = tab or getattr(self, "tab", "YouTube")
        tabs = ctk.CTkSegmentedButton(
            page, values=["YouTube", "Gemini AI", "Preferences"], height=36, font=font(13),
            fg_color=SIDE, unselected_color=SIDE, selected_color=BURGUNDY,
            selected_hover_color=BROWN, command=lambda t: self.draw_settings(page, t))
        tabs.set(self.tab)
        tabs.pack(anchor="w", pady=(0, 12))
        key, model = ai_service.settings()
        title, text, actions = {
            "YouTube": ("YouTube account", "Connected" if self.yt.api else "Not connected",
                        (("Connect", self.connect), ("Disconnect", self.disconnect))),
            "Gemini AI": ("Gemini AI", f"API key: {'saved' if key else 'not set'}\nModel: {model}",
                          (("Edit and test", self.gemini_settings),)),
            "Preferences": ("Time zone and scheduling",
                            "Times use this computer's time zone.\n"
                            "Set publishing preferences by chatting in AI Scheduler.",
                            (("Open AI Scheduler", lambda: self.go("AI Scheduler")),)),
        }[self.tab]
        box = self.card_box(page, title)
        box.pack(fill="x")
        self.label(box, text, muted=True).pack(fill="x", padx=18, pady=(0, 12))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(anchor="e", padx=14, pady=(0, 14))
        for i, (name, command) in enumerate(actions):
            self.button(row, name, command, i == 0).pack(side="left", padx=4)
