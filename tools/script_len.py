"""Estimate a reel's length from its script before voicing, and fail if it is over the format cap. Stdlib only.

usage: python tools/script_len.py eNNN-slug
Reads vo.txt + cta.txt (audio tags removed), format from topic.json. Speaking rate (characters per second) is learnt
from earlier episodes that have both vo.txt and data/words.json in Malayalam; default 14 chars/s.
Caps (founder, 6 Nov 2026: long scripts get boring; 9 Nov 2026: valuable content may use the full 60 s): short 20–35 s,
story up to 60 s, closing question ≤ 6 s.
Exit 0 = OK, 1 = too long (cut before asking for script approval).
"""
import json
import pathlib
import re
import sys

from _paths import CHANNEL as ROOT, ENGINE, PY, brand, exe, load_env, thumb, trash  # noqa: F401
CAPS = {"short": (20, 35), "story": (35, 60), "purana": (45, 100), "reel": (30, 100)}  # reel = the default story flow
CTA_MAX = 6.0


def spoken(t):
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", t)).strip()


def rate():
    rs = []
    for d in ROOT.glob("e[0-9][0-9][0-9]-*"):
        try:
            w = json.loads((d / "data" / "words.json").read_text())
            w = w.get("words", w) if isinstance(w, dict) else w
            meta = json.loads((d / "vo-meta.json").read_text()) if (d / "vo-meta.json").exists() else {}
            if meta.get("lang", "ml") != "ml" or (json.loads((d / "status.json").read_text()).get("voice") or {}).get("id") == "a7eiKhYzBg9DmM4ejI4u":
                continue  # English voice reads at a different pace
            chars = len(spoken((d / "vo.txt").read_text() + " " + ((d / "cta.txt").read_text() if (d / "cta.txt").exists() else "")))
            if w and w[-1].get("end"):
                rs.append(chars / w[-1]["end"])
        except Exception:
            continue
    return (round(sum(rs) / len(rs), 1), len(rs)) if rs else (14.0, 0)


def main(ep):
    d = ROOT / ep
    fmt = json.loads((d / "topic.json").read_text()).get("format") or "reel"
    lo, hi = CAPS.get(fmt, CAPS["reel"])
    cps, n = rate()
    vo = spoken((d / "vo.txt").read_text())
    cta = spoken((d / "cta.txt").read_text()) if (d / "cta.txt").exists() else ""
    t_vo, t_cta = len(vo) / cps, len(cta) / cps
    total = t_vo + t_cta + 1.5  # breaths and the end card hold
    ok = total <= hi and t_cta <= CTA_MAX
    print(f"{ep}: format {fmt}, target {lo}–{hi} s")
    print(f"  story {len(vo)} chars ≈ {t_vo:.0f} s · question {len(cta)} chars ≈ {t_cta:.1f} s (max {CTA_MAX:.0f}) · total ≈ {total:.0f} s")
    print(f"  rate {cps} chars/s ({'learnt from ' + str(n) + ' episodes' if n else 'default'}) · max story chars ≈ {int((hi - 1.5 - min(t_cta, CTA_MAX)) * cps)}")
    if total < lo:
        print("  note: under the target; fine if the idea is complete")
    if not ok and fmt == "short" and total <= CAPS["story"][1] and t_cta <= CTA_MAX:
        print("  hint: if every beat adds a new fact (no padding), set \"format\": \"story\" in topic.json (cap 60 s) instead of cutting")
    print("  OK" if ok else f"  TOO LONG: cut about {max(0, total - hi):.0f} s ({int(max(0, total - hi) * cps)} chars)" + (" · closing question too long" if t_cta > CTA_MAX else ""))
    return 0 if ok else 1


raise SystemExit(main(sys.argv[1]) if len(sys.argv) == 2 else print(__doc__) or 2)
