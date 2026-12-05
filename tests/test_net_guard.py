"""Hostile-peer guards for rpg.net. All hosts use ephemeral ports (port 0)."""
import socket
import threading
import time

import pytest

from rpg import net

LOCAL = "127.0.0.1"


@pytest.fixture
def host():
    h = net.Host(port=0)
    yield h
    h.close()


def _port(h):
    return h.srv.getsockname()[1]


def _raw(h):
    s = socket.create_connection((LOCAL, _port(h)), timeout=3)
    s.settimeout(3)
    return s


def _poll_until(h, pred, timeout=4.0):
    """Poll the host (must never raise) until pred(collected) is true."""
    got = []
    end = time.time() + timeout
    while time.time() < end:
        got.extend(h.poll())
        if pred(got):
            return got
        time.sleep(0.02)
    return got


def _closed(got):
    return any(m.get("t") == "_closed" for _, m in got)


def _assert_peer_eof(s, timeout=3.0):
    """The host really hung up: the raw peer sees EOF/reset, not just a _closed message."""
    s.settimeout(timeout)
    end = time.time() + timeout
    while time.time() < end:
        try:
            if s.recv(65536) == b"":
                return
        except (ConnectionError, OSError) as e:
            assert not isinstance(e, socket.timeout), "host never closed the socket"
            return
    raise AssertionError("host never closed the socket")


def _serves_good_client(h):
    c = net.connect(LOCAL, _port(h))
    try:
        c.send({"t": "hello", "name": "ok"})
        got = _poll_until(h, lambda g: any(m.get("t") == "hello" for _, m in g))
        hello = [(cid, m) for cid, m in got if m.get("t") == "hello"]
        assert hello and hello[0][1]["name"] == "ok"
        h.send(hello[0][0], {"t": "pong"})
        end = time.time() + 3
        back = []
        while time.time() < end and not back:
            back = c.recv_all()
            time.sleep(0.02)
        assert back and back[0]["t"] == "pong"
    finally:
        c.close()


def test_default_bind_is_loopback(host):
    assert host.srv.getsockname()[0] == "127.0.0.1"


def test_explicit_bind_is_honoured():
    try:
        h = net.Host(port=0, bind="127.0.0.2")
    except OSError:
        pytest.skip("platform has no 127.0.0.2")
    try:
        assert h.srv.getsockname()[0] == "127.0.0.2"
    finally:
        h.close()


def test_lan_constant_is_all_interfaces():
    assert net.LAN == "0.0.0.0" and net.LOOPBACK == "127.0.0.1"


class _FakeHost:
    """Records Host kwargs and refuses, so no real socket (esp. 0.0.0.0) is ever bound."""
    calls = []

    def __init__(self, *a, **kw):
        _FakeHost.calls.append((a, kw))
        raise OSError("fake host: no bind in tests")


def test_title_host_coop_opts_into_lan(monkeypatch):
    from types import SimpleNamespace
    from helpers import game
    from rpg.scenes.title import TitleScene
    _FakeHost.calls.clear()
    monkeypatch.setattr(net, "Host", _FakeHost)
    g = game()
    t = TitleScene(g)
    t.host_choice = SimpleNamespace(result=0)
    t.resume()
    assert len(_FakeHost.calls) == 1
    assert _FakeHost.calls[0][1].get("bind") == net.LAN


@pytest.mark.parametrize("row", [2, 3])
def test_arena_host_opts_into_lan(monkeypatch, row):
    from helpers import game
    from rpg.scenes.netplay import ArenaSetupScene
    _FakeHost.calls.clear()
    monkeypatch.setattr(net, "Host", _FakeHost)
    s = ArenaSetupScene(game())
    s.start(bots={2: 0, 3: 1}[row], host=True)
    assert len(_FakeHost.calls) == 1
    assert _FakeHost.calls[0][1].get("bind") == net.LAN



def _junk_then_hello(host, junk):
    """Junk then a valid hello on the SAME socket: the peer must stay connected and be heard."""
    s = _raw(host)
    s.sendall(junk + b'\n{"t":"hello","name":"after-junk"}\n')
    got = _poll_until(host, lambda g: any(m.get("t") == "hello" for _, m in g))
    assert any(m.get("t") == "hello" for _, m in got), "valid line after junk was not delivered"
    assert not _closed(got), "a few junk lines must not drop the peer"
    assert all(isinstance(m, dict) for _, m in got)
    s.close()
    _serves_good_client(host)


