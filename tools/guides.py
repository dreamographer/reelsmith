"""How to get every key and tool the engine uses, written for someone doing it for the first time.

The home page shows these steps under each line of its check list, with a box to paste the key and a Test button.
RULE: a check without a guide here cannot be listed (tools/channels.py builds its list from this file). When a new
key, service or program is added to the engine, add its guide here in the same change.

A guide:
  why    one line: what it is for, and what works without it
  time   how long it takes, and what it costs
  steps  what to do, in order. One action per step. `code` and [text](https://link) are shown as code and links.
  key    the line in the .env file the pasted value is saved to (None: nothing to paste)
  scope  "shared" (one for the whole installation) or "channel" (one per channel)
  test   name of a check in tools/key_check.py, run by the Test button (None: no live test)
  after  one line shown when it is set: what to do next
"""

GUIDES = {
    "libs": {
        "why": "The Python packages the tools need.",
        "time": "2 minutes, free",
        "steps": [
            "Close this app (`python start.py --stop` in a terminal opened in the Reelsmith folder).",
            "Run `python start.py`. It makes the `.venv` folder and installs everything.",
            "If it stops with an error, copy the last lines and give them to Claude in a terminal opened in this folder.",
        ],
    },
    "ffmpeg": {
        "why": "Joins clips, mixes sound and writes the final video. Nothing can be rendered without it.",
        "time": "5 minutes, free",
        "steps": [
            "Mac: open Terminal and run `brew install ffmpeg`. No `brew`? Install it first from [brew.sh](https://brew.sh).",
            "Windows: open PowerShell and run `winget install Gyan.FFmpeg`.",
            "Linux (Ubuntu, Debian): run `sudo apt install ffmpeg`.",
            "Close the terminal, open a new one and run `ffmpeg -version`. A version number means it worked.",
            "Restart this app: `python start.py --restart`.",
        ],
    },
    "chrome": {
        "why": "The captions on the video are drawn with a browser running in the background.",
        "time": "3 minutes, free",
        "steps": [
            "Install Google Chrome from [google.com/chrome](https://www.google.com/chrome/). Microsoft Edge or Chromium also work.",
            "Restart this app: `python start.py --restart`.",
            "Still not found? The browser is in an unusual place. Open the file `.env` in the Reelsmith folder and add a line `CHROME_PATH=` followed by the full path to the browser program.",
        ],
    },
    "claude": {
        "why": "Claude writes the research, script and storyboard, and answers in the dashboard chat.",
        "time": "5 minutes; needs a Claude subscription or API credit",
        "steps": [
            "Install Node.js first (see the Node line below) if `node -v` shows nothing.",
            "In a terminal run `npm install -g @anthropic-ai/claude-code`.",
            "Run `claude`. It opens the browser: log in with your Claude account.",
            "Type `/exit` to leave. Restart this app: `python start.py --restart`.",
            "Other ways to install are on [claude.com/claude-code](https://claude.com/claude-code).",
        ],
    },
    "node": {
        "why": "Only needed to install Claude Code and for one older video format. The story videos do not use it.",
        "time": "3 minutes, free",
        "steps": [
            "Download the LTS installer from [nodejs.org](https://nodejs.org) and run it with the default choices.",
            "Open a new terminal and run `node -v`. A version number (20 or higher) means it worked.",
            "Restart this app: `python start.py --restart`.",
        ],
    },
    "moda": {
        "why": "Makes the picture frames and AI clips for the image styles (flat, storybook, caricature). The drawn-in-code styles (paper puppet, shadow play, block print) work without it.",
        "time": "5 minutes; Moda is a paid service with credits",
        "steps": [
            "Make an account on Moda and add credits. One frame costs about 10 credits, one AI clip about 100.",
            "Install the Moda command line tool with the install command shown in your Moda account.",
            "In a terminal run `moda auth login` and finish the login in the browser. On a computer with no browser (a server you reach over SSH) run `moda auth login --paste` instead: open the link it prints on any computer, copy the key the page shows once, and paste it at the hidden prompt.",
            "Run `moda doctor`. It should say you are logged in.",
            "Restart this app: `python start.py --restart`. The image styles then appear in the style picker.",
        ],
    },
    "lemo": {
        "why": "Adds 96 more art styles drawn in code (shadow puppetry, ink wash, watercolor, whiteboard explainer, data viz, newsreel, pixel RPG and many others) from the free Lemo-Opuscar library. People with faces too. No credits. The other styles work without it.",
        "time": "5 minutes, free; needs Node.js and git, about 60 MB",
        "steps": [
            "Make sure the Node.js line above says Ready.",
            "Open a terminal in the Reelsmith folder and run `python reel.py lemo fetch`. It downloads the library into the `vendor` folder and installs two small packages.",
            "When it says `ready`, restart this app: `python start.py --restart`.",
            "Open a channel, start a topic, and the style picker shows the new styles with `(film, all code)` in their names.",
            "The library is by Lemomo (LemoLab). Its code is MIT; its style guides are free to use for making your own videos, commercial ones included, but may not be resold as part of another product. Its licence is in `vendor/lemo-opuscar/LICENSE`.",
        ],
        "after": "To see every style in the library: `python reel.py lemo list`.",
    },
    "blender": {
        "why": "Adds the realistic 3D art style: sets, objects, light and camera built and rendered in Blender on this computer. No credits. The other styles work without it.",
        "time": "10 minutes, free; about 2 GB. Needs a graphics chip from the last ten years. A 60-second video takes three to seven hours to render on a small computer",
        "steps": [
            "Mac: in Terminal run `brew install --cask blender`. Or download it from [blender.org/download](https://www.blender.org/download/) and drag it to Applications.",
            "Windows: in PowerShell run `winget install BlenderFoundation.Blender.LTS.5.2`, or use the installer from [blender.org/download](https://www.blender.org/download/).",
            "Linux: download the Linux file from [blender.org/download/lts](https://www.blender.org/download/lts/), unpack it into `~/.local/opt`, then run `ln -s ~/.local/opt/blender-*/blender ~/.local/bin/blender`. On a computer with no screen also run `sudo usermod -aG render,video $USER`, then log out and in.",
            "Version 5.1 or newer is needed. Run `blender --version` in a new terminal: the version number means it worked (on a Mac it is enough that Blender is in Applications).",
            "Restart this app: `python start.py --restart`. The style picker now shows **Realistic 3D (Blender)**.",
        ],
        "after": "Next: the line below, for the people and so Claude can see the scenes while it builds them.",
    },
    "blender_mcp": {
        "why": "Connects Claude to Blender (Blender Lab's official MCP server), so Claude tries a 3D scene, looks at it and corrects it while it works. Without it Claude can only render test pictures one by one, which is slower.",
        "time": "3 minutes, free; needs git",
        "steps": [
            "Make sure the Blender line above says Ready.",
            "Open a terminal in the Reelsmith folder and run `python reel.py blender fetch`. It sets everything up in the `vendor` folder and leaves your own Blender settings alone.",
            "When it says `ready`, restart this app: `python start.py --restart`. Nothing else to switch on: each episode in the Blender style gets its own Blender while Claude works on it.",
        ],
    },
    "blender_people": {
        "why": "The people in the realistic 3D style: whole bodies with real-looking faces, made in Blender on this computer (MPFB, by the MakeHuman community; free for any use). Without it a 3D scene can only show small far-off figures.",
        "time": "5 to 10 minutes, free; downloads 420 MB",
        "steps": [
            "Make sure the Blender line above says Ready.",
            "Open a terminal in the Reelsmith folder and run `python reel.py blender fetch`. It sets everything up in the `vendor` folder and leaves your own Blender settings alone.",
            "When it says `people ready` it worked. Nothing to restart. If it stops with a download error, run the same line again.",
        ],
    },
    "elevenlabs": {
        "why": "The narrator's voice. A video cannot be finished without it.",
        "time": "3 minutes; free plan gives a small monthly amount, a 60-second story uses about 900 credits",
        "key": "ELEVENLABS_API_KEY", "scope": "shared", "test": "elevenlabs",
        "steps": [
            "Open [elevenlabs.io](https://elevenlabs.io) and sign in or make an account.",
            "Click your name at the bottom left, then **API keys** (it can also be under **Developers**).",
            "Click **Create key**. Give it any name, for example `reelsmith`. Leave the permissions open, or allow at least Text to Speech, Speech to Text (reads what is said in a video you upload) and Voices.",
            "Copy the key now. It is shown only once and starts with `sk_`.",
            "Paste it in the box below and press **Save**, then **Test**.",
        ],
        "after": "Next: choose the narrator's voice in the channel dashboard, on an episode's Voice and build tab.",
    },
    "ig_token": {
        "why": "Lets the app post the approved reel and read view counts. Without it you post by hand from the ready-to-post folder and type the numbers in.",
        "time": "20 to 30 minutes the first time, free. The token made this way does not expire",
        "key": "IG_TOKEN", "scope": "channel", "test": "instagram",
        "steps": [
            "On the phone, in Instagram: **Settings → Account type and tools → Switch to professional account**. Choose Creator or Business. Skip this if the channel's account is already professional.",
            "On the computer open [business.facebook.com](https://business.facebook.com) and log in with your Facebook account. If it asks, create a business portfolio (free; any name).",
            "Open **Settings** (gear icon) **→ Accounts → Instagram accounts → Add**. Log in to the channel's Instagram account when asked.",
            "Open [developers.facebook.com/apps](https://developers.facebook.com/apps) and click **Create app**. Give it a name, choose the Instagram use case (it is named along the lines of \"Manage messaging and content on Instagram\"), choose your business portfolio, and finish. The app can stay in Development mode.",
            "Back in business.facebook.com **Settings → Accounts → Apps**: your new app should be listed. If it is not, click **Add**, choose \"Connect an app ID\" and paste the app's ID (shown at the top of the app's page).",
            "**Settings → Users → System users → Add**. Name it `reelsmith`, role **Admin**, create.",
            "Select that system user and click **Assign assets**. Under **Instagram accounts** tick the channel's account with full control. Under **Apps** tick your app with full control. Save.",
            "Still on the system user, click **Generate token**. Choose your app. Expiry: **Never**. Tick the permissions for: basic profile, content publish, manage comments, manage insights, manage messages (their names start with `instagram_`), plus `business_management`, `pages_show_list` and `pages_messaging` if they are listed. Click **Generate**. (Manage messages is for comment replies that send the resource by private message.)",
            "Copy the long token that appears. It is shown only once.",
            "Paste it in the box below and press **Save**, then **Test**. Test shows the account's name and saves the account id for you.",
            "Meta moves these menus now and then. If a step does not match what you see, ask Claude in the channel's chat: \"help me get the Instagram token\", and it will go through Meta's current page with you.",
            "Only for private messages to people who comment a keyword (Tracking page, Comment replies): while the app is in Development mode Instagram delivers messages only to people who have a role on the app. To message everyone, open the app on developers.facebook.com, **App Review → Permissions and features**, request **Advanced Access** for the messaging permission (it asks for business verification and a short screen recording), and wait for Meta's answer, usually days to a few weeks. Public replies under comments work without this.",
        ],
        "after": "Next: install cloudflared (line below) to post from this computer, then switch on posting and stats in the channel dashboard.",
    },
    "ig_user_id": {
        "why": "The number that names the channel's Instagram account. The app needs it to post.",
        "time": "filled in for you",
        "key": "IG_USER_ID", "scope": "channel",
        "steps": [
            "Set the Instagram token first (line above) and press its **Test** button. The id is found and saved here by itself.",
            "By hand, only if that did not work: in business.facebook.com **Settings → Accounts → Instagram accounts**, click the account. The id is the long number under its name. Paste it below and press **Save**.",
        ],
    },
    "cloudflared": {
        "why": "To post, Instagram has to fetch the video from this computer. This small free program opens a private door for the few minutes that takes, then closes it. No account needed.",
        "time": "3 minutes, free",
        "steps": [
            "Mac: in Terminal run `brew install cloudflared`.",
            "Windows: in PowerShell run `winget install --id Cloudflare.cloudflared`.",
            "Linux: download the file for your system from [the cloudflared releases page](https://github.com/cloudflare/cloudflared/releases/latest) and install it (`sudo dpkg -i cloudflared-linux-amd64.deb` on Ubuntu and Debian).",
            "Open a new terminal and run `cloudflared --version`. A version number means it worked.",
            "Restart this app: `python start.py --restart`.",
        ],
    },
    "funnel": {
        "why": "A steadier way to post than cloudflared: Instagram fetches the video from this computer's own fixed Tailscale address instead of a brand-new link each time. Only the one video answers, and only for the few minutes of posting. Optional: without it, posting uses cloudflared.",
        "time": "10 minutes, free; needs a Tailscale account",
        "steps": [
            "Install Tailscale on this computer from [tailscale.com/download](https://tailscale.com/download) and sign in. Linux: `curl -fsSL https://tailscale.com/install.sh | sh`, then `sudo tailscale up`.",
            "Linux only: in a terminal run `sudo tailscale set --operator=$USER`, so this app may open the link without your password.",
            "In a terminal run `tailscale funnel 18999`. The first time it prints a link starting with `https://login.tailscale.com/f/funnel`. Open it, sign in and click **Enable**.",
            "Back in the terminal it shows **Available on the internet** and an address ending in `.ts.net`. Press **Ctrl-C** to close it.",
            "Restart this app: `python start.py --restart`. This line now shows a tick, and posting uses it.",
        ],
    },
    "telegram": {
        "why": "Approve storyboards and videos from your phone. The app sends you the pictures and the video with Approve buttons. Optional.",
        "time": "3 minutes, free",
        "key": "TELEGRAM_BOT_TOKEN", "scope": "channel", "test": "telegram",
        "steps": [
            "Open Telegram and search for **@BotFather** (the one with the blue tick). Open the chat and press **Start**.",
            "Send `/newbot`.",
            "It asks for a name. Send any name, for example `My channel approvals`.",
            "It asks for a username. Send one that ends in `bot`, for example `mychannel_approve_bot`. If it is taken, try another.",
            "BotFather answers with a token that looks like `1234567890:AAH…`. Copy the whole token.",
            "Paste it in the box below and press **Save**, then **Test**. Test shows your bot's name.",
            "Open this channel's dashboard. Its home page shows a 6-digit code under Telegram. (No code after a minute? Restart with `python start.py --restart`.)",
            "In Telegram open your new bot, press **Start**, and send the 6 digits. The bot answers that it is paired.",
            "Use one bot per channel. Do not share the token: anyone who has it can read what the bot receives.",
        ],
        "after": "Paired? Storyboards and videos now arrive on your phone when they are ready.",
    },
}
