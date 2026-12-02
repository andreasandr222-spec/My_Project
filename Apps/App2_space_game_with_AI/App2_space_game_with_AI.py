import json
import math
import random
import tkinter as tk
from pathlib import Path

W, H = 480, 640
FPS_MS = 16
HS_FILE = Path.home() / ".space_game_score.json"


def load_highscore():
    try:
        return int(json.loads(HS_FILE.read_text())["best"])
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return 0


def save_highscore(score):
    try:
        HS_FILE.write_text(json.dumps({"best": score}))
    except OSError:
        pass


class Game(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Διαστημική Άμυνα")
        self.resizable(False, False)
        self.canvas = tk.Canvas(self, width=W, height=H, bg="#05060f", highlightthickness=0)
        self.canvas.pack()

        self.keys = set()
        self.bind("<KeyPress>", self.on_press)
        self.bind("<KeyRelease>", lambda e: self.keys.discard(e.keysym.lower()))

        self.best = load_highscore()
        self.stars = [
            [random.uniform(0, W), random.uniform(0, H), random.choice([0.5, 1, 2])]
            for _ in range(90)
        ]
        self.reset()
        self.tick()

    # ---------- κατάσταση ----------
    def reset(self):
        self.state = "play"  # play | paused | over
        self.px, self.py = W / 2, H - 70
        self.bullets, self.enemies, self.ebullets, self.particles = [], [], [], []
        self.score = 0
        self.kills = 0
        self.lives = 3
        self.cooldown = 0
        self.spawn_timer = 40
        self.invuln = 0
        self.frame = 0
        self.banner = 0

    @property
    def wave(self):
        return 1 + self.kills // 12

    def on_press(self, e):
        key = e.keysym.lower()
        self.keys.add(key)
        if key == "escape":
            self.destroy()
        elif key == "p" and self.state in ("play", "paused"):
            self.state = "paused" if self.state == "play" else "play"
        elif key in ("r", "return") and self.state == "over":
            self.reset()

    # ---------- λογική ----------
    def explode(self, x, y, color, n=18):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(1, 5)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, random.randint(15, 35), color])

    def hit_player(self):
        if self.invuln > 0:
            return
        self.lives -= 1
        self.invuln = 100
        self.explode(self.px, self.py, "#ffb347", 30)
        if self.lives <= 0:
            self.state = "over"
            if self.score > self.best:
                self.best = self.score
                save_highscore(self.best)

    def update(self):
        self.frame += 1

        # κίνηση παίκτη
        if self.keys & {"left", "a"}:
            self.px -= 6
        if self.keys & {"right", "d"}:
            self.px += 6
        self.px = max(22, min(W - 22, self.px))

        # πυρά παίκτη
        self.cooldown -= 1
        if "space" in self.keys and self.cooldown <= 0:
            self.bullets.append([self.px, self.py - 22])
            self.cooldown = 9
        self.bullets = [[x, y - 11] for x, y in self.bullets if y > -10]

        # εμφάνιση εχθρών
        self.spawn_timer -= 1
        if self.spawn_timer <= 0:
            tough = random.random() < min(0.1 + self.wave * 0.04, 0.45)
            self.enemies.append({
                "x": random.uniform(30, W - 30), "y": -20,
                "vx": random.choice([-1.2, -0.6, 0.6, 1.2]),
                "vy": 1.3 + self.wave * 0.25,
                "hp": 3 if tough else 1,
                "tough": tough,
                "phase": random.uniform(0, math.tau),
            })
            self.spawn_timer = max(14, 55 - self.wave * 4)

        # κίνηση εχθρών
        for en in self.enemies:
            en["y"] += en["vy"]
            en["x"] += en["vx"] + math.sin(self.frame / 20 + en["phase"]) * 0.8
            if en["x"] < 20 or en["x"] > W - 20:
                en["vx"] *= -1
            if random.random() < 0.003 + self.wave * 0.0008 and en["y"] > 0:
                self.ebullets.append([en["x"], en["y"] + 16])

        # εχθρικά πυρά
        self.ebullets = [[x, y + 5.5] for x, y in self.ebullets if y < H + 10]
        for b in self.ebullets[:]:
            if abs(b[0] - self.px) < 16 and abs(b[1] - self.py) < 20:
                self.ebullets.remove(b)
                self.hit_player()

        # συγκρούσεις
        for en in self.enemies[:]:
            for b in self.bullets[:]:
                if abs(b[0] - en["x"]) < 20 and abs(b[1] - en["y"]) < 20:
                    self.bullets.remove(b)
                    en["hp"] -= 1
                    self.explode(b[0], b[1], "#ffffff", 4)
                    break
            if en["hp"] <= 0:
                self.score += 30 if en["tough"] else 10
                self.kills += 1
                if self.kills == 10:
                    self.banner = 300
                self.explode(en["x"], en["y"], "#ff5577")
                self.enemies.remove(en)
            elif abs(en["x"] - self.px) < 26 and abs(en["y"] - self.py) < 26:
                self.explode(en["x"], en["y"], "#ff5577")
                self.enemies.remove(en)
                self.hit_player()
            elif en["y"] > H + 20:
                self.enemies.remove(en)
                self.score = max(0, self.score - 5)

        self.invuln = max(0, self.invuln - 1)
        self.banner = max(0, self.banner - 1)

        # σωματίδια
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]

    # ---------- σχεδίαση ----------
    def draw(self):
        c = self.canvas
        c.delete("all")

        for s in self.stars:
            if self.state == "play":
                s[1] += s[2]
                if s[1] > H:
                    s[0], s[1] = random.uniform(0, W), 0
            shade = {0.5: "#3a3f66", 1: "#7a82b8", 2: "#ffffff"}[s[2]]
            c.create_rectangle(s[0], s[1], s[0] + s[2] + 0.5, s[1] + s[2] + 0.5, fill=shade, outline="")

        for x, y in self.bullets:
            c.create_rectangle(x - 2, y - 8, x + 2, y + 8, fill="#7cf7ff", outline="")
        for x, y in self.ebullets:
            c.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#ff9f43", outline="")

        for en in self.enemies:
            x, y = en["x"], en["y"]
            color = "#ff4d6d" if en["hp"] == 1 else ("#b24dff" if en["hp"] == 2 else "#7c5cff")
            c.create_polygon(x - 18, y - 12, x + 18, y - 12, x, y + 16, fill=color, outline="#ffffff")
            c.create_oval(x - 4, y - 8, x + 4, y, fill="#ffffff", outline="")

        if self.state != "over" and (self.invuln == 0 or (self.frame // 4) % 2 == 0):
            x, y = self.px, self.py
            c.create_polygon(x, y - 24, x + 18, y + 16, x, y + 8, x - 18, y + 16,
                             fill="#4ade80", outline="#ffffff")
            flame = 6 + (self.frame % 6)
            c.create_polygon(x - 6, y + 10, x + 6, y + 10, x, y + 10 + flame, fill="#ffb347", outline="")

        for x, y, _, _, life, color in self.particles:
            r = max(1, life / 10)
            c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="")

        # HUD
        c.create_text(14, 14, anchor="nw", fill="#e6e6f0", font=("Consolas", 14, "bold"),
                      text=f"ΣΚΟΡ {self.score}")
        c.create_text(W / 2, 14, anchor="n", fill="#8888a0", font=("Consolas", 11),
                      text=f"ΚΥΜΑ {self.wave}   ΡΕΚΟΡ {self.best}")
        c.create_text(W - 14, 14, anchor="ne", fill="#ff5577", font=("Consolas", 14, "bold"),
                      text="♥ " * self.lives)

        if self.banner > 0 and self.state == "play":
            color = "#ffd166" if (self.frame // 8) % 2 == 0 else "#ffffff"
            c.create_rectangle(20, H / 2 - 70, W - 20, H / 2 + 70, fill="#05060f",
                               outline="#ffd166", width=3)
            c.create_text(W / 2, H / 2 - 20, fill=color, font=("Consolas", 24, "bold"),
                          text="ΜΠΡΑΒΟ ΑΝΔΡΕΑ!")
            c.create_text(W / 2, H / 2 + 25, fill="#ffffff", font=("Consolas", 18, "bold"),
                          text="Έσωσες τον μπαμπά! 🎉")

        if self.state == "paused":
            self.overlay("ΠΑΥΣΗ", "P για συνέχεια")
        elif self.state == "over":
            msg = "ΝΕΟ ΡΕΚΟΡ!" if self.score >= self.best and self.score > 0 else f"Σκορ: {self.score}"
            self.overlay("ΤΕΛΟΣ ΠΑΙΧΝΙΔΙΟΥ", f"{msg}\nR ή Enter για νέο παιχνίδι")

    def overlay(self, title, subtitle):
        c = self.canvas
        c.create_rectangle(0, H / 2 - 90, W, H / 2 + 90, fill="#05060f", outline="#7c5cff", width=2)
        c.create_text(W / 2, H / 2 - 35, fill="#ffffff", font=("Consolas", 26, "bold"), text=title)
        c.create_text(W / 2, H / 2 + 30, fill="#8888a0", font=("Consolas", 13), text=subtitle,
                      justify="center")

    def tick(self):
        if self.state == "play":
            self.update()
        self.draw()
        if self.frame < 200 and self.state == "play":
            self.canvas.create_text(W / 2, H - 20, fill="#8888a0", font=("Consolas", 10),
                                    text="← → κίνηση   SPACE πυρ   P παύση   ESC έξοδος")
        self.after(FPS_MS, self.tick)


if __name__ == "__main__":
    Game().mainloop()