@pytest.fixture
def thread_errors(monkeypatch):
    errs = []
    monkeypatch.setattr(threading, "excepthook", lambda a: errs.append(a.exc_value))
    yield errs
    assert not errs, f"unhandled exception in a net thread: {errs!r}"


def test_garbage_bytes_do_not_break_host(host, thread_errors):
    _junk_then_hello(host, b"\x00\xff\xfe garbage\n\xff\xfe\xfd")


def test_invalid_utf8_does_not_break_host(host, thread_errors):
    _junk_then_hello(host, b'{"t":"\xc3\x28"}')


def test_bad_json_does_not_break_host(host, thread_errors):
    _junk_then_hello(host, b'not json at all\n{{{{\n{"t":')


def test_garbage_flood_drops_client(host):
    s = _raw(host)
    s.sendall(b"junk\n" * 500)
    got = _poll_until(host, _closed)
    assert _closed(got), "client spamming bad lines must be dropped"
    _assert_peer_eof(s)
    s.close()
    _serves_good_client(host)


def test_deeply_nested_json_does_not_kill_reader(host):
    s = _raw(host)
    s.sendall(b"[" * 30000 + b'\n{"t":"hello","name":"after"}\n')
    got = _poll_until(host, lambda g: any(m.get("t") == "hello" for _, m in g))
    s.close()
    assert any(m.get("t") == "hello" for _, m in got), "reader must survive RecursionError"
    _serves_good_client(host)


@pytest.mark.parametrize("payload", [b"[1,2]", b"5", b"null", b'"str"', b"true", b"1.5"])
def test_non_dict_json_never_reaches_poll(host, payload):
    s = _raw(host)
    s.sendall(payload + b'\n{"t":"hello","name":"dict"}\n')
    got = _poll_until(host, lambda g: any(m.get("t") == "hello" for _, m in g))
    assert all(isinstance(m, dict) for _, m in got)
    assert any(m.get("t") == "hello" for _, m in got), "dict after non-dict still delivered"
    s.close()
    _serves_good_client(host)


def test_oversized_line_with_newline_drops_client(host):
    s = _raw(host)
    pad = "a" * (net.MAX_LINE + 10)
    try:
        s.sendall(('{"t":"big","pad":"%s"}\n' % pad).encode())
    except OSError:
        pass
    got = _poll_until(host, _closed)
    assert _closed(got)
    assert not any(m.get("t") == "big" for _, m in got)
    _assert_peer_eof(s)
    s.close()
    _serves_good_client(host)


