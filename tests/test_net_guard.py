"""Hostile-peer guards for rpg.net. All hosts use ephemeral ports (port 0)."""
import json
import math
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


def _boot_hosted_play():
    """Boot a live PlayScene host bound to an ephemeral loopback port."""
    from helpers import game
    from rpg.scenes.play import PlayScene
    from rpg.state import Character, GameState

    g = game()
    st = GameState()
    st.party = [Character("kael", 5)]
    st.map_id, st.pos = "brinehollow", (15, 10)
    g.state = st
    h = net.Host(port=0)
    scene = PlayScene(g, mode="campaign", host=h)
    g.reset(scene)
    return g, scene, h


def _step_until(g, pred, timeout=3.0):
    """Pump live PlayScene Game.step() until pred() holds or timeout expires."""
    end = time.time() + timeout
    while time.time() < end:
        g.step(1 / 30, [])
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def _send_line(sock, payload):
    raw = (
        payload
        if isinstance(payload, bytes)
        else (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    )
    sock.sendall(raw)


def _recv_json_lines(sock, timeout=0.3):
    """Read buffered newline-delimited JSON messages from a raw socket."""
    sock.settimeout(timeout)
    buf = b""
    out = []
    end = time.time() + timeout
    while time.time() < end:
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            break
        except OSError:
            break
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if line.strip():
                out.append(json.loads(line.decode("utf-8")))
        sock.settimeout(0.05)
    return out


def test_inp_merge_rejects_malformed_and_non_finite_values():
    """Inp.merge must clamp finite axes, reject NaN/Inf/overflow/bad types, and keep valid slots."""
    from rpg.action import Inp

    inp = Inp()
    inp.sel = 2
    for bad_root in (None, "not_a_dict", [1, 2], 42):
        inp.merge(bad_root)
    assert inp.mx == 0.0 and inp.my == 0.0 and inp.sel == 2 and inp.cast is None

    for bad_axis in (
        "not_a_float",
        None,
        [1],
        {"a": 1},
        float("nan"),
        float("inf"),
        float("-inf"),
        "NaN",
        "Infinity",
        "-Infinity",
        10**400,
        True,
    ):
        inp.mx = 0.5
        inp.my = -0.5
        inp.merge({"mx": bad_axis, "my": bad_axis})
        assert inp.mx == 0.0 and inp.my == 0.0, bad_axis
        assert math.isfinite(inp.mx) and math.isfinite(inp.my)
        assert inp.sel == 2 and inp.cast is None

    for bad_slot in (
        "bad",
        None,
        [1],
        {"a": 1},
        float("nan"),
        float("inf"),
        float("-inf"),
        "NaN",
        "Infinity",
        True,
    ):
        inp.merge({"sel": bad_slot, "cast": bad_slot})
        assert inp.sel == 2 and inp.cast is None, bad_slot

    inp.merge({"mx": 0.5, "my": -2.5, "cast": 5, "sel": 7, "atk": True, "dash": True})
    assert inp.mx == 0.5 and inp.my == -1.0
    assert inp.cast == 1 and inp.sel == 3
    assert inp.atk is True and inp.dash is True


def test_compile_spell_rejects_malformed_definitions():
    """SP.compile_spell must return None on non-dict or malformed els/mods/shape."""
    from rpg import spells as SP

    bad_defs = [
        None,
        "not_a_dict",
        123,
        ["fire"],
        {"els": 123, "shape": "bolt"},
        {"els": "fire", "shape": "bolt"},
        {"els": [["bad"]], "shape": "bolt"},
        {"els": ["fire", ["bad"]], "shape": "bolt"},
        {"els": ["fire"], "shape": ["bolt"]},
        {"els": ["fire"], "shape": 123},
        {"els": ["fire"], "shape": "bolt", "mods": 123},
        {"els": ["fire"], "shape": "bolt", "mods": "quick"},
        {"els": ["fire"], "shape": "bolt", "mods": [["bad"]]},
        {"els": ["fire"], "shape": "bolt", "mods": None},
    ]
    for bad in bad_defs:
        assert SP.compile_spell(bad) is None, bad

    good = SP.compile_spell({"els": ["fire"], "shape": "bolt"})
    assert good is not None and good["name"] == "Fire Bolt"


def test_play_host_survives_malformed_input_after_hello(thread_errors):
    """Malformed input field types and NaN/Inf after hello must never crash PlayScene.step."""
    from rpg import settings as S

    g, scene, h = _boot_hosted_play()
    s = _raw(h)
    good = None
    try:
        _send_line(s, {"t": "hello", "version": S.VERSION, "name": "BadInput", "cls": "mage"})
        assert _step_until(g, lambda: len(scene.net_clients) == 1)
        cid = next(iter(scene.net_clients))
        pid = scene.net_clients[cid]["pid"]
        actor = scene.sim.player(pid)
        assert actor is not None
        x0, y0 = actor.x, actor.y

        _send_line(s, b'{"t":"input","mx":"not_a_float","my":"bad","sel":1}\n')
        assert _step_until(g, lambda: actor.sel == 1)
        _send_line(s, b'{"t":"input","mx":NaN,"my":Infinity,"cast":NaN,"sel":2}\n')
        assert _step_until(g, lambda: actor.sel == 2)
        _send_line(s, b'{"t":"input","mx":-Infinity,"my":[1],"cast":"bad","sel":Infinity}\n')
        _send_line(s, b'{"t":"input","mx":{"a":1},"my":null,"cast":{"b":2},"sel":null}\n')
        _send_line(s, b'{"t":"input","mx":' + b"9" * 400 + b',"my":0,"sel":3}\n')
        assert _step_until(g, lambda: actor.sel == 3)

        assert math.isfinite(actor.x) and math.isfinite(actor.y)
        assert math.isfinite(actor.fx) and math.isfinite(actor.fy)
        assert (actor.x, actor.y) == (x0, y0)

        good = net.connect(LOCAL, _port(h))
        good.send({"t": "hello", "version": S.VERSION, "name": "GoodPeer", "cls": "cleric"})
        assert _step_until(g, lambda: len(scene.net_clients) == 2)
        got = _recv_until(good, lambda msgs: any(m.get("t") == "welcome" for m in msgs))
        assert any(m.get("t") == "welcome" for m in got)
    finally:
        if good is not None:
            good.close()
        s.close()
        scene.end_net("test done")


def test_play_host_survives_malformed_spells_after_hello(thread_errors):
    """Malformed spells payloads after hello must never crash PlayScene.poll_net or Sim.cast."""
    from rpg import settings as S
    from rpg import spells as SP

    g, scene, h = _boot_hosted_play()
    s = _raw(h)
    try:
        _send_line(s, {"t": "hello", "version": S.VERSION, "name": "BadSpell", "cls": "mage"})
        assert _step_until(g, lambda: len(scene.net_clients) == 1)
        cid = next(iter(scene.net_clients))
        actor = scene.sim.player(scene.net_clients[cid]["pid"])
        assert actor is not None

        _send_line(
            s,
            {
                "t": "spells",
                "spells": [
                    "not_a_dict",
                    {"els": 123, "shape": "bolt"},
                    {"els": [["bad"]], "shape": "bolt"},
                ],
            },
        )
        _send_line(
            s,
            {
                "t": "spells",
                "spells": [
                    {"els": ["fire"], "shape": ["bolt"]},
                    {"els": ["fire"], "shape": "bolt", "mods": 123},
                    {"els": ["fire"], "shape": "bolt", "mods": [["bad"]]},
                ],
            },
        )
        _send_line(s, {"t": "spells", "spells": "not_a_list"})
        _send_line(s, {"t": "spells", "spells": []})
        _send_line(s, {"t": "input", "cast": 3, "sel": 3})
        assert _step_until(g, lambda: actor.sel == 3)
        assert len(actor.char.spells) == 4
        assert len(actor.compiled) == 4
        assert all(sp is None for sp in actor.compiled)

        valid = SP.make(["fire", "ice"], "bolt", ["quick"])
        _send_line(s, {"t": "spells", "spells": [valid, None, None, None]})
        assert _step_until(
            g,
            lambda: actor.compiled[0] is not None and actor.compiled[0]["name"] == "Swift Shatter Bolt",
        )
        assert len(actor.char.spells) == 4
    finally:
        s.close()
        scene.end_net("test done")


def test_play_host_guards_duplicate_and_malformed_hello(thread_errors):
    """Malformed initial hello and repeated hello on an existing cid must not crash or spawn duplicates."""
    from rpg import settings as S

    g, scene, h = _boot_hosted_play()
    s1 = _raw(h)
    s2 = _raw(h)
    try:
        _send_line(s1, {"t": "hello", "version": S.VERSION, "cls": ["unhashable"], "name": ["bad_name"]})
        assert _step_until(g, lambda: len(scene.net_clients) == 1)
        cid1 = next(iter(scene.net_clients))
        assert scene.net_clients[cid1]["name"] == f"Player{cid1}"
        assert len(scene.sim.heroes()) == 2

        _send_line(s2, {"t": "hello", "version": S.VERSION, "cls": "warrior", "name": "Second"})
        assert _step_until(g, lambda: len(scene.net_clients) == 2)
        heroes_after_second = len(scene.sim.heroes())
        assert heroes_after_second == 3

        _send_line(s1, {"t": "hello", "version": S.VERSION, "cls": ["unhashable"], "name": "DupeBad"})
        _send_line(s1, {"t": "hello", "version": S.VERSION, "cls": "cleric", "name": "DupeGood"})
        _send_line(s1, {"t": "hello", "version": "0.0.0", "cls": "mage", "name": "DupeVer"})
        _send_line(s1, {"t": "input", "sel": 2})
        actor1 = scene.sim.player(scene.net_clients[cid1]["pid"])
        assert _step_until(g, lambda: actor1.sel == 2)

        assert len(scene.sim.heroes()) == heroes_after_second
        assert len(scene.net_clients) == 2
        assert scene.net_clients[cid1]["name"] == f"Player{cid1}"
        msgs1 = _recv_json_lines(s1)
        assert sum(1 for m in msgs1 if m.get("t") == "welcome") == 1
        assert not any(m.get("t") == "end" for m in msgs1)
    finally:
        s1.close()
        s2.close()
        scene.end_net("test done")


def test_play_host_rejects_version_mismatch_for_v2_1_0(thread_errors):
    """PlayScene.poll_net must enforce VERSION == '2.1.0' and reject missing or stale versions."""
    from rpg import settings as S

    assert S.VERSION == "2.1.0"
    g, scene, h = _boot_hosted_play()
    good = None
    try:
        for bad_hello in (
            {"t": "hello", "name": "Stale", "cls": "mage", "version": "2.0.0"},
            {"t": "hello", "name": "NoVer", "cls": "mage"},
            {"t": "hello", "name": "NumVer", "cls": "mage", "version": 210},
            {"t": "hello", "name": "BoolVer", "cls": "mage", "version": True},
            {"t": "hello", "name": "ListVer", "cls": "mage", "version": ["2.1.0"]},
        ):
            c = net.connect(LOCAL, _port(h))
            try:
                c.send(bad_hello)
                got = []

                def got_end(conn=c, buf=got):
                    buf.extend(conn.recv_all())
                    return any(m.get("t") == "end" for m in buf)

                assert _step_until(g, got_end, timeout=3.0), (bad_hello, got)
                ends = [m for m in got if m.get("t") == "end"]
                assert ends and "2.1.0" in ends[-1].get("reason", ""), (bad_hello, got)
                assert not any(m.get("t") == "welcome" for m in got)
            finally:
                c.close()
            _step_until(g, lambda: True, timeout=0.05)
        assert len(scene.net_clients) == 0
        assert len(scene.sim.heroes()) == 1

        good = net.connect(LOCAL, _port(h))
        good.send({"t": "hello", "name": "Valid210", "cls": "cleric", "version": S.VERSION})
        assert _step_until(g, lambda: len(scene.net_clients) == 1)
        got = _recv_until(good, lambda msgs: any(m.get("t") == "welcome" for m in msgs))
        assert any(m.get("t") == "welcome" for m in got)
    finally:
        if good is not None:
            good.close()
        scene.end_net("test done")


def _boot_client_against_host(host):
    from helpers import game
    from rpg.scenes.netplay import ClientScene

    g = game()
    c = net.connect(LOCAL, _port(host))
    c.send({"t": "hello", "name": "Client", "cls": "mage"})
    got = _poll_until(host, lambda msgs: any(m.get("t") == "hello" for _, m in msgs))
    cid = [i for i, m in got if m.get("t") == "hello"][0]
    cs = ClientScene(g, c, "Client")
    g.reset(cs)
    return g, cs, c, cid


def _valid_snap():
    return {
        "t": "snap",
        "map": "brinehollow",
        "mode": "campaign",
        "actors": [[1, 0, "lyra", 376.0, 170.0, "up", 0, 50, 50, 0, "Lyra", 0, "", 1, 0]],
        "proj": [],
        "zones": [],
        "party": [["Lyra", 50, 50, 20, 20, 5, 1, "lyra", 0, 0.0]],
        "hidden": [],
        "ev": [],
        "banner": None,
        "hud": {
            "id": 1,
            "slots": [["Fire Bolt", 4, 0.0, [255, 120, 40]], None, None, None],
            "sel": 0,
            "pot": 2,
            "eth": 1,
            "gold": 50,
            "dash": 0.0,
            "aim": None,
        },
    }


def _pump_client_msg(host, cid, g, msg, frames=10):
    host.send(cid, msg)
    for _ in range(frames):
        g.step(1 / 30, [])
        time.sleep(0.004)


def test_client_scene_survives_hostile_hud_and_warn_over_socket(host, thread_errors):
    """ClientScene.draw and View must survive malformed hud types, NaN/overflow numbers, and bad warn events."""
    from rpg.scenes.netplay import _draw_client_world, client_interact_target

    g, cs, c, cid = _boot_client_against_host(host)
    try:
        _pump_client_msg(host, cid, g, {"t": "welcome", "pid": 1, "mode": "campaign", "cls": "mage", "spells": [], "name": "Lyra"})
        _pump_client_msg(host, cid, g, _valid_snap())
        assert cs.pid == 1 and cs.snap is not None

        hostile_snaps = [
            dict(_valid_snap(), hud=None),
            dict(_valid_snap(), hud=[1]),
            dict(_valid_snap(), hud=True),
            dict(_valid_snap(), hud="bad"),
            dict(_valid_snap(), hud=123),
            dict(_valid_snap(), hud={
                "id": 1,
                "slots": [
                    ["LongSingleWord", True, float("nan"), [999, -5, "x"]],
                    ["OverflowCost", 10**400, float("inf"), [255, 255, 255]],
                    "bad",
                    None,
                ],
                "sel": True,
                "pot": "bad",
                "eth": 10**400,
                "gold": None,
                "dash": float("nan"),
                "aim": True,
            }),
            dict(_valid_snap(), hud={
                "slots": "not_a_list",
                "sel": 10**400,
                "dash": 10**400,
                "aim": 10**400,
            }),
            dict(
                _valid_snap(),
                actors=[
                    [1, 0, "lyra", 376.0, 170.0, "up", 0, 50, 50, 0, "Lyra", 0, "", 1, 0],
                    [2, 1, "slime", 1e40, 1e40, "down", 0, 10, 10, 0, "Far", 0, "", -1, 0],
                ],
                hud={"slots": [], "sel": 0, "dash": 0.0, "aim": 2},
            ),
            dict(_valid_snap(), ev=[
                {"k": "warn"},
                {"k": "warn", "x": True, "y": 10, "x2": 20, "y2": 20},
                {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "d": True},
                {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "w": False},
                {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "d": float("nan")},
                {"k": "warn", "x": 1e400, "y": 0, "x2": 10, "y2": 10},
                {"k": "warn", "x": 10**20, "y": 0, "x2": 10**20 + 10, "y2": 10},
            ]),
        ]
        for snap in hostile_snaps:
            _pump_client_msg(host, cid, g, snap, frames=4)
            cs.draw(g.screen)
            _draw_client_world(cs, g.screen, cs.snap, cs.statics())
            client_interact_target(cs, cs.snap)
        assert cs.ended is None and g.scene is cs
    finally:
        c.close()


def test_client_scene_rejects_malformed_welcome_and_bool_pid(host, thread_errors):
    """ClientScene.update and View must ignore malformed welcomes and never match bool pid=True to pid=1."""
    from rpg.scenes.netplay import client_interact_target

    g, cs, c, cid = _boot_client_against_host(host)
    try:
        for bad_welcome in (
            {"t": "welcome"},
            {"t": "welcome", "pid": True, "spells": 123},
            {"t": "welcome", "pid": "bad", "spells": None},
        ):
            _pump_client_msg(host, cid, g, bad_welcome, frames=4)
            assert cs.pid is None
            cs.draw(g.screen)

        _pump_client_msg(host, cid, g, {"t": "welcome", "pid": 1, "mode": "campaign", "cls": "mage", "spells": [], "name": "Lyra"})
        _pump_client_msg(host, cid, g, _valid_snap())
        assert cs.pid == 1 and client_interact_target(cs, cs.snap) is not None

        bool_pid_snap = dict(
            _valid_snap(),
            actors=[[99, 1, "slime", 376.0, 170.0, "up", 0, 33, 50, 0, "Spoof", 0, "", True, 0]],
            party=[["Spoof", 33, 50, 20, 20, 5, True, "lyra", 0, 0.0]],
        )
        cs.view.my_hp = None
        assert client_interact_target(cs, bool_pid_snap) is None
        cs.view.draw(g.screen, bool_pid_snap, 1, None, [], set())
        assert cs.view.my_hp is None, "View.draw must not treat bool pid=True as integer pid=1"
    finally:
        c.close()


def test_client_scene_survives_hostile_actors_and_dir_over_socket(host, thread_errors):
    """ClientScene.draw, View, and client_interact_target must survive short rows and corrupt actor fields/dir."""
    from rpg.scenes.netplay import _draw_client_world, client_interact_target, interp_snapshot

    g, cs, c, cid = _boot_client_against_host(host)
    try:
        _pump_client_msg(host, cid, g, {"t": "welcome", "pid": 1, "mode": "campaign", "cls": "mage", "spells": [], "name": "Lyra"})
        _pump_client_msg(host, cid, g, _valid_snap())

        hostile_actor_snaps = [
            dict(_valid_snap(), actors=[[1, 0, "lyra", 376.0, 170.0], [2, 1], "junk"]),
            dict(_valid_snap(), actors=None),
            dict(_valid_snap(), actors=[[1, 0, "lyra", 376.0, 170.0, "up", 0, 50, 50, True, "Lyra", 0, "", True, 0]]),
            dict(_valid_snap(), actors=[[1, 0, "lyra", 376.0, 170.0, "up", 0, 50, 50, "bad", "Lyra", 0, "", 1, 0]]),
            dict(_valid_snap(), actors=[[1, 0, "lyra", 376.0, 170.0, "diag", 0, 50, 50, 0, "Lyra", 0, "", 1, 0]]),
            dict(_valid_snap(), actors=[[1, 0, "lyra", 376.0, 170.0, ["down"], 0, 50, 50, 0, "Lyra", 0, "", 1, 0]]),
            dict(_valid_snap(), actors=[[1, 0, ["lyra"], float("nan"), 10**400, None, "bad", "bad", None, None, 123, "bad", 123, 1, "bad"]]),
        ]
        for snap in hostile_actor_snaps:
            _pump_client_msg(host, cid, g, snap, frames=3)
            cs.draw(g.screen)
            cleaned = interp_snapshot(cs.snap_prev, snap, 0.5)
            _draw_client_world(cs, g.screen, cleaned, cs.statics())
            client_interact_target(cs, cleaned)
        assert cs.ended is None and g.scene is cs
    finally:
        c.close()


def test_client_scene_survives_hostile_snap_containers_and_arena_scores(host, thread_errors):
    """ClientScene must survive corrupt party/zones/proj/hidden/banner/ev/map/flags/inv and arena scores."""
    from rpg.scenes.netplay import _draw_client_world, client_interact_target, interp_snapshot

    g, cs, c, cid = _boot_client_against_host(host)
    try:
        _pump_client_msg(host, cid, g, {"t": "welcome", "pid": 1, "mode": "campaign", "cls": "mage", "spells": [], "name": "Lyra"})
        _pump_client_msg(host, cid, g, _valid_snap())

        hostile_payloads = [
            dict(_valid_snap(), party="bad"),
            dict(_valid_snap(), party=[["Lyra"], ["Lyra", "bad", 50, 10**400, 20, 5, True, "lyra", 0, "bad"]]),
            dict(_valid_snap(), zones=[[100, 100, -5, [255, 0, 0], 1.0], [100, 100]]),
            dict(_valid_snap(), proj=[[100, 100], [100, 100, -1, "bad", "bolt"]]),
            dict(_valid_snap(), hidden=[["unhashable"]]),
            dict(_valid_snap(), banner=["OnlyOne"]),
            dict(_valid_snap(), banner=True),
            dict(_valid_snap(), ev="not_a_list"),
            dict(_valid_snap(), ev=["bad_item", {}, {"k": "pop"}]),
            dict(_valid_snap(), mode="arena", actors=[[1, 0, "lyra", 376.0, 170.0, "up", 0, 50, 50, 0, 123, 0, "", 1, "bad"], [2, 0]]),
            dict(_valid_snap(), map="bogus_map"),
            dict(_valid_snap(), map=["brinehollow"]),
            dict(_valid_snap(), flags=None, opened=None, inv="bad", quests={"main": "bad"}),
            dict(_valid_snap(), flags=["met_elder"], inv={"shard_1": "bad"}),
        ]
        for snap in hostile_payloads:
            _pump_client_msg(host, cid, g, snap, frames=3)
            cs.draw(g.screen)
            cleaned = interp_snapshot(cs.snap_prev, snap, 0.5)
            _draw_client_world(cs, g.screen, cleaned, cs.statics())
            client_interact_target(cs, cleaned)

        cs.show_map = True
        _pump_client_msg(host, cid, g, dict(_valid_snap(), actors=[[1, 0, "lyra", "bad", None], "junk"]), frames=3)
        cs.draw(g.screen)
        assert cs.ended is None and g.scene is cs
    finally:
        cs.show_map = False
        c.close()

