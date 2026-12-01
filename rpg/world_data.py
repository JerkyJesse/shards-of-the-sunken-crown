"""All maps, NPCs, events and story scripts."""
from .mapgrid import Grid

MAPS = {}


# ------------------------------------------------------------- entity helpers
def npc(eid, x, y, sprite, talk, d="down", show=None, wander=False):
    return {"type": "npc", "id": eid, "x": x, "y": y, "sprite": sprite, "talk": talk, "dir": d,
            "show": show, "wander": wander}


def door(x, y, script, eid=None):
    return {"type": "door", "id": eid or f"door_{x}_{y}", "x": x, "y": y, "talk": [(None, script)]}


def warp(x, y, to, tx, ty, d="down", tile=None, show=None):
    return {"type": "warp", "id": f"warp_{x}_{y}", "x": x, "y": y, "to": to, "tx": tx, "ty": ty, "dir": d,
            "tile": tile, "show": show}


def chest(eid, x, y, item=None, n=1, gold=0):
    return {"type": "chest", "id": eid, "x": x, "y": y, "item": item, "n": n, "gold": gold}


def crystal(x, y):
    return {"type": "save", "id": f"save_{x}_{y}", "x": x, "y": y}


def trigger(eid, x, y, w, h, script, show=None):
    return {"type": "trigger", "id": eid, "x": x, "y": y, "w": w, "h": h, "script": script, "show": show}


def barrier(eid, x, y, tile, script, show=None):
    return {"type": "barrier", "id": eid, "x": x, "y": y, "tile": tile, "talk": [(None, script)], "show": show}


def boss(eid, x, y, kind, script, show=None):
    return {"type": "boss", "id": eid, "x": x, "y": y, "kind": kind, "talk": [(None, script)], "show": show}


def sign(x, y, txt):
    return {"type": "sign", "id": f"sign_{x}_{y}", "x": x, "y": y, "talk": [(None, [("say", None, txt)])]}


def pickup(eid, x, y, script, show=None):
    return {"type": "pickup", "id": eid, "x": x, "y": y, "talk": [(None, script)], "show": show}


def say(who, *lines):
    return [("say", who, ln) for ln in lines]


def inn(price, who="Innkeeper"):
    return [("inn", price, who)]


# ------------------------------------------------------------- home
def build_home():
    g = Grid(12, 9, "=")
    g.rect(0, 0, 12, 2, "#")
    g.frame("#")
    g.put(3, 1, "t")
    g.put(8, 1, "t")
    g.put(1, 2, "d")
    g.put(5, 3, "k")
    g.put(6, 3, "k")
    g.put(5, 8, "+")
    ents = [
        warp(5, 8, "brinehollow", 5, 8, "down", tile="path"),
        chest("home_chest", 10, 2, "potion", 2),
        npc("mom", 8, 4, "villager2", [
            ("!talked_mom", say("Mother", "Kael, you're finally awake! Did you have that dream again?",
                                "The one about the crown beneath the waves...",
                                "Elder Maren came by at dawn. She wants to see you at her hall, east of here.",
                                "Take the potions from the chest by the wall. And be careful.")
             + [("flag", "talked_mom"), ("quest", "main", 0)]),
            ("shards>=1", say("Mother", "You look exhausted. Rest a moment, my brave boy.")
             + [("heal",), ("sfx", "heal"), ("say", None, "Your party was fully restored.")]),
            (None, say("Mother", "Elder Maren is waiting at her hall. Go on now.")
             + [("heal",), ("say", None, "Mother fusses over you. Your party was fully restored.")]),
        ], "left"),
    ]
    return {"name": "Kael's House", "grid": g.rows(), "music": "town", "entities": ents, "zones": [],
            "bg": "field", "indoor": True}


