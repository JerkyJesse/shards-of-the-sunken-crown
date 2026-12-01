"""Turn-based party combat."""
import math
import random

import pygame

from .. import assets, db, settings as S, ui
from ..engine import Scene, is_confirm, is_cancel, key_dir

ELEM_COL = {"fire": (255, 140, 40), "ice": (140, 220, 255), "bolt": (255, 240, 90), "holy": (255, 255, 220),
            "dark": (170, 80, 220), "water": (70, 150, 255), "earth": (170, 120, 60), None: (240, 120, 255)}


class Battler:
    def __init__(self, ref=None, enemy_id=None):
        self.ref = ref
        self.enemy_id = enemy_id
        self.buffs = {}
        self.defending = False
        self.flash = 0.0
        self.shake = 0.0
        self.offset = 0.0
        self.fade = 1.0
        self.pos = (0, 0)
        if enemy_id:
            d = db.ENEMIES[enemy_id]
            self.data = d
            self.name = d["name"]
            self._hp = d["hp"]
            self.max_hp_ = d["hp"]
            self._mp = 999
            self.status = set()
            self.image = assets.enemy_image(d["sprite"], d.get("palette", 0), d.get("boss", False))
        else:
            self.data = None
            self.name = ref.name

    @property
    def is_enemy(self):
        return self.enemy_id is not None

    @property
    def hp(self):
        return self._hp if self.is_enemy else self.ref.hp

    @hp.setter
    def hp(self, v):
        v = int(max(0, min(v, self.max_hp)))
        if self.is_enemy:
            self._hp = v
        else:
            self.ref.hp = v

    @property
    def mp(self):
        return self._mp if self.is_enemy else self.ref.mp

    @mp.setter
    def mp(self, v):
        if self.is_enemy:
            self._mp = v
        else:
            self.ref.mp = int(max(0, min(v, self.ref.max_mp)))

    @property
    def max_hp(self):
        return self.max_hp_ if self.is_enemy else self.ref.max_hp

    @property
    def status(self):
        return self._status if self.is_enemy else self.ref.status

    @status.setter
    def status(self, v):
        if self.is_enemy:
            self._status = v
        else:
            self.ref.status = v

    @property
    def alive(self):
        return self.hp > 0

    def base(self, stat):
        if self.is_enemy:
            return self.data[stat]
        return self.ref.stat(stat)

    def stat(self, stat):
        mult = 1.0 + self.buffs.get(stat, (0, 0))[0]
        return max(1, self.base(stat) * mult)

    def immune(self):
        if self.is_enemy:
            return set(self.data.get("immune", []))
        return self.ref.immunities()

    def element_mod(self, elem):
        if not elem or not self.is_enemy:
            return 1.0
        if elem in self.data["absorb"]:
            return -1.0
        if elem in self.data["weak"]:
            return 1.5
        if elem in self.data["resist"]:
            return 0.5
        return 1.0


class Popup:
    def __init__(self, text, x, y, color, delay=0.0):
        self.text, self.x, self.y, self.color = text, x, y, color
        self.t = -delay

    def alive(self):
        return self.t < 1.1


class Particle:
    def __init__(self, x, y, vx, vy, color, life, size=2):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.color, self.life, self.size = color, life, size
        self.t = 0.0


