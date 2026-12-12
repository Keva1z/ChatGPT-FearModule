# ChatGPT Browser for FearClient

A personal, human-in-the-loop helper that opens a dedicated ChatGPT browser
profile and moves prompts and manually copied answers between ChatGPT and
Telegram.

This module deliberately does **not** automate ChatGPT conversations:
- It opens ChatGPT in a persistent Chromium profile.
- You log in manually and submit prompts yourself.
- You copy the answer yourself and send it back to Telegram with `.gptresult`.
- The module never reads page contents, extracts responses, accesses cookies,
  or calls undocumented ChatGPT endpoints.

## Requirements

- FearClient with the FearModule SDK version declared by this module template.
- Python 3.14+.
- A graphical desktop session on the machine running FearClient. The browser
  opens on that machine, not on your Telegram device.
- Playwright and its Chromium browser.

Install the optional browser dependency into the **same Python environment used
by FearClient**:

```bash
uv pip install --python /path/to/fearclient/python -r requirements-browser.txt
/path/to/fearclient/python -m playwright install chromium
```

On Linux, install the browser's system dependencies as well:

```bash
/path/to/fearclient/python -m playwright install --with-deps chromium
```

The dependency is kept separate from the module's locked production dependencies
because Playwright is only needed for this optional local browser workflow.
The module archive can therefore be built with the repository's existing lockfile.
Run `uv run build` to create the FUR-compatible archive.

## Commands

| Command | Description |
|---|---|
| `.gpt <prompt>` | Opens ChatGPT and displays the prompt in Telegram for manual copy/paste. |
| `.gptresult <text>` | Sends manually copied ChatGPT output to Telegram. |
| `.gptresult` | Reply to a text message containing the copied answer to reformat it as a new message. |
| `.gptstatus` | Shows whether the browser session is open and the profile path. |
| `.gptclose` | Closes the browser and its persistent profile session. |

For a long prompt, `.gpt` sends it as a text document.

## Browser profile

By default, the persistent profile is stored at:

```text
~/.fearclient/chatgpt-browser-profile
```

Override it with `CHATGPT_PROFILE_DIR`. The profile contains your authenticated
browser session, so protect it like a password. Do not share it, commit it, or
place it in a public directory. Use a separate ChatGPT account if you want to
isolate testing from your primary account.

The browser is launched in headed mode because login and all ChatGPT interaction
must be performed manually. On a headless VPS, use a secured desktop/VNC session
or run FearClient on a machine with a graphical display. The module does not
attempt to bypass CAPTCHA or other access controls.

## Usage

1. Run `.gpt Explain how Python asyncio cancellation works` in a private chat.
2. In the browser opened on the FearClient host, log in if necessary.
3. Paste the prompt from Telegram into ChatGPT and submit it manually.
4. Copy ChatGPT's answer.
5. Send `.gptresult` with the copied text, or reply to a Telegram message
   containing the answer with `.gptresult`.

## Limitations

This is intentionally a manual bridge, not a ChatGPT API client or a fully
automated browser agent. It does not guarantee that browser automation is
permitted by OpenAI's terms; it avoids automated submission and extraction by
leaving those actions to you.
