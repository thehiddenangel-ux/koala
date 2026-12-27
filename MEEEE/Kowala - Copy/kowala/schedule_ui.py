"""Kowala AI Scheduler Workspace — responsive layout, formatted AI bubbles, grounded library & history."""
import io
import logging
import re
import threading
import tkinter as tk
import urllib.request
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

from . import change_history, dashboard, scheduler

BG_DARK = "#1D0F10"
PANEL_BG = "#2A1718"
CHAT_BG = "#231214"
BURGUNDY = "#4A1022"
ESPRESSO = "#4E2A1C"
OLIVE = "#33321C"
TEXT = "#F5EEE9"
MUTED = "#B8AAA2"


def open_window(app, window):
    if not app.videos:
        return messagebox.showinfo("Kowala", "Connect your channel first.")

    for child in window.winfo_children():
        child.destroy()

    by_id = {v["id"]: v for v in app.videos}
    selected_ids = list(dict.fromkeys(vid for vid in (app.selected or set()) if vid in by_id))
    history = []
    proposals = []
    thumb_cache = {}
    rendered_labels = []
    rendered_texts = []

    window.grid_columnconfigure(0, weight=0, minsize=270)
    window.grid_columnconfigure(1, weight=1, minsize=360)
    window.grid_rowconfigure(0, weight=1)

    def copy_text(value, label="Copied"):
        if not value:
            return
        window.clipboard_clear()
        window.clipboard_append(value)
        if hasattr(app, "toast"):
            app.toast(label)

    def open_history_popup(video_id=None, video_title=None):
        popup = ctk.CTkToplevel(window, fg_color=BG_DARK)
        popup.title(f"History — {video_title}" if video_id else "AI Scheduler Activity History")
        popup.geometry("680x480")
        popup.after(80, popup.grab_set)

        events = (
            change_history.get_video_history(video_id)
            if video_id
            else change_history.get_all_history(limit=80)
        )

        header = ctk.CTkFrame(popup, fg_color=PANEL_BG, corner_radius=10)
        header.pack(fill="x", padx=12, pady=(12, 6))
        title_txt = (
            f"Change history for {video_title} ({video_id})"
            if video_id
            else f"Global AI Scheduler history ({len(events)} event(s))"
        )
        ctk.CTkLabel(header, text=title_txt, font=("Segoe UI", 13, "bold"), text_color=TEXT).pack(
            side="left", padx=12, pady=10
        )

        scroll = ctk.CTkScrollableFrame(popup, fg_color=CHAT_BG, corner_radius=10)
        scroll.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        if not events:
            ctk.CTkLabel(scroll, text="No recorded changes yet.", text_color=MUTED).pack(pady=24)
            return

        for evt in events:
            card = ctk.CTkFrame(scroll, fg_color=PANEL_BG, corner_radius=10, border_width=1, border_color=OLIVE)
            card.pack(fill="x", pady=4, padx=4)
            top_line = (
                f"{evt.get('timestamp', '')[:19].replace('T', ' ')} UTC  •  "
                f"{evt.get('operation', '').upper()}  •  "
                f"{'VERIFIED' if evt.get('verified') else ('APPLIED' if evt.get('success') else 'FAILED')}"
            )
            ctk.CTkLabel(card, text=top_line, font=("Segoe UI", 11, "bold"), text_color=TEXT, anchor="w").pack(
                fill="x", padx=10, pady=(8, 2)
            )
            ctk.CTkLabel(
                card, text=f"Video: {evt.get('video_title', '')} ({evt.get('video_id', '')})",
                font=("Segoe UI", 11), text_color=MUTED, anchor="w",
            ).pack(fill="x", padx=10)
            detail = (
                f"Status: {evt.get('prev_status')} -> {evt.get('new_status')}   |   "
                f"PublishAt: {evt.get('prev_publish_at') or '-'} -> {evt.get('new_publish_at') or '-'}"
            )
            ctk.CTkLabel(card, text=detail, font=("Segoe UI", 11), text_color=TEXT, anchor="w").pack(
                fill="x", padx=10, pady=(2, 4)
            )
            if evt.get("error"):
                ctk.CTkLabel(
                    card, text=f"Error: {evt['error']}", font=("Segoe UI", 11),
                    text_color="#E58A8A", anchor="w", wraplength=600,
                ).pack(fill="x", padx=10, pady=(0, 8))
            else:
                ctk.CTkLabel(card, text="", height=4).pack()

    # ================= LEFT SIDEBAR: YOUR VIDEOS =================
    sidebar = ctk.CTkFrame(window, fg_color=PANEL_BG, corner_radius=14, border_width=1, border_color=OLIVE)
    sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=2)
    sidebar.grid_rowconfigure(3, weight=1)
    sidebar.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(sidebar, text="Your videos", font=("Segoe UI", 16, "bold"), text_color=TEXT).grid(
        row=0, column=0, sticky="w", padx=12, pady=(10, 4)
    )

    search_entry = ctk.CTkEntry(
        sidebar, placeholder_text="Search title or ID...", height=32,
        fg_color=CHAT_BG, border_color=OLIVE, text_color=TEXT,
    )
    search_entry.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))

    filter_bar = ctk.CTkFrame(sidebar, fg_color="transparent")
    filter_bar.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))
    status_menu = ctk.CTkOptionMenu(
        filter_bar, values=["all", "private", "scheduled", "public", "unlisted"],
        width=96, height=28, fg_color=OLIVE, button_color=OLIVE,
        command=lambda _: render_video_list(),
    )
    status_menu.pack(side="left")
    selected_count_lbl = ctk.CTkLabel(
        filter_bar, text="SELECTED · 0", font=("Segoe UI", 10, "bold"), text_color=MUTED,
    )
    selected_count_lbl.pack(side="right")

    video_scroll = ctk.CTkScrollableFrame(sidebar, fg_color=CHAT_BG, corner_radius=12)
    video_scroll.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 6))
    video_scroll.grid_columnconfigure(0, weight=1)

    sel_actions = ctk.CTkFrame(sidebar, fg_color="transparent")
    sel_actions.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 8))

    def load_thumb(v, lbl):
        vid = v["id"]
        if vid in thumb_cache:
            if lbl.winfo_exists():
                lbl.configure(image=thumb_cache[vid], text="")
            return
        url = v.get("snippet", {}).get("thumbnails", {}).get("default", {}).get("url")
        if not url:
            return

        def worker():
            try:
                with urllib.request.urlopen(url, timeout=8) as resp:
                    img = Image.open(io.BytesIO(resp.read()))
                    img.load()
                ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(52, 34))
                thumb_cache[vid] = ctk_img
                if window.winfo_exists() and lbl.winfo_exists():
                    window.after(0, lambda: lbl.configure(image=ctk_img, text=""))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def filtered_videos():
        term = search_entry.get().strip().lower()
        kind = status_menu.get()
        out = []
        for v in app.videos:
            st = scheduler.status_of(v)
            if kind != "all" and st != kind:
                continue
            if term and term not in v["snippet"]["title"].lower() and term not in v["id"].lower():
                continue
            out.append(v)
        return out

    def toggle_select(vid):
        if vid in selected_ids:
            selected_ids.remove(vid)
        else:
            selected_ids.append(vid)
        app.selected = set(selected_ids)
        render_video_list()
        refresh_attached_strip()

    def select_filtered():
        for v in filtered_videos():
            if v["id"] not in selected_ids:
                selected_ids.append(v["id"])
        app.selected = set(selected_ids)
        render_video_list()
        refresh_attached_strip()

    def clear_selection():
        selected_ids.clear()
        app.selected.clear()
        render_video_list()
        refresh_attached_strip()

    ctk.CTkButton(sel_actions, text="Select filtered", width=94, height=26, fg_color=OLIVE, command=select_filtered).pack(
        side="left", padx=(0, 4)
    )
    ctk.CTkButton(sel_actions, text="Clear", width=62, height=26, fg_color=ESPRESSO, command=clear_selection).pack(
        side="right"
    )

    def render_video_list():
        for child in video_scroll.winfo_children():
            child.destroy()
        selected_set = set(selected_ids)
        selected_count_lbl.configure(text=f"SELECTED · {len(selected_ids)}")
        items = filtered_videos()
        if not items:
            ctk.CTkLabel(video_scroll, text="No videos match.", text_color=MUTED).pack(pady=16)
            return
        for v in items[:120]:
            vid = v["id"]
            st = scheduler.status_of(v)
            is_sel = vid in selected_set
            row = ctk.CTkFrame(
                video_scroll,
                fg_color=BURGUNDY if is_sel else PANEL_BG,
                corner_radius=10,
                border_width=1,
                border_color="#7A2940" if is_sel else "#3C3330",
            )
            row.pack(fill="x", pady=3, padx=2)

            thumb = ctk.CTkLabel(row, text="IMG", width=52, height=34, fg_color=CHAT_BG, corner_radius=6, font=("Segoe UI", 9))
            thumb.pack(side="left", padx=(6, 6), pady=6)
            load_thumb(v, thumb)

            btns_right = ctk.CTkFrame(row, fg_color="transparent")
            btns_right.pack(side="right", padx=(2, 6))

            ctk.CTkButton(
                btns_right, text="✓" if is_sel else "○", width=24, height=24,
                fg_color="#6E2438" if is_sel else "transparent",
                hover_color=ESPRESSO,
                command=lambda i=vid: toggle_select(i),
            ).pack(side="right", padx=(2, 0))

            ctk.CTkButton(
                btns_right, text="🕒", width=24, height=24, fg_color="transparent", hover_color=ESPRESSO,
                command=lambda i=vid, t=v["snippet"]["title"]: open_history_popup(i, t),
            ).pack(side="right")

            meta = ctk.CTkFrame(row, fg_color="transparent")
            meta.pack(side="left", fill="both", expand=True, pady=4)
            title_lbl = ctk.CTkLabel(meta, text=v["snippet"]["title"][:28], font=("Segoe UI", 11, "bold"), text_color=TEXT, anchor="w")
            title_lbl.pack(fill="x")
            sub_lbl = ctk.CTkLabel(meta, text=st.title(), font=("Segoe UI", 10), text_color=MUTED, anchor="w")
            sub_lbl.pack(fill="x")

            for w in (row, meta, title_lbl, sub_lbl):
                w.bind("<Button-1>", lambda e, i=vid: toggle_select(i))

    search_entry.bind("<KeyRelease>", lambda e: render_video_list())

    # ================= RIGHT MAIN PANE: AI SCHEDULER =================
    main = ctk.CTkFrame(window, fg_color=BG_DARK, corner_radius=14)
    main.grid(row=0, column=1, sticky="nsew", pady=2)
    main.grid_rowconfigure(0, weight=0)
    main.grid_rowconfigure(1, weight=1)
    main.grid_rowconfigure(2, weight=0)
    main.grid_rowconfigure(3, weight=0)
    main.grid_columnconfigure(0, weight=1)

    top_bar = ctk.CTkFrame(main, fg_color="transparent")
    top_bar.grid(row=0, column=0, sticky="ew", padx=6, pady=(2, 4))
    ctk.CTkLabel(top_bar, text="✦  AI Scheduler\nChat with your scheduling assistant", justify="left", font=("Georgia", 18), text_color=TEXT).pack(side="left")

    def clear_chat():
        if messagebox.askyesno("Clear chat", "Clear this conversation?", parent=window):
            history.clear()
            proposals.clear()
            rendered_labels.clear()
            rendered_texts.clear()
            for child in chat_scroll.winfo_children():
                child.destroy()
            render_proposal_panel([])
            add_ai_message("Conversation cleared. Select videos on the left and tell me how to schedule them.")

    ctk.CTkButton(
        top_bar, text="Clear", width=60, height=28, fg_color=PANEL_BG, hover_color=ESPRESSO,
        command=clear_chat,
    ).pack(side="right", padx=(6, 0))
    ctk.CTkButton(
        top_bar, text="🕒 History", width=88, height=28, fg_color=PANEL_BG, hover_color=ESPRESSO,
        border_width=1, border_color=OLIVE,
        command=lambda: open_history_popup(),
    ).pack(side="right")

    chat_scroll = ctk.CTkScrollableFrame(main, fg_color=CHAT_BG, corner_radius=12, border_width=1, border_color="#362E2B")
    chat_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
    chat_scroll.grid_columnconfigure(0, weight=1)

    def _current_wrap_px():
        w = main.winfo_width()
        return max(260, w - 72) if w > 100 else 520

    def _sync_wraplengths(_event=None):
        wrap_px = _current_wrap_px()
        for lbl in rendered_labels:
            if lbl.winfo_exists():
                lbl.configure(wraplength=wrap_px)
        wrap_chars = max(36, wrap_px // 8)
        for box, raw_text in rendered_texts:
            if box.winfo_exists():
                lines = (raw_text or "").splitlines() or [""]
                est = sum(max(1, (len(line) // wrap_chars) + 1) for line in lines)
                box.configure(height=min(max(est + 1, 2), 28))

    main.bind("<Configure>", _sync_wraplengths)

    def add_user_message(text):
        bubble = ctk.CTkFrame(chat_scroll, fg_color=ESPRESSO, corner_radius=12, border_width=1, border_color="#634337")
        bubble.pack(anchor="e", padx=6, pady=8)
        lbl = ctk.CTkLabel(
            bubble, text=text, font=("Segoe UI", 12), text_color=TEXT,
            anchor="w", justify="left", wraplength=420,
        )
        lbl.pack(fill="x", padx=12, pady=9)
        window.after(40, lambda: chat_scroll._parent_canvas.yview_moveto(1.0))

    def _render_formatted_text(parent, raw_text):
        wrap_px = _current_wrap_px()
        wrap_chars = max(36, wrap_px // 8)
        lines = (raw_text or "").splitlines() or [""]
        est_lines = sum(max(1, (len(line) // wrap_chars) + 1) for line in lines)
        box = tk.Text(
            parent,
            bg=PANEL_BG,
            fg=TEXT,
            bd=0,
            highlightthickness=0,
            wrap="word",
            font=("Segoe UI", 12),
            height=min(max(est_lines + 1, 2), 28),
            padx=2,
            pady=2,
            cursor="arrow",
        )
        box.tag_configure("bold", font=("Segoe UI", 12, "bold"), foreground="#FFFFFF")
        box.tag_configure("italic", font=("Segoe UI", 12, "italic"), foreground="#E7DDD6")
        box.tag_configure("bullet", lmargin1=14, lmargin2=26, foreground=TEXT)

        token_re = re.compile(r"(\*\*.*?\*\*|\*[^*]+\*|`[^`]+`)")
        for idx, line in enumerate(lines):
            stripped = line.lstrip()
            is_bullet = stripped.startswith(("* ", "- ", "• "))
            if is_bullet:
                line = "  • " + stripped[2:]
            pos = 0
            for m in token_re.finditer(line):
                if m.start() > pos:
                    box.insert("end", line[pos:m.start()], ("bullet",) if is_bullet else ())
                tok = m.group(0)
                if tok.startswith("**") and tok.endswith("**"):
                    box.insert("end", tok[2:-2], ("bold", "bullet") if is_bullet else ("bold",))
                elif tok.startswith("*") and tok.endswith("*"):
                    box.insert("end", tok[1:-1], ("italic", "bullet") if is_bullet else ("italic",))
                elif tok.startswith("`") and tok.endswith("`"):
                    box.insert("end", tok[1:-1], ("bold", "bullet") if is_bullet else ("bold",))
                pos = m.end()
            if pos < len(line):
                box.insert("end", line[pos:], ("bullet",) if is_bullet else ())
            if idx < len(lines) - 1:
                box.insert("end", "\n")

        box.configure(state="disabled")
        box.pack(fill="x", expand=True)
        rendered_texts.append((box, raw_text))
        return box

    def add_ai_message(text):
        card = ctk.CTkFrame(chat_scroll, fg_color=PANEL_BG, corner_radius=12, border_width=1, border_color="#3E3532")
        card.pack(fill="x", padx=6, pady=5)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(8, 2))
        ctk.CTkLabel(head, text="🐨  Kowala AI", font=("Segoe UI", 12, "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkButton(
            head, text="Copy", width=56, height=22, fg_color=OLIVE, hover_color=ESPRESSO,
            command=lambda t=text: copy_text(t, "AI response copied"),
        ).pack(side="right")
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=12, pady=(0, 8))
        _render_formatted_text(body, text)
        window.after(40, lambda: chat_scroll._parent_canvas.yview_moveto(1.0))

    def apply_proposal_rows(rows_to_apply):
        actionable = [r for r in rows_to_apply if r["status"] != "public" or r.get("action") == "cancel"]
        if not actionable:
            return messagebox.showinfo("Kowala", "No eligible videos to schedule.", parent=window)
        if not messagebox.askyesno(
            "Approve and apply",
            f"Apply scheduling changes to {len(actionable)} video(s) on YouTube?",
            parent=window,
        ):
            return

        def done(result):
            ok, failed, verified_count = result
            if hasattr(app, "data_changed"):
                app.data_changed()
            msg = f"Schedule updated: {ok} verified ({verified_count} confirmed), {len(failed)} failed."
            if hasattr(app, "toast"):
                app.toast(msg)
            details = "\n\n" + "\n".join(failed[:8]) if failed else ""
            messagebox.showinfo("Kowala", msg + details, parent=window)

        app.run("Applying and verifying...", lambda: scheduler.apply_and_verify(app.yt, actionable), done)

    old_actions = []

    def change_dates():
        input_txt.delete("1.0", "end")
        input_txt.insert("1.0", "Change the dates: ")
        input_txt.focus_set()

    def render_proposal_panel(rows):
        for widget in old_actions:
            if widget.winfo_exists():
                widget.destroy()
        old_actions.clear()
        if not rows:
            return
        card = dashboard.box(chat_scroll, "Here is the suggested schedule")
        card.pack(fill="x", padx=6, pady=5)
        for r in rows:
            item = dashboard.box(card)
            item.pack(fill="x", padx=12, pady=2)
            pic = ctk.CTkLabel(item, text="", width=110, height=62, fg_color=BURGUNDY, corner_radius=6)
            pic.pack(side="left", padx=8, pady=8)
            dashboard.thumb(app, r["video"], pic, (110, 62))
            dt = r.get("proposed_dt")
            when = dt.strftime("%b %d, %Y  •  %I:%M %p") if dt else (
                "Cancel schedule" if r.get("action") == "cancel" else "No date")
            public = r["status"] == "public" and r.get("action") != "cancel"
            ctk.CTkLabel(item, text="Already public" if public else "✓ Ready",
                         fg_color=ESPRESSO if public else "#2F4A2A", corner_radius=12,
                         text_color=TEXT, width=100).pack(side="right", padx=10)
            dashboard.text(item, f"{r['title'][:55]}\n▦  {when}\n{r.get('reason', '')[:70]}",
                           12, wraplength=360).pack(side="left", fill="x", padx=6)
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(fill="x", padx=12, pady=10)
        old_actions.append(actions)
        for name, color, command in (("✓  Confirm schedule", BURGUNDY, lambda: apply_proposal_rows(rows)),
                                     ("✎  Change dates", ESPRESSO, change_dates),
                                     ("Copy", OLIVE, lambda: copy_text(scheduler.rows_to_text(rows), "Proposal copied"))):
            ctk.CTkButton(actions, text=name, height=34, corner_radius=17, fg_color=color,
                          command=command).pack(side="left", padx=(0, 8))
        window.after(60, lambda: chat_scroll._parent_canvas.yview_moveto(1.0))

    add_ai_message(
        "Select videos on the left and tell me how you want to schedule them. "
        "I will propose dates first and wait for your approval before updating YouTube."
    )

    # Compact Bottom Composer Box (keeps send button always visible)
    composer_box = ctk.CTkFrame(main, fg_color=PANEL_BG, corner_radius=14, border_width=1, border_color="#4B403B")
    composer_box.grid(row=3, column=0, sticky="ew", padx=6, pady=(0, 4))

    attached_lbl = ctk.CTkLabel(composer_box, text="", font=("Segoe UI", 10), text_color=MUTED, anchor="w")
    attached_lbl.pack(fill="x", padx=12, pady=(5, 0))

    def refresh_attached_strip():
        if not selected_ids:
            attached_lbl.configure(text="No videos selected — click videos on the left to attach.")
        else:
            names = [by_id[vid]["snippet"]["title"][:24] for vid in selected_ids[:3] if vid in by_id]
            extra = f" +{len(selected_ids) - 3}" if len(selected_ids) > 3 else ""
            attached_lbl.configure(text=f"Attached ({len(selected_ids)}): " + ", ".join(names) + extra)

    input_row = ctk.CTkFrame(composer_box, fg_color="transparent")
    input_row.pack(fill="x", padx=10, pady=(4, 6))

    input_txt = ctk.CTkTextbox(input_row, height=44, wrap="word", fg_color=CHAT_BG, text_color=TEXT, font=("Segoe UI", 12))
    input_txt.pack(side="left", fill="x", expand=True, padx=(0, 8))

    status_lbl = ctk.CTkLabel(composer_box, text="Enter to send • Shift+Enter for newline", font=("Segoe UI", 10), text_color=MUTED)
    status_lbl.pack(anchor="w", padx=12, pady=(0, 5))

    def send(event=None):
        if event and (event.state & 0x1):
            return None
        text = input_txt.get("1.0", "end").strip()
        input_txt.delete("1.0", "end")
        if not text or app.busy:
            return "break"

        history.append({"user": text})
        add_user_message(text)
        status_lbl.configure(text="Kowala AI is checking your channel…")

        def done(result):
            reply, rows = result
            history.append({"assistant": reply})
            proposals[:] = rows
            if window.winfo_exists():
                add_ai_message(reply)
                render_proposal_panel(proposals)
                status_lbl.configure(text="Enter to send • Shift+Enter for newline")

        app.run(
            "Asking Gemini...",
            lambda: scheduler.chat_workspace(list(history), app.videos, list(selected_ids), yt_client=app.yt),
            done,
        )
        return "break"

    input_txt.bind("<Return>", send)
    ctk.CTkButton(input_row, text="➤", width=44, height=44, fg_color=BURGUNDY, hover_color="#6E2438", command=send).pack(
        side="right"
    )

    render_video_list()
    refresh_attached_strip()
    window.after(80, _sync_wraplengths)