# ------------------------------------------------------------- brinehollow
def build_brinehollow():
    g = Grid(32, 24, ".")
    g.frame("T")
    g.rect(0, 0, 32, 2, "T")
    g.rect(0, 19, 32, 2, "s")
    g.rect(0, 21, 32, 3, "~")
    g.scatter(",", 26, 4, 1, 2, 30, 16)
    g.rect(3, 8, 26, 1, "+")
    g.rect(3, 17, 26, 1, "+")
    g.rect(15, 0, 2, 18, "+")
    g.rect(11, 9, 10, 3, "+")
    g.put(13, 10, "W")
    g.house(3, 3, 5, "R")
    g.house(21, 3, 7, "B")
    g.house(2, 12, 6, "R")
    g.house(9, 12, 5, "R")
    g.house(22, 12, 5, "B")
    for x in (5, 24):
        g.put(x, 7, "D")
    g.rect(9, 5, 4, 1, "f")
    g.rect(27, 21, 1, 3, "|")
    g.put(18, 3, "S")
    for p in ((10, 3), (12, 3), (19, 14), (29, 13), (1, 10)):
        g.put(*p, "T")
    g.put(16, 16, "+")
    ents = [
        warp(15, 0, "overworld", 12, 35, "down"), warp(16, 0, "overworld", 12, 35, "down"),
        warp(5, 7, "home", 5, 7, "up"),
        door(24, 7, say(None, "Elder Maren's hall. The door is barred while she is out.")),
        door(5, 16, inn(10)),
        door(24, 16, [("shop", "brine_general")]),
        door(11, 16, [("if", "quest:moonpetal==1", say(None, "Nell is asleep. Her breathing is shallow."),
                       say(None, "Hilde's cottage. Someone coughs softly inside."))]),
        sign(18, 3, "NORTH: The Wilds.  Thornwood lies north-west. Saltmere is east across the river."),
        crystal(8, 17),
        npc("elder", 23, 9, "elder", [
            ("!met_elder", say("Elder Maren", "Kael. Thank the tides you came.",
                               "Last night the sea glowed black, and the old bells rang without wind.",
                               "Long ago the Drowned King ruled these shores. His crown was shattered into five shards "
                               "and scattered so he could never rise again.",
                               "But his power is waking. Should he reclaim the shards, he will drown the realm.",
                               "Your father carried this map when he sought the shards. Now it falls to you.",
                               "The first shard, the Verdant Shard, was hidden in Thornwood to the north-west.",
                               "Find it before the King's servants do. Take these, and go with the tides.")
             + [("give", "potion", 3), ("gold", 100), ("flag", "met_elder"), ("quest", "main", 1),
                ("say", "Elder Maren", "I have told the guard at the north road to let you pass.")]),
            ("shards>=3&!got_crest", say("Elder Maren", "Three shards already... Your father would be proud.",
                                         "This crest was his. It belongs to you now.")
             + [("give", "heros_crest", 1), ("flag", "got_crest")]),
            ("item:shard_1&!party:brom", say("Elder Maren", "The Verdant Shard! Its light is warm, like spring.",
                                             "Cross the eastern bridge to Saltmere. The harbor folk have whispered "
                                             "of pirates who stole something that glows like the sea.")),
            (None, say("Elder Maren", "The shards call to one another. Trust their light, Kael.")),
        ], "down"),
        npc("guard_block1", 15, 2, "guard", [(None, say("Guard", "The wilds are dangerous. Elder Maren asked to "
                                                                 "see you before you leave the village."))],
            show="!met_elder"),
        npc("guard_block2", 16, 2, "guard", [(None, say("Guard", "Speak with the Elder first. Her hall is east."))],
            show="!met_elder"),
        npc("guard", 17, 2, "guard", [(None, say("Guard", "Safe travels, Kael. Slimes and rats roam the fields "
                                                          "- nothing a sword can't handle.",
                                                 "Tall grass draws monsters. Stick to the road if you're hurt."))],
            show="met_elder"),
        npc("hilde", 10, 17, "villager2", [
            ("item:moonpetal", say("Hilde", "Is that... a Moonpetal? Oh, Kael!")
             + [("take", "moonpetal", 1), ("quest", "moonpetal", 2), ("give", "phoenix_feather", 1), ("gold", 150),
                ("say", "Hilde", "Take this feather and some coin. It's all we have. Thank you!")]),
            ("quest:moonpetal<0", say("Hilde", "Kael... my Nell has the marsh fever. The healer says only a "
                                               "Moonpetal can cure it.",
                                      "They bloom in Thornwood, in the eastern glade. Please, if you see one...")
             + [("quest", "moonpetal", 0)]),
            ("quest:moonpetal==2", say("Hilde", "Nell's fever broke this morning. She keeps asking about you!")),
            (None, say("Hilde", "Moonpetals glow faintly blue. Please hurry...")),
        ], "up"),
        npc("child", 18, 10, "child", [
            ("quest:treasure==0", say("Pip", "Ooh, a pirate map! Lemme see... It's in Squiggle Code! Easy peasy.",
                                      "Three waves, a river, and an X on the west side... That's the sandy cove "
                                      "where the big river meets the south sea!",
                                      "If you find treasure, you have to tell me EVERYTHING.")
             + [("quest", "treasure", 1), ("flag", "map_read")]),
            (None, say("Pip", "When I grow up I'm gonna fight a sea serpent!",
                                                  "Did you know you can run by holding SHIFT? I'm super fast.")),
        ], wander=True),
        npc("fisher", 27, 22, "sailor", [(None, say("Old Tamsin", "Fish won't bite. The sea's gone sour.",
                                                    "Forty years I've fished here. Never seen the water this dark.",
                                                    "There's a legend: a keep that sank south of here, with a "
                                                    "king still sitting on his throne."))], "down"),
        npc("villager", 20, 14, "villager", [(None, say("Bram", "The Saltmere bridge is choked with black thorns.",
                                                        "Folk say they grew overnight, out of Thornwood."))],
            wander=True),
        npc("shopkeep", 25, 18, "merchant", [(None, [("shop", "brine_general")])], "up"),
        npc("villager3", 6, 10, "villager3", [(None, say("Corin", "Press C or ESC to open your menu. You can save "
                                                                  "anywhere outside of battle.",
                                                         "Those blue crystals restore your whole party, too."))],
            wander=True),
    ]
    return {"name": "Brinehollow", "grid": g.rows(), "music": "town", "entities": ents, "zones": [], "bg": "field"}


