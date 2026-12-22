# Claude usage meter for Windows

A small always-on widget with the Claude plan's usage: **week** and **5h**, each as a percentage, a thin bar and the
time until that window resets. Top right of the main screen, above your other windows.

## Where the numbers come from

Claude Code hands its status line the plan's `rate_limits` every 10 s while a **terminal** session is open.
`~/.claude/statusline/statusline.js` saves the latest as `~/.claude/statusline/limits-<account>.json`
(`main`, or `max` for a second login set through `CLAUDE_CONFIG_DIR`). The meter reads those files every 5 s.
Nothing leaves this PC. The Claude desktop app does not run the status line, so only terminal sessions update it.

The status line script is not part of this repo. Yours has to save the `rate_limits` it receives to that file, or the
meter shows "waiting for a reading". This is an unofficial project, not made by Anthropic.

## The rules (meter_core.py)

- The newest reading, from either login, is the one shown.
- A window whose reset time has passed never shows its old number: it shows a dash and "reset" until a new reading.
- A reading older than 30 min shows its age ("2h ago") instead of the countdown, greyed, so it never passes as live.
- No reading at all: "waiting for a reading".
- Bars are lamp gold, rose from 90%.

## The window (claude_meter.pyw)

Always on top, never takes focus, clicks pass through, no taskbar button, one copy only. Hides while a fullscreen
app covers the main screen. Follows the screen's DPI. Errors go to `%APPDATA%\ClaudeMeter\meter.log`.

## Run and test

    pythonw claude_meter.pyw
    python -m pytest tests -q

`tests/test_render.py` writes every state to `tests/out/*.png` to look at.

Fonts: both ship in `fonts/` (Maple Mono NF as is, Fraunces converted to TTF), under the SIL Open Font License. See `fonts/LICENSES.txt` and `fonts/OFL.txt`.

## Who made this

Joseph Leung, a student founder in Ontario, Canada. More of my projects: [idontreallyknow-20.github.io](https://idontreallyknow-20.github.io/)
