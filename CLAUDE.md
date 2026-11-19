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
| `brand/` | shared guides and assets: `ART-STYLE.md`, storytelling guides, fonts, music bed, examples, style samples |
| `channel-template/` | what a new channel starts from |
| `channels/<slug>/` | one channel. **Not in git.** See below |
| `.env` | shared keys. **Never read, print, search or copy it.** `.env.example` lists what goes in it |
| `.venv/`, `.cache/` | Python environment, logs, map tiles. Do not edit |

Inside `channels/<slug>/`:

| Path | What |
|---|---|
| `channel.json` | name, handle, language, niche, dashboard port, `setup` (`draft` or `ready`) |
| `CHANNEL.md` | the channel's identity and rules |
| `settings.json` | voice, schedule (`runner`, `publish`), caption font. The dashboard writes it |
| `.env` | this channel's keys (Instagram, Telegram). **Never read, print, search or copy it** |
| `brand/` | the channel's own overrides: a file here wins over the same path in the shared `brand/` |
| `topics/` | `candidates.json`, `shortlist.json`, `calendar.json`, `LEARNINGS.json` |
| `eNNN-slug/` | one episode (name matches `^e\d{3}-[a-z0-9-]+$`) |
| `ready-to-post/<episode>/` | post kit: reel, cover, caption, first comment |
| `dashboard-data/` | chats, jobs, logs, Telegram pairing. Do not edit |
| `.trash/` | where "removed" files go. Nothing is ever hard-deleted |

Inside an episode:

| File | What |
|---|---|
| `topic.json` | title, hook, why, sources, scores; written when the topic is picked |
| `research/RESEARCH.md` | facts, each with its sources; conflicts between versions |
| `SCRIPT.md` | scene table: number, time, narration, English, picture, fact references |
| `vo.txt` | the narration as voiced, one line per scene, with `[audio tags]`; `@NAME:` starts a character's line |
| `voices.json` | optional: `{"NAME": "elevenlabs voice id"}` for character lines |
| `caption.txt`, `first-comment.txt` | the post text and the sources comment |
| `auto-reply.json` | optional: keyword, public replies and messages for a comment-to-message tool (docs/PRODUCTION.md) |
| `storyboard/scenes.json` | per scene: `n`, `vo`, `en`, `prompt`, `motion`, `sfx`, optional `seconds`, then `image`, `clip` |
| `storyboard/style.txt` | the art style. **The owner sets it in the dashboard. Never change it yourself** |
| `storyboard/characters.txt`, `characters.png` | cast description and reference sheet (image styles) |
| `storyboard/motion/sNN.json` | what moves in a frame (style `flat-coded`) |
| `storyboard/code/cast.py`, `sNN.py` | the drawing code (the all-code styles) |
| `storyboard/film/index.html` + `.js` | the page that draws every scene (the `film-<slug>` styles); `film/check/` holds your own check sheets |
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
5. **Gate 2: the owner approves the video.** With `runner.auto_publish` on, that publishes it; otherwise the owner
   presses Publish.
6. **Posted.** Stats are pulled on a schedule; cleanup moves leftovers to `.trash/`.

Stop at each gate and say what is waiting. If the owner asks for changes, make them, say what changed, and stop at
the same gate again.

## Art styles

Defined in `tools/art_style.py`, described in `brand/ART-STYLE.md`. The owner picks one per episode.

| Style | Frames | Clips | Needs Moda |
|---|---|---|---|
| `flat`, `storybook`, `caricature` | image model | AI image-to-video | yes |
| `flat-coded` | image model | coded motion (`tools/code_clips.py`) | yes, frames only |
| `code` (paper puppet), `shadow` (shadow play), `blockprint` (four-ink print), `papercraft`, `stopmotion`, `collage`, `origami`, `clay` | drawn in code (`tools/puppet.py`) | rendered from the same code | no |

| `film-<slug>` (14 styles from the Lemo-Opuscar library: shadow puppetry, paper-cut, ink wash, woodcut…) | one web page per episode in `storyboard/film/`, captured frame by frame (`tools/film_scenes.py`) | rendered from the same page | no, but needs `python reel.py lemo fetch` |

`vendor/lemo-opuscar/` is someone else's library, fetched at a pinned version and not in git. Read its guides, never
edit it, never copy its text or demo drawings into this repository or into an episode. For a film style use only the
picture side of its guides; voice, music, sound, captions and mix stay with Reelsmith's tools.

The dashboard shows the Moda styles only while the Moda CLI is installed and logged in. `storyboard` and `clips`
hand over to the right tool for the style, so the same commands and buttons work for all of them.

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
  cannot be changed after posting, so never set or change `publish.trial` yourself.

**Files**
- Never hard-delete. To remove something, `tools/_paths.trash()` (the tools use it) moves it to the channel's `.trash/`.
- Never overwrite a render; never change another episode, another channel, `tools/`, `dashboard/` or shared `brand/`
  while producing an episode. Changing the engine itself is a separate task the owner asks for.
- Never change `storyboard/style.txt`, `settings.json` schedule values or `channel.json` unless the owner asks.

**Content**
- Every fact in the voice or on screen has a source; sources go in the first comment.
- Narration is written natively in the channel's language, never translated from English.
- Say when the art is AI-made (first comment) and remind the owner to switch on the platform's AI label.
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
python reel.py scene_sfx <episode>                # sound effects from the web, per scenes.json
python reel.py vo_elevenlabs <episode>            # narration (CREDITS: confirm unless in approved production)
python reel.py build_story <episode>              # timeline, mix, captions data
python reel.py check_mix <episode>                # must say PASS before rendering
python reel.py fast_render <episode>              # final video, next free -vN
python reel.py make_post_kit <episode> <file>     # after the video is approved
python reel.py code_scenes --file brand/examples/code-scene-s03.py --out out.png --look shadow   # try a drawing
```

`<episode>` is the folder name inside the channel, for example `e003-the-lamp-that-never-went-out`.

## When something fails

Read the job log (dashboard Jobs page, or the tool's output), fix the cause, run it again. A tool that finds a render
already paid for collects it instead of paying twice (`assets/clips/tasks.json`). If a paid call errors without a
result, check before retrying: a second submit may bill again.
