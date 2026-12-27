# Smooth AI Titles modal helper (drop-in replacement for ai_titles in kowala/app.py)
import customtkinter as ctk

def ai_titles_smooth(self, v):
    window = self.popup("AI titles")
    window.geometry("620x460")
    window.minsize(520, 380)

    ctk.CTkLabel(
        window,
        text=v["snippet"]["title"],
        wraplength=580,
        justify="left",
        font=("Segoe UI", 13, "bold"),
    ).pack(padx=16, pady=(14, 6), fill="x")

    notes = self.field(window, "Optional: topic, keywords, tone, language")

    results_frame = ctk.CTkScrollableFrame(window, fg_color="#1A1513", corner_radius=10, height=220)
    results_frame.pack(fill="both", expand=True, padx=16, pady=(4, 8))

    status_lbl = ctk.CTkLabel(window, text="", text_color="#B5A79E", font=("Segoe UI", 11))
    status_lbl.pack(padx=16, anchor="w")

    def render_results(titles):
        for child in results_frame.winfo_children():
            child.destroy()
        for title in titles:
            row = ctk.CTkFrame(results_frame, fg_color="#472F26", corner_radius=8)
            row.pack(padx=6, pady=4, fill="x")
            entry = ctk.CTkEntry(row, height=32)
            entry.insert(0, title)
            entry.pack(side="left", fill="x", expand=True, padx=(8, 6), pady=6)

            def use(e=entry):
                new = e.get().strip()
                window.destroy()
                self.save_title(v, new)

            self.button(row, "Use", use).pack(side="right", padx=(0, 8), pady=6)
        status_lbl.configure(text=f"{len(titles)} suggestions ready — edit any line and click Use.")

    def generate():
        if self.busy:
            return
        text = notes.get().strip()
        status_lbl.configure(text="Generating titles...")
        gen_btn.configure(state="disabled")

        def done(titles):
            if window.winfo_exists():
                gen_btn.configure(state="normal")
                render_results(titles)

        self.run(
            "Asking Gemini...",
            lambda: __import__("kowala.ai_service", fromlist=["suggest_titles"]).suggest_titles(
                v["snippet"]["title"], v["snippet"].get("description", ""), text
            ),
            done,
        )

    gen_btn = self.button(window, "Generate", generate, primary=True)
    gen_btn.pack(pady=(0, 12))
