import csv
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk


def number_of(path):
    found = re.search(r"\d+", Path(path).name)
    return int(found.group()) if found else None


def name_key(text):
    return "".join(c for c in text.lower() if c.isalpha())


def open_window(app, window):
    if not app.videos:
        return messagebox.showinfo("Kowala", "Connect your channel first.")
    if not hasattr(app, "sequence"):
        app.sequence, app.files = [], []  # kept while Kowala is open
    by_id = {v["id"]: v for v in app.videos}
    app.sequence = [i for i in app.sequence if i in by_id]

    shown = []
    drag = {"active": False, "source": None, "row": None, "vid": None}

    for child in window.winfo_children():
        child.destroy()

    window.grid_columnconfigure((0, 1, 2), weight=1, uniform="seq_col")
    window.grid_rowconfigure(0, weight=0)
    window.grid_rowconfigure(1, weight=1)
    window.grid_rowconfigure(2, weight=0)

    # Top summary bar
    top = ctk.CTkFrame(window, fg_color="#2A2321", corner_radius=12, border_width=1, border_color="#43473D")
    top.grid(row=0, column=0, columnspan=3, sticky="ew", padx=8, pady=(6, 4))
    summary_lbl = ctk.CTkLabel(
        top,
        text="Sequence Organizer • Drag videos into Column 1 or reorder • Right-click / buttons to copy",
        font=("Segoe UI", 12, "bold"),
        text_color="#F3ECE6",
    )
    summary_lbl.pack(side="left", padx=12, pady=8)
    drop_remove_lbl = ctk.CTkLabel(
        top,
        text="🗑 Drop here to remove",
        font=("Segoe UI", 11, "bold"),
        fg_color="#3A181D",
        text_color="#F5C2C7",
        corner_radius=8,
        padx=10,
        pady=4,
    )
    stats_lbl = ctk.CTkLabel(top, text="", font=("Segoe UI", 11), text_color="#B5A79E")
    stats_lbl.pack(side="right", padx=12, pady=8)

    def copy_text(value, label="Copied"):
        if not value:
            return
        window.clipboard_clear()
        window.clipboard_append(value)
        if hasattr(app, "toast"):
            app.toast(label)

    def make_column(col_idx, title, accent_color):
        frame = ctk.CTkFrame(
            window,
            fg_color="#2A2321",
            corner_radius=14,
            border_width=1,
            border_color=accent_color,
        )
        frame.grid(row=1, column=col_idx, sticky="nsew", padx=6, pady=6)
        frame.grid_rowconfigure(2, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(frame, fg_color=accent_color, corner_radius=10)
        header.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(header, text=title, font=("Segoe UI", 14, "bold"), text_color="#F3ECE6").pack(
            side="left", padx=10, pady=6
        )

        toolbar = ctk.CTkFrame(frame, fg_color="transparent")
        toolbar.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 4))

        list_wrap = ctk.CTkFrame(frame, fg_color="#1A1513", corner_radius=10)
        list_wrap.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 8))
        list_wrap.grid_rowconfigure(0, weight=1)
        list_wrap.grid_columnconfigure(0, weight=1)

        listbox = tk.Listbox(
            list_wrap,
            bg="#1A1513",
            fg="#F3ECE6",
            selectbackground="#421220",
            selectforeground="#F3ECE6",
            highlightthickness=0,
            bd=0,
            font=("Consolas", 11),
            exportselection=False,
            activestyle="none",
        )
        scrollbar = tk.Scrollbar(list_wrap, orient="vertical", command=listbox.yview)
        listbox.configure(yscrollcommand=scrollbar.set)
        listbox.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 4))
        return frame, toolbar, listbox

    c1, bar1, one = make_column(0, "1. Selected Sequence", "#421220")
    c2, bar2, two = make_column(1, "2. Thumbnail Filenames", "#472F26")
    c3, bar3, three = make_column(2, "3. YouTube Videos", "#43473D")

    # Column 2 sort selector (isolated: never mutates app.sequence)
    order_var = ctk.StringVar(value="001 → 114")
    order_seg = ctk.CTkSegmentedButton(
        bar2,
        values=["001 → 114", "114 → 001"],
        variable=order_var,
        command=lambda _: refresh(),
    )
    order_seg.pack(side="left", fill="x", expand=True, padx=(0, 4))

    # Column 3 search bar
    search_var = tk.StringVar()
    search_entry = ctk.CTkEntry(bar3, textvariable=search_var, placeholder_text="Search title or ID...")
    search_entry.pack(side="left", fill="x", expand=True)

    # Floating drag ghost
    ghost = tk.Toplevel(window)
    ghost.overrideredirect(True)
    ghost.attributes("-topmost", True)
    ghost.withdraw()
    ghost_lbl = tk.Label(
        ghost,
        text="",
        bg="#421220",
        fg="#F3ECE6",
        font=("Segoe UI", 10, "bold"),
        padx=10,
        pady=4,
        relief="solid",
        bd=1,
    )
    ghost_lbl.pack()

    status_bar = ctk.CTkFrame(window, fg_color="#2A2321", corner_radius=10)
    status_bar.grid(row=2, column=0, columnspan=3, sticky="ew", padx=8, pady=(4, 8))
    status = ctk.CTkLabel(status_bar, text="Ready.", font=("Segoe UI", 11), text_color="#F3ECE6")
    status.pack(side="left", padx=12, pady=6)

    def ordered_files():
        numbered = sorted(
            (f for f in app.files if number_of(f) is not None),
            key=lambda f: (number_of(f), Path(f).name.lower()),
            reverse=order_var.get().startswith("114"),
        )
        unnumbered = [f for f in app.files if number_of(f) is None]
        return numbered + unnumbered

    def pair_status(idx, files):
        vid = app.sequence[idx] if idx < len(app.sequence) else None
        fpath = files[idx] if idx < len(files) else None
        if vid and fpath:
            title = by_id[vid]["snippet"]["title"]
            stem = Path(fpath).stem
            if name_key(stem) and name_key(stem) in name_key(title):
                return "MATCH", "#6B8E5A"
            return "CHECK", "#C29B38"
        if vid and not fpath:
            return "NO THUMB", "#C25959"
        if fpath and not vid:
            return "NO VIDEO", "#C25959"
        return "", "#B5A79E"

    def refresh(select_one=None):
        files = ordered_files()
        one.delete(0, "end")
        two.delete(0, "end")
        three.delete(0, "end")

        total_rows = max(len(app.sequence), len(files))
        matched_count = 0

        if not app.sequence:
            one.insert("end", "  [Empty] Drag videos from Column 3 or double-click them.")
            one.itemconfig(0, fg="#B5A79E")
        else:
            for idx, vid in enumerate(app.sequence):
                title = by_id[vid]["snippet"]["title"]
                tag, color = pair_status(idx, files)
                if tag == "MATCH":
                    matched_count += 1
                badge = f"[{tag}] " if tag else ""
                one.insert("end", f"{idx + 1:02d}. {badge}{title} ({vid})")
                one.itemconfig(idx, fg=color if tag in ("CHECK", "NO THUMB") else "#F3ECE6")

        if not files:
            two.insert("end", "  [Empty] Click 'Add Files' to load 001..114 thumbnails.")
            two.itemconfig(0, fg="#B5A79E")
        else:
            for idx, path in enumerate(files):
                num = number_of(path)
                num_str = f"#{num:03d}" if num is not None else "#???"
                tag, color = pair_status(idx, files)
                one.see(0)
                two.insert("end", f"{idx + 1:02d}. {num_str}  {Path(path).name}")
                if tag == "NO VIDEO":
                    two.itemconfig(idx, fg="#C25959")

        term = search_var.get().strip().lower()
        shown[:] = [
            v for v in app.videos
            if not term
            or term in v["snippet"]["title"].lower()
            or term in v["id"].lower()
        ]
        used_set = set(app.sequence)
        if not shown:
            three.insert("end", "  No matching videos.")
            three.itemconfig(0, fg="#B5A79E")
        else:
            for row, v in enumerate(shown):
                used = v["id"] in used_set
                prefix = "✓ " if used else "• "
                three.insert("end", f"{prefix}{v['snippet']['title']} ({v['id']})")
                if used:
                    three.itemconfig(row, bg="#363B2F", fg="#D9E2C8")

        if select_one is not None and 0 <= select_one < len(app.sequence):
            one.selection_clear(0, "end")
            one.selection_set(select_one)
            one.see(select_one)
            if select_one < len(files):
                two.selection_clear(0, "end")
                two.selection_set(select_one)
                two.see(select_one)

        stats_lbl.configure(
            text=f"Seq: {len(app.sequence)} | Thumbs: {len(files)} | Matched: {matched_count}/{total_rows}"
        )

    def add_video(row, position=None):
        if not shown or not (0 <= row < len(shown)):
            return
        vid = shown[row]["id"]
        if vid in app.sequence:
            pos = app.sequence.index(vid) + 1
            status.configure(text=f"Duplicate blocked: '{by_id[vid]['snippet']['title'][:40]}' is already at #{pos}.")
            refresh(pos - 1)
            return
        target = len(app.sequence) if position is None else max(0, min(position, len(app.sequence)))
        app.sequence.insert(target, vid)
        status.configure(text=f"Added at position #{target + 1}.")
        refresh(target)

    def move_seq(old, new):
        if 0 <= old < len(app.sequence) and 0 <= new < len(app.sequence) and old != new:
            vid = app.sequence.pop(old)
            app.sequence.insert(new, vid)
            status.configure(text=f"Moved #{old + 1} → #{new + 1}.")
            refresh(new)

    def step_seq(delta):
        sel = one.curselection()
        if not sel:
            return status.configure(text="Select a row in Column 1 first.")
        move_seq(sel[0], sel[0] + delta)

    def remove_seq():
        sel = one.curselection()
        if not sel or not app.sequence:
            return status.configure(text="Select a row in Column 1 to remove.")
        removed = app.sequence.pop(sel[0])
        status.configure(text=f"Removed {removed} from sequence.")
        refresh(min(sel[0], len(app.sequence) - 1) if app.sequence else None)

    def clear_seq():
        if not app.sequence:
            return
        if messagebox.askyesno("Clear sequence", "Remove all videos from Column 1?", parent=window):
            app.sequence.clear()
            status.configure(text="Cleared Column 1.")
            refresh()

    def add_files():
        picked = filedialog.askopenfilenames(
            parent=window,
            title="Select thumbnail images",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")],
        )
        if not picked:
            return
        existing = set(app.files)
        added = [f for f in picked if f not in existing]
        app.files.extend(added)
        status.configure(text=f"Added {len(added)} thumbnail file(s).")
        refresh()

    def remove_file():
        sel = two.curselection()
        files = ordered_files()
        if not sel or not files or sel[0] >= len(files):
            return
        target = files[sel[0]]
        app.files.remove(target)
        status.configure(text=f"Removed {Path(target).name}.")
        refresh()

    # Copy helpers
    def copy_selected_id():
        sel = one.curselection()
        if sel and sel[0] < len(app.sequence):
            vid = app.sequence[sel[0]]
            copy_text(vid, f"Copied ID {vid}")
            return
        sel3 = three.curselection()
        if sel3 and sel3[0] < len(shown):
            vid = shown[sel3[0]]["id"]
            copy_text(vid, f"Copied ID {vid}")

    def copy_sequence_ids():
        if not app.sequence:
            return
        copy_text("\n".join(app.sequence), f"Copied {len(app.sequence)} video IDs")

    def copy_sequence_titles():
        if not app.sequence:
            return
        lines = [f"{i + 1}. {by_id[vid]['snippet']['title']}" for i, vid in enumerate(app.sequence)]
        copy_text("\n".join(lines), "Copied numbered titles")

    def copy_pairs_tsv():
        files = ordered_files()
        rows = ["position\tvideo_id\tvideo_title\tthumbnail_file"]
        for i in range(max(len(app.sequence), len(files))):
            vid = app.sequence[i] if i < len(app.sequence) else ""
            title = by_id[vid]["snippet"]["title"] if vid else ""
            fname = Path(files[i]).name if i < len(files) else ""
            rows.append(f"{i + 1}\t{vid}\t{title}\t{fname}")
        copy_text("\n".join(rows), "Copied sequence table")

    # Context menus (right-click)
    def show_menu(event, box, kind):
        idx = box.nearest(event.y)
        if idx >= 0 and box.size() > 0:
            box.selection_clear(0, "end")
            box.selection_set(idx)
        menu = tk.Menu(window, tearoff=0, bg="#2A2321", fg="#F3ECE6", activebackground="#421220")
        if kind == "seq":
            menu.add_command(label="Copy Video ID", command=copy_selected_id)
            menu.add_command(label="Copy All Sequence IDs", command=copy_sequence_ids)
            menu.add_command(label="Copy Numbered Titles", command=copy_sequence_titles)
            menu.add_command(label="Copy Pairs (TSV)", command=copy_pairs_tsv)
            menu.add_separator()
            menu.add_command(label="Move Up", command=lambda: step_seq(-1))
            menu.add_command(label="Move Down", command=lambda: step_seq(1))
            menu.add_command(label="Remove", command=remove_seq)
        elif kind == "files":
            files = ordered_files()
            if 0 <= idx < len(files):
                fname = Path(files[idx]).name
                menu.add_command(label="Copy Filename", command=lambda n=fname: copy_text(n, f"Copied {n}"))
            menu.add_command(label="Add Files...", command=add_files)
            menu.add_command(label="Remove Selected", command=remove_file)
        else:
            menu.add_command(label="Copy Video ID", command=copy_selected_id)
            menu.add_command(label="Add to Column 1", command=lambda: add_video(idx))
        menu.tk_popup(event.x_root, event.y_root)

    one.bind("<Button-3>", lambda e: show_menu(e, one, "seq"))
    two.bind("<Button-3>", lambda e: show_menu(e, two, "files"))
    three.bind("<Button-3>", lambda e: show_menu(e, three, "videos"))

    # Drag-and-drop with floating ghost preview
    def on_press(event, source):
        box = event.widget
        if box.size() == 0:
            return
        row = box.nearest(event.y)
        if source == "seq" and not app.sequence:
            return
        if source == "videos" and (not shown or row >= len(shown)):
            return
        drag["active"] = True
        drag["source"] = source
        drag["row"] = row
        if source == "seq":
            vid = app.sequence[row]
            drag["vid"] = vid
            ghost_lbl.configure(text=f"Move #{row + 1}: {by_id[vid]['snippet']['title'][:36]}")
        else:
            v = shown[row]
            drag["vid"] = v["id"]
            ghost_lbl.configure(text=f"Add: {v['snippet']['title'][:36]}")

    def _is_over_remove_zone(x_root, y_root):
        if not drop_remove_lbl.winfo_ismapped():
            return False
        rx, ry = drop_remove_lbl.winfo_rootx(), drop_remove_lbl.winfo_rooty()
        rw, rh = drop_remove_lbl.winfo_width(), drop_remove_lbl.winfo_height()
        return rx <= x_root <= rx + rw and ry <= y_root <= ry + rh

    def _is_inside_listbox(widget, x_root, y_root):
        if widget is None:
            return False
        cur = widget
        while cur is not None:
            if cur in (one, two, three):
                return True
            parent_name = cur.winfo_parent()
            cur = cur._nametowidget(parent_name) if parent_name else None
        return False

    def on_motion(event):
        if not drag["active"]:
            return
        if drag["source"] == "seq":
            drop_remove_lbl.pack(side="right", padx=(0, 10), pady=6)
            if _is_over_remove_zone(event.x_root, event.y_root):
                drop_remove_lbl.configure(fg_color="#8A1C28", text_color="#FFFFFF")
                ghost_lbl.configure(bg="#8A1C28")
            else:
                drop_remove_lbl.configure(fg_color="#3A181D", text_color="#F5C2C7")
                ghost_lbl.configure(bg="#421220")
        ghost_lbl.update_idletasks()
        ghost.geometry(f"+{event.x_root + 14}+{event.y_root + 14}")
        ghost.deiconify()

    def on_release(event, source):
        ghost.withdraw()
        was_seq = drag["source"] == "seq"
        drag["active"] = False
        if was_seq:
            drop_remove_lbl.pack_forget()
        src_row = drag["row"]
        if src_row is None:
            return
        target_widget = window.winfo_containing(event.x_root, event.y_root)
        if was_seq and (
            _is_over_remove_zone(event.x_root, event.y_root)
            or not _is_inside_listbox(target_widget, event.x_root, event.y_root)
        ):
            if 0 <= src_row < len(app.sequence):
                removed = app.sequence.pop(src_row)
                status.configure(text=f"Removed #{src_row + 1} ({removed}) via drag-delete.")
                refresh(min(src_row, len(app.sequence) - 1) if app.sequence else None)
            return
        if target_widget != one:
            return
        if one.size() == 0 or not app.sequence:
            target_idx = 0
        else:
            rel_y = event.y_root - one.winfo_rooty()
            bbox = one.bbox("end")
            if bbox and rel_y > bbox[1] + bbox[3]:
                target_idx = len(app.sequence) - 1 if source == "seq" else len(app.sequence)
            else:
                target_idx = one.nearest(rel_y)
        if source == "seq":
            move_seq(src_row, target_idx)
        else:
            add_video(src_row, target_idx)

    for box, kind in ((one, "seq"), (three, "videos")):
        box.bind("<ButtonPress-1>", lambda e, k=kind: on_press(e, k), add="+")
        box.bind("<B1-Motion>", on_motion, add="+")
        box.bind("<ButtonRelease-1>", lambda e, k=kind: on_release(e, k), add="+")

    three.bind("<Double-Button-1>", lambda e: three.curselection() and add_video(three.curselection()[0]))
    one.bind("<Delete>", lambda e: remove_seq())
    one.bind("<BackSpace>", lambda e: remove_seq())
    search_entry.bind("<KeyRelease>", lambda e: refresh())

    # Column action buttons
    for text, cmd in (
        ("Up", lambda: step_seq(-1)),
        ("Down", lambda: step_seq(1)),
        ("Copy ID", copy_selected_id),
        ("Copy TSV", copy_pairs_tsv),
        ("Remove", remove_seq),
        ("Clear", clear_seq),
    ):
        btn = ctk.CTkButton(bar1, text=text, width=54, height=28, command=cmd)
        btn.pack(side="left", padx=2)

    for text, cmd in (("Add Files", add_files), ("Remove", remove_file)):
        btn = ctk.CTkButton(bar2, text=text, width=76, height=28, command=cmd)
        btn.pack(side="left", padx=2)

    # Bottom review & export bar
    bottom = ctk.CTkFrame(window, fg_color="transparent")
    bottom.grid(row=3, column=0, columnspan=3, pady=(0, 8))

    def problems(pairs, files):
        found = []
        numbers = [number_of(f) for f in files if number_of(f) is not None]
        if numbers:
            gaps = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
            if gaps:
                found.append(f"Missing thumbnail numbers: {', '.join(map(str, gaps))}")
            if len(numbers) != len(set(numbers)):
                found.append("Duplicate thumbnail numbers detected.")
        found += [f"No number in filename: {Path(f).name}" for f in files if number_of(f) is None]
        for n, (v, f) in enumerate(pairs, 1):
            if not v:
                found.append(f"Row {n}: thumbnail without video -> {Path(f).name}")
            elif not f:
                found.append(f"Row {n}: video without thumbnail -> {v['snippet']['title']}")
            elif name_key(Path(f).stem) not in name_key(v["snippet"]["title"]):
                found.append(f"Row {n}: name mismatch warning")
        return found

    def review():
        files = ordered_files()
        pairs = [
            (
                by_id[app.sequence[i]] if i < len(app.sequence) else None,
                files[i] if i < len(files) else None,
            )
            for i in range(max(len(files), len(app.sequence)))
        ]
        if not pairs:
            return messagebox.showinfo("Sequence Organizer", "Add videos or thumbnails first.", parent=window)
        result = app.popup("Review before export / upload")
        result.geometry("820x540")
        box = ctk.CTkTextbox(result, wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        found = problems(pairs, files)
        box.insert("end", "PROBLEMS\n" + ("\n".join(found) or "None found.") + "\n\nPAIRS\n")
        for n, (v, f) in enumerate(pairs, 1):
            v_str = f"{v['snippet']['title']} ({v['id']})" if v else "(no video)"
            f_str = Path(f).name if f else "(no file)"
            box.insert("end", f"{n:02d}. {v_str}  -->  {f_str}\n")
        box.configure(state="disabled")
        matched = [(v, f) for v, f in pairs if v and f]

        def save_csv():
            path = filedialog.asksaveasfilename(parent=result, defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as out:
                    writer = csv.writer(out)
                    writer.writerow(["position", "video_id", "video_title", "thumbnail_file"])
                    for n, (v, f) in enumerate(pairs, 1):
                        writer.writerow([
                            n,
                            v["id"] if v else "",
                            v["snippet"]["title"] if v else "",
                            Path(f).name if f else "",
                        ])
                messagebox.showinfo("Saved", f"Exported {path}", parent=result)
            except OSError as e:
                messagebox.showerror("Error", str(e), parent=result)

        def work():
            ok, failed = 0, []
            for v, f in matched:
                try:
                    if Path(f).stat().st_size > 2 * 1024 * 1024:
                        raise ValueError("file is over 2 MB")
                    app.yt.set_thumbnail(v["id"], f)
                    app.images.pop(v["id"], None)
                    ok += 1
                except Exception as e:
                    failed.append(f"{Path(f).name}: {e}")
                    if "quota" in str(e).lower():
                        break
            return ok, failed

        def upload():
            if app.busy or not matched:
                return
            if not messagebox.askyesno(
                "Confirm upload",
                f"Upload {len(matched)} thumbnail(s)? ({len(found)} warning(s))",
                parent=result,
            ):
                return
            result.destroy()
            app.run("Uploading thumbnails...", work, app.report)

        app.button(result, "Copy TSV", lambda: copy_text(box.get("1.0", "end"), "Review copied")).pack(side="left", padx=12, pady=8)
        app.button(result, "Save CSV", save_csv).pack(side="left", padx=6, pady=8)
        app.button(result, "Upload", upload, primary=True).pack(side="right", padx=12, pady=8)

    app.button(bottom, "Copy Sequence IDs", copy_sequence_ids).pack(side="left", padx=4)
    app.button(bottom, "Copy Titles", copy_sequence_titles).pack(side="left", padx=4)
    app.button(bottom, "Review & Export", review, primary=True).pack(side="left", padx=8)

    refresh()
