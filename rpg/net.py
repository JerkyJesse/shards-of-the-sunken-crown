"""Minimal TCP networking: newline-delimited JSON, one host and up to 3 clients."""
import json
import queue
import socket
import threading

DEFAULT_PORT = 7777
MAX_CLIENTS = 3


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    ips.discard("127.0.0.1")
    return sorted(ips) or ["127.0.0.1"]


class Conn:
    """One socket with a reader thread and a writer thread."""

    def __init__(self, sock, cid=0):
        self.sock = sock
        self.cid = cid
        self.inbox = queue.Queue()
        self.outbox = queue.Queue()
        self.alive = True
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._write, daemon=True).start()

    def _read(self):
        buf = b""
        try:
            while self.alive:
                data = self.sock.recv(65536)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line:
                        try:
                            self.inbox.put(json.loads(line.decode("utf-8")))
                        except ValueError:
                            pass
        except OSError:
            pass
        self.alive = False
        self.inbox.put({"t": "_closed"})

    def _write(self):
        try:
            while self.alive:
                msg = self.outbox.get()
                if msg is None:
                    break
                self.sock.sendall(msg)
        except OSError:
            pass
        self.alive = False

    def send(self, obj):
        if self.alive:
            if self.outbox.qsize() > 60:
                return
            self.outbox.put((json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8"))

    def recv_all(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self.alive = False
        self.outbox.put(None)
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class Host:
    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.clients = {}
        self.pending = queue.Queue()
        self.next_id = 1
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("0.0.0.0", port))
        self.srv.listen(4)
        self.running = True
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while self.running:
            try:
                sock, addr = self.srv.accept()
            except OSError:
                break
            if len(self.clients) >= MAX_CLIENTS:
                try:
                    sock.sendall(b'{"t":"full"}\n')
                    sock.close()
                except OSError:
                    pass
                continue
            cid = self.next_id
            self.next_id += 1
            c = Conn(sock, cid)
            c.addr = addr
            self.clients[cid] = c

    def poll(self):
        """Return list of (cid, msg); disconnected clients yield a _closed message once."""
        out = []
        for cid, c in list(self.clients.items()):
            for m in c.recv_all():
                out.append((cid, m))
                if m.get("t") == "_closed":
                    self.clients.pop(cid, None)
        return out

    def send(self, cid, obj):
        c = self.clients.get(cid)
        if c:
            c.send(obj)

    def broadcast(self, obj):
        data = obj
        for c in list(self.clients.values()):
            c.send(data)

    def close(self):
        self.running = False
        for c in list(self.clients.values()):
            c.close()
        try:
            self.srv.close()
        except OSError:
            pass


def connect(host, port=DEFAULT_PORT, timeout=5.0):
    sock = socket.create_connection((host, port), timeout=timeout)
    sock.settimeout(None)
    return Conn(sock)