# ------------------------------------------------------------- overworld
def build_overworld():
    g = Grid(64, 48, "w")
    g.ellipse(32, 24, 28, 20, ".", seed=3, rough=0.12)
    g.rect(10, 34, 6, 6, ".")
    g.rect(46, 30, 12, 9, ".")
    g.rect(20, 38, 6, 5, ".")
    g.ellipse(53, 9, 9, 7, ".", seed=4, rough=0.15)
    g.ellipse(14, 13, 10, 7, "T", seed=9, rough=0.25, only=".")
    g.ellipse(32, 6, 17, 4, "M", seed=5, rough=0.3, only=".")
    g.ellipse(52, 10, 11, 9, "*", seed=7, rough=0.2, only=".M")
    g.ellipse(52, 4, 9, 3, "N", seed=8, rough=0.2, only="*.M")
    g.scatter("Y", 40, 11, 42, 3, 22, 18, only="*")
    g.scatter("P", 30, 12, 2, 20, 26, 14, only=".")
    g.scatter('"', 160, 13, only=".")
    g.scatter(",", 50, 14, only=".")
    g.scatter("T", 40, 15, 34, 20, 26, 20, only=".")
    g.shore()
    g.path([(30, 8), (30, 20), (32, 20), (32, 47)], "~", width=2)
    # roads
    g.path([(13, 36), (26, 36), (26, 30), (52, 30), (52, 32)], "+")
    g.path([(12, 35), (12, 26), (14, 26), (14, 22)], "+")
    g.path([(40, 30), (40, 27)], "+")
    g.path([(38, 30), (38, 10)], "+")
    g.path([(38, 20), (46, 20), (46, 19)], "+")
    g.path([(46, 20), (54, 20), (54, 8)], "+")
    g.path([(52, 33), (52, 36), (50, 36)], "+")
    g.path([(22, 36), (22, 42)], "+")
    g.rect(32, 30, 2, 1, "-")
    # landmarks
    g.put(12, 36, "J")
    g.put(14, 21, "4")
    g.rect(13, 20, 3, 1, "T")
    g.put(53, 32, "J")
    g.rect(36, 8, 5, 2, "M")
    g.put(38, 9, "C")
    g.put(38, 10, "+")
    g.rect(52, 4, 5, 3, "N")
    g.put(54, 6, "1")
    g.put(54, 7, "*")
    g.rect(48, 37, 5, 3, "%")
    g.put(50, 37, "C")
    g.put(45, 18, "3")
    g.put(47, 18, "3")
    g.put(39, 26, "3")
    g.put(41, 26, "3")
    g.rect(21, 43, 3, 5, "w")
    g.put(22, 43, "s")
    g.put(22, 44, "s")
    g.put(22, 45, "w")
    g.rect(20, 46, 5, 2, "w")
    ents = [
        warp(12, 36, "brinehollow", 15, 1, "down"),
        warp(14, 21, "thornwood", 19, 30, "up"),
        warp(53, 32, "saltmere", 1, 11, "right"),
        warp(38, 9, "emberdeep", 21, 30, "up"),
        warp(54, 6, "frostspire", 19, 32, "up"),
        warp(50, 37, "grotto", 20, 28, "up", show="grotto_open"),
        warp(22, 45, "sunken_keep", 19, 38, "up", tile="keepicon", show="shards>=4"),
        barrier("thorns", 32, 30, "thorns",
                say(None, "A wall of black, writhing thorns blocks the bridge.",
                    "They seem to pulse in time with something deep in Thornwood..."),
                show="!boss_thornmother"),
        barrier("grotto_gate", 50, 37, "gate",
                [("if", "item:grotto_key",
                  say(None, "You unlock the iron gate with the Grotto Key.") + [("sfx", "door"),
                                                                                 ("flag", "grotto_open")],
                  say(None, "A rusted iron gate bars the cave. It is locked tight."))],
                show="!grotto_open"),
        barrier("ice_wall", 54, 7, "icebarrier",
                [("if", "item:ember_heart",
                  say(None, "The Ember Heart flares! The ice wall hisses and melts away.") +
                  [("sfx", "fire"), ("flag", "ice_melted")],
                  say(None, "A wall of ancient, enchanted ice seals the ruins.",
                      "Ordinary flame would never melt it."))],
                show="!ice_melted"),
        barrier("whirlpool", 22, 44, "whirlpool",
                say(None, "A violent whirlpool churns where the sea meets the sand.",
                    "Something vast sleeps beneath it... waiting for the shards."),
                show="!shards>=4"),
        npc("miner_block", 38, 11, "miner", [
            (None, [("if", "item:miners_pass",
                     say("Foreman Odo", "A pass from Doran himself? Right then. Mind the lava, it bites.")
                     + [("flag", "miner_ok")],
                     say("Foreman Odo", "Emberdeep's closed. Salamanders, fire bats and worse.",
                         "No one goes in without a Miner's Pass from the Saltmere harbormaster."))])],
            show="!miner_ok"),
        npc("miner", 39, 11, "miner", [(None, say("Foreman Odo", "Something huge stirs at the bottom of the mine. "
                                                                 "The heat's never been this bad."))],
            show="miner_ok"),
        npc("bandit_chief", 40, 26, "pirate", [
            ("!bandit_chief_down", say("Bandit Chief Rourke", "Well, well. Fresh pockets on my road.",
                                       "Hand over your gold, or we take it off your corpse!")
             + [("battle", "bandit_chief", True, "field"), ("flag", "bandit_chief_down"),
                ("say", "Bandit Chief Rourke", "Argh! Fine, fine! We're leaving!")]),
        ], show="!bandit_chief_down"),
        npc("trader", 46, 18, "merchant", [(None, say("Wandering Trader", "Ah, a customer! Out here, you need the "
                                                                          "best gear. And I have it.")
                                             + [("shop", "camp_trader")])]),
        crystal(48, 19),
        chest("ow_chest1", 5, 27, "swift_boots", 1),
        chest("ow_chest2", 58, 26, "guard_amulet", 1),
        chest("ow_chest3", 60, 12, "hi_ether", 2),
        chest("ow_chest4", 34, 44, "phoenix_feather", 2),
        chest("ow_chest5", 24, 10, "power_ring", 1),
        pickup("buried_treasure", 29, 44, say(None, "You dig into the sand where the map's X should be...",
                                                "Your shovel strikes wood! An old pirate strongbox!")
               + [("gold", 1500), ("give", "sage_staff", 1), ("give", "elixir", 2), ("quest", "treasure", 2),
                  ("flag", "dug_treasure")],
               show="map_read&!dug_treasure"),
        boss("kraken", 44, 40, "horror",
             say(None, "A vast, ancient shape stirs in the tidal pool. Dozens of eyes open at once.",
                 "This is no servant of the King. It is far older... and far stronger.")
             + [("choice", "Challenge the Elder Kraken?",
                 [("Fight!", [("battle", "elder_kraken", True, "beach", "final"), ("flag", "boss_kraken"),
                              ("say", None, "The Elder Kraken sinks beneath the waves, leaving a shimmering pearl."),
                              ("give", "kraken_pearl", 1)]),
                  ("Back away", [("say", None, "You slowly back away. Perhaps when you are stronger...")])])],
             show="!boss_kraken"),
    ]
    zones = [(0, 0, 30, 48, "field_1"), (30, 21, 34, 27, "field_2"), (30, 0, 14, 21, "field_3"),
             (44, 0, 20, 21, "field_4")]
    return {"name": "The Wilds", "grid": g.rows(), "music": "overworld", "entities": ents, "zones": zones,
            "bg": "field", "rate": (14, 30), "overworld": True}


