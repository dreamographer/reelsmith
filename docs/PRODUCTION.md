# PRODUCTION.md: making one episode

Read `CLAUDE.md` and the channel's `CHANNEL.md` first. `<ep>` below is the episode folder name; every command runs
from the repository root.

## 1. Research

- Start from `topic.json` (title, hook, sources). Read the named source and at least one more.
- Write `research/RESEARCH.md`: a facts table (F1, F2 … each with its sources), what differs between versions,
  the source list. A fact with no source does not go in the script.

## 2. Script

- Follow the channel's storytelling guide (CHANNEL.md names it). Write natively in the channel's language.
- `vo.txt`: one line per scene. `[audio tags]` in square brackets direct the read and are not spoken.
  A character's own line may start with `@NAME:` and be voiced by another voice listed in `voices.json`.
- `SCRIPT.md`: the scene table for the owner (number, time, narration, English, picture, fact references).
- `caption.txt` and `first-comment.txt` (sources; say the art is AI-made when it is).
- Length: `python reel.py script_len <ep>` must print OK.

## 3. Storyboard

- `storyboard/scenes.json`: one object per scene.

  | Key | Meaning |
  |---|---|
  | `n` | scene number, from 1 |
  | `vo`, `en` | the narration line and its English meaning |
  | `prompt` | what is in the frame: who (by the names in `characters.txt`, with "reference sheet"), doing what, where, time of day. Style words are added by the tool: leave them out |
  | `motion` | what moves and how the camera moves, one line |
  | `sfx` | real sounds the frame implies: `[{"id", "query", "at", "dur", "gain"}]`, or `"lib": "<name>"` for the sound library |
  | `seconds` | optional clip length for coded styles (default 10) |

- Image styles: `storyboard/characters.txt` describes the whole cast in one paragraph; the tool makes the sheet and
  passes it to every frame whose prompt says "reference sheet". A scene with no cast member (a landscape, a crowd)
  must not mention the sheet, or the cast walks into it.
- Code styles: no sheet. Draw the cast once in `storyboard/code/cast.py`, one module `sNN.py` per scene
  (`brand/ART-STYLE.md`, example `brand/examples/code-scene-s03.py`).
- `python reel.py storyboard <ep>` makes what is missing. **Look at every frame.** Redo the wrong ones:
  `--scene N --note "…"` for image styles; edit the scene code and run `--scene N` for code styles.
- Style `flat-coded`: after the frames exist, write `storyboard/motion/sNN.json` for each (example
  `brand/examples/motion-s03.json`).
- Stop. The owner reviews the storyboard in the dashboard.

## 4. Production (after the storyboard is approved)

The dashboard runs these as one job; by hand the order is:

```bash
python reel.py clips <ep>            # AI clips, coded motion or code renders, by style
python reel.py scene_sfx <ep>        # web recordings: sound library, Openverse/Freesound, Wikimedia Commons
python reel.py vo_elevenlabs <ep>    # narration + word timings
python reel.py build_story <ep>      # clips timed to the narration, music bed, effects, mix
python reel.py check_mix <ep>        # must say PASS
python reel.py fast_render <ep>      # captions burned in, final -vN-ig.mp4, video review set to pending
```

- **Sound.** Effects are real recordings, sparse, each caused by something on screen. A sound with no free
  recording is skipped and listed in the log; a channel can add its own recordings to `brand/sounds/`.
- **Music.** A calm bed that never competes with the voice. Default: the shared tanpura drone (CC0). An episode can
  carry its own `assets/sfx/music.mp3` with its credit in `data/music.json`.
- **Mix rule (measured).** During speech the bed sits at least 15 LU under the voice; with nobody talking the music
  stays at or below -30 LUFS.
- **Captions.** Font, size and the highlighted spoken word come from the channel's `settings.json` → `captions`.
- **End credit.** If the channel has `brand/endcredit/assets/audio/vo.mp3` (a recorded "follow" line), it is added
  to every reel unless `topic.json` has `"end_credit": false`.

## 5. Review and posting

- Stop after the render. The owner reviews the video in the dashboard.
- After approval: `python reel.py make_post_kit <ep> <file>` writes `ready-to-post/<ep>/`. Publishing is the
  owner's button or the daily job, never yours.

## Changing something later

| Asked for | Do |
|---|---|
| a different picture | `storyboard --scene N --note …` (its old clip moves to `.trash/`), then `clips --scene N` |
| different motion | `clips --scene N --note …`, or edit the motion file / scene code and run `clips --scene N` |
| a changed line | edit `vo.txt` and `scenes.json`, voice again (credits: confirm), build, check, render |
| different sounds | edit `sfx` in `scenes.json`, `scene_sfx --refetch id,id`, build, check, render |

A new render never replaces an old one: it gets the next `-vN`.
