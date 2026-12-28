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
  A character's own line starts with `@NAME:` and is read by that character's voice (below).
- **Character voices.** Every `@NAME:` needs a voice that fits who speaks (age, gender, mood): a woman's line never
  falls back to a man's narrator voice. In `voices.json` map each name to a role of this channel's cast
  (`python reel.py voices cast`), e.g. `{"SREEJITH": "YOUNG_MAN", "FATHIMA": "YOUNG_WOMAN"}`, or to a voice id. No
  role fits: `python reel.py voices find --gender female --age young --words "warm, calm"` (free), pick one, and add
  it: `python reel.py voices cast set YOUNG_WOMAN <id> --for "women 20-35"`. Voices need not be labelled with the
  channel's language: ElevenLabs speaks the narration's language with any voice (owner, 12 Dec 2026); ones verified
  in it come first. Prefer the owner's approved cast voices; a new one stays unapproved until the owner listens on
  the Voice and build tab. Then `python reel.py voices fill <episode>` must list a voice for every name.
- **Narrator without a default voice** (owner, 28 Dec 2026). The switch on the Voice and build tab (`settings.json` →
  `use_default_voice`) turns the channel's default voice off. Then choose the narrator for each story while writing it:
  an approved cast voice that suits it, else one from `voices find`, saved with
  `python reel.py voices narrator <episode> <ROLE or voice id>`. With none chosen, the recording step takes an approved
  cast voice (episodes take turns), then a Voice Library search. A voice the owner set for the episode always wins.
- **A voice that is not available** (deleted, no access, not on the plan) does not stop the recording: the next fitting
  voice, same gender where known, reads those lines. The log and the Voice panel say which voice was swapped; tell the
  owner. Credits, key and rate-limit errors still stop it.
- `SCRIPT.md`: the scene table for the owner (number, time, narration, English, picture, fact references).
- `caption.txt` and `first-comment.txt` (sources; say the art is AI-made when it is). Sources, the AI note and
  credits go in the first comment, unless the channel keeps them in the caption (`settings.json` → `post.sources:
  "caption"`, written in its CHANNEL.md): then they close the caption in short form (publisher, title, date, no
  links), above the hashtag line, the whole caption under 2,200 characters (publishing refuses more), and the first
  comment is what CHANNEL.md says it is. `music` puts the bed's credit in the same place.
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
  | `sfx` | real sounds the frame implies: `[{"id", "query", "at", "dur", "gain"}]`, or `"lib": "<name>"` for the channel's own sound library (`brand/sounds/`) |
  | `seconds` | optional clip length for coded styles (default 10) |

- `storyboard/music.json`: the music bed this story wants (see "Background music" below): `{"bed": "<name>"}` from
  `python reel.py music list`, or `{"query": "<English search words>", "mood": "<a few words>"}` to find a new one.

- Image styles: `storyboard/characters.txt` describes the whole cast in one paragraph; the tool makes the sheet and
  passes it to every frame whose prompt says "reference sheet". A scene with no cast member (a landscape, a crowd)
  must not mention the sheet, or the cast walks into it.
- Code styles: no sheet. Draw the cast once in `storyboard/code/cast.py`, one module `sNN.py` per scene
  (`brand/ART-STYLE.md`, example `brand/examples/code-scene-s03.py`).
- Style `facecut`: no sheet to make; the cast are the owner's face sets (`python reel.py faces list --episode <ep>`).
  Run `python reel.py faces kit <ep>` and write the scenes in `storyboard/film/main.js` with the kit
  (`brand/examples/facecut/README.md`). No face set: stop and ask the owner to upload one (Characters).