# ------------------------------------------------------------- thornwood
def build_thornwood():
    g = Grid(40, 32, "T")
    g.path([(19, 31), (19, 24)], ".", 2)
    g.ellipse(20, 22, 4, 3, ".")
    g.path([(16, 22), (8, 22), (8, 12)], ".", 2)
    g.ellipse(8, 10, 4, 3, ".")
    g.path([(23, 21), (31, 21), (31, 12)], ".", 2)
    g.path([(31, 22), (31, 27), (35, 27)], ".", 2)
    g.ellipse(33, 9, 4, 3, ".")
    g.path([(8, 7), (8, 5), (18, 5)], ".", 2)
    g.path([(31, 6), (22, 6)], ".", 2)
    g.ellipse(20, 6, 3, 2, ".")
    g.ellipse(20, 2, 6, 2, ".")
    g.rect(0, 0, 40, 1, "T")
    g.scatter('"', 90, 21, only=".")
    g.scatter(",", 20, 22, only=".")
    g.scatter("P", 60, 23, only="T")
    for p in ((15, 1), (25, 1), (14, 3), (26, 3)):
        g.put(*p, "P")
    ents = [
        warp(19, 31, "overworld", 14, 22, "down"), warp(20, 31, "overworld", 14, 22, "down"),
        chest("tw_chest1", 35, 27, gold=150),
        chest("tw_chest2", 11, 10, "ether", 2),
        chest("tw_chest3", 36, 9, "hi_potion", 1),
        chest("tw_chest4", 5, 9, "antidote", 3),
        crystal(22, 6),
        npc("lyra_npc", 8, 9, "mage", [(None, say("Lyra", "Stay back! These wolves are mine to... "
                                                          "okay, maybe I could use a hand."))],
            show="!lyra_joined"),
        trigger("lyra_event", 7, 12, 3, 1, say("???", "Get away from me, you mangy beasts! Ember! EMBER!")
                + say("Lyra", "Out of mana... Hey! You with the sword! A little help?!")
                + [("battle", ["wolf", "wolf", "sprite"], False, "forest")]
                + say("Lyra", "Phew. Thanks. I'm Lyra, apprentice of the Saltmere Mages' Circle.",
                      "I came to study the corrupted thorns. Something in the heart of this forest is "
                      "feeding on a powerful relic.",
                      "A shard? Of the Sunken Crown? Then we want the same thing. I'm coming with you!")
                + [("recruit", "lyra"), ("sfx", "levelup"), ("say", None, "Lyra joined the party!"),
                   ("flag", "lyra_joined")],
                show="!lyra_joined"),
        pickup("moonpetal", 33, 7, [("give", "moonpetal", 1), ("flag", "got_moonpetal"),
                                    ("if", "quest:moonpetal==0", [("quest", "moonpetal", 1)], [])],
               show="!got_moonpetal"),
        boss("thornmother", 20, 2, "thornmother", say("Thornmother", "Little warm things... come to steal my "
                                                                      "pretty shard?",
                                                      "It sings to me. It makes my roots so... very... strong.",
                                                      "I will wrap you in thorns and drink you slowly!")
             + [("battle", "thornmother", True, "forest", "boss"), ("flag", "boss_thornmother"),
                ("give", "shard_1", 1), ("quest", "main", 2), ("sfx", "levelup"),
                ("say", None, "As the Thornmother withers, the black thorns across the land crumble to dust."),
                ("say", None, "The eastern bridge to Saltmere is open!")],
             show="!boss_thornmother"),
    ]
    return {"name": "Thornwood", "grid": g.rows(), "music": "dungeon", "entities": ents, "bg": "forest",
            "zones": [(0, 0, 40, 32, "forest")], "rate": (12, 24)}


