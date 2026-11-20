"""Style previews from the episode's own topic: one drawing, shown in every drawn-in-code art style.

usage: python reel.py style_preview eNNN-slug

Reads eNNN/storyboard/code/preview.py: one scene module for tools/puppet.py (pattern: brand/examples/code-scene-s03.py)
that draws the key moment of this topic. Renders it once per look and writes eNNN/storyboard/preview/<style id>.jpg
(540x960). The dashboard's style picker shows these instead of the stock sample pictures, so the owner sees their
own story in each style before choosing. No image model, no credits.

The `film-<slug>` styles get a picture too, when the film-style library is fetched: the same drawing is handed as
plain shapes to brand/examples/film-preview/ (one small renderer per style, written for Reelsmith), and captured as
film-<slug>.jpg. Those are quick sketches of each look, not the full style: a real film-style episode gets its own
page written from the style's guide. The image-model styles keep their samples (a preview would cost credits).
"""
import importlib.util
import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import puppet  # noqa: E402
from art_style import CODE_LOOKS  # noqa: E402
from _paths import ENGINE, episode  # noqa: E402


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
    film_previews(mod, out, ep)
    print("done")


def film_previews(mod, out, ep):
    """The same drawing in each film style: export the shapes, let the sketch page draw them, capture one frame each."""
    import lemo
    import film_scenes
    from PIL import Image
    if not lemo.ready():
        print("film styles: skipped (the film-style library is not fetched: python reel.py lemo fetch)")
        return
    puppet.set_look("paper")
    layers = [{"name": k, "depth": round(v.depth, 3), "light": bool(v.light), "back": v.cover > 0.35, "ops": v.ops}
              for k, v in mod.build().items()]
    src = ENGINE / "brand" / "examples" / "film-preview"
    with tempfile.TemporaryDirectory() as td:
        film = pathlib.Path(td) / "film"
        shutil.copytree(src, film)
        (film / "scene.json").write_text(json.dumps({"layers": layers}, separators=(",", ":")), encoding="utf-8")
        shots = pathlib.Path(td) / "shots"
        times = [f"{i:.2f}" for i in range(len(lemo.PICKS))]        # second i of the page = style i (ORDER in looks.js)
        film_scenes.node("still.mjs", film, *times, "--out", str(shots), "--prefix", "f_")
        for t, slug in zip(times, lemo.PICKS):
            Image.open(shots / f"f_{t}.jpg").convert("RGB").resize((540, 960)).save(out / f"film-{slug}.jpg", quality=86)
            print(f"film-{slug}: {(out / ('film-' + slug + '.jpg')).relative_to(ep.parent)}", flush=True)


if __name__ == "__main__":
    main()