def test_oversized_unterminated_buffer_drops_client(host):
    s = _raw(host)
    try:
        for _ in range(8):
            s.sendall(b"x" * (net.MAX_LINE // 2))
    except OSError:
        pass
    got = _poll_until(host, _closed)
    assert _closed(got), "unterminated flood must drop the client, not buffer forever"
    _assert_peer_eof(s)
    s.close()
    _serves_good_client(host)


def test_hostile_client_does_not_starve_second_client(host):
    bad = _raw(host)
    bad.sendall(b"[1,2]\nnull\n\xff\xfe\n" + b"x" * (net.MAX_LINE + 5))
    _serves_good_client(host)
    bad.close()


def test_silent_peer_times_out():
    h = net.Host(port=0, idle_timeout=0.4)
    try:
        s = _raw(h)
        got = _poll_until(h, _closed, 4.0)
        assert _closed(got), "silent peer must be dropped by recv timeout"
        _assert_peer_eof(s)
        s.close()
    finally:
        h.close()


def test_accept_loop_has_timeout(host):
    t = host.srv.gettimeout()
    assert t is not None and 0 < t <= 1.0


def test_client_connect_has_timeout_and_recv_timeout(host):
    c = net.connect(LOCAL, _port(host))
    try:
        t = c.sock.gettimeout()
        assert t is not None and 0 < t <= 300
    finally:
        c.close()
    c2 = net.connect(LOCAL, _port(host), idle_timeout=0.3)
    try:
        got = _recv_until(c2, lambda g: any(m.get("t") == "_closed" for m in g), 3.0)
        assert any(m.get("t") == "_closed" for m in got)
    finally:
        c2.close()


def test_connect_refused_is_prompt():
    s = socket.socket()
    s.bind((LOCAL, 0))
    port = s.getsockname()[1]
    s.close()
    t0 = time.time()
    with pytest.raises(OSError):
        net.connect(LOCAL, port, timeout=1.0)
    assert time.time() - t0 < 4


def test_close_frees_port_and_stops_threads():
    before = threading.active_count()
    h = net.Host(port=0)
    port = _port(h)
    c = net.connect(LOCAL, port)
    c.send({"t": "hello"})
    _poll_until(h, lambda g: any(m.get("t") == "hello" for _, m in g))
    h.close()
    end = time.time() + 3
    while c.alive and time.time() < end:
        time.sleep(0.02)
    assert not c.alive, "Host.close() left a client connection open"
    c.close()
    probe = socket.socket()
    probe.settimeout(1.0)
    with pytest.raises(OSError):
        probe.connect((LOCAL, port))
    probe.close()
    s = socket.socket()
    s.bind((LOCAL, port))
    s.listen(1)
    s.close()
    assert not h._thread.is_alive()
    end = time.time() + 3
    while time.time() < end and threading.active_count() > before:
        time.sleep(0.05)
    assert threading.active_count() <= before, "reader/writer/accept threads leaked"


def test_wire_cannot_forge_internal_closed_sentinel(host):
    s = _raw(host)
    s.sendall(b'{"t":"_closed"}\n{"t":"hello","name":"still-here"}\n')
    got = _poll_until(host, lambda g: any(m.get("t") == "hello" for _, m in g))
    assert any(m.get("t") == "hello" for _, m in got)
    assert not _closed(got), "peer forged the internal _closed message"
    assert len(host.clients) == 1, "forged _closed must not unregister a live client"
    s.close()


def test_second_host_on_same_port_is_refused(host):
    with pytest.raises(OSError):
        net.Host(port=_port(host))


def test_connect_passes_timeout_to_create_connection(host, monkeypatch):
    seen = {}
    real = socket.create_connection

    def spy(addr, timeout=None, **kw):
        seen["timeout"] = timeout
        return real(addr, timeout=timeout, **kw)

    monkeypatch.setattr(net.socket, "create_connection", spy)
    c = net.connect(LOCAL, _port(host))
    c.close()
    assert seen.get("timeout") is not None and seen["timeout"] > 0


def test_close_is_idempotent():
    h = net.Host(port=0)
    h.close()
    h.close()


def test_full_host_tells_extra_peer_and_hangs_up(host):
    good = [net.connect(LOCAL, _port(host)) for _ in range(net.MAX_CLIENTS)]
    try:
        for i, c in enumerate(good):
            c.send({"t": "hello", "name": f"p{i}"})
        _poll_until(host, lambda g: sum(m.get("t") == "hello" for _, m in g) == net.MAX_CLIENTS)
        assert len(host.clients) == net.MAX_CLIENTS
        extra = _raw(host)
        try:
            buf = b""
            while b"\n" not in buf:
                chunk = extra.recv(4096)
                assert chunk, "EOF before full message"
                buf += chunk
            line, rest = buf.split(b"\n", 1)
            assert line == b'{"t":"full"}'
            assert rest == b""
            _assert_peer_eof(extra, timeout=1.5)
        finally:
            extra.close()
        assert len(host.clients) == net.MAX_CLIENTS
        good[0].send({"t": "ping"})
        got = _poll_until(host, lambda g: any(m.get("t") == "ping" for _, m in g))
        assert any(m.get("t") == "ping" for _, m in got)
    finally:
        for c in good:
            c.close()


def _client_and_cid(host):
    c = net.connect(LOCAL, _port(host))
    c.send({"t": "hello"})
    got = _poll_until(host, lambda g: any(m.get("t") == "hello" for _, m in g))
    return c, [cid for cid, m in got if m.get("t") == "hello"][0]


def _recv_until(c, pred, timeout=4.0):
    got = []
    end = time.time() + timeout
    while time.time() < end:
        got.extend(c.recv_all())
        if pred(got):
            break
        time.sleep(0.02)
    return got


def test_client_accepts_snapshot_larger_than_host_cap(host):
    c, cid = _client_and_cid(host)
    try:
        host.send(cid, {"t": "snap", "pad": "a" * (net.MAX_LINE + 1000)})
        got = _recv_until(c, lambda g: any(m.get("t") == "snap" for m in g))
        assert any(m.get("t") == "snap" for m in got)
        assert c.alive
    finally:
        c.close()


def test_client_drops_host_line_over_client_cap(host):
    c, cid = _client_and_cid(host)
    try:
        host.send(cid, {"t": "snap", "pad": "a" * (net.CLIENT_MAX_LINE + 1000)})
        got = _recv_until(c, lambda g: any(m.get("t") == "_closed" for m in g))
        assert any(m.get("t") == "_closed" for m in got)
        assert not any(m.get("t") == "snap" for m in got)
    finally:
        c.close()
