import tkinter as tk
import requests

URL = "http://localhost:5000"
PRICES = {"sword": 50, "shield": 30, "potion": 10}

def refresh():
    s = requests.get(f"{URL}/state").json()
    coins_label.config(text=f"Νομίσματα: {s['coins']}")
    owned_label.config(text="Αντικείμενα: " + (", ".join(s["owned"]) or "-"))

def work():
    requests.post(f"{URL}/click")
    refresh()

def buy(item):
    r = requests.post(f"{URL}/buy", json={"item": item, "price": PRICES[item]})
    d = r.json()
    status.config(text=d.get("error", f"Αγόρασες: {item}"),
                  fg="red" if "error" in d else "green")
    refresh()

win = tk.Tk()
win.title("Το παιχνίδι μου")
win.geometry("320x320")

coins_label = tk.Label(win, text="Νομίσματα: 0", font=("Arial", 16))
coins_label.pack(pady=10)
tk.Button(win, text="Δούλεψε (+5)", command=work, width=22).pack(pady=5)

for it, pr in PRICES.items():
    tk.Button(win, text=f"Αγόρασε {it} ({pr})",
              command=lambda i=it: buy(i), width=22).pack(pady=3)

owned_label = tk.Label(win, text="Αντικείμενα: -")
owned_label.pack(pady=10)
status = tk.Label(win, text="")
status.pack()

refresh()
win.mainloop()