- Style `blender`: no sheet. Load the `realistic-video` skill, then write `storyboard/blender/cast.py` and one `sNN.py` per
  scene (`brand/ART-STYLE.md`, Realistic 3D; example `brand/examples/blender-scene/`). Set `seconds` just over each line's length.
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
python reel.py check_sync <ep>       # must say PASS: sound and picture line up (below)
```

- **Sync check.** `check_sync` holds every render to its build: render newer than the build and the build newer
  than the voice; each `@NAME:` recorded with the voice it is mapped to; one audio and one video stream of the same
  length; the recorded voice found in the render with under 45 ms offset and no drift; the picture within one frame
  of `assets/bg.mp4`; every narration line spoken while its own scene is on screen; captions inside the voice. It
  also writes `data/sync-sheet.jpg` (a frame from each scene with the English of its line): look at it, and fix any
  scene whose picture does not show what its line says. The dashboard's produce and render jobs run it and fail
  when it fails; never send a video for review that has not passed.

- **Sound.** Effects are real recordings, sparse, each caused by something on screen. A sound with no free
  recording is skipped and listed in the log; a channel can add its own recordings to `brand/sounds/`.
- **Music.** A bed that never competes with the voice, always from this channel's own library or the web (there
  is no shared bed). `build_story` picks it when the episode has none yet (`music auto`, below) and writes
  `assets/sfx/music.mp3` + `data/music.json`.
- **Mix rule (measured).** During speech the bed sits at least 15 LU under the voice; with nobody talking the music
  stays at or below -30 LUFS.
- **Captions.** Font, size and the highlighted spoken word come from the channel's `settings.json` → `captions`.
- **End credit.** If this channel has its own `brand/endcredit/assets/audio/vo.mp3` (a recorded "follow" line), it is added
  to every reel unless `topic.json` has `"end_credit": false`.

## 5. Review and posting

- Stop after the render. The owner reviews the video in the dashboard or on Telegram and picks **Approve & post**
  (publishes now) or **Approve only** (waits for the Publish tab or the daily posting job).
- After approval: `python reel.py make_post_kit <ep> <file>` writes `ready-to-post/<ep>/`. Publishing is the
  owner's button or the daily job, never yours.

## An uploaded video (made outside Reelsmith)

`status.json` has `upload`. Only its texts are made here. Read `upload/info.json`, look at every `upload/sheet-N.jpg`, read
`upload/transcript.txt` if it is there (a machine wrote it), and the owner's notes in `topic.json` `why`. Then write the title
and hook in `topic.json`, `caption.txt`, `first-comment.txt` and, when the channel uses comment replies, `auto-reply.json`.
Say only what the video or the notes show. If it is not clear what the video is about, ask; do not guess.

## Changing something later

| Asked for | Do |
|---|---|
| a different picture | `storyboard --scene N --note …` (its old clip moves to `.trash/`), then `clips --scene N` |
| different motion | `clips --scene N --note …`, or edit the motion file / scene code and run `clips --scene N` |
| a changed line | edit `vo.txt` and `scenes.json`, voice again (credits: confirm), build, check, render |
| different sounds | edit `sfx` in `scenes.json`, `scene_sfx --refetch id,id`, build, check, render |

A new render never replaces an old one: it gets the next `-vN`.

## Background music

- Every bed belongs to one channel: `channels/<slug>/brand/music/` (`python reel.py music list`), each with a mood
  line. One channel's music is never used for another channel, and there is no shared default (owner, 12 Dec 2026).
- With the storyboard, write `storyboard/music.json`: the library bed whose mood fits this story, or search words for
  a new one that suits the theme. Do not use the same bed for more than two episodes in a row.
- `build_story` runs `python reel.py music auto <episode>` when the episode has no bed yet: the named bed, else the
  library bed that fits best (least used first), else it searches the web with the words, downloads the first clean
  recording into the channel's library and uses it. Music is never generated. With nothing found the reel is built
  without music and the build says so. The owner can change the bed on the Voice and build tab (`music use`).
- Only CC0, CC BY and public-domain music. A credit does not make copyrighted music usable; a film or label song
  can only be added by the owner inside the Instagram app from its own music library, when posting by hand.
- If `check_mix` says NEEDS FIX, set `"gain"` in the episode's `data/music.json` to its suggested factor (1 = normal)
  and build again; a bed that is always too loud can carry `"gain"` in `library.json`.
- The bed's credit (`data/music.json`) goes into the first comment; `music use` and `music auto` add it there.
- New beds: `python reel.py music find "<words>"`, then `music add`. It scans each file for dropouts, because a
  drone that stops usually means someone is talking in the recording. Melodic pieces have natural pauses; add those
  with `--keep` only after the owner has listened to them.

## Comment replies

Someone comments a keyword under the reel and gets a public reply and a private message with a resource. The
engine sends both itself when the channel's **Comment replies** switch is on (Tracking page; `settings.json` →
`comments`): `tools/ig_comments.py` checks the reels posted in the last 14 days every 5 minutes, replies under each
keyword comment with one of `public_replies` (at random, never one of the last few used on that reel, starting with
@their name, so Instagram does not see the same reply again and again), and sends `resource_message` as Instagram's
private reply to that comment, with `resource_link` on a tap button (`button_title`); a typed link is plain text in
the Requests folder, where the message lands for people who do not follow the account. When Instagram refuses the
button, the message goes as text with the link (one per person per reel; Instagram allows it within 7 days of the comment). Private
messages need the messaging permission on the token and, for people without a role on the Meta app, Meta's Advanced
Access (home page → Instagram token, last step); until then the public replies go out, the messages wait and are tried
again daily, and Telegram says why once a day. The owner can type or change an episode's keyword and texts on its Post tab (keyword, up to ten public replies,
message, link, button text), and keep **channel keywords** on the Tracking page (`settings.json` → `comments.keywords`): they work
on every reel of the last 14 days, after the reel's own keyword, for things the channel offers all the time.
Follow-first (`follow_message`, `follow_button`) needs live webhooks
and is not done by the engine: everyone who comments the keyword gets the resource. With the switch off, the owner
can still paste the texts into an outside tool from the Post tab's copy buttons.

`CHANNEL.md` (Posting) says whether the channel uses this, whether people must follow first, and what the resource
is. When it is on, write `auto-reply.json` in the episode folder together with the caption:

```json
{
  "keyword": "KATHA",
  "caption_line": "the caption line that asks for the keyword",
  "public_replies": ["6 to 10 short wordings of 'sent, check your messages', each built differently"],
  "follow_message": "asks them to follow to get it",
  "follow_button": "I followed",
  "not_following_message": "kind nudge when they tap without following",
  "resource_message": "the resource itself, or one line plus the link",
  "resource_link": "",
  "button_title": "the link button's text, up to 20 characters, in the channel's language"
}
```

- One keyword per episode: one plain word, capitals, easy to type on a phone in Latin letters, not used by another
  episode of the channel still collecting comments.
- `caption_line` is copied into `caption.txt` word for word. It promises exactly what `resource_message` delivers.
- Messages are in the channel's language, under 600 characters each, no more than one link. Every fact in the
  resource has a source, like the script.
- Leave out `follow_message`, `follow_button` and `not_following_message` when the channel does not ask for a follow.
- Public replies: write 6 to 10, each built differently (not one sentence with a word swapped): some short, some with
  an emoji, one that says to look in Message requests, one that invites a question in the DM. Same meaning, never a
  promise the resource does not keep.
- Never invent a link. If the resource needs one and the owner has not given it, leave `resource_link` empty and say so.
