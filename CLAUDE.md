# CLAUDE.md: Reelsmith

Reelsmith is a content engine for short vertical story videos (Instagram Reels, 1080×1920). It turns a topic into a
researched script, a storyboard, motion clips, a narrated and captioned video, and a post, with a person approving at
two points. One installation runs any number of **channels**. Each channel has its own identity, rules, keys, topics,
episodes and dashboard; the flow, the tools and the art styles are shared.

You work here in two ways, and both follow this file: in a terminal session opened in this folder, and in the chat
panel of a channel dashboard (which starts you in this folder with a context line naming the channel and the episode).

**First time on this machine, or anything looks unset:** follow `SETUP.md`. It is written for you to run with the owner.

## Read before you make anything

1. This file (engine rules, same for every channel).
2. `channels/<slug>/CHANNEL.md` of the channel you are working on: language, audience, what to cover and avoid, how a
   story is told, voice, posting rules. It wins over this file for that channel, except the safety rules below.
   If it still says `Setup status: draft`, run the channel interview (SETUP.md part 3) before producing.
3. `docs/PRODUCTION.md` before producing any part of an episode.
4. `brand/ART-STYLE.md` for the episode's art style before writing scene prompts or scene code.

## Layout

| Path | What |
|---|---|
| `start.py` | starts everything (sets up `.venv` on first run). `start.command` / `start.bat` / `start.sh` only call it |
| `hub.py`, `hub/` | home page: the list of channels, add a channel, this computer's check list |
| `reel.py` | command line: choose a channel, run a tool, check the machine |
| `dashboard/` | one channel's dashboard (server, UI, chat runner, Telegram approvals). One process per channel |
| `tools/` | the pipeline scripts. `_paths.py` decides which channel a command works on. `guides.py` holds the setup steps for every key and tool |
| `brand/` | shared engine assets only: `ART-STYLE.md`, fonts, drawing examples, style samples. No music, sounds, storytelling guide or other channel content |
| `channel-template/` | what a new channel starts from |
| `deploy/` | the always-on server: its system service and the updater that pulls `main` from GitHub when idle (`deploy/README.md`). Engine fixes reach the server only by commit and push |
| `channels/<slug>/` | one channel. **Not in git.** See below |
| `.env` | shared keys. **Never read, print, search or copy it.** `.env.example` lists what goes in it |
| `.venv/`, `.cache/` | Python environment, logs, map tiles. Do not edit |

Inside `channels/<slug>/`:

| Path | What |
|---|---|
| `channel.json` | name, handle, language, niche, dashboard port, `setup` (`draft` or `ready`) |
| `CHANNEL.md` | the channel's identity and rules |
| `settings.json` | voice (`use_default_voice` false = default voice off), schedule (`runner`, `publish`), caption font. The dashboard writes it |
| `.env` | this channel's keys (Instagram, Telegram). **Never read, print, search or copy it** |
| `brand/` | the channel's own: `faces/<NAME>/` (face sets for the `facecut` style, `tools/faces.py`), `music/` (beds, `library.json`), `voices.json` (the cast: character voices by role), `sounds/`, `endcredit/`, `STORYTELLING.md`, `examples/`, `picture.json` (world, picture rules, people: added to every image and clip prompt), `endcard.json` (title, follow line, handle); `fonts/` adds to the shared fonts |
| `topics/` | `candidates.json`, `shortlist.json`, `calendar.json`, `LEARNINGS.json` |
| `eNNN-slug/` | one episode (name matches `^e\d{3}-[a-z0-9-]+$`) |
| `ready-to-post/<episode>/` | post kit: reel, cover, caption, first comment |
| `dashboard-data/` | chats, jobs, logs, Telegram pairing. Do not edit |
| `.trash/` | where "removed" files go while an episode is in production. Emptied for an episode once it is posted |

Inside an episode:

