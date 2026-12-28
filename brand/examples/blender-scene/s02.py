"""Example scene for the `blender` style: the same traveller walks away down a wet road at sunrise, seen against the light."""
import math

import cast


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
    man = cast.traveller(K, (0, .6, 0), rot=180)
    man.walk([(0, (0, .6)), (dur, (0, .6 + dur * 1.0))])
    K.golden_hour(direction=14, elevation=7, sun_strength=6)
    K.fog(.018, (1, .86, .68), size=(90, 90, 16), loc=(0, 30, 0))
    K.camera([(0, (.5, -3.4, 1.0)), (dur, (.3, -1.4, 1.15))], [(0, (0, 2, 1.15)), (dur, (0, 5, 1.2))], lens=32, fstop=5.6, focus=man.face, dur=dur)
    K.finish(bloom=.16, exposure=.5)
