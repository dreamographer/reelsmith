#!/bin/bash
# Bring the server's Reelsmith up to date with GitHub: run every 2 minutes by reelsmith-update.timer (as root).
#
# Only engine code comes from git. Channels, keys, .venv and vendor/ are not in git and are never touched.
# It pulls only while Reelsmith is idle (no render, publish, Claude chat or other job running), so a restart never
# cuts work off. Then it reinstalls libraries if requirements.txt changed, refetches the film library if its pin
# changed, and restarts the service if code the running dashboards have loaded changed (tools/ alone needs none:
# every tool starts fresh for each job). Log: .cache/update.log
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
OWNER="$(stat -c %U "$DIR")"
UNIT=reelsmith
LOG="$DIR/.cache/update.log"
mkdir -p "$DIR/.cache"
as_owner() { runuser -u "$OWNER" -- "$@"; }
log() { echo "$(date -Iseconds) $*" >> "$LOG"; }
cd "$DIR" || exit 1

as_owner git fetch -q origin main 2>>"$LOG" || { log "fetch failed (network or GitHub key)"; exit 1; }
old="$(as_owner git rev-parse HEAD)"
new="$(as_owner git rev-parse origin/main)"
[ "$old" = "$new" ] && exit 0

if ! as_owner git merge-base --is-ancestor HEAD origin/main; then
    log "not updating to ${new:0:7}: the server has commits GitHub does not have. Push or drop them first"
    exit 0
fi
dirty="$(as_owner git status --porcelain --untracked-files=no)"
if [ -n "$dirty" ]; then
    log "not updating to ${new:0:7}: these engine files were changed on the server: $(echo "$dirty" | awk '{print $2}' | tr '\n' ' ')- commit them from a computer and push, or undo them"
    exit 0
fi

busy=""
if systemctl is-active -q "$UNIT"; then
    for pid in $(cat "/sys/fs/cgroup/system.slice/$UNIT.service/cgroup.procs" 2>/dev/null); do
        cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)"
        case "$cmd" in
            ""|*start.py*|*hub.py*|*dashboard/server.py*) ;;
            *) busy="$cmd"; break ;;
        esac
    done
fi
if [ -n "$busy" ]; then
    [ "$(cat "$DIR/.cache/update.waiting" 2>/dev/null)" = "$new" ] || log "update ${new:0:7} waiting: Reelsmith is busy (${busy:0:80})"
    echo "$new" > "$DIR/.cache/update.waiting"
    exit 0
fi
rm -f "$DIR/.cache/update.waiting"

as_owner git merge -q --ff-only origin/main 2>>"$LOG" || { log "merge to ${new:0:7} failed"; exit 1; }
changed="$(as_owner git diff --name-only "$old" "$new")"
log "updated ${old:0:7} -> ${new:0:7}: $(as_owner git log --format=%s -1 "$new")"

if echo "$changed" | grep -qx "requirements.txt"; then
    as_owner python3 start.py --setup-only >>"$LOG" 2>&1 && log "libraries reinstalled" || log "library install FAILED"
fi
if echo "$changed" | grep -qx "tools/lemo.py"; then
    as_owner "$DIR/.venv/bin/python" reel.py lemo fetch >>"$LOG" 2>&1 && log "film library refetched" || log "film library fetch FAILED"
fi
if echo "$changed" | grep -qx "tools/blender.py"; then
    as_owner env PATH="$(getent passwd "$OWNER" | cut -d: -f6)/.local/bin:$PATH" "$DIR/.venv/bin/python" reel.py blender fetch >>"$LOG" 2>&1 && log "Blender connection checked" || log "Blender connection setup FAILED"
fi
if echo "$changed" | grep -qvE '^(tools/|docs/|brand/|deploy/|README\.md|SETUP\.md|CLAUDE\.md|START-PROMPT\.md|channel-template/|\.gitignore)'; then
    systemctl restart "$UNIT" && log "restarted $UNIT" || log "restart FAILED"
fi
if echo "$changed" | grep -qE '^deploy/reelsmith(-update)?\.(service|timer)$'; then
    log "deploy/ unit files changed: install them by hand (deploy/README.md)"
fi
