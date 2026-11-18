"""Map step: stitch Sentinel-2 cloudless satellite tiles (EOX, 2016 layer, CC BY 4.0) into one still.

usage: python tools/tiles.py <out.jpg> <z> <lon0> <lon1> <lat_south> <lat_north>
Longitudes may run past -180 (continuous, for routes that wrap the globe); tiles wrap mod 2^z.
Writes <out.jpg> plus <out>.json {z, px0, py0, w, h} so overlays can project lon/lat -> image px:
    x = (lon + 180) / 360 * 256 * 2^z - px0
    y = (1 - ln(tan(pi/4 + lat/2)) / pi) / 2 * 256 * 2^z - py0
Attribution: "Sentinel-2 cloudless by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016)".
"""
import io, json, math, pathlib, sys, time, urllib.error, urllib.request

from PIL import Image

URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"
UA = {"User-Agent": "explainer-pipeline/0.1 (map still builder)"}
CACHE = pathlib.Path(__file__).resolve().parent.parent / ".cache" / "tiles"


def tile(z, x, y):
    f = CACHE / f"{z}-{x}-{y}.jpg"
    if not f.exists():
        f.parent.mkdir(exist_ok=True)
        for i in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(URL.format(z=z, x=x, y=y), headers=UA), timeout=60) as r:
                    f.write_bytes(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503):
                    raise
                time.sleep(3 * (i + 1))
        time.sleep(0.05)
    return Image.open(io.BytesIO(f.read_bytes())).convert("RGB")


def main():
    out, z, lon0, lon1, lats, latn = sys.argv[1], int(sys.argv[2]), *map(float, sys.argv[3:7])
    n, size = 2 ** z, 256 * 2 ** z
    gx = lambda lon: (lon + 180) / 360 * size
    gy = lambda lat: (1 - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) / math.pi) / 2 * size
    px0, px1, py0, py1 = int(gx(lon0)), int(gx(lon1)), int(gy(latn)), int(gy(lats))
    img = Image.new("RGB", (px1 - px0, py1 - py0))
    for ty in range(py0 // 256, py1 // 256 + 1):
        for tx in range(math.floor(px0 / 256), math.floor((px1 - 1) / 256) + 1):
            img.paste(tile(z, tx % n, ty), (tx * 256 - px0, ty * 256 - py0))
    img.save(out, quality=88)
    pathlib.Path(out).with_suffix(".json").write_text(json.dumps({"z": z, "px0": px0, "py0": py0, "w": img.width, "h": img.height}))
    print(out, img.size)


main()