class BattleScene(Scene):
    def __init__(self, game, enemy_ids, bg="field", boss=False, music=None):
        super().__init__(game)
        self.st = game.state
        self.boss = boss
        self.bg = assets.battle_bg(bg)
        self.music = music or ("boss" if boss else "battle")
        self.result = None
        self.enemies = []
        names = {}
        for eid in enemy_ids:
            b = Battler(enemy_id=eid)
            names[b.name] = names.get(b.name, 0) + 1
            self.enemies.append(b)
        counts = {}
        for b in self.enemies:
            if names[b.name] > 1:
                counts[b.name] = counts.get(b.name, 0) + 1
                b.name = f"{b.name} {'ABCD'[counts[b.name] - 1]}"
        self.party = [Battler(ref=m) for m in self.st.party]
        self.layout()
        self.popups = []
        self.particles = []
        self.message = ""
        self.msg_t = 0.0
        self.mode = "intro"
        self.intro_t = 0.0
        self.seq = None
        self.wait = 0.0
        self.actions = []
        self.cur = 0
        self.menu = None
        self.submenu = None
        self.sub_kind = None
        self.target_mode = None
        self.target_idx = 0
        self.pending = None
        self.slash = []
        self.shake = 0.0
        self.time = 0.0
        self.round = 0
        self.log = []
        self.cmd_menu = ui.Menu(["Attack", "Skill", "Item", "Defend", "Run"], (8, 220, 120, 96), row_h=16)

    # -------------------------------------------------------------- setup
    def layout(self):
        n = len(self.enemies)
        total_w = sum(b.image.get_width() for b in self.enemies) + 16 * (n - 1)
        x = max(10, 150 - total_w // 2)
        for i, b in enumerate(self.enemies):
            w, h = b.image.get_size()
            y = 190 - h + (12 if i % 2 else 0) * (n > 2)
            b.pos = (x + w // 2, y + h // 2)
            b.rect = pygame.Rect(x, y, w, h)
            x += w + 16
        for i, p in enumerate(self.party):
            x, y = 372 + i * 16, 64 + i * 46
            p.pos = (x + 24, y + 24)
            p.rect = pygame.Rect(x, y, 48, 48)

    def enter(self):
        self.game.audio.sfx("encounter")
        self.game.audio.music(self.music)

    # -------------------------------------------------------------- helpers
    def alive_enemies(self):
        return [e for e in self.enemies if e.alive]

    def alive_party(self):
        return [p for p in self.party if p.alive]

    def say(self, msg):
        self.message = msg
        self.log.append(msg)

    def popup(self, b, text, color, delay=0.0):
        self.popups.append(Popup(str(text), b.pos[0], b.rect.top - 4, color, delay))

    def burst(self, b, color, n=18, spread=60, up=False, life=0.6):
        cx, cy = b.pos
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = random.uniform(spread * 0.3, spread)
            vy = -abs(math.sin(a) * sp) if up else math.sin(a) * sp
            self.particles.append(Particle(cx + random.uniform(-10, 10), cy + random.uniform(-10, 10),
                                           math.cos(a) * sp * (0.3 if up else 1), vy, color,
                                           random.uniform(life * 0.5, life), random.choice((1, 2, 2, 3))))

    def able(self, b):
        return b.alive and "sleep" not in b.status and "stun" not in b.status

    def next_member(self, start):
        for i in range(start, len(self.party)):
            if self.able(self.party[i]):
                return i
        return None

    # -------------------------------------------------------------- input
    def handle_event(self, ev):
        if self.mode == "command":
            self.handle_command(ev)
        elif self.mode in ("victory_wait", "defeat_wait"):
            if is_confirm(ev):
                self.advance_seq_now = True

    def handle_command(self, ev):
        if self.target_mode:
            self.handle_target(ev)
            return
        if self.submenu:
            r = self.submenu.handle(ev, self.game.audio)
            if not r:
                return
            if r[0] == "cancel":
                self.submenu = None
                return
            if r[0] == "select":
                key = self.sub_keys[r[1]]
                if self.sub_kind == "skill":
                    sk = db.SKILLS[key]
                    self.pending = ("skill", key)
                    self.begin_target(sk["target"])
                else:
                    it = db.ITEMS[key]
                    self.pending = ("item", key)
                    self.begin_target(it["target"])
            return
        r = self.cmd_menu.handle(ev, self.game.audio)
        if not r:
            return
        if r[0] == "cancel":
            self.back_member()
            return
        if r[0] != "select":
            return
        choice = r[1]
        member = self.party[self.cur]
        if choice == 0:
            self.pending = ("attack", None)
            self.begin_target("enemy")
        elif choice == 1:
            skills = member.ref.skills()
            self.sub_keys = skills
            opts = [(db.SKILLS[s]["name"], member.mp >= db.SKILLS[s]["mp"], str(db.SKILLS[s]["mp"])) for s in skills]
            self.submenu = ui.Menu(opts, (132, 196, 220, 120), row_h=16)
            self.sub_kind = "skill"
        elif choice == 2:
            items = self.st.items_of("consumable")
            reserved = {}
            for a in self.actions:
                if a[1] == "item":
                    reserved[a[2]] = reserved.get(a[2], 0) + 1
            items = [(k, n - reserved.get(k, 0)) for k, n in items if n - reserved.get(k, 0) > 0]
            self.sub_keys = [k for k, _ in items]
            opts = [(db.ITEMS[k]["name"], True, f"x{n}") for k, n in items]
            if not opts:
                self.game.audio.sfx("buzz")
                return
            self.submenu = ui.Menu(opts, (132, 196, 220, 120), row_h=16)
            self.sub_kind = "item"
        elif choice == 3:
            self.commit(("defend", None, None))
        elif choice == 4:
            if self.boss:
                self.game.audio.sfx("buzz")
                self.say("There's no escape!")
                return
            self.actions = [a for a in self.actions if False]
            self.mode = "execute"
            self.seq = self.run_flee()

    def begin_target(self, kind):
        self.target_mode = kind
        if kind == "enemy":
            alive = self.alive_enemies()
            self.target_list = alive
        elif kind == "ally":
            self.target_list = self.alive_party()
        elif kind == "dead_ally":
            self.target_list = [p for p in self.party if not p.alive]
            if not self.target_list:
                self.game.audio.sfx("buzz")
                self.target_mode = None
                return
        elif kind == "self":
            self.target_list = [self.party[self.cur]]
        else:
            self.target_list = None
        self.target_idx = 0
        if kind == "ally" and self.party[self.cur] in self.target_list:
            self.target_idx = self.target_list.index(self.party[self.cur])
        if kind == "none":
            self.finish_target()

    def handle_target(self, ev):
        d = key_dir(ev)
        if d and self.target_list:
            self.target_idx = (self.target_idx + (d[0] or d[1])) % len(self.target_list)
            self.game.audio.sfx("cursor")
        elif is_confirm(ev):
            self.game.audio.sfx("confirm")
            self.finish_target()
        elif is_cancel(ev):
            self.game.audio.sfx("cancel")
            self.target_mode = None

    def finish_target(self):
        kind, key = self.pending
        tm = self.target_mode
        if tm in ("enemy", "ally", "dead_ally", "self"):
            target = self.target_list[self.target_idx]
        else:
            target = tm
        self.target_mode = None
        self.submenu = None
        self.commit((kind, key, target))

    def commit(self, act):
        member = self.party[self.cur]
        self.actions.append((member,) + act)
        nxt = self.next_member(self.cur + 1)
        if nxt is None:
            self.start_round()
        else:
            self.cur = nxt
            self.cmd_menu.index = 0

    def back_member(self):
        for i in range(self.cur - 1, -1, -1):
            if self.able(self.party[i]):
                self.actions = [a for a in self.actions if a[0] is not self.party[i] and
                                self.party.index(a[0]) < i]
                self.cur = i
                return

    # -------------------------------------------------------------- round flow
    def begin_command_phase(self):
        self.actions = []
        for p in self.party:
            p.defending = False
        nxt = self.next_member(0)
        if nxt is None:
            self.start_round()
            return
        self.cur = nxt
        self.cmd_menu.index = 0
        self.mode = "command"
        self.say("")

    def start_round(self):
        self.round += 1
        for e in self.alive_enemies():
            n = 2 if (e.data["boss"] and len(self.alive_enemies()) == 1) else 1
            for _ in range(n):
                self.actions.append(self.enemy_ai(e))
        for p in self.party:
            if p.alive and not self.able(p) and not any(a[0] is p for a in self.actions):
                self.actions.append((p, "skip", None, None))
        for e in self.enemies:
            e.defending = False
        order = sorted(self.actions, key=lambda a: -(a[0].stat("agi") * random.uniform(0.8, 1.2) +
                                                      (1000 if a[1] == "defend" else 0)))
        self.mode = "execute"
        self.seq = self.run_round(order)

    def enemy_ai(self, e):
        if not self.able(e):
            return (e, "skip", None, None)
        opts = [("attack", 3)] + list(e.data["skills"])
        choices = []
        for key, w in opts:
            if key != "attack":
                sk = db.SKILLS[key]
                if sk["kind"] == "heal" and e.hp > e.max_hp * 0.5:
                    continue
                if sk["kind"] == "buff" and sk["buff"][0] in e.buffs:
                    continue
            choices.append((key, w))
        total = sum(w for _, w in choices)
        r = random.uniform(0, total)
        for key, w in choices:
            r -= w
            if r <= 0:
                break
        targets = self.alive_party()
        tgt = random.choice(targets) if targets else None
        if key == "attack":
            return (e, "attack", None, tgt)
        sk = db.SKILLS[key]
        if sk["target"] == "self":
            return (e, "skill", key, e)
        if sk["target"] == "enemies":
            return (e, "skill", key, "enemies")
        return (e, "skill", key, tgt)

    def run_round(self, order):
        for act in order:
            user = act[0]
            if not user.alive or not self.alive_enemies() or not self.alive_party():
                continue
            yield from self.perform(act)
            if not self.alive_enemies():
                break
            if not self.alive_party():
                break
        if self.alive_enemies() and self.alive_party():
            yield from self.end_of_round()
        if not self.alive_enemies():
            yield from self.run_victory()
        elif not self.alive_party():
            yield from self.run_defeat()
        else:
            self.begin_command_phase()

    def end_of_round(self):
        any_fx = False
        for b in self.party + self.enemies:
            if not b.alive:
                continue
            if "poison" in b.status:
                dmg = max(1, int(b.max_hp * 0.07)) if not b.is_enemy or not b.data["boss"] else int(b.max_hp * 0.02)
                b.hp -= dmg
                self.popup(b, dmg, (190, 120, 255))
                any_fx = True
                if not b.alive:
                    self.say(f"{b.name} succumbs to poison!")
                    yield from self.kill_anim(b)
            if "regen" in b.buffs:
                heal = int(b.max_hp * b.buffs["regen"][0])
                b.hp += heal
                self.popup(b, heal, S.HEAL_COL)
                any_fx = True
            if "sleep" in b.status and random.random() < 0.3:
                b.status.discard("sleep")
                self.popup(b, "Awake", S.UI_TEXT)
            for k in list(b.buffs):
                amt, turns = b.buffs[k]
                if turns <= 1:
                    del b.buffs[k]
                else:
                    b.buffs[k] = (amt, turns - 1)
        if any_fx:
            yield 0.6

    # -------------------------------------------------------------- actions
    def perform(self, act):
        user, kind, key, target = act
        if kind == "skip":
            if "stun" in user.status:
                user.status.discard("stun")
                self.say(f"{user.name} is stunned and can't move!")
                yield 0.7
            elif "sleep" in user.status:
                self.say(f"{user.name} is fast asleep...")
                yield 0.6
            return
        if not self.able(user):
            return
        if kind == "defend":
            user.defending = True
            self.say(f"{user.name} takes a defensive stance.")
            yield 0.45
            return
        if kind == "attack":
            tgt = self.retarget(user, target, "enemy")
            if not tgt:
                return
            self.say(f"{user.name} attacks!")
            yield from self.lunge(user)
            elem = None if user.is_enemy else user.ref.weapon_element()
            yield from self.apply_damage(user, tgt, {"kind": "phys", "power": 1.0, "element": elem}, slash=True)
            return
        if kind == "skill":
            sk = db.SKILLS[key]
            if user.mp < sk["mp"]:
                self.say(f"{user.name} doesn't have enough MP!")
                yield 0.6
                return
            user.mp -= sk["mp"]
            self.say(f"{user.name} uses {sk['name']}!")
            yield from self.lunge(user, cast=sk["kind"] != "phys")
            targets = self.resolve_targets(user, sk["target"], target)
            yield from self.apply_skill(user, sk, targets)
            return
        if kind == "item":
            it = db.ITEMS[key]
            if not self.st.has(key):
                self.say("Nothing left!")
                yield 0.5
                return
            self.st.remove_item(key)
            self.say(f"{user.name} uses {it['name']}!")
            yield from self.lunge(user, cast=True)
            yield from self.apply_item(user, it, target)

    def retarget(self, user, target, kind):
        pool = (self.alive_party() if user.is_enemy else self.alive_enemies()) if kind == "enemy" else (
            self.alive_enemies() if user.is_enemy else self.alive_party())
        if isinstance(target, Battler) and target.alive and target in pool:
            return target
        return random.choice(pool) if pool else None

    def resolve_targets(self, user, tkind, target):
        foes = self.alive_party() if user.is_enemy else self.alive_enemies()
        friends = self.alive_enemies() if user.is_enemy else self.alive_party()
        if tkind == "enemies":
            return foes
        if tkind == "allies":
            return friends
        if tkind == "self":
            return [user]
        if tkind == "dead_ally":
            if isinstance(target, Battler) and not target.alive:
                return [target]
            dead = [p for p in (self.enemies if user.is_enemy else self.party) if not p.alive]
            return dead[:1]
        if tkind == "ally":
            t = target if isinstance(target, Battler) and target.alive else (random.choice(friends) if friends else None)
            return [t] if t else []
        t = self.retarget(user, target, "enemy")
        return [t] if t else []

    def lunge(self, user, cast=False):
        if cast:
            col = (120, 200, 255)
            self.burst(user, col, 10, 30, up=True, life=0.4)
            self.game.audio.sfx("magic") if not user.is_enemy else None
        for i in range(6):
            user.offset = (i + 1) * (3 if user.is_enemy else -3)
            if user.is_enemy:
                user.flash = 0.15
            yield 0.016
        yield 0.08
        for i in range(6):
            user.offset = (5 - i) * (3 if user.is_enemy else -3)
            yield 0.016
        user.offset = 0

    def hit_chance(self, user, target):
        return max(0.75, min(0.99, 0.95 + (user.stat("agi") - target.stat("agi")) * 0.004))

    def calc_damage(self, user, target, sk):
        power = sk.get("power", 1.0)
        if sk["kind"] == "phys":
            a, d = user.stat("atk"), target.stat("def")
        else:
            a, d = user.stat("mag"), target.stat("res")
        base = power * (a * 2.0 - d)
        base = max(base, power * a * 0.3)
        dmg = base * random.uniform(0.9, 1.1)
        crit = False
        if sk["kind"] == "phys" and random.random() < 0.05 + user.stat("agi") / 900:
            dmg *= 1.6
            crit = True
        if target.defending:
            dmg *= 0.5
        mod = target.element_mod(sk.get("element"))
        dmg *= mod
        return int(dmg) if mod < 0 else max(1, int(dmg)), crit, mod

    def apply_damage(self, user, target, sk, slash=False):
        if sk["kind"] == "phys" and random.random() > self.hit_chance(user, target):
            self.popup(target, "Miss", S.UI_DIM)
            self.game.audio.sfx("miss")
            yield 0.45
            return
        dmg, crit, mod = self.calc_damage(user, target, sk)
        elem = sk.get("element")
        if slash or sk["kind"] == "phys":
            self.slash.append([target.pos, 0.0, ELEM_COL.get(elem) if elem else (255, 255, 255)])
            self.game.audio.sfx("crit" if crit else "hit")
        else:
            self.burst(target, ELEM_COL.get(elem, ELEM_COL[None]), 26, 70)
            self.game.audio.sfx(elem if elem in ("fire", "ice", "bolt") else "magic")
        yield 0.12
        if mod < 0:
            target.hp += -dmg
            self.popup(target, -dmg, S.HEAL_COL)
            self.say(f"{target.name} absorbs the attack!")
        else:
            target.hp -= dmg
            target.flash = 0.25
            target.shake = 0.3
            if crit or (user.is_enemy and dmg > target.max_hp * 0.25):
                self.shake = 0.3
            self.popup(target, dmg, (255, 230, 90) if crit else S.DMG_COL)
            if crit:
                self.popup(target, "Critical!", (255, 160, 60), 0.15)
            elif mod > 1:
                self.popup(target, "Weak!", (255, 140, 140), 0.15)
            elif 0 < mod < 1:
                self.popup(target, "Resist", S.UI_DIM, 0.15)
            if "sleep" in target.status and sk["kind"] == "phys":
                target.status.discard("sleep")
        if sk.get("status") and target.alive:
            self.try_status(target, sk["status"], sk.get("chance", 1.0))
        if sk.get("steal") and not target.is_enemy:
            stolen = min(self.st.gold, random.randint(5, 20) + user.data["level"] * 3)
            if stolen:
                self.st.gold -= stolen
                self.popup(target, f"-{stolen}G", (255, 220, 120), 0.3)
        if sk["kind"] == "drain" and mod >= 0:
            user.hp += dmg // 2
            self.popup(user, dmg // 2, S.HEAL_COL, 0.2)
        yield 0.35
        if not target.alive:
            yield from self.kill_anim(target)

    def try_status(self, target, status, chance):
        if status in target.immune() or status in target.status:
            return False
        if target.is_enemy and target.data["boss"]:
            chance *= 0.3
        if random.random() < chance:
            target.status.add(status)
            self.popup(target, db.STATUS_NAMES[status], (220, 150, 255), 0.25)
            return True
        return False

    def kill_anim(self, b):
        self.game.audio.sfx("die")
        if b.is_enemy:
            self.burst(b, (255, 255, 255), 30, 50, life=0.8)
            for i in range(10):
                b.fade = 1 - (i + 1) / 10
                yield 0.03
        else:
            b.status.clear()
            b.buffs.clear()
            self.say(f"{b.name} has fallen!")
            yield 0.4

    def apply_skill(self, user, sk, targets):
        kind = sk["kind"]
        if not targets:
            yield 0.3
            return
        if kind in ("phys", "mag", "drain"):
            for t in targets:
                if t.alive:
                    yield from self.apply_damage(user, t, sk)
        elif kind == "heal":
            self.game.audio.sfx("heal")
            for t in targets:
                if not t.alive:
                    continue
                amt = int(sk["power"] * user.stat("mag") * 2.0 * random.uniform(0.95, 1.05)) + 10
                if user.is_enemy:
                    amt = int(user.max_hp * 0.12 * sk["power"] / 2.5)
                t.hp += amt
                if sk.get("cure"):
                    t.status.clear()
                self.burst(t, (140, 255, 160), 16, 40, up=True)
                self.popup(t, amt, S.HEAL_COL)
            yield 0.6
        elif kind == "buff":
            stat, amt, turns = sk["buff"]
            self.game.audio.sfx("magic")
            names = {"atk": "ATK", "def": "DEF", "regen": "Regen"}
            for t in targets:
                if t.alive:
                    t.buffs[stat] = (amt, turns)
                    self.burst(t, (255, 220, 120), 12, 30, up=True)
                    self.popup(t, f"{names.get(stat, stat)} Up", (255, 220, 120))
            yield 0.6
        elif kind == "status":
            self.game.audio.sfx("magic")
            for t in targets:
                if not t.alive:
                    continue
                self.burst(t, (220, 150, 255), 14, 40)
                if not self.try_status(t, sk["status"], sk.get("chance", 1.0)):
                    self.popup(t, "Miss", S.UI_DIM)
            yield 0.6
        elif kind == "cure":
            self.game.audio.sfx("heal")
            for t in targets:
                t.status.clear()
                self.burst(t, (200, 255, 255), 14, 40, up=True)
                self.popup(t, "Cured", S.HEAL_COL)
            yield 0.5
        elif kind == "revive":
            self.game.audio.sfx("heal")
            for t in targets:
                if not t.alive:
                    t.hp = max(1, int(t.max_hp * sk["power"]))
                    t.status.clear()
                    self.burst(t, (255, 255, 200), 24, 40, up=True)
                    self.popup(t, "Revived", S.HEAL_COL)
            yield 0.6

    def apply_item(self, user, it, target):
        eff, val = it["effect"]
        if eff == "escape":
            self.game.audio.sfx("run")
            self.say("The party vanishes in a puff of smoke!")
            yield 0.8
            self.end_battle("flee")
            yield 10
            return
        if eff == "bomb":
            self.game.audio.sfx(it.get("element", "fire"))
            for t in self.alive_enemies():
                mod = t.element_mod(it.get("element"))
                dmg = int(val * mod * random.uniform(0.9, 1.1))
                self.burst(t, ELEM_COL.get(it.get("element")), 20, 60)
                if mod < 0:
                    t.hp += -dmg
                    self.popup(t, -dmg, S.HEAL_COL)
                else:
                    t.hp -= dmg
                    t.flash = 0.25
                    self.popup(t, dmg, S.DMG_COL)
            yield 0.6
            for t in list(self.enemies):
                if not t.alive and t.fade > 0:
                    yield from self.kill_anim(t)
            return
        if eff == "heal_all":
            targets = self.alive_party()
        else:
            targets = [target] if isinstance(target, Battler) else []
        if eff == "revive":
            targets = [t for t in targets if not t.alive] or [p for p in self.party if not p.alive][:1]
        elif eff != "heal_all":
            targets = [t for t in targets if t.alive] or self.alive_party()[:1]
        self.game.audio.sfx("heal")
        for t in targets:
            if eff in ("heal", "heal_all"):
                t.hp += val
                self.popup(t, val, S.HEAL_COL)
            elif eff == "mp":
                t.mp += val
                self.popup(t, f"{val} MP", S.MP_COL)
            elif eff == "full":
                t.hp = t.max_hp
                t.mp = t.ref.max_mp
                self.popup(t, "Full", S.HEAL_COL)
            elif eff == "cure":
                if val == "all":
                    t.status.clear()
                else:
                    t.status.discard(val)
                self.popup(t, "Cured", S.HEAL_COL)
            elif eff == "revive":
                t.hp = max(1, int(t.max_hp * val))
                t.status.clear()
                self.popup(t, "Revived", S.HEAL_COL)
            self.burst(t, (140, 255, 160), 16, 40, up=True)
        yield 0.6

    # -------------------------------------------------------------- endings
    def run_flee(self):
        pa = sum(p.stat("agi") for p in self.alive_party()) / max(1, len(self.alive_party()))
        ea = sum(e.stat("agi") for e in self.alive_enemies()) / max(1, len(self.alive_enemies()))
        chance = max(0.25, min(0.95, 0.55 + (pa - ea) * 0.03))
        self.say("The party tries to run...")
        yield 0.5
        if random.random() < chance:
            self.game.audio.sfx("run")
            self.say("Got away safely!")
            for p in self.party:
                p.offset = 0
            yield 0.7
            self.end_battle("flee")
            yield 10
            return
        self.say("Couldn't escape!")
        yield 0.6
        self.actions = []
        for e in self.alive_enemies():
            self.actions.append(self.enemy_ai(e))
        order = sorted(self.actions, key=lambda a: -a[0].stat("agi"))
        yield from self.run_round(order)

    def run_victory(self):
        self.game.audio.jingle("victory")
        xp = sum(db.ENEMIES[e.enemy_id]["xp"] for e in self.enemies)
        gold = sum(db.ENEMIES[e.enemy_id]["gold"] for e in self.enemies)
        drops = []
        for e in self.enemies:
            for item, chance in db.ENEMIES[e.enemy_id]["drops"]:
                if random.random() < chance:
                    drops.append(item)
        for p in self.party:
            p.buffs.clear()
            p.defending = False
        self.st.gold += gold
        self.st.battles_won += 1
        self.st.bestiary.update(e.enemy_id for e in self.enemies)
        self.mode = "victory_wait"
        lines = [f"Victory! Gained {xp} EXP and {gold} gold."]
        for item in drops:
            self.st.add_item(item)
            lines.append(f"Found {db.ITEMS[item]['name']}!")
        for p in self.party:
            before = {k: p.ref.stat(k) for k in ("hp", "mp", "atk", "def", "mag", "res", "agi")}
            ups = p.ref.gain_xp(xp)
            for lvl, learned in ups:
                lines.append(("lvl", f"{p.name} reached level {lvl}!"))
                for sid in learned:
                    lines.append(("lvl", f"{p.name} learned {db.SKILLS[sid]['name']}!"))
            if ups:
                gains = [f"{k.upper()}+{p.ref.stat(k) - v}" for k, v in before.items() if p.ref.stat(k) > v]
                lines.append(" ".join(gains))
        for line in lines:
            if isinstance(line, tuple):
                self.game.audio.sfx("levelup")
                line = line[1]
            self.say(line)
            yield from self.wait_confirm(2.5)
        for p in self.party:
            p.ref.status.discard("sleep")
            p.ref.status.discard("stun")
        self.end_battle("win")
        yield 10

    def run_defeat(self):
        self.mode = "defeat_wait"
        self.game.audio.jingle("gameover")
        self.say("The party has fallen...")
        yield from self.wait_confirm(3.0)
        from .gameover import GameOverScene
        self.result = "lose"
        self.game.fade_to(lambda: self.game.reset(GameOverScene(self.game)), 1.5)
        yield 10

    def wait_confirm(self, max_t):
        self.advance_seq_now = False
        t = 0.0
        while t < max_t and not self.advance_seq_now:
            yield 0.05
            t += 0.05
        self.advance_seq_now = False

    def end_battle(self, result):
        self.result = result
        if self.game.state.all_dead() and result != "lose":
            self.game.state.party[0].hp = 1
        self.game.fade_to(self.game.pop, 3.0)

    # -------------------------------------------------------------- update/draw
    def update(self, dt):
        dt *= getattr(self.game, "options", {}).get("battle_speed", 1.0)
        self.time += dt
        if self.mode == "intro":
            self.intro_t += dt
            if self.intro_t > 0.7:
                names = ", ".join(sorted({e.name.rsplit(' ', 1)[0] if e.name[-2:-1] == ' ' else e.name
                                          for e in self.enemies}))
                self.say(f"{names} appeared!" if not self.boss else f"{names} blocks the way!")
                self.mode = "pause"
                self.wait = 0.9
            return
        if self.mode == "pause":
            self.wait -= dt
            if self.wait <= 0:
                self.begin_command_phase()
        if self.seq and self.mode in ("execute", "victory_wait", "defeat_wait"):
            self.wait -= dt
            while self.wait <= 0 and self.seq:
                gen = self.seq
                try:
                    self.wait += next(gen)
                except StopIteration:
                    if self.seq is gen:
                        self.seq = None
                    break
        for b in self.party + self.enemies:
            b.flash = max(0.0, b.flash - dt)
            b.shake = max(0.0, b.shake - dt)
        self.shake = max(0.0, self.shake - dt)
        for p in self.popups:
            p.t += dt
        self.popups = [p for p in self.popups if p.alive()]
        for p in self.particles:
            p.t += dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vy += 40 * dt
        self.particles = [p for p in self.particles if p.t < p.life]
        for s in self.slash:
            s[1] += dt
        self.slash = [s for s in self.slash if s[1] < 0.25]

    def draw(self, surf):
        ox = random.randint(-3, 3) if self.shake > 0 else 0
        oy = random.randint(-2, 2) if self.shake > 0 else 0
        surf.blit(self.bg, (ox, oy))
        for e in self.enemies:
            if e.fade <= 0:
                continue
            img = e.image
            x = e.rect.x + ox + int(e.offset) + (random.randint(-2, 2) if e.shake > 0 else 0)
            y = e.rect.y + oy + int(math.sin(self.time * 2 + e.pos[0]) * 2)
            shadow = pygame.Surface((e.rect.width, 10), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 70), shadow.get_rect())
            surf.blit(shadow, (x, e.rect.bottom - 5 + oy))
            if e.fade < 1:
                img = img.copy()
                img.set_alpha(int(255 * e.fade))
            surf.blit(img, (x, y))
            if e.flash > 0 and int(e.flash * 30) % 2 == 0:
                surf.blit(assets.white_flash(e.image), (x, y))
            if e.status and e.alive:
                tags = " ".join(db.STATUS_NAMES[s] for s in sorted(e.status))
                ui.text(surf, tags, (e.pos[0], e.rect.bottom + 2), (220, 150, 255), 11, center=True)
            if e.alive and e.enemy_id in self.st.bestiary:
                bw = min(60, e.rect.width)
                ui.bar(surf, (e.pos[0] - bw // 2, e.rect.bottom + 14, bw, 4), e.hp / max(1, e.max_hp), S.HP_COL)
        for i, p in enumerate(self.party):
            pose = "dead" if not p.alive else ("attack" if p.offset else "idle")
            img = assets.battle_hero(p.ref.sprite, pose)
            x = p.rect.x + ox + int(p.offset) + (random.randint(-2, 2) if p.shake > 0 else 0)
            y = p.rect.y + oy + (8 if not p.alive else 0)
            if self.mode == "command" and i == self.cur and not self.target_mode:
                x -= 8
            shadow = pygame.Surface((36, 10), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 80), shadow.get_rect())
            surf.blit(shadow, (x + 6, p.rect.bottom - 6 + oy))
            surf.blit(img, (x, y))
            if p.flash > 0 and int(p.flash * 30) % 2 == 0:
                surf.blit(assets.white_flash(img), (x, y))
            if p.defending and p.alive:
                pygame.draw.circle(surf, (140, 200, 255), (x + 24, y + 24), 26, 1)
        for s in self.slash:
            (cx, cy), t, col = s
            k = t / 0.25
            for off in (-6, 0, 6):
                a = (cx - 18 + off + k * 6, cy - 18 + k * 4)
                b = (cx + 18 + off - k * 6, cy + 18 - k * 4)
                pygame.draw.line(surf, col, a, b, 2)
        for p in self.particles:
            fade = 1 - p.t / p.life
            col = tuple(int(c * (0.4 + 0.6 * fade)) for c in p.color)
            pygame.draw.rect(surf, col, (int(p.x), int(p.y), p.size, p.size))
        for p in self.popups:
            if p.t < 0:
                continue
            rise = min(p.t, 0.3) * 40
            ui.text(surf, p.text, (p.x, p.y - rise), p.color, 16, center=True, bold=True)
        if self.target_mode and self.target_list is not None:
            targets = [self.target_list[self.target_idx]]
        elif self.target_mode in ("enemies",):
            targets = self.alive_enemies()
        elif self.target_mode in ("allies",):
            targets = self.alive_party()
        else:
            targets = []
        for t in targets:
            bob = int(math.sin(self.time * 10) * 2)
            x, y = t.pos[0], t.rect.top - 10 + bob
            pygame.draw.polygon(surf, S.UI_SHADOW, [(x - 5, y + 1), (x + 7, y + 1), (x + 1, y + 8)])
            pygame.draw.polygon(surf, S.UI_HILITE, [(x - 6, y), (x + 6, y), (x, y + 7)])
            ui.text(surf, t.name, (x, y - 14), S.UI_TEXT, 12, center=True)
        if self.message:
            w = min(S.VIEW_W - 20, ui.text_width(self.message, 14) + 30)
            r = pygame.Rect((S.VIEW_W - w) // 2, 8, w, 26)
            ui.window(surf, r)
            ui.text(surf, self.message, (r.centerx, r.y + 6), S.UI_TEXT, 14, center=True)
        self.draw_panel(surf)
        if self.mode == "intro":
            k = min(1.0, self.intro_t / 0.7)
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.fill((0, 0, 0))
            for i in range(12):
                h = int(S.VIEW_H / 12 * (1 - k))
                veil.fill((255, 255, 255) if i % 2 else (0, 0, 0), (0, i * S.VIEW_H // 12, S.VIEW_W, h))
            veil.set_colorkey((0, 0, 0))
            surf.blit(veil, (0, 0))

    def draw_panel(self, surf):
        panel = pygame.Rect(132, 220, S.VIEW_W - 140, 96)
        ui.window(surf, panel)
        for i, p in enumerate(self.party):
            y = panel.y + 8 + i * 28
            active = self.mode == "command" and i == self.cur
            col = S.UI_HILITE if active else (S.UI_TEXT if p.alive else S.BAD_COL)
            ui.text(surf, p.name, (panel.x + 12, y), col, 14)
            tags = " ".join(db.STATUS_NAMES[s] for s in sorted(p.status) if s in db.STATUS_NAMES)
            buffs = " ".join({"atk": "ATK+", "def": "DEF+", "regen": "RGN"}.get(k, "") for k in p.buffs)
            ui.text(surf, (tags + " " + buffs).strip(), (panel.x + 62, y + 1), (220, 150, 255), 11)
            hx = panel.x + 120
            ui.text(surf, f"{p.hp}/{p.max_hp}", (hx + 70, y - 1), S.UI_TEXT if p.hp > p.max_hp * 0.25 else
                    (255, 200, 80), 13, right=True)
            ui.bar(surf, (hx, y + 13, 72, 4), p.hp / max(1, p.max_hp), S.HP_COL)
            mx = hx + 84
            ui.text(surf, f"{p.mp}/{p.ref.max_mp}", (mx + 58, y - 1), S.UI_TEXT, 13, right=True)
            ui.bar(surf, (mx, y + 13, 58, 4), p.mp / max(1, p.ref.max_mp), S.MP_COL)
        ui.text(surf, "HP", (panel.x + 120, panel.y - 1), S.UI_DIM, 10)
        ui.text(surf, "MP", (panel.x + 204, panel.y - 1), S.UI_DIM, 10)
        if self.mode == "command":
            self.cmd_menu.draw(surf, active=not self.submenu and not self.target_mode)
            if self.submenu:
                self.submenu.draw(surf, active=not self.target_mode)
                key = self.sub_keys[self.submenu.index] if self.sub_keys else None
                if key:
                    desc = (db.SKILLS[key] if self.sub_kind == "skill" else db.ITEMS[key]).get("desc", "")
                    r = pygame.Rect(132, 172, 220, 22)
                    ui.window(surf, r)
                    ui.text(surf, desc, (r.x + 8, r.y + 4), S.UI_TEXT, 12)
        else:
            r = pygame.Rect(8, 220, 120, 96)
            ui.window(surf, r)
            ui.text(surf, f"Round {max(1, self.round)}", (r.x + 12, r.y + 10), S.UI_DIM, 13)
            ui.text(surf, f"Gold {self.st.gold}", (r.x + 12, r.y + 28), S.UI_DIM, 13)