# ------------------------------------------------------------- saltmere
def build_saltmere():
    g = Grid(36, 26, ".")
    g.rect(30, 0, 6, 26, "~")
    g.rect(0, 22, 36, 4, "~")
    g.rect(28, 0, 2, 22, "s")
    g.rect(0, 20, 30, 2, "s")
    g.rect(0, 0, 30, 1, "T")
    g.rect(0, 0, 1, 20, "T")
    g.scatter(",", 20, 31, 1, 1, 26, 18)
    g.rect(0, 11, 28, 2, "+")
    g.rect(14, 1, 2, 19, "+")
    doors = {}
    doors["inn"] = g.house(2, 4, 6, "R")
    doors["items"] = g.house(9, 4, 5, "B")
    doors["arms"] = g.house(18, 4, 5, "B")
    doors["chapel"] = g.house(23, 2, 5, "R")
    doors["harbor"] = g.house(19, 14, 5, "R")
    doors["mira"] = g.house(2, 14, 5, "R")
    doors["tavern"] = g.house(8, 14, 5, "B")
    for name, (x, y) in doors.items():
        if y < 11:
            g.line(x, y + 1, x, 10, "+")
        else:
            g.line(x, 13, x, y - 5, "+")
    g.put(25, 7, "+")
    g.rect(25, 7, 1, 4, "+")
    for name, (x, y) in doors.items():
        g.put(x, y, "D")
    g.rect(30, 8, 4, 1, "-")
    g.rect(30, 16, 5, 1, "-")
    g.put(12, 2, "S")
    g.put(0, 11, "+")
    g.put(0, 12, "+")
    ents = [
        warp(0, 11, "overworld", 52, 32, "left"), warp(0, 12, "overworld", 52, 32, "left"),
        door(*doors["inn"], inn(25)),
        door(*doors["items"], [("shop", "saltmere_items")]),
        door(*doors["arms"], [("shop", "saltmere_arms")]),
        door(*doors["chapel"], say(None, "The chapel of the Tide Mother. Candles flicker for the lost at sea.")),
        door(*doors["harbor"], say(None, "The harbormaster's office. A sign reads: 'Ask for Doran outside.'")),
        door(*doors["mira"], say(None, "Old Mira's cottage. It smells of lavender and salt.")),
        door(*doors["tavern"], say(None, "The Rusty Anchor tavern. Sailors sing off-key inside.",
                                   "Rumor: 'They say Brack's ghost crew walks the Grotto... and the Captain "
                                   "drinks from a glowing blue stone.'")),
        sign(12, 2, "SALTMERE - Jewel of the Eastern Coast. Mind the gulls."),
        crystal(13, 13),
        npc("doran", 23, 19, "sailor", [
            ("!saltmere_quest", say("Harbormaster Doran", "Travelers from the west? The bridge is open again? "
                                                          "Then there's hope yet.",
                                    "Saltmere is strangled. Captain Brack and his pirates raid every ship.",
                                    "A month ago they hauled a glowing blue stone out of the sea - the Tidal "
                                    "Shard, the old priests called it.",
                                    "Since then his crew... changed. Bones and salt. They hide in the "
                                    "Smuggler's Grotto, south-west of town.",
                                    "This key opens the grotto gate. Bring that shard back, and the town owes "
                                    "you everything.")
             + [("give", "grotto_key", 1), ("flag", "saltmere_quest"), ("quest", "main", 3)]),
            ("boss_brack&!item:miners_pass", say("Harbormaster Doran", "Brack is gone? The seas are ours again!",
                                                 "The priests say the next shard burns in Emberdeep, the old mine "
                                                 "north of the river.",
                                                 "Foreman Odo guards it. Show him this pass.")
             + [("give", "miners_pass", 1), ("gold", 500), ("quest", "main", 4)]),
            (None, say("Harbormaster Doran", "May the tides carry you, friends.")),
        ], "up"),
        npc("brom", 26, 9, "cleric", [
            ("!saltmere_quest", say("Brother Brom", "Peace be with you. I pray for the sailors lost to Brack's "
                                                    "raids. So many...")),
            ("saltmere_quest&!party:brom", say("Brother Brom", "You go to face Brack? Into the Grotto of the "
                                                               "walking dead?",
                                               "Then you will need the Tide Mother's light. And a healer.",
                                               "I have mended sailors for twenty years. Let me mend you.")
             + [("recruit", "brom"), ("sfx", "levelup"), ("say", None, "Brom joined the party!"),
                ("flag", "brom_joined")]),
            (None, say("Brother Brom", "...")),
        ], show="!party:brom"),
        npc("mira", 3, 19, "oldwoman", [
            ("item:lost_locket", say("Old Mira", "My locket! You found it! Oh, bless you...",
                                     "No, you keep it, dearie. It brought me luck for fifty years. "
                                     "Let it protect you now.")
             + [("take", "lost_locket", 1), ("give", "lucky_locket", 1), ("quest", "locket", 2)]),
            ("quest:locket<0", say("Old Mira", "Oh, dearie, have you seen a silver locket? My late husband gave "
                                               "it to me.",
                                   "Those pirates snatched it and fled into their Grotto. I'll never see it again...")
             + [("quest", "locket", 0)]),
            ("quest:locket==2", say("Old Mira", "Wear it well, dearie.")),
            (None, say("Old Mira", "Somewhere in that Grotto... my locket...")),
        ], "up"),
        npc("hale", 16, 10, "guard", [
            ("bandit_chief_down&quest:bandits<2", say("Captain Hale", "Rourke fled? Hah! Fine work.",
                                                      "Here - a soldier's ring, and your bounty.")
             + [("give", "power_ring", 1), ("gold", 300), ("quest", "bandits", 2)]),
            ("quest:bandits<0", say("Captain Hale", "You came by the eastern road? Then you passed Rourke's bandit "
                                                    "camp, north of the road past the bridge.",
                                    "Bring that rat down and I'll reward you from the town coffers.")
             + [("quest", "bandits", 0)]),
            (None, say("Captain Hale", "Saltmere guard stands ready.")),
        ]),
        npc("sailor1", 32, 8, "sailor", [(None, say("Sailor", "Ship's grounded until the pirates are dealt with.",
                                                    "Ever seen a whirlpool the size of a town? I have. South "
                                                    "of Brinehollow. Never sailing there again."))], "left"),
        npc("kid", 9, 12, "child", [(None, say("Tilly", "My papa says magic users are weak to physical attacks "
                                                        "but strong against magic.",
                                               "And skeletons hate holy light! Everybody knows that."))],
            wander=True),
        npc("woman", 22, 11, "villager2", [(None, say("Fishwife Greta", "The Wandering Trader camps north-east, "
                                                                        "by the frozen lands.",
                                                      "Pricey, but the best steel this side of the sea."))],
            wander=True),
    ]
    return {"name": "Saltmere", "grid": g.rows(), "music": "town", "entities": ents, "zones": [], "bg": "beach"}


