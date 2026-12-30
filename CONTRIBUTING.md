# Contributing

Bug reports, documentation fixes and small features are welcome. First-time contributors too. Please be kind to each other: see the [code of conduct](CODE_OF_CONDUCT.md).

You don't need a server. The simulation has three invented hosts, and the tests use only those.

## Take a task

1. Pick a free one from [the open tasks](https://github.com/scalingwolf/ssh-aimirror-mcp/issues?q=is%3Aissue%20is%3Aopen%20no%3Aassignee%20label%3A%22good%20first%20issue%22).
2. Write `/take` as a comment on it. It is then assigned to you. You can have two at a time.
3. If you can't continue, say so in a comment, so somebody else can take it.

For anything larger than a small fix, open an issue first.

## Run it

You need Python 3.12. On Windows, use WSL.

```sh
git clone https://github.com/YOUR-NAME/ssh-aimirror-mcp
cd ssh-aimirror-mcp
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python mirror.py dashboard
```

Open http://127.0.0.1:8787 and choose **Scan fleet**.

## Test it

```sh
.venv/bin/python -m unittest
```

If you changed the page (`index.html`, `app.js` or `offline.js`), also run this and commit `docs/index.html`:

```sh
.venv/bin/python build_demo.py
```

GitHub also checks the page in a real browser. To do the same on your computer:

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python browser_smoke.py
```

Then open a pull request that says what changed and why.

## Where things are

| File | What it does |
|---|---|
| `mirror.py` | Reads the hosts, keeps the history, handles requests, and offers the MCP tools |
| `web.py` | Serves the page |
| `index.html`, `app.js` | The page |
| `offline.js` | The simulation inside the standalone demo |
| `team.py` | Team mode on Linux |
| `test_*.py` | The tests |

## Two rules

- **No free commands.** An AI can never send its own command text to a host. Every command is fixed in the code, and every answer is checked before it is stored.
- **No change without a person.** Anything that changes a host is off by default and waits for a person to approve it outside MCP.

Use only invented names and data in code, tests, issues and screenshots. Report security problems privately to admin@thola.ai, not in an issue.
