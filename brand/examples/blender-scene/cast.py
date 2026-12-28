"""What several scenes share: materials, props, the set. Scenes do `import cast`."""


def oil_lamp(K, loc=(0, 0, 0), dur=10, power=9):
    """A brass standing lamp with one flame. Returns the flame, so a scene can move or put it out."""
    brass = K.material("brass", (0.72, 0.46, 0.16), rough=0.28, metal=1.0, dirt=0.45, dirt_color=(0.05, 0.035, 0.015), bump=0.12, scale=7)
    x, y, z = loc
    K.lathe([(0, 0), (.17, 0), (.18, .02), (.13, .05), (.045, .09), (.03, .16), (.05, .20), (.028, .25), (.028, .45), (.05, .49),
             (.03, .53), (.03, .60), (.07, .63), (.15, .66), (.155, .675), (.13, .668), (0, .655)], loc, brass, "lamp")
    oil = K.material("oil", (0.20, 0.10, 0.02), rough=0.05, dirt=0, bump=0, coat=1)
    K.shape("cylinder", (x, y, z + .664), (.25, .25, .004), mat=oil, bevel=0)
    fire = K.material("flame", (1, .4, .08), glow=(1, .36, .07), glow_strength=22, dirt=0, bump=0, ao=0)
    f = K.lathe([(0, 0), (.011, .008), (.014, .022), (.009, .045), (0, .075)], (x, y - .11, z + .672), fire, "flame")
    K.key(f, "scale", [(i / 8, (1, 1, 1 + .16 * ((i * 7) % 5 - 2) / 2)) for i in range(int(dur * 8) + 2)])
    K.sway(f, "x", 4, 1.3, dur)
    K.lamp((x, y - .12, z + .74), power, 1900, .03, .3, dur)
    return f


def traveller(K, loc=(0, 0, 0), rot=0):
    """The same words and the same seed in every scene: the same man."""
    cloth = K.material("ochre cloth", (.44, .20, .07), rough=.9, dirt=.3, bump=.3, scale=12)
    white = K.material("cotton", (.60, .55, .46), rough=.9, dirt=.35, bump=.3, scale=10)
    return K.person(loc, rot, sex="male", age=66, skin="brown", hair="topknot", beard="long", grey=.85,
                    clothes=[("wrap", white), ("shawl", cloth)], seed=4, name="traveller")
