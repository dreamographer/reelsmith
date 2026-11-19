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
- `auto-reply.json`, only when CHANNEL.md has **Comment replies** on, or the owner asks for it (see "Comment replies"
  below). The caption then also carries the line that asks for the keyword.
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

## Background music

- The channel keeps a small library of music beds (`python reel.py music list`): each has a mood line. Before the
  build, choose the bed whose mood fits this story and set it with `python reel.py music use <episode> <name>`.
  Do not use the same bed for more than two episodes in a row. The owner can change it on the Voice and build tab.
- Only CC0, CC BY and public-domain music. A credit does not make copyrighted music usable; a film or label song
  can only be added by the owner inside the Instagram app from its own music library, when posting by hand.
- The bed's credit (`data/music.json`) goes into the first comment.
- New beds: `python reel.py music find "<words>"`, then `music add`. It scans each file for dropouts, because a
  drone that stops usually means someone is talking in the recording. Melodic pieces have natural pauses; add those
  with `--keep` only after the owner has listened to them.

## Comment replies

Someone comments a keyword under the reel and gets a public reply and a private message with a resource. The engine
does not send anything: an outside comment-to-message tool does (it holds Meta's approval for messaging). Claude
writes the texts, the dashboard shows them on the Post tab with copy buttons, the owner pastes them into the tool
after posting.

`CHANNEL.md` (Posting) says whether the channel uses this, whether people must follow first, and what the resource
is. When it is on, write `auto-reply.json` in the episode folder together with the caption:

```json
{
  "keyword": "KATHA",
  "caption_line": "the caption line that asks for the keyword",
  "public_replies": ["three short wordings of 'sent, check your messages'"],
  "follow_message": "asks them to follow to get it",
  "follow_button": "I followed",
  "not_following_message": "kind nudge when they tap without following",
  "resource_message": "the resource itself, or one line plus the link",
  "resource_link": ""
}
```

- One keyword per episode: one plain word, capitals, easy to type on a phone in Latin letters, not used by another
  episode of the channel still collecting comments.
- `caption_line` is copied into `caption.txt` word for word. It promises exactly what `resource_message` delivers.
- Messages are in the channel's language, under 600 characters each, no more than one link. Every fact in the
  resource has a source, like the script.
- Leave out `follow_message`, `follow_button` and `not_following_message` when the channel does not ask for a follow.
- Never invent a link. If the resource needs one and the owner has not given it, leave `resource_link` empty and say so.
