"""Worked example for the `code` art style: one scene (a sage blesses a kneeling woman in a hut, lamp-lit) drawn and
animated entirely in code with tools/puppet.py. Copy the pattern for eNNN/storyboard/code/sNN.py.

render: python reel.py code_scenes --file brand/examples/code-scene-s03.py --out /path/out.mp4 [--seconds 6]

Pattern: one Art per cut-out, wrapped in a Layer with a depth (0 far .. 1 near) and, if it swings, a pivot.
Figures are drawn in local coordinates (Art(ox, oy)) and split into body / head / arm layers so they can move.
"""
import math

from puppet import *  # noqa: F401,F403

ORDER = ["forest", "wall", "hroot0", "hroot1", "hroot2", "ground", "light", "pots", "sage_body", "sage_arm",
         "sage_head", "sab_body", "sab_head", "tear", "lamp", "flame", "rope", "leaf1", "leaf2", "leaf3", "roof",
         "vine1", "vine2", "vine3", "root0", "root1", "post", "plants"]


def build():
    L = {}

    a = Art()                                                           # 0 forest behind the hut
    a.poly([(0, 0), (W, 0), (W, H), (0, H)], "night")
    for x, w_, col in [(40, 60, "teal0"), (190, 38, "teal1"), (330, 70, "teal0"), (980, 80, "teal0"), (880, 34, "teal1")]:
        a.poly([(x, 0), (x + w_, 0), (x + w_ * 0.8, 1500), (x + w_ * 0.1, 1500)], col)
    for cx, cy, r in [(120, 180, 150), (300, 60, 170), (950, 120, 190), (60, 520, 110)]:
        a.blob([(cx - r, cy), (cx - r * 0.5, cy - r * 0.7), (cx + r * 0.4, cy - r * 0.8), (cx + r, cy - r * 0.1),
                (cx + r * 0.6, cy + r * 0.6), (cx - r * 0.4, cy + r * 0.7)], "teal1")
    L["forest"] = Layer(a, 0.0)

    a = Art()                                                           # 1 mud wall inside the hut, woven screen
    a.poly([(120, 600), (1080, 560), (1080, 1560), (120, 1560)], "teal0")
    a.blob([(400, 1580), (380, 1040), (500, 860), (780, 800), (1100, 820), (1160, 1580)], "wall")
    a.blob([(470, 1580), (500, 1320), (640, 1220), (900, 1230), (1000, 1580)], "wall2", 90)
    a.line([(640, 930), (690, 990), (670, 1040), (720, 1090)], "crack", 4)
    a.line([(1010, 1040), (960, 1090), (990, 1130)], "crack", 4)
    a.blob([(930, 1500), (910, 1160), (970, 1000), (1050, 990), (1100, 1150), (1110, 1500)], "shadow")  # sage's shadow
    a.poly([(150, 950), (500, 950), (500, 1420), (150, 1420)], "straw2")
    for i in range(12):                                                 # weave
        for j in range(16):
            x, y = 162 + i * 28, 962 + j * 28
            if (i + j) % 2:
                a.poly([(x, y), (x + 22, y), (x + 22, y + 22), (x, y + 22)], "straw", 200)
    for x in (150, 500):
        a.line([(x, 930), (x, 1440)], "straw3", 16)
    for y in (950, 1180, 1420):
        a.line([(140, y), (510, y)], "straw3", 14)
    a.line([(175, 640), (175, 1470)], "straw", 22)                      # bamboo post
    for y in (760, 900, 1040, 1180, 1320):
        a.line([(163, y), (187, y)], "straw2", 5)
    L["wall"] = Layer(a, 0.25)

    a = Art()                                                           # 2 ground, lamp-lit patch, straw mat
    a.poly([(0, 1470), (W, 1420), (W, H), (0, H)], "earth")
    a.poly([(0, 1760), (W, 1700), (W, H), (0, H)], "earth2")
    a.poly([(470, 1500), (1040, 1470), (1090, 1570), (430, 1600)], "straw")
    a.poly([(470, 1500), (1040, 1470), (1050, 1490), (465, 1520)], "straw3")
    for i in range(26):
        x = 440 + i * 25
        a.line([(x, 1596 - i * 1.2), (x - 10, 1622 - i * 1.2)], "straw2", 4)
    L["ground"] = Layer(a, 0.45)

    a = Art()                                                           # 3 lamp light on the ground (pulses)
    a.poly([(300, 1640), (470, 1585), (700, 1575), (880, 1620), (840, 1720), (600, 1770), (380, 1740)], "lit")
    a.poly([(430, 1650), (540, 1610), (700, 1610), (790, 1650), (740, 1710), (580, 1730), (460, 1705)], "lit2")
    a.poly([(520, 1668), (600, 1640), (680, 1645), (720, 1672), (670, 1700), (570, 1702)], "lit3")
    L["light"] = Layer(a, 0.47, grain=0.05, light=True)

    a = Art()                                                           # 4 thatch roof
    a.poly([(0, 0), (W, 0), (W, 610), (0, 700)], "thatch0")
    a.poly([(0, 360), (W, 250), (W, 610), (0, 700)], "#1f2c22")
    for i in range(520):                                                # straw streaks along the slope
        x = rng.uniform(-40, W)
        y = rng.uniform(40, 640) - x * 0.08
        ln = rng.uniform(50, 130)
        col = rng.choice(["thatch1", "thatch1", "thatch0", "#33412a", "thatch2", "thatch3"], p=[.3, .2, .2, .17, .09, .04])
        wd = rng.uniform(9, 20)
        a.poly([(x - wd / 2, y), (x + wd / 2, y), (x - ln * 0.3 + 2, y + ln)], col)
    for i in range(110):                                                # fringe
        x = i * 10.2 - 10 + rng.uniform(-5, 5)
        y = 698 - x * 0.083
        ln = rng.uniform(50, 170)
        col = rng.choice(["thatch0", "thatch1", "#33412a", "thatch2", "thatch3", "straw2"], p=[.3, .25, .2, .13, .07, .05])
        a.poly([(x - 16, y - 20), (x + 16, y - 22), (x - 6 + rng.uniform(-14, 4), y + ln)], col)
    a.line([(0, 470), (W, 390)], "thatch0", 7)
    L["roof"] = Layer(a, 0.55)

    a = Art()                                                           # 5 rope
    pts = [(430 + i * 34, 760 + 46 * math.sin(i / 20 * math.pi) - i * 2.2) for i in range(21)]
    a.line(pts, "vine", 5)
    L["rope"] = Layer(a, 0.5)

    def hang(name, x, yfun, Lf, w_, c1, c2, lobes, depth=0.52):
        y = yfun(x)
        a = Art()
        leaf(a, x, y, Lf, w_, c1, c2, lobes)
        L[name] = Layer(a, depth, pivot=(x, y - 12))

    rope_y = lambda x: 760 + 46 * math.sin((x - 430) / 34 / 20 * math.pi) - (x - 430) / 34 * 2.2 + 16
    hang("leaf1", 640, rope_y, 190, 62, "leaf_o", "leaf_o2", 4)
    hang("leaf2", 880, rope_y, 150, 40, "leaf_g", "leaf_g2", 4)
    hang("leaf3", 985, rope_y, 215, 46, "leaf_y", "leaf_y2", 5)

    def vine(name, x, top, length, depth, col="leaf_g", col2="leaf_g2"):
        a = Art()
        a.line([(x, top), (x + 6, top + length * 0.5), (x, top + length)], col2, 4)
        for i in range(int(length / 46)):
            y = top + 30 + i * 46
            s = 1 if i % 2 else -1
            a.poly([(x, y), (x + s * 36, y - 4), (x + s * 62, y + 30), (x + s * 26, y + 34)], col if i % 3 else col2)
        a.blob([(x - 12, top + length - 6), (x + 12, top + length - 6), (x, top + length + 54)], col)
        L[name] = Layer(a, depth, pivot=(x, top))

    vine("vine1", 830, -20, 250, 0.7)
    vine("vine2", 960, -20, 420, 0.75)
    vine("vine3", 1040, -20, 330, 0.72, "leaf_y", "leaf_y2")
    for k, (x, ln) in enumerate([(140, 520), (112, 360)]):
        a = Art()
        a.line([(x, -10), (x + 14, ln * 0.4), (x - 6, ln * 0.75), (x + 8, ln)], "vine", 6)
        L[f"root{k}"] = Layer(a, 0.72, pivot=(x, -10))
    for k, (x, ln) in enumerate([(540, 300), (575, 420), (606, 250)]):   # roots hanging in front of the wall
        a = Art()
        a.line([(x, 690), (x + 10, 690 + ln * 0.5), (x - 8, 690 + ln)], "straw2" if k != 1 else "vine", 8)
        L[f"hroot{k}"] = Layer(a, 0.5, pivot=(x, 690))

    # ---- sage (local origin = middle of his seat)
    SX, SY = 815, 1520
    a = Art(SX, SY)
    a.blob([(-235, 30), (-185, -45), (-60, -85), (70, -85), (195, -45), (245, 25), (185, 78), (0, 96), (-175, 84)], "dhoti")
    a.poly([(-235, 30), (-120, -20), (20, 20), (-40, 92), (-175, 84)], "dhoti2")
    a.poly([(70, -85), (195, -45), (245, 25), (120, 10)], "dhoti2", 150)
    a.blob([(40, 40), (110, 28), (140, 55), (95, 82), (45, 72)], "skin_m")                 # foot
    a.blob([(-98, -330), (-60, -350), (60, -350), (98, -330), (86, -70), (-86, -70)], "skin_m")   # torso
    a.poly([(-98, -330), (-40, -345), (-58, -70), (-86, -70)], "skin_m2")
    a.blob([(84, -322), (138, -292), (152, -170), (64, -58), (8, -70), (22, -104), (96, -182)], "skin_m")  # resting arm
    a.poly([(-6, -350), (104, -334), (124, -58), (-90, -58), (-66, -150)], "saffron")       # shawl
    a.poly([(52, -342), (104, -334), (124, -58), (70, -58)], "saffron2")
    a.poly([(-66, -150), (-90, -58), (-30, -58)], "saffron2")
    a.blob([(-18, -92), (30, -104), (62, -82), (40, -56), (-10, -58)], "skin_m")            # hand in lap
    for i in range(15):                                                                     # beads
        t = i / 14
        a.oval(-52 + 104 * t, -322 + 150 * math.sin(t * math.pi), 9, 9, "bead")
    L["sage_body"] = Layer(a, 0.5)

    a = Art(SX, SY)                                                                         # raised arm
    a.poly([(-92, -326), (-120, -300), (-190, -196), (-160, -170), (-84, -262)], "skin_m2")
    a.poly([(-196, -200), (-158, -168), (-176, -330), (-216, -326)], "skin_m")
    a.blob([(-228, -330), (-168, -334), (-164, -396), (-232, -396)], "palm")                # palm
    for i, (fx, fl) in enumerate([(-224, 52), (-207, 62), (-190, 60), (-173, 48)]):
        a.blob([(fx - 8, -392), (fx + 8, -392), (fx + 7, -392 - fl), (fx - 7, -392 - fl)], "palm")
    a.blob([(-166, -350), (-150, -372), (-138, -400), (-150, -408), (-168, -384)], "palm")  # thumb
    a.line([(-214, -352), (-184, -350)], "skin_m", 3)
    L["sage_arm"] = Layer(a, 0.5, pivot=(SX - 92, SY - 320))

    a = Art(SX, SY)                                                                         # head
    a.blob([(-70, -450), (-56, -500), (0, -516), (56, -500), (70, -450), (84, -372), (104, -300), (70, -296), (52, -350), (-52, -350), (-70, -296), (-104, -300), (-84, -372)], "white2")
    a.poly([(-20, -360), (20, -360), (24, -330), (-24, -330)], "skin_m2")                   # neck
    a.blob([(-58, -430), (-50, -488), (0, -504), (50, -488), (58, -430), (44, -372), (0, -352), (-44, -372)], "skin_m")
    a.blob([(-56, -460), (-40, -502), (0, -514), (40, -502), (56, -460), (30, -486), (0, -492), (-30, -486)], "white")  # hairline
    a.oval(0, -534, 36, 32, "white")                                                        # bun
    a.line([(-30, -512), (30, -512)], "bead", 7)
    for y in (-470, -461, -452):                                                            # ash lines
        a.line([(-22, y), (22, y)], "white", 3, 200)
    a.blob([(-46, -406), (-24, -392), (0, -398), (24, -392), (46, -406), (40, -330), (0, -262), (-40, -330)], "white")  # beard
    a.blob([(4, -372), (30, -384), (28, -334), (4, -284)], "white2")
    a.blob([(-34, -404), (-6, -412), (0, -404), (6, -412), (34, -404), (14, -394), (0, -398), (-14, -394)], "white")    # moustache
    a.poly([(-5, -440), (7, -412), (-9, -412)], "skin_m2")                                  # nose
    a.line([(-40, -446), (-14, -450)], "white", 8)                                          # brows
    a.line([(14, -450), (40, -446)], "white", 8)
    a.line([(-36, -430), (-26, -426), (-14, -430)], "hair", 4)                              # closed eyes
    a.line([(14, -430), (26, -426), (36, -430)], "hair", 4)
    L["sage_head"] = Layer(a, 0.5, pivot=(SX, SY - 345))

    # ---- Sabari (local origin = ground under her knees), facing right
    BX, BY = 285, 1650
    a = Art(BX, BY)
    a.blob([(-186, -6), (-150, -30), (-128, -8), (-150, 12)], "skin_s2")                    # heel behind
    a.blob([(-150, 0), (-172, -120), (-120, -236), (-20, -262), (92, -200), (192, -110), (232, -20), (200, 12), (0, 22)], "cream")
    a.poly([(-150, 0), (-172, -120), (-120, -236), (-70, -120), (-40, 18)], "cream2")
    a.poly([(60, -214), (92, -200), (40, 18), (4, 20)], "ochre")                            # border falling over the knee
    a.blob([(110, -150), (190, -100), (222, -24), (150, -50)], "cream2")
    a.blob([(-96, -250), (-104, -384), (-64, -452), (24, -452), (64, -384), (54, -250)], "skin_s")   # torso
    a.poly([(-96, -250), (-104, -384), (-80, -430), (-60, -250)], "skin_s2")
    a.poly([(-100, -326), (44, -444), (74, -384), (62, -236), (-96, -236)], "cream")        # drape over the chest
    a.poly([(-100, -326), (44, -444), (56, -422), (-98, -300)], "ochre")
    a.poly([(20, -330), (62, -350), (62, -236), (10, -236)], "cream2")
    a.blob([(-72, -440), (-30, -436), (26, -300), (-6, -276), (-58, -330)], "skin_s")       # upper arm
    a.poly([(-6, -276), (26, -300), (118, -394), (92, -416)], "skin_s2")                    # forearm
    a.blob([(84, -372), (98, -470), (116, -486), (136, -470), (140, -376), (112, -356)], "skin_s")   # joined hands
    a.line([(112, -474), (116, -366)], "skin_s2", 4)
    L["sab_body"] = Layer(a, 0.5)

    a = Art(BX, BY)                                                                         # head, turned to the right
    a.poly([(-34, -470), (10, -470), (16, -436), (-40, -436)], "skin_s2")                   # neck
    a.oval(-84, -532, 40, 38, "hair")                                                       # bun
    a.blob([(-66, -520), (-56, -592), (0, -616), (52, -596), (66, -540), (54, -480), (14, -458), (-36, -472)], "skin_s")
    a.blob([(-70, -510), (-62, -596), (0, -626), (50, -612), (62, -576), (20, -596), (-20, -584), (-40, -540), (-48, -488)], "hair")
    a.oval(-44, -520, 10, 16, "skin_s2")                                                    # ear
    a.poly([(54, -548), (70, -518), (50, -516)], "skin_s2")                                 # nose
    a.line([(-10, -566), (16, -574)], "hair", 5)                                            # brows, inner ends raised
    a.line([(36, -574), (54, -566)], "hair", 5)
    a.blob([(-14, -546), (4, -557), (24, -546), (4, -538)], "cream")                        # near eye
    a.oval(7, -547, 7, 7, "hair")
    a.line([(-14, -548), (4, -558), (24, -548)], "hair", 4)
    a.blob([(36, -546), (46, -555), (57, -546), (46, -540)], "cream")                       # far eye
    a.oval(48, -547, 5.5, 6, "hair")
    a.line([(36, -548), (46, -556), (57, -548)], "hair", 4)
    a.oval(26, -590, 6, 6, "red")                                                           # bindi
    a.line([(28, -492), (40, -498), (52, -492)], "skin_s2", 4)                              # mouth
    L["sab_head"] = Layer(a, 0.5, pivot=(BX - 12, BY - 450))

    t = Art(BX + 12, BY - 536)
    t.blob([(0, -9), (5, 2), (0, 9), (-5, 2)], "tear")
    L["tear"] = Layer(t, 0.5, grain=0)

    a = Art()                                                                               # pots
    for cx, cy, s in [(560, 1492, 0.85), (955, 1700, 1.1)]:
        a.blob([(cx - 50 * s, cy), (cx - 40 * s, cy - 50 * s), (cx - 22 * s, cy - 70 * s), (cx + 22 * s, cy - 70 * s),
                (cx + 40 * s, cy - 50 * s), (cx + 50 * s, cy), (cx + 34 * s, cy + 36 * s), (cx - 34 * s, cy + 36 * s)], "clay")
        a.poly([(cx, cy - 70 * s), (cx + 40 * s, cy - 50 * s), (cx + 50 * s, cy), (cx + 34 * s, cy + 36 * s), (cx + 6 * s, cy + 36 * s)], "clay2")
        a.line([(cx - 24 * s, cy - 72 * s), (cx - 20 * s, cy - 108 * s), (cx + 20 * s, cy - 108 * s), (cx + 24 * s, cy - 72 * s)], "clay2", 6)
    L["pots"] = Layer(a, 0.5)

    a = Art()                                                                               # lamp bowl
    a.blob([(566, 1672), (634, 1672), (622, 1698), (600, 1706), (578, 1698)], "clay2")
    a.poly([(566, 1672), (634, 1672), (628, 1680), (572, 1680)], "clay")
    L["lamp"] = Layer(a, 0.5)
    a = Art()
    a.blob([(600, 1618), (613, 1650), (606, 1672), (594, 1672), (587, 1650)], "flame")
    a.blob([(600, 1642), (606, 1660), (600, 1672), (594, 1660)], "flame2")
    L["flame"] = Layer(a, 0.5, pivot=(600, 1672), grain=0, light=True)

    a = Art()                                                                               # foreground: straw post, leaves
    a.poly([(-40, 760), (40, 780), (170, 1760), (-40, 1800)], "straw")
    a.poly([(-40, 760), (0, 770), (70, 1780), (-40, 1800)], "straw2")
    for i in range(40):
        y = 800 + i * 24
        x = 40 + (y - 780) * 0.133
        a.poly([(x - 16, y - 8), (x - 12, y + 14), (x + rng.uniform(18, 50), y + rng.uniform(16, 40))], rng.choice(["straw", "straw3", "straw2"]))
    for y in (1040, 1420):
        a.line([(-40, y), (40 + (y - 780) * 0.133 + 6, y - 14)], "earth2", 9)
    L["post"] = Layer(a, 1.0)
    a = Art()
    for bx, by, s, col in [(40, 1900, 1.0, "fg"), (150, 1930, 0.8, "fg2"), (1010, 1900, 0.9, "fg"), (900, 1940, 0.7, "fg2")]:
        for ang in (-70, -35, 0, 35, 70):
            r = math.radians(ang - 90)
            tx, ty = bx + math.cos(r) * 250 * s, by + math.sin(r) * 250 * s
            nx, ny = -math.sin(r) * 38 * s, math.cos(r) * 38 * s
            a.blob([(bx, by), ((bx + tx) / 2 + nx, (by + ty) / 2 + ny), (tx, ty), ((bx + tx) / 2 - nx, (by + ty) / 2 - ny)], col)
    L["plants"] = Layer(a, 1.15, pivot=(540, 1920))
    return {k: L[k] for k in ORDER}


