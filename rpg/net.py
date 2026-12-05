"""Minimal TCP networking: newline-delimited JSON, one host and up to 3 clients."""
import json
import queue
import socket
import sys
import threading

DEFAULT_PORT = 7777
MAX_CLIENTS = 3
LOOPBACK = "127.0.0.1"
LAN = "0.0.0.0"
MAX_LINE = 64 * 1024
CLIENT_MAX_LINE = 1024 * 1024
MAX_BAD_LINES = 32
IDLE_TIMEOUT = 60.0
ACCEPT_POLL = 0.25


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

    def __init__(self, sock, cid=0, idle_timeout=IDLE_TIMEOUT, max_line=MAX_LINE):
        self.sock = sock
        self.cid = cid
        self.max_line = max_line
        self.inbox, self.outbox = queue.Queue(), queue.Queue()
        self.alive = True
        sock.settimeout(idle_timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        threading.Thread(target=self._read, daemon=True).start()
        self._writer = threading.Thread(target=self._write, daemon=True)
        self._writer.start()

    @staticmethod
    def _parse(line):
        """Decode one line to a dict, or None if it is anything else."""
        try:
            msg = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            return None
        if not isinstance(msg, dict):
            return None
        t = msg.get("t")
        if isinstance(t, str) and t.startswith("_"):
            return None
        return msg

    def _read(self):
        buf = b""
        bad = 0
        try:
            while self.alive:
                data = self.sock.recv(65536)
                if not data:
                    break
                buf += data
                while True:
                    nl = buf.find(b"\n")
                    if nl < 0:
                        break
                    line, buf = buf[:nl], buf[nl + 1:]
                    if len(line) > self.max_line:
                        return
                    if not line.strip():
                        continue
                    msg = self._parse(line)
                    if msg is None:
                        bad += 1
                        if bad > MAX_BAD_LINES:
                            return
                    else:
                        self.inbox.put(msg)
                if len(buf) > self.max_line:
                    return
        except OSError:
            pass
        finally:
            self.close()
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
    def __init__(self, port=DEFAULT_PORT, bind=LOOPBACK, idle_timeout=IDLE_TIMEOUT):
        self.idle_timeout = idle_timeout
        self.clients = {}
        self.pending = queue.Queue()
        self.next_id = 1
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if sys.platform == "win32":
                self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.srv.bind((bind, port))
            self.srv.listen(4)
        except OSError:
            self.srv.close()
            raise
        self.srv.settimeout(ACCEPT_POLL)
        self.port = self.srv.getsockname()[1]
        self.running = True
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self):
        while self.running:
            try:
                sock, addr = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not self.running:
                sock.close()
                break
            if len(self.clients) >= MAX_CLIENTS:
                try:
                    sock.settimeout(1.0)
                    sock.sendall(b'{"t":"full"}\n')
                except OSError:
                    pass
                finally:
                    sock.close()
                continue
            cid = self.next_id
            self.next_id += 1
            c = Conn(sock, cid, self.idle_timeout)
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

    def close(self, flush=False):
        self.running = False
        try:
            self.srv.close()
        except OSError:
            pass
        if self._thread is not threading.current_thread():
            self._thread.join(2.0)
        for c in list(self.clients.values()):
            if flush and c.alive:
                c.outbox.put(None)
                if c._writer is not threading.current_thread():
                    c._writer.join(0.1)
            c.close()


def connect(host, port=DEFAULT_PORT, timeout=5.0, idle_timeout=IDLE_TIMEOUT):
    sock = socket.create_connection((host, port), timeout=timeout)
    return Conn(sock, idle_timeout=idle_timeout, max_line=CLIENT_MAX_LINE)
