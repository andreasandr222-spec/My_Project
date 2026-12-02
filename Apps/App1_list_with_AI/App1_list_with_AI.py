import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

DATA_FILE = Path.home() / ".todo_app.json"

BG = "#1e1e2e"
PANEL = "#2a2a3d"
FG = "#e6e6f0"
MUTED = "#8888a0"
ACCENT = "#7c5cff"
DONE = "#4ade80"
DANGER = "#f87171"


class TodoApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Οι Εργασίες μου")
        self.geometry("460x600")
        self.minsize(380, 480)
        self.configure(bg=BG)

        self.tasks = self.load()
        self.filter = tk.StringVar(value="all")

        self.build_ui()
        self.render()

    # ---------- δεδομένα ----------
    def load(self):
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def save(self):
        try:
            DATA_FILE.write_text(
                json.dumps(self.tasks, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            messagebox.showerror("Σφάλμα", "Δεν ήταν δυνατή η αποθήκευση.")

    # ---------- διεπαφή ----------
    def build_ui(self):
        tk.Label(
            self, text="✅ Οι Εργασίες μου", bg=BG, fg=FG,
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(20, 4))

        self.counter = tk.Label(self, bg=BG, fg=MUTED, font=("Segoe UI", 10))
        self.counter.pack()

        # πεδίο εισαγωγής
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=20, pady=16)

        self.entry = tk.Entry(
            row, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
            font=("Segoe UI", 12), highlightthickness=2,
            highlightbackground=PANEL, highlightcolor=ACCENT,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.add_task())
        self.entry.focus()

        tk.Button(
            row, text="Προσθήκη", command=self.add_task, bg=ACCENT, fg="white",
            activebackground="#6a4be0", activeforeground="white",
            relief="flat", font=("Segoe UI", 10, "bold"), padx=14, cursor="hand2",
        ).pack(side="right", ipady=6)

        # φίλτρα
        filters = tk.Frame(self, bg=BG)
        filters.pack(pady=(0, 8))
        for text, value in [("Όλες", "all"), ("Ενεργές", "active"), ("Ολοκληρωμένες", "done")]:
            tk.Radiobutton(
                filters, text=text, value=value, variable=self.filter,
                command=self.render, indicatoron=False, bg=PANEL, fg=FG,
                selectcolor=ACCENT, activebackground=ACCENT, activeforeground="white",
                relief="flat", font=("Segoe UI", 9), padx=12, pady=4, cursor="hand2",
            ).pack(side="left", padx=2)

        # κυλιόμενη λίστα
        container = tk.Frame(self, bg=BG)
        container.pack(fill="both", expand=True, padx=20)

        self.canvas = tk.Canvas(container, bg=BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=BG)

        self.list_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfig(self.window, width=e.width)
        )
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # κάτω μπάρα
        tk.Button(
            self, text="Καθαρισμός ολοκληρωμένων", command=self.clear_done,
            bg=BG, fg=MUTED, activebackground=BG, activeforeground=DANGER,
            relief="flat", font=("Segoe UI", 9), cursor="hand2", bd=0,
        ).pack(pady=12)

    # ---------- λειτουργίες ----------
    def add_task(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.tasks.insert(0, {"text": text, "done": False})
        self.entry.delete(0, "end")
        self.save()
        self.render()

    def toggle(self, task):
        task["done"] = not task["done"]
        self.save()
        self.render()

    def delete(self, task):
        self.tasks.remove(task)
        self.save()
        self.render()

    def clear_done(self):
        self.tasks = [t for t in self.tasks if not t["done"]]
        self.save()
        self.render()

    def render(self):
        for child in self.list_frame.winfo_children():
            child.destroy()

        mode = self.filter.get()
        visible = [
            t for t in self.tasks
            if mode == "all" or (mode == "done") == t["done"]
        ]

        if not visible:
            tk.Label(
                self.list_frame, text="Δεν υπάρχουν εργασίες 🎉",
                bg=BG, fg=MUTED, font=("Segoe UI", 11),
            ).pack(pady=40)

        for task in visible:
            card = tk.Frame(self.list_frame, bg=PANEL)
            card.pack(fill="x", pady=4)

            check = tk.Label(
                card, text="●" if task["done"] else "○", bg=PANEL,
                fg=DONE if task["done"] else MUTED,
                font=("Segoe UI", 16), cursor="hand2",
            )
            check.pack(side="left", padx=(12, 8), pady=10)
            check.bind("<Button-1>", lambda e, t=task: self.toggle(t))

            label = tk.Label(
                card, text=task["text"], bg=PANEL, anchor="w", justify="left",
                fg=MUTED if task["done"] else FG, wraplength=270,
                font=("Segoe UI", 11, "overstrike" if task["done"] else "normal"),
            )
            label.pack(side="left", fill="x", expand=True)
            label.bind("<Button-1>", lambda e, t=task: self.toggle(t))

            tk.Button(
                card, text="✕", command=lambda t=task: self.delete(t),
                bg=PANEL, fg=MUTED, activebackground=PANEL, activeforeground=DANGER,
                relief="flat", bd=0, font=("Segoe UI", 11), cursor="hand2",
            ).pack(side="right", padx=12)

        done = sum(t["done"] for t in self.tasks)
        self.counter.config(text=f"{done} από {len(self.tasks)} ολοκληρώθηκαν")


if __name__ == "__main__":
    TodoApp().mainloop()