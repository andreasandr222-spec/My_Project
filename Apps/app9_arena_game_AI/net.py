"""Δίκτυο για παιχνίδι LAN (δύο υπολογιστές στο ίδιο Wi-Fi).

- Ο host ανοίγει TCP θύρα PORT και κάθε 1 δευτερόλεπτο "φωνάζει" στο τοπικό δίκτυο (UDP broadcast)
  ότι υπάρχει, ώστε ο άλλος να τον βρει χωρίς να γράψει IP.
- Μηνύματα: 1 byte είδος (J = JSON, S = στιγμιότυπο αγώνα) + 4 bytes μήκος + δεδομένα.
- Διάβασμα και αποστολή γίνονται σε δεύτερα νήματα, ώστε το παιχνίδι να μην κολλάει ποτέ.
- Αν τα Windows ρωτήσουν για το Firewall: "Να επιτρέπεται" (ιδιωτικά δίκτυα).
"""
import json
import queue
import socket
import struct
import threading
import time

PORT = 50555
DISCOVERY_PORT = 50556
MAGIC = b"SPARKARENA1|"
MAX_MSG = 16 * 1024 * 1024


def local_ip():
    """Η διεύθυνση IP αυτού του υπολογιστή στο τοπικό δίκτυο (π.χ. 192.168.1.5)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # δεν στέλνεται τίποτα – απλώς ρωτάμε το λειτουργικό ποια κάρτα δικτύου θα χρησιμοποιούσε
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = None
    finally:
        s.close()
    if not ip or ip.startswith("0.") or ip.startswith("127."):
        try:
            ips = [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
            ip = next((x for x in ips if not x.startswith("127.")), ips[0] if ips else "127.0.0.1")
        except OSError:
            ip = "127.0.0.1"
    return ip


class Connection:
    """Μία σύνδεση TCP. inbox: ουρά με ("json", dict) / ("snap", bytes) / ("closed", λόγος)."""

    def __init__(self, sock):
        self.sock = sock
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        sock.settimeout(None)
        self.inbox = queue.Queue()
        self.alive = True
        self.peer = sock.getpeername()[0] if sock else "?"
        self.bytes_out = 0
        self.bytes_in = 0
        self._cv = threading.Condition()
        self._control = []
        self._snapshot = None
        self._latest_snap = None
        self._snap_lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._writer, daemon=True).start()

    # ---------- αποστολή ----------
    def send(self, msg):
        if not self.alive:
            return
        data = json.dumps(msg, ensure_ascii=False).encode("utf-8")
        with self._cv:
            self._control.append(b"J" + struct.pack(">I", len(data)) + data)
            self._cv.notify()

    def send_snapshot(self, data):
        """Στιγμιότυπο αγώνα: αν δεν πρόλαβε να φύγει το προηγούμενο, κρατιέται μόνο το νεότερο."""
        if not self.alive:
            return
        with self._cv:
            self._snapshot = b"S" + struct.pack(">I", len(data)) + data
            self._cv.notify()

    def _writer(self):
        try:
            while self.alive:
                with self._cv:
                    while self.alive and not self._control and self._snapshot is None:
                        self._cv.wait(0.5)
                    if not self.alive:
                        break
                    if self._control:
                        out = self._control.pop(0)
                    else:
                        out, self._snapshot = self._snapshot, None
                self.sock.sendall(out)
                self.bytes_out += len(out)
        except OSError as e:
            self._closed(f"αποστολή: {e}")

    # ---------- λήψη ----------
    def _recv_exact(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("ο άλλος έκλεισε τη σύνδεση")
            buf += chunk
        return bytes(buf)

    def _reader(self):
        try:
            while self.alive:
                head = self._recv_exact(5)
                kind, size = head[:1], struct.unpack(">I", head[1:])[0]
                if size > MAX_MSG:
                    raise ConnectionError("πολύ μεγάλο μήνυμα")
                data = self._recv_exact(size)
                self.bytes_in += size + 5
                if kind == b"J":
                    self.inbox.put(("json", json.loads(data.decode("utf-8"))))
                elif kind == b"S":
                    with self._snap_lock:
                        self._latest_snap = data
        except (OSError, ConnectionError, ValueError) as e:
            self._closed(str(e))

    def latest_snapshot(self):
        """Το νεότερο στιγμιότυπο που ήρθε (τα παλιότερα πετιούνται) ή None."""
        with self._snap_lock:
            d, self._latest_snap = self._latest_snap, None
        return d

    def messages(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def _closed(self, why):
        if self.alive:
            self.alive = False
            self.inbox.put(("closed", why))
        try:
            self.sock.close()
        except OSError:
            pass
        with self._cv:
            self._cv.notify_all()

    def close(self):
        if self.alive:
            # προσπάθησε να στείλεις ό,τι έμεινε (π.χ. "bye") πριν κλείσεις
            deadline = time.time() + 0.3
            while time.time() < deadline:
                with self._cv:
                    if not self._control:
                        break
                time.sleep(0.01)
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
        with self._cv:
            self._cv.notify_all()


class Host:
    """Περιμένει έναν παίκτη (guest) και "φωνάζει" στο δίκτυο ότι υπάρχει."""

    def __init__(self, name, port=PORT):
        self.name = name
        self.port = port
        self.error = None
        self.pending = queue.Queue()      # νέες συνδέσεις
        self.alive = True
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.server.bind(("", port))
            self.server.listen(2)
        except OSError as e:
            self.error = f"Δεν άνοιξε η θύρα {port}: {e}"
            self.alive = False
            self.server.close()
            return
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._announce, daemon=True).start()

    def _accept(self):
        while self.alive:
            try:
                sock, _ = self.server.accept()
            except OSError:
                break
            self.pending.put(Connection(sock))

    def _announce(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        targets = ["255.255.255.255", "127.0.0.1"]
        ip = local_ip()
        if ip.count(".") == 3 and not ip.startswith("127."):
            targets.append(ip.rsplit(".", 1)[0] + ".255")     # broadcast του υποδικτύου (π.χ. 192.168.1.255)
        while self.alive:
            msg = MAGIC + json.dumps({"name": self.name, "port": self.port}, ensure_ascii=False).encode("utf-8")
            for addr in targets:
                try:
                    s.sendto(msg, (addr, DISCOVERY_PORT))
                except OSError:
                    pass
            for _ in range(10):
                if not self.alive:
                    break
                time.sleep(0.1)
        s.close()

    def new_connections(self):
        out = []
        while True:
            try:
                out.append(self.pending.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self.alive = False
        try:
            self.server.close()
        except OSError:
            pass


class Finder:
    """Ακούει τα "φωνάγματα" των host στο δίκτυο. hosts(): [(ip, όνομα, θύρα)]"""

    def __init__(self):
        self.found = {}
        self.alive = True
        self.error = None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("", DISCOVERY_PORT))
            self.sock.settimeout(0.3)
        except OSError as e:
            self.error = str(e)
            self.alive = False
            self.sock.close()
            return
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        while self.alive:
            try:
                data, (ip, _) = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data.startswith(MAGIC):
                continue
            try:
                info = json.loads(data[len(MAGIC):].decode("utf-8"))
                self.found[ip] = (str(info.get("name", "?"))[:20], int(info.get("port", PORT)), time.time())
            except (ValueError, TypeError):
                pass

    def hosts(self):
        now = time.time()
        return sorted((ip, name, port) for ip, (name, port, t) in self.found.items() if now - t < 4)

    def close(self):
        self.alive = False
        try:
            self.sock.close()
        except OSError:
            pass


def connect_async(ip, port=PORT, timeout=4.0):
    """Σύνδεση σε δεύτερο νήμα. Επιστρέφει ουρά που θα πάρει ("ok", Connection) ή ("error", μήνυμα)."""
    q = queue.Queue()

    def run():
        try:
            sock = socket.create_connection((ip, port), timeout=timeout)
            q.put(("ok", Connection(sock)))
        except OSError as e:
            q.put(("error", str(e)))
    threading.Thread(target=run, daemon=True).start()
    return q