# ------------------------------------------------------------- grotto
def build_grotto():
    g = Grid(40, 30, "X")
    g.path([(20, 29), (20, 24)], "c", 2)
    g.ellipse(20, 21, 7, 3, "c")
    g.rect(3, 17, 34, 2, "~")
    g.rect(20, 17, 2, 2, "|")
    g.ellipse(20, 13, 8, 3, "c")
    g.path([(12, 13), (5, 13), (5, 6)], "c", 2)
    g.ellipse(6, 4, 3, 2, "c")
    g.path([(28, 13), (34, 13), (34, 6)], "c", 2)
    g.ellipse(33, 4, 3, 2, "c")
    g.path([(20, 10), (20, 5)], "c", 2)
    g.ellipse(20, 3, 5, 2, "c")
    for p in ((14, 21), (26, 21), (13, 13), (27, 13), (16, 3), (24, 3)):
        g.put(*p, "Q")
    g.ellipse(25, 22, 1, 1, "~")
    g.ellipse(15, 12, 1, 0, "~")
    ents = [
        warp(20, 29, "overworld", 50, 36, "up"), warp(21, 29, "overworld", 50, 36, "up"),
        chest("gr_locket", 5, 3, "lost_locket", 1),
        chest("gr_chest1", 34, 3, gold=400),
        chest("gr_chest2", 32, 3, "fire_bomb", 3),
        chest("gr_chest3", 8, 4, "silk_robe", 1),
        chest("gr_chest4", 26, 20, "hi_potion", 2),
        chest("gr_map", 16, 23, "treasure_map", 1),
        crystal(21, 8),
        npc("ghost_sailor", 18, 20, "spirit", [(None, say("Drowned Sailor", "Brack... made us dig... the stone...",
                                                          "It whispered of a king beneath the waves. "
                                                          "Free us... please..."))]),
        boss("brack", 20, 2, "captain", say("Captain Brack", "Arr, so the landlubbers finally came knockin'.",
                                            "This shard gave me an undying crew! The King below promised me the "
                                            "whole sea!",
                                            "Ye'll make fine deckhands... once ye're DEAD!")
             + [("battle", "captain_brack", True, "cave", "boss"), ("flag", "boss_brack"), ("give", "shard_2", 1),
                ("sfx", "levelup"), ("say", None, "Captain Brack crumbles to salt and bone. The Tidal Shard is yours!"),
                ("say", "Lyra", "Two shards. Let's get back to Harbormaster Doran in Saltmere.")],
             show="!boss_brack"),
    ]
    return {"name": "Smuggler's Grotto", "grid": g.rows(), "music": "cave", "entities": ents, "bg": "cave",
            "zones": [(0, 0, 40, 30, "grotto")], "rate": (12, 24)}


