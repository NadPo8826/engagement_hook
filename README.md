# Claude GameZone

Stop reaching for your phone while Claude works. A mini-game opens in your browser when Claude starts a task, and a full-screen overlay pulls you back when it's done.

![GameZone done overlay](images/image3.png)

---

## Requirements

- Ubuntu 22.04+ with X11
- Python 3.8+ (stdlib only, no pip install)
- [Claude Code](https://claude.ai/code)
- `sudo apt install xdotool`

---

## Setup

```bash
git clone <repo-url> ~/.claude/engagement
```

Add to `~/.claude/settings.json`:

```json
"hooks": {
  "UserPromptSubmit": [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 ~/.claude/engagement/hook.py start"}]}],
  "Stop":             [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 ~/.claude/engagement/hook.py done"}]}],
  "PreToolUse":       [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 ~/.claude/engagement/hook.py permission"}]}],
  "PostToolUse":      [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 ~/.claude/engagement/hook.py resume"}]}]
}
```

That's it. The server starts itself on the first Claude prompt.

---

## Games

10 local games (always work) + optional online games via the in-app settings panel.

| Game | Notes |
|------|-------|
| Snake | Classic, leaderboard |
| 2048 | Leaderboard |
| Space Invaders | Leaderboard |
| Breakout | Leaderboard |
| Flappy Bird | Progressive difficulty, leaderboard |
| Pong | vs AI |
| Minesweeper | Easy / Medium / Hard, leaderboard |
| Chess | vs AI, 3 difficulty levels |
| Damka | Israeli checkers (international rules, flying kings), vs AI, 3 difficulty levels |
| Sesh Bash | Backgammon, vs AI, 3 difficulty levels |

Leaderboards are persisted to `scores.json` and shown in the left panel.

---

## How it works

- Claude starts → browser opens after 3 seconds (so quick responses are ignored)
- Claude finishes → green overlay, browser window comes to front
- Claude needs permission → amber overlay
- Settings gear → jump to a specific game, toggle online games, pause hooks for 15min / 30min / 1hr / 2hr / until tomorrow

![GameZone permission overlay](images/image2.png)

![GameZone settings](images/image1.png)