PARENT = {"sab_head": "sab_body", "tear": "sab_head"}          # the head rides on the breathing body, the tear on the head
CAMERA = dict(zoom=0.09, pan=(-36, 40), focus=(540, 1190))     # slow push-in towards the pair, settling lower
MOTES = dict(box=(330, 1080, 900, 1700), n=30)                 # dust drifting up through the lamp light


def motion(L, t):
    b = breath(t)
    tp = loop(t, 3.2)
    m = {
        "sage_body": (T(0, -1.5 * b), 1),
        "sage_arm": (R(2.2 * math.sin(0.9 * t) - 1.0, *L["sage_arm"].pivot) @ T(0, -2.5 * b), 1),
        "sage_head": (R(1.2 * math.sin(0.7 * t + 1), *L["sage_head"].pivot) @ T(0, -3.0 * b), 1),
        "sab_body": (T(0, -1.2 * breath(t, 1.6, 1)), 1),
        "sab_head": (R(2.5 + 2.5 * math.sin(0.8 * t - 1.2), *L["sab_head"].pivot), 1),
        "tear": (T(2 * tp, 46 * tp ** 1.6), fade(tp, 0.17, 0.33)),
        "flame": (R(5 * flick(t, 4.0), *L["flame"].pivot, 1 + 0.08 * flick(t, 2.0), 1 + 0.16 * flick(t, 1.0)), 1),
        "light": (T(0, 0), 0.82 + 0.14 * flick(t * 0.6, 2.0)),
        "plants": (R(1.0 * sway(t, 0.8, 0.5), *L["plants"].pivot), 1),
    }
    for name, deg, w, ph in [("leaf1", 5.5, 1.7, 0.0), ("leaf2", 6.5, 1.9, 1.3), ("leaf3", 5.0, 1.5, 2.4),
                             ("vine1", 2.6, 1.3, 0.7), ("vine2", 2.2, 1.1, 2.0), ("vine3", 2.8, 1.2, 3.3),
                             ("root0", 1.2, 1.0, 3.1), ("root1", 1.5, 0.9, 1.1),
                             ("hroot0", 1.0, 0.9, 1.0), ("hroot1", 0.8, 0.8, 2.2), ("hroot2", 1.1, 1.0, 4.0)]:
        m[name] = (R(deg * sway(t, w, ph), *L[name].pivot), 1)
    return m
