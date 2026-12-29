# `msw-sdk` CLI

Official CLI for `minesweeper-sdk`. The CLI is a thin layer over existing SDK APIs (no duplicated business logic).

## Install / entry point

After package install:

```bash
msw-sdk --help
```

The console script is declared in `pyproject.toml` as:

```toml
msw-sdk = "minesweeper_sdk.cli:main"
```

## Design guarantees

- **No automatic auth side effects**: no auto-login, no auto-restore, no auto-save, no auto-logout.
- **Explicit session actions**: `auth login --save-session`, `session save`, `session restore`, `auth logout`.
- **Local inspection is offline**: `session inspect` reads only local file metadata and never prints secrets.
- **Credential redaction**: session tokens/passwords/OTP codes are not printed in human or JSON output.
- **Stable JSON mode**: `--json` emits a top-level object with `ok`, `command`, and `data` or `error`.
- **No internal stack traces by default**: errors are mapped to safe messages and stable exit codes.

## Command tree

```text
msw-sdk --help
msw-sdk --version

msw-sdk info [--root PATH] [--json]
msw-sdk inspect [...] [--json]

msw-sdk auth login [--username ...] [--password-stdin] [--otp-code ...] [--save-session] [--session-file PATH] [--overwrite-session] [--json]
msw-sdk auth status [--session-file PATH] [--live] [--connect-role main] [--json]
msw-sdk auth logout [--session-file PATH] [--delete-session-file] [--json]

msw-sdk session save <source> [--session-file PATH] [--overwrite-session] [--json]
msw-sdk session restore [--session-file PATH] [--connect main] [--json]
msw-sdk session inspect [PATH] [--session-file PATH] [--live] [--connect main] [--json]

msw-sdk profile [show] [--user-id ID] [--session-file PATH] [--json]
msw-sdk profile inventory [--user-id ID] [--session-file PATH] [--json]
msw-sdk profile equipment [--session-file PATH] [--json]
msw-sdk profile talents [--session-file PATH] [--json]
```

## Session behavior

Default session path:

```text
~/.config/minesweeper-sdk/session.json
```

Rules:

- `auth login` authenticates through SDK auth flow. It saves credentials only with `--save-session`.
- `auth status` is local-only by default. With `--live` it explicitly restores/verifies the session over network.
- `session inspect` is local-only by default. With `--live` it explicitly restores/verifies the session over network.
- `session save` validates source session JSON and writes target using SDK persistence (`0600` permissions).
- `session restore` explicitly restores a session using SDK `from_session_file()`; optional `--connect` connects a role.
- `auth logout` explicitly attempts remote logout and local memory wipe; with `--delete-session-file` it deletes the local file.

The CLI never mutates existing session files unless an explicit write flag/path is provided (`--save-session`, `session save`, `--overwrite-session`, `--delete-session-file`).

## JSON output

Success:

```json
{
  "ok": true,
  "command": "session.inspect",
  "data": {
    "session_file": "/home/user/.config/minesweeper-sdk/session.json",
    "exists": true,
    "format_valid": true,
    "has_session_token": true,
    "device_id_present": true,
    "live_verified": false
  }
}
```

Error:

```json
{
  "ok": false,
  "command": "auth.status",
  "error": {
    "code": "session_not_found",
    "message": "Session file not found: ...",
    "exit_code": 5
  }
}
```

## Exit codes

- `0`: success
- `1`: generic/runtime error
- `2`: usage/input error
- `3`: auth/session error
- `4`: network/transport/protocol error
- `5`: not found
- `130`: interrupted

## Security notes

- Password input uses hidden prompt (`getpass`) unless `--password-stdin` is explicitly selected.
- OTP code is never echoed; in non-interactive mode it must be passed explicitly as `--otp-code` only when the operator chooses.
- `session inspect` reports only metadata (`exists`, `format_valid`, `has_session_token`, `device_id_present`) and never token values.
- Session files are created with mode `0600` by SDK persistence.
- Debug logging (`--debug`) goes to stderr and should not be used with secrets in command arguments.

## Profile commands

Profile commands use existing SDK APIs (`client.player.get_profile()`, `client.equipment.get_user_items()`, etc.) and require network access. They do not perform login/save automatically.

By default, `msw-sdk profile` uses the bundled `en-1089` profile metadata catalog and automatically syncs and caches newer `/js/en-{build}.js` catalogs on live builds (via `client.refresh_metadata_catalog()`, cached under `~/.cache/minesweeper-sdk/metadata/` or `MSW_METADATA_CACHE_DIR`) without requiring manual SDK updates. If live metadata sync fails, commands fall back safely to the cached or bundled catalog.

### Human-readable output (M28/M29)

Default human output is **player-oriented and compact** (name-first): it shows grouped sections (identity/progression/performance/gameplay/competition/resources/equipment summary) and omits raw payload dumps/internal IDs in normal output.

- `msw-sdk profile --user-id <id>` / `msw-sdk profile show --user-id <id>`: compact overview.
- Add `--detailed` for a fuller profile view (includes records/wins breakdown, bio, and additional details when available).
- `msw-sdk profile equipment ...`: equipment-focused view (equipped/available items, rarity tag, model code when available, quality/upgrade/boost/price fields only when present, modifiers when present).
- `msw-sdk profile inventory ...`: inventory-focused name-first view.

