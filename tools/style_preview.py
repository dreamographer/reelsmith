"""Style previews from the episode's own topic: one drawing, shown in every drawn-in-code art style.

usage: python reel.py style_preview eNNN-slug

Reads eNNN/storyboard/code/preview.py: one scene module for tools/puppet.py (pattern: brand/examples/code-scene-s03.py)
that draws the key moment of this topic. Renders it once per look and writes eNNN/storyboard/preview/<style id>.jpg
(540x960). The dashboard's style picker shows these instead of the stock sample pictures, so the owner sees their
own story in each style before choosing. No image model, no credits.

Only the styles drawn with tools/puppet.py can be previewed this way (the same drawing is re-inked per look). The
image-model styles would cost credits, and each `film-<slug>` style needs its own page, so those keep their samples.
"""
import importlib.util
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import puppet  # noqa: E402
from art_style import CODE_LOOKS  # noqa: E402
from _paths import episode  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ep = episode(sys.argv[1])
    src = ep / "storyboard" / "code" / "preview.py"
    if not src.exists():
        sys.exit(f"no {src.relative_to(ep.parent)} yet: draw the topic's key moment there first")
    sys.path.insert(0, str(src.parent))
    spec = importlib.util.spec_from_file_location("scene_preview", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = ep / "storyboard" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    for style, look in CODE_LOOKS.items():
        puppet.set_look(look)
        if hasattr(mod, "_motes"):
            del mod._motes
        im = puppet.render(mod, mod.build(), 2.4, 6)
        im.resize((540, 960)).save(out / f"{style}.jpg", quality=86)
        print(f"{style}: {(out / (style + '.jpg')).relative_to(ep.parent)}", flush=True)
    print("done")


if __name__ == "__main__":
    main()
