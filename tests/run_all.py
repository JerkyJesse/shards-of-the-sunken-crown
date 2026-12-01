"""Run every headless test module without needing pytest: python run_all.py"""
import importlib
import time

MODULES = ["test_reach", "test_game", "test_action"]

if __name__ == "__main__":
    total = 0
    for name in MODULES:
        mod = importlib.import_module(name)
        for attr in dir(mod):
            if attr.startswith("test_") and callable(getattr(mod, attr)):
                t = time.time()
                getattr(mod, attr)()
                total += 1
                print(f"PASS {name}.{attr} ({time.time() - t:.1f}s)")
    print(f"all {total} tests passed")