| File | What |
|---|---|
| `topic.json` | title, hook, why, sources, scores; written when the topic is picked |
| `research/RESEARCH.md` | facts, each with its sources; conflicts between versions |
| `SCRIPT.md` | scene table: number, time, narration, English, picture, fact references |
| `vo.txt` | the narration as voiced, one line per scene, with `[audio tags]`; `@NAME:` starts a character's line |
| `voices.json` | each `@NAME:` → a cast role of the channel (`brand/voices.json`) or an ElevenLabs voice id (`python reel.py voices`); `NARRATOR` → the narrator when the channel's default voice is off |
| `caption.txt`, `first-comment.txt` | the post text and the sources comment |
| `auto-reply.json` | optional: keyword, public replies and the resource message; sent by `tools/ig_comments.py` when the channel's comment replies are on (docs/PRODUCTION.md) |
| `comments.json` | written by `tools/ig_comments.py`: which keyword comments were answered and messaged. Do not edit |
| `storyboard/scenes.json` | per scene: `n`, `vo`, `en`, `prompt`, `motion`, `sfx`, optional `seconds`, then `image`, `clip` |
| `storyboard/style.txt` | the art style. **The owner sets it in the dashboard. Never change it yourself** |
| `storyboard/characters.txt`, `characters.png` | cast description and reference sheet (image styles) |
| `storyboard/motion/sNN.json` | what moves in a frame (style `flat-coded`) |
| `storyboard/code/cast.py`, `sNN.py` | the drawing code (the all-code styles) |
| `storyboard/film/index.html` + `.js` | the page that draws every scene (the `film-<slug>` styles); `film/check/` holds your own check sheets |
| `storyboard/blender/cast.py`, `sNN.py` | the 3D scenes (style `blender`); `blender/check/` holds your own check pictures |
| `storyboard/faces/<NAME>/` | face sets uploaded for this episode only (style `facecut`); the channel's are in `brand/faces/` |
| `assets/clips/cNN.mp4`, `assets/audio/vo.mp3`, `data/words.json` | clips, voice, word timings |
| `eNNN-slug-vN-ig.mp4` | renders; a new render always gets the next free `-vN` |
| `status.json` | review and posting state |

## Which channel a command works on

`python reel.py channels` lists them, `python reel.py use <slug>` chooses one, `python reel.py -c <slug> <tool> …`
runs one command for another channel. In the dashboard chat the channel is already set: do not switch it.

## The flow

`topic → research → script → storyboard → clips → voice → video → review → ready → posted`

1. **Topics.** `topics/shortlist.json` holds scored topics; the owner queues them on the Topics page. How to find and
   score topics for a channel is in its `CHANNEL.md` (pattern and file format: `docs/TOPICS.md`).
2. **Runner.** At `settings.json` `runner.time` the dashboard takes the top queued topic and makes the episode folder.
   With `runner.style: "ask"` it then waits for the owner to **choose the art style** (Storyboard tab); a fixed style
   skips the wait. The choice starts step 3.
3. **Research, script, storyboard.** You research, write the narration as `CHANNEL.md` says, write `scenes.json`,
   and make the storyboard (`python reel.py storyboard <episode>`). Then stop.
4. **Gate 1: the owner approves the storyboard.** That approval authorises production of this episode: clips, sound
   effects from the web, voice, build, render run as one job with no further questions.
5. **Gate 2: the owner approves the video**, with one of two buttons (dashboard Review tab and Telegram, owner,
   10 Dec 2026): **Approve & post** publishes it now (normal or trial reel, chosen with the button); **Approve &
   schedule** posts it at a date and time the owner picks (`status.json` `publish.scheduled_at`, posted by the
   dashboard's `schedule_loop`; changed or cancelled on the Publish tab; on Telegram the owner replies with a time;
   owner, 15 Dec 2026); **Approve only** keeps it ready, and it posts from the Publish tab or with the daily posting
   job, which skips scheduled videos. `runner.auto_publish` only
   applies when an approval comes without that choice.
6. **Posted.** Stats are pulled on a schedule; cleanup (`tools/cleanup.py`, run by the publish step) deletes the
   episode's videos, audio and pictures for good, its `.trash/` entries too, and keeps only the records: status and
   metrics, topic, script, narration text, caption, sources, research text, `scenes.json`, one thumbnail.

