# GhostCorp Native Browser Worker

A free-first, self-hostable browser worker for owner-authorized AI web sessions. The first adapter target is the Muse web chat. It uses Playwright directly; it does not use TinyFish, paid browser APIs, proxy services, or remote browser vendors.

## What it does

- Opens a persistent Chromium profile so the owner can sign in once in the browser.
- Restricts navigation and interaction to `muse.ai` and its subdomains.
- Reads one bounded task from a local JSON file, sends it to the configured Muse chat input, waits for a configured response element, and writes a structured result JSON file.
- Keeps browser cookies and local storage in a private local profile directory.
- Does not store passwords, copy cookies to GhostCorp, execute code from chat, spend money, publish content, or send messages to people.

## Install

Python 3.11+ is recommended.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r browser_worker/requirements.txt
python -m playwright install chromium
```

## First sign-in

Run on a machine with a graphical desktop:

```bash
python browser_worker/muse_worker.py --login
```

A Chromium window opens with a persistent profile at `~/.ghostcorp/muse-browser-profile`. Sign in directly on Muse. Do not send credentials to GhostCorp or put them in a task file. Close the browser when signed in.

## Configure chat selectors

Muse's DOM can change, so selectors are deliberately configurable rather than pretending one guessed selector works forever. Set these environment variables after inspecting the current chat page:

- `MUSE_CHAT_INPUT_SELECTOR`: CSS selector for the chat composer.
- `MUSE_SEND_BUTTON_SELECTOR`: CSS selector for its send button.
- `MUSE_RESPONSE_SELECTOR`: CSS selector for assistant response containers.

Optional:
- `MUSE_CHAT_URL`: exact Muse chat URL to open (must remain on muse.ai).
- `GHOSTCORP_MUSE_PROFILE`: persistent profile directory.
- `MUSE_RESPONSE_TIMEOUT_SECONDS`: maximum wait, default 180.

## Send one task

Create a JSON task file:

```json
{
  "task_id": "muse-research-001",
  "prompt": "Research the assigned public topic and return a concise report with source links."
}
```

Then run:

```bash
python browser_worker/muse_worker.py --task-file task.json --output result.json
```

The worker refuses to run without all three selectors. It records the task id, final response text, URL, and timestamps. It does not claim success if the response cannot be detected.

## Continuous queue mode

Keep the worker running and drop one JSON task file per assignment into a local queue folder:

\`\`\`bash
python browser_worker/muse_worker.py --watch-dir ./muse-queue --results-dir ./muse-results
\`\`\`

The worker claims files by atomic rename, processes one task at a time, writes result or error JSON, and moves source files into \`processed/\` or \`failed/\`. Stop it with Ctrl+C. Do not put secrets in task files.

## Runtime and cost

The software is free and open source. It does not require a TinyFish subscription or paid browser API. The browser still needs a machine to run on. It can run on an owner-controlled computer or a volunteer GhostCorp node. A GitHub-hosted CI runner is not a durable signed-in browser host, and an Android phone cannot be assumed to provide an always-on desktop Chromium session. Do not add paid infrastructure by default.

## Security

- Use a dedicated browser profile for Muse.
- Keep the profile directory private and excluded from Git.
- Do not run untrusted task files.
- Treat Muse responses as untrusted content. Review them before merging code, changing settings, publishing, spending, or contacting anyone.
- Never expose browser debugging ports to the public internet.
- Do not enable remote-control endpoints without owner authentication and network restrictions.
- The worker only automates the Muse chat UI. It does not bypass CAPTCHAs, access controls, or provider limits.
