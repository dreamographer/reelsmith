"""Example scene for the `blender` style: an oil lamp on a wet stone floor at dusk, the camera easing in.
Setting changed the skill's golden-hour default: the key light is the flame, the sky is only a cool fill."""
import cast


def build(K, dur):
    stone = K.pbr("cobblestone_floor_08", size=2.2, wet=0.3)
    wall = K.pbr("castle_brick_02_red", size=2.4)
    K.terrain(30, 0.0, mat=stone, detail=8)
    K.shape("box", (0, 3.2, 1.8), (9, .5, 3.8), mat=wall, bevel=.03)
    for x in (-1.25, 1.25):                                   # a doorway of two pillars
        K.shape("box", (x, 2.7, .16), (.62, .62, .32), mat=stone, bevel=.03)
        K.shape("cylinder", (x, 2.7, 1.5), (.42, .42, 2.5), mat=stone, bevel=.02)
    cast.oil_lamp(K, (0, 0, 0), dur, power=75)
    K.lamp((-2.2, 1.6, 1.7), 45, 2300, .15, .15, dur, seed=5)      # a second flame out of frame shapes the wall
    K.night(direction=-60, elevation=30, moon=1.6, sky_color=(.05, .075, .13))
    K.fog(.016, (.8, .88, 1), size=(24, 24, 6), loc=(0, 2, 0))
    K.camera([(0, (.55, -3.3, .75)), (dur, (.18, -2.3, .62))], [(0, (0, 0, .62)), (dur, (0, 0, .60))], lens=42, fstop=2.8, dur=dur)
    K.finish(bloom=.2, exposure=.45)