At gate 1 the owner can also **change the art style** (Storyboard tab → Change style; a rejected episode comes back
the same way): `restyle()` in `dashboard/server.py` keeps the research, narration, caption and recorded voice, moves
the old frames, drawing code, film page, clips and renders to `.trash/`, and asks Claude to redraw only the picture
side. Claude still never changes `style.txt` itself.

Stop at each gate and say what is waiting. If the owner asks for changes, make them, say what changed, and stop at
the same gate again.

### Videos made outside Reelsmith (owner, 24 Dec 2026)

Board or Topics → **Upload a video**. The file becomes an episode with `status.json` → `upload` and skips steps 1 to 4:
the job `import` (`tools/video_import.py`) makes a playable copy, frame sheets and, when the owner ticked it (that tick is
their yes to the ElevenLabs credits), a transcript, all in `<episode>/upload/`. Claude then writes only the texts: title and
hook in `topic.json`, `caption.txt`, `first-comment.txt`, `auto-reply.json` when the channel uses it. The owner edits and
approves them on the Review tab. After approval it is an episode like any other: post now, schedule, daily job, the
automation's approved queue, comment replies, stats, cleanup. It is never posted without an approval, also under full
automation. Never make a storyboard, voice or render for it, and never change its video. The AI label follows the owner's
"AI-made" tick (`upload.ai_made`).

### Full automation (per channel, owner, 8 Dec 2026)