# ------------------------------------------------------------- emberdeep
def build_emberdeep():
    g = Grid(44, 32, "X")
    g.path([(21, 31), (21, 25)], "a", 2)
    g.ellipse(22, 22, 8, 3, "a")
    g.ellipse(22, 22, 3, 1, "L")
    g.path([(14, 22), (6, 22), (6, 8)], "a", 2)
    g.ellipse(7, 6, 4, 2, "a")
    g.path([(30, 22), (37, 22), (37, 8)], "a", 2)
    g.ellipse(36, 6, 4, 2, "a")
    g.path([(10, 5), (33, 5)], "a", 2)
    g.ellipse(22, 4, 6, 2, "a")
    g.rect(10, 12, 24, 6, "a")
    g.rect(10, 14, 24, 2, "L")
    g.path([(21, 7), (21, 11)], "a", 2)
    g.rect(8, 12, 2, 2, "L")
    g.ellipse(36, 16, 1, 1, "L")
    for p in ((4, 15), (39, 15), (16, 22), (28, 22)):
        g.put(*p, "Q")
    ents = [
        warp(21, 31, "overworld", 38, 10, "down"), warp(22, 31, "overworld", 38, 10, "down"),
        chest("em_chest1", 4, 6, "hi_ether", 1),
        chest("em_chest2", 39, 6, "steel_blade", 1),
        chest("em_chest3", 9, 6, "frost_bomb", 2),
        chest("em_chest4", 34, 6, "scale_armor", 1),
        chest("em_chest5", 22, 11, "phoenix_feather", 1),
        crystal(21, 11),
        npc("miner_ghost", 6, 18, "miner", [(None, say("Trapped Miner", "The wyrm... it woke when the red stone "
                                                                        "started to glow.",
                                                       "Water and ice hurt it. Don't let it breathe on all of you "
                                                       "at once!"))]),
        boss("wyrm", 22, 3, "wyrm", say(None, "The ground trembles. A colossal wyrm uncoils from the magma.",
                                        "Its eyes blaze with the light of the Ember Shard embedded in its brow.")
             + [("shake",), ("battle", "magma_wyrm", True, "ember", "boss"), ("flag", "boss_wyrm"),
                ("give", "shard_3", 1), ("give", "ember_heart", 1), ("quest", "main", 5), ("sfx", "levelup"),
                ("say", None, "You obtained the Ember Shard and the wyrm's Ember Heart!"),
                ("say", "Brom", "That heart still burns... It could melt the enchanted ice at Frostspire, "
                                "in the frozen north-east.")],
             show="!boss_wyrm"),
    ]
    return {"name": "Emberdeep", "grid": g.rows(), "music": "cave", "entities": ents, "bg": "ember",
            "zones": [(0, 0, 44, 32, "ember")], "rate": (12, 24)}


# ------------------------------------------------------------- frostspire
def build_frostspire():
    g = Grid(40, 34, "z")
    g.path([(19, 33), (19, 27)], "*", 2)
    g.ellipse(20, 25, 8, 2, "I")
    g.path([(13, 25), (5, 25), (5, 18), (30, 18), (30, 11), (10, 11), (10, 5), (18, 5)], "*", 2)
    g.path([(28, 25), (33, 25)], "*", 2)
    g.ellipse(34, 25, 3, 2, "*")
    g.path([(31, 11), (33, 11)], "I", 2)
    g.ellipse(34, 11, 3, 2, "I")
    g.ellipse(25, 4, 6, 2, "*")
    g.path([(18, 5), (20, 5)], "*", 2)
    g.ellipse(18, 18, 4, 1, "I")
    for p in ((13, 25), (27, 24), (14, 3), (36, 3), (22, 11), (8, 18)):
        if g.get(*p) in "*I":
            g.put(*p, "q")
    ents = [
        warp(19, 33, "overworld", 54, 7, "down"), warp(20, 33, "overworld", 54, 7, "down"),
        chest("fs_chest1", 36, 25, "sage_ring", 1),
        chest("fs_chest2", 36, 11, "elixir", 1),
        chest("fs_chest3", 6, 19, "mystic_robe", 1),
        chest("fs_chest4", 11, 6, "hi_ether", 2),
        crystal(20, 6),
        npc("frozen_knight", 29, 19, "guard", [(None, say("Frozen Knight", "So... cold... The Lich... was once "
                                                                         "the King's court wizard.",
                                                        "Fire... and holy light... are its bane."))]),
        boss("lich", 25, 3, "lich", say("Frost Lich", "The Ember Heart... clever. But warmth always fades.",
                                        "I served the King in life. I serve him still in death.",
                                        "Your hearts will freeze, and the shards will go home to my master!")
             + [("battle", "frost_lich", True, "ice", "boss"), ("flag", "boss_lich"), ("give", "shard_4", 1),
                ("quest", "main", 6), ("sfx", "levelup"),
                ("say", None, "You obtained the Frost Shard! The four shards begin to hum together..."),
                ("shake",),
                ("say", "Lyra", "Did you feel that? Something just rose from the sea... south of Brinehollow!"),
                ("say", "Kael", "The Sunken Keep. The Drowned King holds the last shard. Let's end this.")],
             show="!boss_lich"),
    ]
    return {"name": "Frostspire Ruins", "grid": g.rows(), "music": "ice", "entities": ents, "bg": "ice",
            "zones": [(0, 0, 40, 34, "frost")], "rate": (12, 24)}


