# Shared sound library (founder, 17 Nov 2026)

Web recordings only: sound effects are never generated. `tools/scene_sfx.py` looks here first (a scene's sfx entry
with `"lib": "<name>"`), then Openverse/Freesound, then Wikimedia Commons (CC0 / CC-BY / public domain only).

Put culture-specific sounds the web does not have under a free licence here once, and reuse them in every reel:
e.g. a "Swamiye Saranam Ayyappa" group chant (record it yourself or with friends, or a recording you have the
rights to). Add an entry to `index.json`:

    [{"name": "swamiye-saranam", "file": "swamiye-saranam.mp3", "credit": "own recording, Nov 2026"}]

Never put YouTube/Instagram rips or film/devotional album tracks here (copyright).
