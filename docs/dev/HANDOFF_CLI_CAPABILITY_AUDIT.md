# Handoff - CLI Capability & Command Architecture Audit (M25)

## Verified repository state
- Repo (git root): `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main`
- HEAD at audit: `cc4811a fix(cli): resolve profile identity from session`
- Recent commits: `cc4811a` (M24 profile identity resolution), `da9fae7` (M23 CLI UX validation), `7ce69f8` (M22 official CLI)
- Dirty/untracked files present before audit (preserved, not staged/committed): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? output.txt`
- No push. No live login. No live account operations. No side-effectful CLI commands executed.

## Scope / method
- Documentation/audit only (M25). No SDK/CLI feature implementation, no refactor.
- Inputs read: `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/API_REFERENCE.md`, `docs/CLI.md`.
- Source verified against: `src/minesweeper_sdk/__init__.py` (public exports), `src/minesweeper_sdk/cli/main.py` (`msw-sdk`), `src/minesweeper_sdk/__main__.py` (legacy inspector CLI), `src/minesweeper_sdk/client.py`, `src/minesweeper_sdk/auth/*`, `src/minesweeper_sdk/config.py`, `src/minesweeper_sdk/rpc/dispatcher.py`, `src/minesweeper_sdk/domains/*`, `src/minesweeper_sdk/models.py`, `src/minesweeper_sdk/server_selection.py`, `src/minesweeper_sdk/events/*`, `src/minesweeper_sdk/stats.py`, `src/minesweeper_sdk/profile_metadata.py`, `src/minesweeper_sdk/equipment_codec.py`, `src/minesweeper_sdk/profile_integration.py`.
- Classification used per capability: `CLI_EXISTING`, `CLI_CANDIDATE`, `PYTHON_API_ONLY`, `UNSAFE_OR_REQUIRES_CONFIRMATION`, `INTERNAL_OR_UNSTABLE`.

## Deliverable
- `docs/dev/CLI_CAPABILITY_MATRIX.md` — capability inventory, safety classification, dependencies, suitability, recommendation/rationale.

## Current CLI coverage (verified)

### Official `msw-sdk` (primary)
- Global/UX: `--help`, `--version`, no-arg prints help (exit 0), `--json` no-command => structured usage error (exit 2), `--debug` sanitized stderr logging.
- `auth`: `login` (hidden password prompt; explicit `--password-stdin`, `--otp-code`, `--save-session`, `--overwrite-session`), `status` (local default; explicit `--live` network verify), `logout` (explicit; optional `--delete-session-file`).
- `session`: `save` (explicit source/target, no overwrite by default), `restore` (explicit network restore; optional `--connect`), `inspect` (local metadata only by default; explicit `--live` verify).
- `profile`: `show` (default), `inventory`, `equipment`, `talents` with `--session-file`/`--user-id`/`--timeout` as applicable; profile identity resolution is explicit-user-id > explicit session file > default session file when present.
- Safety controls present: no auto-login/restore/save; session files saved via SDK 0600 path; secrets redacted in JSON/human output by sensitive-key pass; no stack traces by default.

### Legacy `minesweeper-sdk` (`python -m minesweeper_sdk`) still present
- Offline inspector: `inspect ...`
- Read-oriented network commands: `info`, `auth status`, `session inspect`, `players search`, `player profile`, `leaderboards online`, `events monitor`.
- Contract differs from `msw-sdk` (different argv/JSON shape/exit behavior). Compatibility risk if removed, but product surface is fragmented.

## CLI architecture audit (findings)

### Strengths (no refactor required now)
- **Thin command handlers**: CLI delegates to SDK (`MinesweeperClient`, auth persistence, domain services) rather than duplicating protocol/business logic.
- **Consistent safety baseline**: explicit session actions; local inspect/status default; no credential/token/OTP output; redaction centralized in `_json_ready()`.
- **JSON envelope/exit mapping**: stable success `{ok,command,data}` / error `{ok,command,error{code,message,exit_code,details?}}`; exit codes mapped for usage/auth/network/not-found/interrupted.
- **Session/identity**: default session path shared; M24 fixed profile identity resolution with clear priority and no identity guessing.
- **Testability**: command handlers are asyncio functions with argparse namespace inputs; tests monkeypatch `MinesweeperClient` and run through `main(argv)` capturing stdout/stderr.

### Specific issues / gaps (evidence-backed)

1. **Monolithic command module (`src/minesweeper_sdk/cli/main.py`, ~917 lines).**
   - Parser construction, output formatting, session/path helpers, identity resolution, auth/session/profile handlers, dispatch, and exception mapping are all in one file.
   - Impact: adding safe read-only domains (players/leaderboards/servers/account) will raise change risk and review cost.
   - Recommendation: refactor only when starting M27/M28 implementation; split into `commands/`, `render/`, `errors.py`, `session.py` while preserving CLI contract.

2. **Human output is generic, not product-shaped for profile.**
   - `_render_human()` prints nested dict/list structure (`src/minesweeper_sdk/cli/main.py`) which preserves data but is not name-first and not grouped for Minesweeper profile semantics.
   - Current output can expose raw IDs/field names (e.g. itemType numbers) as primary text; this fails the name-first usability requirement from the additional instruction.
   - Recommendation: introduce a dedicated profile presentation layer for human mode only; keep JSON raw/provenance-rich.

3. **Name-first profile presentation gap (high, product-critical).**
   - Required by additional instruction: no icons/emojis/images/numeric IDs as substitutes for names; group sections like general stats/equipment/mastery/streaks/arena/league/season/resources when available; show quantities and meaningful decoded attributes; unknowns must be explicit (`Unknown resource (ID: 123)`), never fabricated.
   - Current SDK already has building blocks (`profile_metadata` catalog/resolution, `equipment_codec`, `profile_integration`) but CLI does not use them.
   - Recommendation: make this the next implementation milestone (M26) before broad command expansion.

4. **Command-surface fragmentation (official vs legacy).**
   - Legacy `__main__` exposes read-only commands not in `msw-sdk` (`players search`, `player profile`, `leaderboards online`, `events monitor`) but with different output contract.
   - Impact: users may pick legacy path and lose new JSON/error/identity guarantees.
   - Recommendation: migrate selected safe read commands into `msw-sdk` with stable contract; keep legacy inspector compatibility until explicitly deprecated.

5. **No explicit "read-only vs stateful" command grouping beyond current small tree.**
   - Auth includes sensitive stateful ops and local status in one group (acceptable now). Future additions (resend OTP, refresh, post-2FA recovery, server preference apply) need clearer guardrails.
   - Recommendation: require explicit verbs/flags and confirmation gates for stateful/sensitive commands; keep read-only under separate nouns (`players`, `leaderboards`, `servers`, `account`).

6. **Minor consistency nits (non-blocking).**
   - `profile` default subcommand is `show` via dispatch but help text could be clearer about identity fallback.
   - `inventory` historically could accept user id in SDK; CLI now correctly resolves identity but still labeled "optional" in help (`--user-id` optional) while missing identity is an error when no session.
   - `docs/CLI.md` does not yet mention default-session identity fallback / missing-id guidance from M24.

## Safety boundary (audit conclusion)

### Safe by default for CLI
- Local inspection/rendering/metadata resolution (`session inspect` local, offline metadata/catalog/evidence helpers).
- Read-only network commands only when explicitly invoked.

### Network read-only (candidate/default-eligible with explicit command)
- Player search/profile, leaderboards/stats/maintenance, gameplay difficulty/mines limits, marketplace/quests/arena/events/championship/shop/help public or session read endpoints.
- Account/equipment reads when session is explicitly resolved.

### State-changing / sensitive / confirmation-required
- Auth/session state: `login`, `complete_2fa`, `resend_2fa`, `refresh`, `restore_session`, `logout`, post-2FA retry/abort.
- Local secret/file mutation: `session save`, `auth login --save-session`, `--delete-session-file`.
- Runtime connection/preference mutation: `connect_role/connect`, `set_game_server` (especially `persist`/`apply`), `reinitialize_server_context`.
- Potential side effect: `marketplace.get_trade_detail(..., visit=True)` (`tradeDetailVisit` flag) — do not expose as default read path without confirmation.
- Raw `call_rpc` generic exposure: unsafe; would bypass curated safety/UX.

### Trading/market side effects
- **No public SDK buy/sell/cancel/create/accept trade mutation methods found** in audited domain services.
- Therefore no trading mutation CLI commands should be added now; if future SDK adds them, require separate milestone + explicit permission gate + confirmation + non-default dangerous flags.

## Coverage summary

- Public SDK surface is broad (client lifecycle, auth/session, 15 domain services, server selection, events, stats, metadata/codec/integration, evidence pipeline).
- `msw-sdk` currently covers a narrow but safe slice: **auth/session management + profile read (4 subcommands)**.
- Estimated practical coverage: high for core auth/session safety flows; low for read-only domain breadth; intentionally zero for state-changing/trading actions.
- Biggest value gaps are read-only player/server/leaderboard/account diagnostics and name-first profile presentation.

## Important gaps (priority)

1. **P0 UX gap:** profile output is not name-first/grouped; IDs/raw keys dominate human mode.
2. **P1 coverage gap:** no CLI for safe read APIs already stable in SDK (`players search/profile`, leaderboards online/stats, server list/probe, account entitlements).
3. **P1 contract gap:** legacy and official CLI overlap with different contracts.
4. **P2 architecture gap:** monolithic `cli/main.py` will slow safe expansion.
5. **P2 docs gap:** `docs/CLI.md` lacks M24 identity-resolution/default-session note and name-first output contract.

## Proposed next milestone (do not start)

**M26 — Name-first Profile Presentation (read-only, no new side effects)**
- Scope: `msw-sdk profile show` (and only if needed `profile inventory`) human output rendering; JSON remains machine-complete.
- Use existing local/SDK data only: `get_profile()` plus optional already-available profile-related snapshots already fetched by explicit command; resolve names via `profile_metadata`/`equipment_codec` and/or `profile_integration` where safe.
- Present grouped sections when data exists: general statistics, equipment, mastery, streaks, arena, league, season, resources/other.
- Render names first; quantities/values alongside names; meaningful decoded equipment attributes (rarity/type/gem/quality/upgrade/perfect/known attrs) when evidence exists.
- Unknown metadata: `Unknown <kind> (ID: ...)`; never fabricate names.
- Keep raw IDs, source paths, provenance/evidence in JSON (and optional debug details), not as primary human labels.
- Add tests for redaction, null/unknown preservation, no-fabrication, and grouping/name-first formatting using fixtures/mocks only.

**M27 (after M26):** CLI command-module refactor (no behavior change) then add safe read-only `players`/`leaderboards`/`servers` commands.

## Constraints / unresolved

- Audit-only: no code behavior changes, no commits created for M25 docs.
- Dirty files preserved as requested: `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`.
- `output.txt` is an untracked local file in repo root (contains profile output); left untouched.
- No live verification performed; conclusions are from static source/API inspection.
- Some endpoint semantics remain evidence-limited (e.g. `tradeDetailVisit`, "check" endpoints) and should stay conservative in CLI exposure decisions.
