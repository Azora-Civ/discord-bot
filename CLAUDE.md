# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

"RoyalSteward", the Discord bot of Azora, a town on the CivMC Minecraft server (Python 3.11, discord.py, Tortoise ORM
on SQLite). **Every push to `main` deploys to production**, with no CI checks first, so run the tests and lint before.

## Commands

Uses the `.venv` in this folder (pytest is not installed; tests use unittest):

    .venv/Scripts/python -m unittest discover tests
    .venv/Scripts/python -m unittest tests.test_creative_rules.ReconcileTest.test_nothing_to_do
    .venv/Scripts/ruff check .
    .venv/Scripts/python main.py     # connects to Discord for real; needs a .env, see .env.example

The code is not kept in `ruff format` style; don't reformat files as a side effect.

## Architecture

Each feature is a package: `cog.py` (events, loops, and `setup()`, which builds the slash command group from the
functions in `commands/`), `models.py`, `settings.py`, `listeners/`, `ui/`. `libs/` is shared. A new feature must be
registered by hand:
- its cog in `setup_hook`, and its `settings.py` and section in `load_settings` (`main.py`)
- its models module in the list in `libs/database.py`

Conventions that span files:
- **Interactions** (commands, buttons, modals) run inside `async with try_accept(interaction) as should_process:` and
  return if it is false. It defers, delays shutdown until the work is done, and shows errors. Raise a
  `ShownException` subclass (`libs/exceptions.py`) for messages to the user; anything else shows "Unexpected error."
- **Settings** are not env vars. Declare a `Setting` (`libs/settings.py`): that puts it in `/config` and stores it in
  the database, and `SETTING.value` reads it synchronously. `config.py` is only for bootstrap values and state keys.
- **Schema changes**: new tables are created on start, but a new column on an existing table needs a migration.
  Append it to `MIGRATIONS` in `libs/database.py`; never reorder, as the position is the version.
- **Model signals have side effects.** Saving a `Citizen` validates it and syncs Discord roles, and triggers a
  creative access sync, unless `update_fields` has only `NO_SYNC_FIELDS` (`citizens/listeners/citizen_changed.py`).
  Saving a permission with level `DEFAULT` deletes it.
- **Logs channel**: call `report()` (`libs/log_channel.py`) for mod actions and automatic changes. Warnings from the
  bot's code and all errors are forwarded there too, so don't log expected situations as warnings.
- **People in embeds** are mentions, not names: `citizen_label()` (`libs/discord_utils/formatting.py`). Embed titles,
  authors and footers can't show mentions, so put them in the description or a field.
- `globals.guild` is a REST-only guild without member or role cache until `on_ready`; use `bot.get_guild(...)` when
  those matter. Treat missing data as "skip", not as "nobody has access": the sync code guards against this.

**Creative access** (`creative/`): a level is either `direct` (set by command or in-game) or follows from Discord
roles; direct wins. `applied` is the last level the server confirmed, which is how in-game changes are told apart from
pending ones. The rules are pure functions in `rules.py`, with tests; `access.py` does the syncing.

`creative/link.py` is the WebSocket server that the AzoraCreative plugin (separate repo, `creative-plugin`) connects to;
the protocol is documented at its top. The names in `Level` (`creative/models.py`) are sent over the wire, so they must
match the plugin's `Level.java`.

**Macros access** (`macros/`): the players' `run.js` (separate repo, `macros`) gets its updates here, because that repo
is to become private. `run.js` is only a starter: it runs `updater.js`, which the API serves. `mirror.py` keeps the newest GitHub releases, `announce.py`
posts new ones in Discord, `api.py` is the HTTP API (documented at its top; public
through a Cloudflare Tunnel, so treat every request as hostile), `linking.py` the sign-in through Kira and `access.py` who
may use it. `/v1/farms` tells the macros which farms are ready (`/bot farm list true`). Released copies of `run.js` depend on the API: keep it backwards compatible. The macros run whatever this
API sends them, so a mistake here reaches every player's PC.

**Messages from the game** arrive through the third-party Kira bot and are parsed by regex: snitch hits in the citizens
and registration features, and `started: <farm>` / `finished: <farm>` in `farms/listeners/farm_update.py`. The latter
are said in group chat by the jsMacros bot (separate repo, `macros`).