Field parity (when payload provides data):
- `Rank`: derived from `user_stat.score` using verified build-1064 thresholds (`assets/index-1064.js` `R21`/`g298`, labels `assets/en-1064.js` `rank_*`). Omitted when score is missing.
- `Best time`: `profile.time_results[1..3].duration` (ms), displayed as seconds (`4 / 43 / 130` style). Omitted when missing/partial.
- `Efficiency`: `profile.eff_results[1..3].eff100` (percent*100), displayed as whole percents. Omitted when missing/partial.
- `Mastery` / `Win streak`: `user_stat.mastery1..3` / `user_stat.ws1..3` as three values on one line. Per-mode best time records remain in `--detailed` Details only.
- `Season`: `season_user_stat.season` displayed via verified build-1064 formula `S + (season_id - 24192 + 1)` (`g254`, `assets/index-1064.js`; observed `24323 -> S132`). Score/event items use `season_user_stat.score / season_user_stat.eventItems`. Explicit override mapping wins; raw `Season <id>` is fallback only when formula cannot be applied.
- `League`: explicit `leagueName` is preserved when present; otherwise derived from `mmr` using verified build-1064 `m71` + `pvp_league_{tier}` (shown as `Name (rating)`, e.g. `Iron (95)` for `mmr=1190`), only when `mmr > 3` per UI gate.
- `Endurance`: explicit duration-ms field (`endurance` / `endBestDuration`) takes precedence. If absent, `endBestPoints/end1` is rendered via verified build-1064 `g230` remaining-time formula (`86400000 - points`, 24h window); raw points remain in detailed details. `endDuration` is shown only as raw value labeled `unit unknown` (no ms/s guessing).

Equipment metadata is shown with evidence-backed labels on indented continuation lines: `Upgraded: x of y` (decoded `upgrade` / `g289` max when payload max missing), `Quality: n%` (payload or decoded quality), `Gem: ...` (decoded gem name/ID when resolved), `Boosted: until YYYY-MM-DD UTC` (epoch-ms from `user_stat.boosts[itemId]`, rendered per item). No redundant rarity bracket when name already carries rarity. Model codes/modifier names+units/slot percentages/estimated prices are shown only when payload provides them; decoded prop indices are not guessed into stat names. Unknown/unresolved metadata remains explicit (`Unknown ... (ID: ...)`). In compact profile output, unresolved resource entries are aggregated as `Unknown items: N entries`; `--detailed` preserves each unknown item ID and quantity.

### Equipment rarity colors (terminal)

Equipment rarity is shown as **text + color** (color is never the only indicator). Verified rarity tiers/prefix mapping used for model codes:

| Rarity | Prefixes | Source HEX (from `assets/styles-1064.css`) | Terminal-adapted HEX | ANSI 256 (terminal) |
|---|---|---:|---:|---:|
| Common | `CE, CH, CT, CR, CS` | `#3C763D` | `#5FD75F` | `77` |
| Rare | `RE, RH, RT, RR, RS` | `#236A97` | `#5FAFD7` | `74` |
| Unique | `UE, UH, UT, UR, US` | `#A040C0` | `#D787FF` | `177` |
| Legendary | `LE, LH, LT, LR, LS` | `#D05000` | `#FFAF00` | `214` |
| Perfect | `PE, PH, PT, PR, PS` | `#A94442` | `#FF5F5F` | `203` |

Rendering behavior:
- Uses ANSI truecolor when enabled; falls back to ANSI 256-color when truecolor is not advertised.
- Respects `NO_COLOR`.
- Disables ANSI styling when output is not a TTY.
- Narrow terminals are supported (layout wraps; `COLUMNS` can be used by wrappers/tests).

### JSON output

`--json` keeps the stable envelope and includes full command `data` (including raw IDs/provenance/raw payload fields when present). Presentation fields added for human rendering are backward-compatible additions; existing JSON fields are preserved. Redaction is still applied to sensitive keys.

## Profile command usage

- `profile show` -> `client.player.get_profile()`
- `profile inventory` -> `client.equipment.get_user_items()`
- `profile equipment` -> `client.equipment.get_equipment_data()`
- `profile talents` -> `client.equipment.get_talents_data()`

These are read-only network operations. They do not perform gameplay actions or state-changing mutations.

Human output for `profile show` and `profile inventory` is name-first/grouped when data is available (resolved names, quantities, and available decoded equipment attributes). Unknown/unresolved metadata is shown explicitly as `Unknown <kind> (ID: <id>)` (no fabricated names, no numeric ID used as a name substitute). JSON output remains machine-compatible and preserves raw IDs/fields/provenance; sensitive fields remain redacted.

## Offline protocol inspection

- `msw-sdk info [--root PATH] [--json]`: reports offline SDK capabilities, protocol catalog summary, and bundle metadata without network access or credentials.
- `msw-sdk inspect [...] [--json]`: runs the offline protocol inspector over bundled or specified protocol data (`--root PATH`).

## Legacy `minesweeper-sdk` deprecation

Per the approved **Option 1** CLI consolidation plan:
- `msw-sdk` (`minesweeper_sdk.cli:main`) is the single official thin operator CLI and now includes offline `info` and `inspect` commands.
- Legacy `minesweeper-sdk` (`minesweeper_sdk.__main__:main` / `python -m minesweeper_sdk`) is **deprecated** and emits a deprecation notice on stderr. It remains temporarily for backward compatibility during the transition period before removal in a future breaking release.
- Migrate scripts and CI checks from `minesweeper-sdk info --json` / `minesweeper-sdk inspect` to `msw-sdk info --json` / `msw-sdk inspect --json`.

## Notes

- `session save` also accepts `--source PATH` as an alternative to positional source.
- `profile inventory` can be queried for a public user by ID; other profile endpoints may require an authenticated session depending on server behavior.
- The CLI intentionally does not expose SDK state-changing gameplay/economy controllers.
