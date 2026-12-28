"""Example scene for the `blender` style: a traveller walks away down a wet road at sunrise. Golden hour, seen against the
light: the person is a silhouette from behind, which is how people work in this style."""
import math


def walk(steps, stride=.11):
    """Poses for K.figure: legs and arms swing in turn."""
    out = []
    for i in range(steps * 4 + 1):
        a = math.sin(i * math.pi / 2)
        l, r = a * stride, -a * stride
        up = .05 * abs(math.cos(i * math.pi / 2))
        lift_l, lift_r = (up, 0) if i % 4 == 0 else (0, up) if i % 4 == 2 else (0, 0)
        out.append((i * .27, {
            "l_kne": (.055, -.03 + l * .45, .28 + lift_l * .5), "l_ank": (.055, l + .01, .038 + lift_l), "l_toe": (.06, l - .075, .016 + lift_l),
            "r_kne": (-.055, -.03 + r * .45, .28 + lift_r * .5), "r_ank": (-.055, r + .01, .038 + lift_r), "r_toe": (-.06, r - .075, .016 + lift_r),
            "l_elb": (.125, .01 + r * .3, .645), "l_wri": (.135, r * .7 - .03, .51), "l_han": (.135, r * .8 - .045, .465),
            "r_elb": (-.125, .01 + l * .3, .645), "r_wri": (-.135, l * .7 - .03, .51), "r_han": (-.135, l * .8 - .045, .465)}))
    return out


def build(K, dur):
    K.terrain(90, 1.6, .10, K.pbr("red_dirt_mud_01", size=3, wet=.75), flat_radius=5, detail=200)
    rock = K.model("boulder_01", (0, 0, -.1))
    K.scatter(rock, 26, ((-16, 16), (2, 34)), seed=4, avoid=4.5, scale=(.4, 1.5))
    rock.location = (2.6, 1.2, -.12)
    tree = K.model("tree_small_02", (-3.4, 5.5, 0), rot=40, scale=1.25)
    K.sway(tree, "x", .5, 3.6, dur)
    for x, y, r, s in ((4.6, 11, 200, 1.4), (-7.5, 17, 100, 1.7), (8.5, 21, 320, 1.6)):
        c = K._copy(tree)
        c.location, c.scale = (x, y, 0), (s,) * 3
        c.rotation_euler.z = math.radians(r)
    cloth = K.material("cloth", (.34, .13, .05), rough=.9, dirt=.3, bump=.4, scale=12, sss=.1)
    white = K.material("wrap", (.62, .56, .46), rough=.9, dirt=.35, bump=.3, scale=10, sss=.15)
    man = K.figure((0, 1.0, 0), 1.7, rot=180, mat=cloth, robe=white, poses=walk(int(dur / 1.08) + 1))
    K.key(man, "location", [(0, (0, .6, 0)), (dur, (0, .6 + dur * 1.0, 0))], "LINEAR")
    K.golden_hour(direction=14, elevation=7, sun_strength=6)
    K.fog(.018, (1, .86, .68), size=(90, 90, 16), loc=(0, 30, 0))
    K.camera([(0, (.5, -3.4, 1.0)), (dur, (.3, -1.4, 1.15))], [(0, (0, 2, 1.15)), (dur, (0, 5, 1.2))], lens=32, fstop=5.6, focus=man, dur=dur)
    K.finish(bloom=.16, exposure=.5)
