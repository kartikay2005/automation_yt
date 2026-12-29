"""Store additional provider credentials locally without command-line secrets."""
from .credentials import SERVICE, keyring, get_secret


def main():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("World in Context | Free provider setup")
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=24)
    panel.pack()
    ttk.Label(panel, text="Free provider setup", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(panel, text="Use replacement keys after revoking any shared in chat.\n"
              "Keys stay in Windows Credential Manager. Leave a field blank to skip it.\n"
              "Your original Kore key will be kept. No billing settings will change.").pack(anchor="w", pady=10)
    fields = {}
    for name, label in (("GEMINI_SECONDARY_API_KEY","Second Gemini key"),
                        ("OPENROUTER_API_KEY","OpenRouter key")):
        ttk.Label(panel, text=label).pack(anchor="w")
        entry = ttk.Entry(panel, show="*", width=62, exportselection=False)
        entry.pack(pady=(4,12))
        fields[name] = entry
    free = tk.BooleanVar()
    ttk.Checkbutton(panel, text="I confirmed the second Gemini project has billing disabled.",
                    variable=free).pack(anchor="w")
    status = ttk.Label(panel, text="", foreground="#9b361e")
    status.pack(anchor="w", pady=8)

    def save():
        values = {k:e.get().strip() for k,e in fields.items() if e.get().strip()}
        if not values or any(not v.isascii() or not v.isprintable() or " " in v or len(v)<25 for v in values.values()):
            return status.configure(text="Paste a complete key into the corresponding field.")
        gemini = values.get("GEMINI_SECONDARY_API_KEY")
        if gemini and (gemini.startswith("sk-") or not free.get()):
            return status.configure(text="Check the Gemini key and confirm free tier, or leave it blank.")
        if not values.get("OPENROUTER_API_KEY","sk-or-").startswith("sk-or-"):
            return status.configure(text="Check the OpenRouter key.")
        try:
            if gemini and gemini == get_secret("GEMINI_API_KEY"):
                return status.configure(text="That Gemini key is already stored for narration.")
            for name, value in values.items():
                keyring.set_password(SERVICE, name, value)
                keyring.set_password(SERVICE, name+"_ACTIVE", "no")
        except Exception:
            return status.configure(text="Windows Credential Manager could not save the settings.")
        root.destroy()

    ttk.Button(panel,text="Save for testing",command=save).pack(side="right")
    ttk.Button(panel,text="Cancel",command=root.destroy).pack(side="left")
    fields["GEMINI_SECONDARY_API_KEY"].focus_set()
    root.mainloop()


if __name__ == "__main__":
    main()
