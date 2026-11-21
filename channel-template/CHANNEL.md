# {{NAME}}

> Setup status: **draft**. Until the owner has answered the questions marked `ASK`, Claude runs the channel setup
> interview (SETUP.md, part 3) before making anything. When every `ASK` is filled, set `"setup": "ready"` in `channel.json`.

This file is the identity and the rules of one channel. The engine rules in the repository's `CLAUDE.md` apply to every
channel; this file adds what is true only here. Where they disagree, this file wins for this channel, except the safety
rules in CLAUDE.md (confirmations, never delete, never read keys), which nothing overrides.

## Identity

- **Name:** {{NAME}}
- **Instagram handle:** {{HANDLE}}
- **Language of the narration and captions:** {{LANGUAGE}} (`{{LANGUAGE_CODE}}`)
- **What the channel is about:** {{NICHE}}
- **In one or two lines:** {{ABOUT}}
- **Who watches:** ASK (age, place, what they already know, why they would follow)

## Stories

- **What counts as a good topic here:** ASK
- **Where topics come from:** ASK (named books or texts, kinds of sources, sites and forums this audience reads, or
  Claude's own research written into `topics/shortlist.json`). Then write `topics/sources.json` for this niche
  (`docs/TOPICS.md`, "Source list"), so the **Find topics** button fetches from this channel's own sources.
- **Never cover:** ASK (subjects, angles, controversies to stay out of)
- **Length:** up to about 100 seconds unless the owner says otherwise.
- **How a story is told:** ASK. If the language is Malayalam, `brand/STORYTELLING-ML.md` and the reference script
  `brand/examples/e013-malikappuram-vo.txt` are the guide. For another language, Claude writes
  `brand/STORYTELLING.md` in this channel folder during setup (voice of the teller, sentence shape, what a first line
  and a last line do, how characters speak), shows it to the owner, and follows it from then on.
- **Closing:** ASK (a spoken "follow" line recorded once, a closing question, or nothing)

## Voice

- **Narrator voice (ElevenLabs voice id):** ASK. Saved in `settings.json` by the dashboard (Voice and build tab).
- **Other voices:** allowed for characters when a script calls for it (`@NAME:` lines in `vo.txt` + `voices.json`).

## Look

- **Art style:** chosen per episode in the dashboard before the storyboard is made. `brand/ART-STYLE.md` describes them.
- **Caption font:** ASK only if the default does not fit the script of the language. A font that has the language's
  letters goes in this channel's `brand/fonts/` and its file name in `settings.json` `captions.font`.
- **Respect rules for pictures:** ASK (for example: no deity idols in AI art, no real people's faces)

## Posting

- **Auto-post:** off until the owner turns it on in the dashboard (Topics page, Schedule).
- **Caption pattern, hashtags, first comment:** ASK
- **Comment replies:** off. (When on: people comment a keyword and a comment-to-message tool sends them a resource.
  Write here: which tool, whether they must follow first, and what the resource is. See docs/PRODUCTION.md.)
- **AI label:** say in the first comment when the art is AI-made, and switch on the platform's AI label.

## Decisions log

Add a dated line whenever the owner decides something that should hold for later episodes.
