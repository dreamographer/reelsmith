# The prompt to give Claude on a new machine

Open Claude Code in this folder and paste the block below as the first message.

```
This folder is Reelsmith, a content engine for short story videos. I have just cloned it onto this machine.

Read CLAUDE.md, then SETUP.md, and set it up with me by following SETUP.md from part 1:

1. Check what is installed on this computer and tell me what is missing. Ask before installing anything.
2. Run the project setup, then go through the integrations one at a time (Claude Code, ElevenLabs, Moda,
   Instagram, Telegram). For each, tell me in one or two sentences what it is for and whether I need it, ask if
   I want to connect it now, and give me the exact steps. Never ask me to paste a key into this chat and never
   open any .env file: tell me which file and which line to fill, then check with `python reel.py doctor`.
3. Start the app, help me add my first channel, and interview me for its CHANNEL.md, a few questions at a time.
4. Help me pick a voice, make the first topic shortlist, set the schedule, and walk me through the first episode
   including both approval steps, telling me what each step spends before it spends it.

Go step by step and wait for my answer at each question. If a step in SETUP.md does not match what you see on
this machine, say so and suggest what to do instead of guessing.
```

After setup, the same Claude session can be used every day: "find topics for <channel>", "make the next episode",
"change scene 4 of e007", "why did the render fail". The dashboard does the same through its buttons and chat.
