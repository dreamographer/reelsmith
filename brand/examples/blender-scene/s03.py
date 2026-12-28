"""Example scene for the `blender` style: a face in close-up. The traveller tells his story by a window, looks up and smiles.
One soft key from the side, a weaker cool rim from behind, the focus on his eyes."""
import cast


def build(K, dur):
    wall = K.material("old plaster", (.20, .15, .11), rough=.92, dirt=.5, bump=.35, scale=5)
    K.shape("box", (0, 2.2, 1.5), (7, .1, 4), mat=wall)
    man = cast.traveller(K, (0, 0, 0), rot=10)
    man.act([(0, {"lean": (6, 0, 0)}), (dur * .6, "stand")])
    man.feel([(0, "think", .5), (dur * .45, "calm"), (dur * .8, "smile", .7)])
    man.look([(0, (-.5, -1.2, 1.15)), (dur * .5, (.05, -1.4, 1.72))])      # down and aside, then to us
    man.talk(dur * .15, dur * .6, .6)
    e = man.head()
    K.window((-1.7, -1.5, e[2] + .55), (1.0, 1.4), e, 85, 4300)
    K.window((1.5, 1.3, e[2] + .5), (.5, 1.4), e, 60, 7500)
    K.ambient((.040, .042, .050), 1)
    K.camera([(0, (.10, -1.55, e[2])), (dur, (.05, -1.25, e[2] + .01))], (0, 0, e[2] - .05), lens=75, fstop=3.2, focus=man.face, dur=dur)
    K.finish(exposure=.9)
