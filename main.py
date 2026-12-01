"""Shards of the Sunken Crown - entry point."""
import os
import sys
import traceback


def main():
    from rpg import settings as S
    from rpg.engine import Game
    from rpg.scenes.title import TitleScene
    try:
        game = Game()
        game.push(TitleScene(game))
        game.run()
    except Exception:
        log = os.path.join(S.base_dir(), "crash.log")
        with open(log, "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
