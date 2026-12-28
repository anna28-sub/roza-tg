# AGENTS.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## Commands

```bash
# Setup
python -m venv .venv
source .venv/bin/activate        # macOS/Linux; Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then fill in BOT_TOKEN_N and CHANNEL_LINK_N

# Run all bots (the only entry point; bot.py is a legacy alias for this)
python mainControllerBot.py
```

There is no test suite, linter, or build step configured. The repo runs directly via `python mainControllerBot.py`.

Bots are single-process, one thread per bot. Stop with Ctrl+C; `mainControllerBot.py` installs SIGINT/SIGTERM handlers in the main thread and propagates a shared `stop_event` so each bot's event loop can shut down cleanly.

## Architecture

This is a **multi-bot Telegram controller**: a single process on a VPS runs many Telegram bots in parallel, each in its own thread with its own asyncio loop. The pattern is plugin-style — a bot is just a folder under `bots/` that the controller auto-discovers at startup.

### Startup flow
1. `mainControllerBot.main()` loads `.env` via `shared.bot_runner.load_env` (dotenv at `PROJECT_ROOT/.env`).
2. `discover_bots()` scans `bots/` and returns only directories that contain **both** `config.json` and `bot.py` (sorted alphabetically — order is deterministic).
3. Each bot folder is handed to `shared.bot_runner.start_bot_thread`, which spawns a daemon thread running `run_bot`.

### Per-bot lifecycle (shared/bot_runner.py:`run_bot`)
This is the non-obvious part. `python-telegram-bot`'s `Application.run_polling()` calls `asyncio.run()` and installs signal handlers — both of which only work in the main thread, so they break when launching multiple bots from sibling threads. Instead `run_bot` drives each `Application` manually with a dedicated per-thread asyncio loop, mirroring the internal lifecycle PTB's `run_polling` uses:
- `app.initialize()`
- `app.updater.start_polling(drop_pending_updates=True)`
- `app.start()`
- spin on `await asyncio.sleep(0.25)` until `stop_event` is set
- `app.updater.stop()` → `app.stop()` → `app.shutdown()`

Any change to bot startup/shutdown must preserve this manual lifecycle, or bots will silently fail to start when more than one is running.

### The bot contract (bots/<name>/bot.py)
Each bot folder must export `build_application(bot_dir: Path, config: dict) -> Application`. `bot_runner.build_application` loads the module via `importlib` (under the synthetic name `bots.<dir>.bot`) and calls it; it asserts the returned object is a `telegram.ext.Application`. If you rename or remove `build_application`, the bot is skipped / raises at discovery time.

The standard `build_application` (see `bots/empireofabot/bot.py`) uses three `shared.bot_base` helpers:
- `get_token(config)` — reads `os.getenv(config["token_env"])`, raises if missing.
- `resolve_substitutions(config)` (from `shared.templates`) — builds the variable map for `$VAR$` template substitution in this bot's response files.
- `create_app(token, name)` — builds the `Application` and stashes `bot_name` in `app.bot_data`.
- `register_text_handlers(app, bot_dir, variables)` — registers `/start` (reads `response_start.txt`) and a catch-all text handler (reads `response_handleMessage.txt`); falls back to hardcoded defaults if a response file is missing.

For a fully custom flow, drop `register_text_handlers` and register your own handlers in `build_application`.

### Template variables (shared/templates.py)
Response `.txt` files use `$UPPER_SNAKE_CASE$` placeholders (regex `\$([A-Z_][A-Z0-9_]*)\$` in `TEMPLATE_PATTERN`). `apply_templates` resolves a key by checking the per-bot `variables` dict first, then `os.getenv(key)`, then leaves the literal `$KEY$` in place if nothing matches. `resolve_substitutions` populates the `variables` dict from `config.json`:
- `"substitutions"`: maps a template key to the env var that holds its value (e.g. `{"CHANNEL_LINK": "CHANNEL_LINK_1"}` → `$CHANNEL_LINK$` resolves to `CHANNEL_LINK_1`).
- `"env_vars"`: raw env var names exposed as themselves (e.g. `"CHANNEL_LINK_1"` lets `$CHANNEL_LINK_1$` work directly in templates).

### config.json shape
```json
{
  "name": "unique_bot_name",
  "token_env": "BOT_TOKEN_N",
  "substitutions": {"CHANNEL_LINK": "CHANNEL_LINK_N"},
  "env_vars": ["CHANNEL_LINK_N"]
}
```
`name` is used for log lines and `bot_data["bot_name"]`. `token_env` must point at an env var present in `.env`.

### Adding a bot
1. Add `BOT_TOKEN_N` (and any `CHANNEL_LINK_N` or other vars) to `.env` — not committed.
2. Create `bots/<newname>/` containing `bot.py` (exporting `build_application`), `config.json`, and optional `response_start.txt` / `response_handleMessage.txt`.
3. Restart `mainControllerBot.py` — the new folder is auto-discovered; no registration elsewhere is needed.

## Conventions
- Secrets live only in `.env` (gitignored). Never hardcode tokens or channel links in `bot.py`, `config.json`, or response files.
- `PROJECT_ROOT` is resolved from `shared/bot_runner.py` (`Path(__file__).resolve().parent.parent`); `.env` and `bots/` are located relative to it, so the project can be run from any working directory.
- Don't introduce `Application.run_polling()` in per-bot code — it conflicts with the threaded, multi-bot model described above. Add handlers via `app.add_handler(...)` and let the runner own the loop lifecycle.