# ------------------------------------------------------------- sunken keep
def build_keep():
    g = Grid(40, 40, "K")
    g.path([(19, 39), (19, 33)], "u", 2)
    g.rect(10, 26, 20, 7, "u")
    for p in ((12, 28), (12, 31), (27, 28), (27, 31)):
        g.put(*p, "i")
    g.path([(10, 29), (4, 29), (4, 10)], "u", 2)
    g.rect(2, 5, 8, 5, "u")
    g.path([(29, 29), (35, 29), (35, 10)], "u", 2)
    g.rect(31, 5, 8, 5, "u")
    g.rect(2, 18, 36, 3, "~")
    g.rect(4, 18, 2, 3, "|")
    g.rect(35, 18, 2, 3, "|")
    g.rect(9, 8, 22, 2, "u")
    g.rect(14, 1, 12, 6, "u")
    g.rect(19, 7, 2, 1, "u")
    for p in ((15, 2), (24, 2), (15, 5), (24, 5)):
        g.put(*p, "i")
    ents = [
        warp(19, 39, "overworld", 22, 43, "down"), warp(20, 39, "overworld", 22, 43, "down"),
        npc("keep_spirit", 20, 27, "spirit", [(None, say("Spirit of the Keep", "I was a merchant, before the "
                                                                               "sea took this place.",
                                                         "Coin means nothing to me now... but I still like to "
                                                         "haggle.")
                                               + [("shop", "keep_spirit")])]),
        npc("queen_spirit", 17, 30, "noble", [(None, say("Queen Ysolde's Echo", "My husband was a just king, once.",
                                                         "The crown's power drowned his heart long before the sea "
                                                         "drowned his keep.",
                                                         "The Keep Sigil lies in the east wing. Please... "
                                                         "set him free."))]),
        crystal(22, 27),
        crystal(23, 9),
        chest("kp_sigil", 37, 6, "keep_sigil", 1),
        chest("kp_chest1", 33, 6, "tidecaller_mail", 1),
        chest("kp_chest2", 3, 6, "crownsworn", 1),
        chest("kp_chest3", 8, 6, "starseer", 1),
        chest("kp_chest4", 5, 8, "mega_potion", 2),
        chest("kp_chest5", 36, 8, "elixir", 2),
        barrier("sanctum_gate1", 19, 7, "gate",
                [("if", "item:keep_sigil", say(None, "The Keep Sigil glows. The great gate grinds open.")
                  + [("sfx", "quake"), ("flag", "sanctum_open")],
                  say(None, "A massive gate engraved with a crown. There is a sigil-shaped hollow in its center."))],
                show="!sanctum_open"),
        barrier("sanctum_gate2", 20, 7, "gate",
                [("if", "item:keep_sigil", say(None, "The Keep Sigil glows. The great gate grinds open.")
                  + [("sfx", "quake"), ("flag", "sanctum_open")],
                  say(None, "The gate will not budge."))],
                show="!sanctum_open"),
        boss("king", 20, 2, "king", say("The Drowned King", "So. The fisherman's son brings my crown home.",
                                        "Four shards, carried so lovingly to my door. How thoughtful.",
                                        "I drowned my kingdom to keep this crown. Do you think I fear a boy "
                                        "with a sword?",
                                        "Kneel, and become the tide!")
             + say("Kael", "For Brinehollow. For my father. For everyone you drowned!")
             + [("battle", "drowned_king", True, "boss", "final"), ("flag", "boss_king"), ("give", "shard_5", 1),
                ("quest", "main", 8), ("ending",)],
             show="!boss_king"),
    ]
    return {"name": "The Sunken Keep", "grid": g.rows(), "music": "keep", "entities": ents, "bg": "keep",
            "zones": [(0, 0, 40, 40, "keep")], "rate": (12, 24)}


BUILDERS = {
    "home": build_home, "brinehollow": build_brinehollow, "overworld": build_overworld,
    "thornwood": build_thornwood, "saltmere": build_saltmere, "grotto": build_grotto,
    "emberdeep": build_emberdeep, "frostspire": build_frostspire, "sunken_keep": build_keep,
}


def get_map(mid):
    if mid not in MAPS:
        m = BUILDERS[mid]()
        m["id"] = mid
        MAPS[mid] = m
    return MAPS[mid]
