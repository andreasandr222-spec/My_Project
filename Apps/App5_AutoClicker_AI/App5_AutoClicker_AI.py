
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import pyautogui
from pynput import keyboard

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

class AndreasAutoClicker:
    def __init__(self, root):
        self.root = root
        self.root.title("ANDREAS AUTO CLICKER")
        self.root.geometry("400x420")
        self.root.resizable(False, False)

        self.stop_event = threading.Event()
        self.running = False
        self.busy = False

        self.interval = tk.StringVar(value="100")
        self.button = tk.StringVar(value="left")
        self.status = tk.StringVar(value="Έτοιμο!")

        self.build_ui()

        self.listener = keyboard.Listener(
            on_press=self.hotkeys
        )
        self.listener.daemon = True
        self.listener.start()

        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        frame = ttk.Frame(self.root, padding=20)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="ANDREAS AUTO CLICKER",
            font=("Arial", 17, "bold")
        ).pack(pady=12)

        ttk.Label(
            frame,
            text="Διάστημα μεταξύ κλικ (milliseconds)"
        ).pack()

        ttk.Entry(
            frame,
            textvariable=self.interval,
            justify="center"
        ).pack(fill="x", pady=8)

        ttk.Label(frame, text="Επιλογή κλικ").pack(pady=5)

        ttk.Radiobutton(
            frame, text="Αριστερό κλικ",
            variable=self.button, value="left"
        ).pack()

        ttk.Radiobutton(
            frame, text="Δεξί κλικ",
            variable=self.button, value="right"
        ).pack()

        self.start_btn = ttk.Button(
            frame,
            text="START (F6)",
            command=self.start
        )
        self.start_btn.pack(fill="x", pady=(20, 5))

        self.stop_btn = ttk.Button(
            frame,
            text="STOP (ESC)",
            command=self.stop,
            state="disabled"
        )
        self.stop_btn.pack(fill="x", pady=5)

        ttk.Label(
            frame,
            textvariable=self.status,
            foreground="green"
        ).pack(pady=12)

        ttk.Label(
            frame,
            text="F6: Έναρξη / Διακοπή\n"
                 "ESC: Διακοπή\n"
                 "Πάνω αριστερή γωνία: Έκτακτη διακοπή",
            justify="center"
        ).pack(pady=8)

    def hotkeys(self, key):
        if key == keyboard.Key.f6:
            self.root.after(0, self.toggle)
        elif key == keyboard.Key.esc:
            self.root.after(0, self.stop)

    def toggle(self):
        if self.busy:
            self.stop()
        else:
            self.start()

    def start(self):
        if self.busy:
            return

        try:
            ms = float(self.interval.get().replace(",", "."))
            if not 0.01 <= ms <= 60000:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Σφάλμα",
                "Βάλε τιμή από 10 έως 60000."
            )
            return

        self.busy = True
        self.stop_event.clear()

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status.set("Μετακίνησε το ποντίκι... 3")

        threading.Thread(
            target=self.click_loop,
            args=(ms / 1000, self.button.get()),
            daemon=True
        ).start()

    def click_loop(self, delay, button):
        try:
            for n in range(3, 0, -1):
                self.root.after(
                    0, lambda x=n:
                    self.status.set(f"Ξεκινά σε {x}...")
                )
                if self.stop_event.wait(1):
                    return

            x, y = pyautogui.position()
            self.running = True

            self.root.after(
                0,
                lambda: self.status.set(
                    f"Ενεργό! X={x}, Y={y}"
                )
            )

            while not self.stop_event.is_set():
                pyautogui.click(x, y, button=button)
                self.stop_event.wait(delay)

        except pyautogui.FailSafeException:
            self.root.after(
                0,
                lambda: self.status.set("Έκτακτη διακοπή!")
            )
        except Exception as error:
            self.root.after(
                0,
                lambda e=str(error):
                messagebox.showerror("Σφάλμα", e)
            )
        finally:
            self.running = False
            self.busy = False
            self.root.after(0, self.finish)

    def stop(self):
        if self.busy:
            self.stop_event.set()
            self.status.set("Διακοπή...")

    def finish(self):
        self.busy = False
        self.running = False
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        if self.status.get() != "Έκτακτη διακοπή!":
            self.status.set("Σταματημένο!")

    def close(self):
        self.stop_event.set()
        self.listener.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = AndreasAutoClicker(root)
    root.mainloop()
