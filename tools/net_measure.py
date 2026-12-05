"""Measure v2 co-op 20 Hz snapshot sizes and bandwidth at live 60 FPS on loopback and local LAN IP.

Usage: python tools/net_measure.py [game_seconds=10]
"""
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game  # noqa: E402
from rpg import net, settings as S  # noqa: E402
from rpg.scenes.play import PlayScene  # noqa: E402
from rpg.state import Character, GameState  # noqa: E402

DT = 1 / 60


def measure(mid, pos, addr, n_clients=1, game_seconds=10.0, seed=0):
    """Run a seeded 60 FPS host + n_clients on (mid, pos, addr) for game_seconds and measure 20 Hz snaps."""
    random.seed(seed)
    g = game()
    st = GameState()
    st.party = [Character("kael", 8), Character("lyra", 8), Character("brom", 8)]
    st.map_id, st.pos = mid, pos
    st.flags.update({"met_lyra", "boss_thornmother"})
    g.state = st
    host = net.Host(port=0, bind=net.LAN)
    g.reset(PlayScene(g, host=host))
    p = g.scene
    conns = []
    sizes = [[] for _ in range(n_clients)]
    try:
        classes = ["mage", "cleric", "warrior"]
        for i in range(n_clients):
            c = net.connect(addr, host.port)
            c.send({"t": "hello", "name": f"Probe{i + 1}", "cls": classes[i % 3], "version": S.VERSION})
            conns.append(c)
        welcomed = [False] * n_clients
        for _ in range(240):
            g.step(DT, [])
            for i, c in enumerate(conns):
                for m in c.recv_all():
                    if m.get("t") == "welcome":
                        welcomed[i] = True
            if all(welcomed):
                break
            time.sleep(0.003)
        assert all(welcomed), f"clients failed welcome on {addr}:{host.port}"
        p.net_acc = 0.0
        time.sleep(0.02)
        for c in conns:
            c.recv_all()
        steps = int(round(game_seconds / DT))
        for step_i in range(steps):
            if step_i % 6 == 0:
                for i, c in enumerate(conns):
                    cast_slot = 0 if (mid == "thornwood" and step_i % 48 == 0) else None
                    c.send({"t": "input", "mx": 1 if ((step_i // 30 + i) % 2 == 0) else -1,
                            "my": 0, "cast": cast_slot, "sel": 0})
            g.step(DT, [])
            time.sleep(0.001)
            for i, c in enumerate(conns):
                for m in c.recv_all():
                    if m.get("t") == "snap":
                        raw = (json.dumps(m, separators=(",", ":")) + "\n").encode("utf-8")
                        sizes[i].append(len(raw))
        deadline = time.time() + 0.3
        while time.time() < deadline:
            for i, c in enumerate(conns):
                for m in c.recv_all():
                    if m.get("t") == "snap":
                        raw = (json.dumps(m, separators=(",", ":")) + "\n").encode("utf-8")
                        sizes[i].append(len(raw))
            time.sleep(0.01)
        assert p.map["id"] == mid, f"host warped unexpectedly from {mid} to {p.map['id']}"
    finally:
        for c in conns:
            c.close()
        host.close()
    all_snaps = [b for per in sizes for b in per]
    total_all = sum(all_snaps)
    c0 = sizes[0]
    mean0 = sum(c0) / len(c0) if c0 else 0.0
    max_b = max(all_snaps) if all_snaps else 0
    per_client_bps = (sum(c0) / game_seconds) if game_seconds > 0 else 0.0
    host_bps = (total_all / game_seconds) if game_seconds > 0 else 0.0
    return {"map": mid, "addr": addr, "clients": n_clients, "snaps": len(c0),
            "mean_b": mean0, "max_b": max_b, "client_bps": per_client_bps, "host_bps": host_bps}


if __name__ == "__main__":
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    lan_ip = net.local_ips()[0]
    addrs = ["127.0.0.1"] if lan_ip == "127.0.0.1" else ["127.0.0.1", lan_ip]
    targets = [("brinehollow", (15, 10), 1), ("thornwood", (19, 22), 1), ("thornwood", (19, 22), 3)]
    for mid, pos, nc in targets:
        for addr in addrs:
            r = measure(mid, pos, addr, n_clients=nc, game_seconds=secs)
            print(f"NET {r['map']:12s} {r['addr']:15s} c={r['clients']} snaps={r['snaps']:3d} "
                  f"mean={r['mean_b']:7.1f}B max={r['max_b']:5d}B "
                  f"peer={r['client_bps']:8.1f}B/s host={r['host_bps']:9.1f}B/s")