`settings.json` → `automation` (`enabled`, `start`, `post_from`, `post_to`, `styles`), switched on in Topics → Full
automation. The only human step is the topic queue. Backlog limit `max_waiting` (default 7, counting videos still being made):
when full, makes pause; when a post frees a place, the next make runs at once. Three makes a day at fixed times 5 h apart (from `start`), each
taking the top queued topic in a random style from the channel's `styles` pool; Claude writes and draws the storyboard
with no gate (the runner message says FULL AUTOMATION: check your own work, then finish), the dashboard approves it,
produces, and puts the video in the posting queue. One post a day at a random time between `post_from` and
`post_to`, taken from the approved pool first (oldest approval first, posted with no question; owner, 18 Dec 2026),
then the oldest unreviewed video: 5 h before it that video goes to Telegram (post now / trial / changes / don't post); with no answer it posts
as a normal reel. A declined video, or one sent back for changes, hands the day to the next ready video with a fresh
5 h window if that still posts by `post_to`. Each step gets two tries; a step that fails twice stops that episode and
says so on Telegram. While it is on, that channel's daily runner and daily posting job stay idle. Switching it on is
the owner's standing authorisation to spend the production credits of every episode it makes. Code:
`dashboard/automation.py` (when) and "Full automation" in `dashboard/server.py` (what). Claude still never approves
anything and never posts: the dashboard does, on the owner's standing choice.

## Art styles

Defined in `tools/art_style.py`, described in `brand/ART-STYLE.md`. The owner picks one per episode.

| Style | Frames | Clips | Needs Moda |
|---|---|---|---|
| `flat`, `storybook`, `caricature` | image model | AI image-to-video | yes |
| `flat-coded` | image model | coded motion (`tools/code_clips.py`) | yes, frames only |
| `code` (paper puppet), `shadow` (shadow play), `blockprint` (four-ink print), `papercraft`, `stopmotion`, `collage`, `origami`, `clay` | drawn in code (`tools/puppet.py`) | rendered from the same code | no |

| `facecut` (face-cut collage: the owner's own character from an uploaded face sheet) | one web page per episode with Reelsmith's kit (`brand/examples/facecut/`, `python reel.py faces kit`) | rendered from the same page | no, but needs `python reel.py lemo fetch` |
| `blender` (realistic 3D: sets, objects, light and camera) | built in Blender, one file per scene (`tools/blender_kit/kit.py`) | rendered from the same files (`tools/blender_scenes.py`) | no, but needs Blender |
| `film-<slug>` (96 styles from the Lemo-Opuscar library: 14 featured story looks such as shadow puppetry, ink wash, woodcut, plus explainers, diagrams, data, documentary, cartoons, print, games…) | one web page per episode in `storyboard/film/`, captured frame by frame (`tools/film_scenes.py`) | rendered from the same page | no, but needs `python reel.py lemo fetch` |

`vendor/lemo-opuscar/` is someone else's library, fetched at a pinned version and not in git. Read its guides, never
edit it, never copy its text or demo drawings into this repository or into an episode. For a film style use only the
picture side of its guides; voice, music, sound, captions and mix stay with Reelsmith's tools.

For the `blender` style load the `realistic-video` skill first (`.claude/skills/`) and follow the "Realistic 3D" section of
`brand/ART-STYLE.md`. Only the chat of an episode in this style gets the live Blender (MCP tools `mcp__blender__*`), each run its
own. Its people have faces (owner, 28 Dec 2026): `K.person(...)` in `tools/blender_kit/people.py`, never a likeness of a real person.
`vendor/mpfb/` is the human generator behind them. `vendor/blender-mcp/` is Blender Lab's code, fetched at a pinned version: never edit it.

The dashboard shows the Moda styles only while the Moda CLI is installed and logged in. `storyboard` and `clips`
hand over to the right tool for the style, so the same commands and buttons work for all of them.

## Channels never share context

Owner's rule, 8 Dec 2026: one channel's topics, story structure, tone, rules and look never reach another channel.
- Anything that belongs to one channel lives in its folder: `CHANNEL.md`, `settings.json`, `topics/`, `brand/`
  (`picture.json`, `endcard.json`, `STORYTELLING.md`, fonts, music). The engine (`tools/`, `dashboard/`, shared
  `brand/`, `docs/`) holds only what every channel uses; never write one channel's rules, words or examples into it.
- No shared music, sounds, character voices (cast), end credit, end card or storytelling guide (owner, 12 Dec 2026). Tools read them only from
  the channel's own `brand/` (`tools/_paths.own()`), never with a fallback to the shared folder. An episode with no
  music bed gets one from its channel's library or a licensed recording found on the web (`python reel.py music
  auto`); music is never generated.
- Every Claude run the dashboard starts (chat, runner, full automation, setup) uses `claude-opus-5-5` only, its
  subagents and helper model included (`MODEL` in `dashboard/chat.py`; owner, 12 Dec 2026).
- The dashboard chat runs Claude with no CLAUDE.md from folders above this one and with Claude's memory off
  (`dashboard/chat.py`, `isolation()`), so a channel's chat knows only the engine and its own channel files.
- The owner customises a channel from its dashboard chat (global scope); `dashboard/chat-system.md` maps each
  request to the file it changes.

## Rules that hold on every channel

**Money and keys**
- Never read, print, search or copy any `.env` file. Tools load keys themselves. Never put a key in code, a file you
  write, or chat. To learn whether a key is set, run `python reel.py doctor`.
- Anything that spends credits outside an approved episode's production needs a yes first: a voice take, a retake
  the owner did not ask for, extra sound effects, an image or clip outside the storyboard, anything on another
  episode. In the dashboard chat, end your reply with exactly one line `[[CONFIRM: <what, with the estimate>]]` and
  stop; a later `CONFIRMED: <same label>` authorises that one action once. In a terminal, ask in words and wait.
- Rough costs: narration about 1 ElevenLabs credit per character of `vo.txt`; a Moda frame about 10 credits; an AI
  clip about 100; a clip made straight from text about 330 (`clips --direct`).

**Every key and tool comes with its steps**
- When the engine gains a new key, service or program, the same change adds its guide to `tools/guides.py` (why,
  how long, numbered steps a first-timer can follow exactly, where the value goes, a live test in
  `tools/key_check.py` when the service allows a free read-only one), its line in the check list
  (`tools/channels.py`), and its line in `.env.example` or `channel-template/env.example`. The home page shows the
  guide under the check with a paste box and a Test button. A check with no guide cannot be listed.
- Write steps as single actions with the exact names of menus and buttons, say what the person should see when it
  worked, and never tell them to open a hidden file when the paste box can save the value.

**Posting**
- Never post anywhere yourself. Publishing happens through the dashboard's Publish button or its daily job, and only
  for a video the owner approved. `ig_publish --dry` is the only form you may run on your own.
- Never set a review to approved, and never edit `posted_at`, `ig_url` or `metrics`.
- Normal or trial reel is the owner's choice (Publish tab per episode, schedule form for the channel default). It
  cannot be changed after posting, so never set or change `publish.trial` on your own: only when the owner asks in
  the dashboard chat, after a `[[CONFIRM: …]]` they accept (same for `publish.enabled`, `publish.time`,
  `publish.per_day` and `runner.auto_publish`).

**Files**
- Never hard-delete. To remove something, `tools/_paths.trash()` (the tools use it) moves it to the channel's `.trash/`.
  The one exception is `tools/cleanup.py` on a **posted** episode (owner's rule, 27 Nov 2026): it deletes that episode's
  media for good. Never run it with `--force`, and never delete anything of an unposted episode.
- Never overwrite a render; never change another episode, another channel, `tools/`, `dashboard/` or shared `brand/`
  while producing an episode. Changing the engine itself is a separate task the owner asks for.
- Never change `storyboard/style.txt`, `settings.json` schedule values or `channel.json` unless the owner asks.

**Content**
- Every fact in the voice or on screen has a source; sources go in the first comment, or at the end of the caption
  for a channel whose CHANNEL.md says so (`settings.json` → `post.sources: "caption"`; owner, 13 Dec 2026).
- Narration is written natively in the channel's language, never translated from English.
- Say when the art is AI-made (where the channel puts its sources) and remind the owner to switch on the platform's AI label.
- Music and sound effects are real recordings under CC0, CC BY or public domain, credited where the licence asks.
  Nothing generated unless the owner asks for it, and then with a confirm.
- Reference images the owner shares are direction only: never trace them, copy a composition, or feed them to a
  model as a reference image.
- The channel's own respect rules (CHANNEL.md) apply to every picture and line.

## Commands

Run from this folder. Do not start a command with `cd`. Use the Read, Write and Edit tools for files.

```bash
python start.py                                   # home page + every channel dashboard
python reel.py doctor                             # what is installed and connected (no key is shown)
python reel.py channels | use <slug> | new "Name" --handle @x --language Hindi
python reel.py script_len <episode>               # length check; must say OK before the storyboard gate
python reel.py storyboard <episode>               # character sheet + missing frames (or code stills)
python reel.py storyboard <episode> --scene 4 --note "what to change"
python reel.py clips <episode> [--scene 4]        # clips for the episode's style
python reel.py blender people                     # poses, feelings and clothes for people in the 3D style
python reel.py blender find model temple           # free CC0 models, textures, skies; then: blender get model <id>
python reel.py scene_sfx <episode>                # sound effects from the web, per scenes.json
python reel.py voices find --gender female --age old   # search ElevenLabs voices (free); voices cast | fill <episode>
python reel.py vo_elevenlabs <episode>            # narration (CREDITS: confirm unless in approved production)
python reel.py build_story <episode>              # timeline, mix, captions data
python reel.py check_mix <episode>                # must say PASS before rendering
python reel.py fast_render <episode>              # final video, next free -vN
python reel.py check_sync <episode>               # must say PASS: audio and video in sync, lines on their scenes
python reel.py make_post_kit <episode> <file>     # after the video is approved
python reel.py code_scenes --file brand/examples/code-scene-s03.py --out out.png --look shadow   # try a drawing
```

`<episode>` is the folder name inside the channel, for example `e003-the-lamp-that-never-went-out`.

## When something fails

The owner can stop any work at any time (owner, 10 Dec 2026): Stop in the chat bar, on every running job, on an
episode's "Claude is working" line, and Stop everything on the Jobs page. A stop ends the Claude run or tool and every
program it started; what was already saved stays, and an automated episode pauses until the owner presses Resume.
After a stop, do not pick the stopped work up again on your own: wait for the owner's next message.

Read the job log (dashboard Jobs page, or the tool's output), fix the cause, run it again. A tool that finds a render
already paid for collects it instead of paying twice (`assets/clips/tasks.json`). If a paid call errors without a
result, check before retrying: a second submit may bill again.
