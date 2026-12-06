# Handoff - Profile Terminal UX & Equipment Rarity Colors (M28)

## Verified repository state
- Repo: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main` (`main...origin/main [ahead 16]` before M28 commit)
- HEAD before M28 commit: `0034a3e refactor(cli): split msw-sdk command architecture`
- Preserved dirty/untracked files (not staged/committed by M28): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`
- No push. No live login/logout/session restore/save. No live RPC/account operations. No real credentials/session tokens/OTP secrets used.

## Scope
M28 only: redesign `msw-sdk profile` human terminal presentation (compact overview + detailed + equipment-focused), add centralized semantic/rarity terminal styling with safe fallbacks, keep CLI thin over existing SDK APIs, preserve JSON/redaction/identity/command behavior, add tests/docs/handoff.

## What changed

### 1) New presentation layer (no duplicated metadata/decoding logic)
- Added `src/minesweeper_sdk/cli/profile_presentation.py`.
- Builds player-oriented view models from existing command payloads and existing resolvers:
  - item/equipment name resolution via `profile_metadata.load_profile_metadata_catalog()` + `resolve_inventory_metadata()` / `classify_inventory_item_id()`
  - encoded equipment structural decode via `equipment_codec.resolve_equipment_item_type()` / `is_probably_encoded_equipment_item_type()`
- Explicit unknowns preserved (`Unknown <kind> (ID: <id>)` / unresolved labels). No fabricated names.
- Equipment semantics safety:
  - shows only evidence-backed fields when present (name/rarity/model code if present in payload, quality, upgrade, boost, estimated price, explicit modifiers when present in payload)
  - decoded equipment prop values are **not** presented as named stats/units (local assets do not evidence stat names/units)
  - no invented formulas for quality/upgrade/gem/final stat calculation

### 2) Compact / detailed / equipment-focused human views
- `profile show` default (`profile.show`) is compact player-oriented overview (identity/progression/performance/gameplay/competition/resources/equipment summary). No raw payload dump in normal human output.
- `profile show --detailed` / `profile --detailed` (`profile_show_detailed`) adds records/wins/bio/additional available details.
- `profile equipment` renders equipped/available equipment-focused lines/cards (rarity tag, model code when available, evidence-backed fields, modifiers when present; `Modifiers: unavailable` when absent).
- `profile inventory` renders name-first grouped inventory/equipment summary (human-focused).
- JSON mode still emits full command `data` envelope and includes `presentation` as a backward-compatible additive field.

### 3) Centralized terminal styling
- Added `src/minesweeper_sdk/cli/terminal.py`.
- Centralized semantic styles + equipment rarity styles; no scattered ANSI codes in command handlers.
- Rarity text colors (source-backed from `assets/styles-1064.css`); terminal-adapted HEX for dark-background readability.
- ANSI 256 mapping computed from real xterm 256-color palette (`nearest_ansi256`): Common `78`, Rare `75`, Unique `141`, Legendary `214`, Perfect `204`.
- Truecolor used when enabled/advertised; 256-color fallback when truecolor not advertised.
- Safety/fallbacks: respects `NO_COLOR`, disables ANSI when output is not a TTY (`isatty()`), monochrome remains readable because rarity names/model codes/text labels remain present.
- Narrow terminal handling: width-aware wrapping (`COLUMNS` honored for wrappers/tests), compact label/value lines.

### 4) CLI integration (backward-compatible)
- `src/minesweeper_sdk/cli/parser.py`: added `--detailed` to `profile` and `profile show` (existing commands/flags preserved).
- `src/minesweeper_sdk/cli/commands/profile.py`: attaches `presentation` view model; passes `detailed` for show.
- `src/minesweeper_sdk/cli/output.py`: renders `presentation` for human mode; keeps JSON envelope/redaction path unchanged (`json_ready`).
- `src/minesweeper_sdk/cli/main.py`: small compatibility shim kept module callable after package/submodule import edge (preserves monkeypatch/import expectations used by tests).
- `tests/unit/test_cli_architecture_m27.py`: minimal resilience update for package entrypoint import pattern.

## Verified equipment rarity mapping used
- Verified 5-tier rarity system (from task/reference evidence): Common/Rare/Unique/Legendary/Perfect.
- Model-code prefix mapping used when a model code is present:
  - Common: `CE,CH,CT,CR,CS`
  - Rare: `RE,RH,RT,RR,RS`
  - Unique: `UE,UH,UT,UR,US`
  - Legendary: `LE,LH,LT,LR,LS`
  - Perfect: `PE,PH,PT,PR,PS`
- Unknown prefixes are not force-mapped to a known rarity.

## Tests / validation run
Commands run:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
```

Results:
- Targeted CLI/profile tests: `46 passed`
- Full suite: `321 passed, 1 skipped`
- Compileall: pass
- Ruff (touched CLI/tests): `All checks passed!`

## Files changed for M28 (intended)
- `src/minesweeper_sdk/cli/profile_presentation.py` (new)
- `src/minesweeper_sdk/cli/terminal.py` (new)
- `src/minesweeper_sdk/cli/commands/profile.py`
- `src/minesweeper_sdk/cli/output.py`
- `src/minesweeper_sdk/cli/parser.py`
- `src/minesweeper_sdk/cli/main.py`
- `tests/unit/test_cli_msw_sdk.py`
- `tests/unit/test_cli_architecture_m27.py`
- `tests/unit/test_cli_profile_presentation_m28.py` (new)
- `docs/CLI.md`
- `docs/dev/HANDOFF_PROFILE_TERMINAL_DESIGN.md` (this handoff)

## Remaining gaps / safe next steps
- Profile/equipment presentation is constrained by available payload fields; model codes/modifiers/boost/price are shown only when present in API payloads. Current SDK equipment snapshots may not include full tooltip-style model codes/modifier breakdowns.
- Decoded equipment prop stat names/units remain unresolved by local evidence; human output intentionally avoids guessing them.
- No new remote live-verification performed (local-only milestone). If future live evidence is captured, store only redacted fixtures and update evidence boundaries.
- M29+ (if requested): consider richer section-specific formatters only when backed by verified payload schemas.

## M28 extension — source-backed color reverse engineering (assets/CSS/SVG)

### Evidence sources inspected (local build 1064)
- `assets/styles-1064.css` (rarity text/border/background, ticket text colors, coin/gem/arena icon CSS classes)
- `assets/index-1064.js` (image path mappings: `/img/gems/{id}.svg`, `/img/arena-coins/{id}.svg`, `/img/item/parts{id}.svg`, `/img/item/coin.svg`, `/img/item/vip-coin-crown.svg`)
- `assets/en-1064.js` + `src/minesweeper_sdk/profile_metadata_catalog.en-1064.json` (names/IDs)
- Remote static icon assets (same paths referenced by JS; read-only fetch, no account state):
  - `https://minesweeper.online/img/gems/1..10.svg`
  - `https://minesweeper.online/img/arena-coins/40..50.svg`
  - `https://minesweeper.online/img/item/parts17..29.svg`
  - `https://minesweeper.online/img/item/coin.svg`
  - `https://minesweeper.online/img/item/vip-coin-crown.svg`

### Equipment rarity (source-backed)
Source (text color): `assets/styles-1064.css`
- Common (0, `CE/CH/CT/CR/CS`): `#3C763D` (terminal-adapted `#5FD75F`, ANSI256 `77`)
- Rare (1, `RE/RH/RT/RR/RS`): `#236A97` (`#5FAFD7`, `74`)
- Unique (2, `UE/UH/UT/UR/US`): `#A040C0` (`#D787FF`, `177`)
- Legendary (3, `LE/LH/LT/LR/LS`): `#D05000` (`#FFAF00`, `214`)
- Perfect (4/5, `PE/PH/PT/PR/PS`): `#A94442` (`#FF5F5F`, `203`)
- Ascended (6, no 5-prefix mapping): `#CC5555` (`#FF8787`, `210`) — present in CSS/catalog; kept separate.

Border/background evidence (same CSS): common `#50D070/#F0FFF0`, rare `#50A0D0/#F2FAFF`, unique `#C080F0/#FFF6FF`, legendary `#F09000/#FFF7F0`, perfect/ascended `#A94442/#FFF0F0` (+ ascended gradient/glow).

### Item/resource identity colors (asset-derived)
Only applied when item identity is known (catalog-resolved name/ID). Not reused as rarity colors.
- Minecoin (`/img/item/coin.svg`): source fill `#FFD578` (terminal `#FFD578`, ANSI256 `222`)
- VIP coin (`/img/item/vip-coin-crown.svg`): `#F5CB68` (`#F5CB68`, `221`)
- Gems (`/img/gems/{1..10}.svg`): Topaz `#FF8844`, Ruby `#FF6677`, Sapphire `#33BBFF`, Amethyst `#EA75DB`, Onyx `#999999`, Aquamarine `#4ACFFF`, Emerald `#21B513`, Garnet `#FF6666`, Jade `#89DB9A`, Diamond `#E7E7E7` (terminal-adapted where needed).
- Arena coins (`/img/arena-coins/{40..50}.svg`): Old `#EEEEEE`, Gold `#FFAA44`, Copper `#FF9977`, Silver `#AACCFF`, Nickel `#CCAAEE`, Steel `#AAAAAA`, Iron `#77CCCC`, Palladium `#88DDAA`, Titanium `#DDAABB`, Zinc `#BBCC99`, Platinum `#D3D3D3`.
- Parts (`/img/item/parts17..29.svg`): Rare parts `#60A0F7`, Unique `#C080F0`, Legendary `#F09000`; perfect gem parts follow gem icon colors (`20` topaz ... `29` diamond).

### Arena ticket text colors (verified CSS, not wired to inventory IDs)
`assets/styles-1064.css`: ticket0 `#666666`, ticket1 `#CC2233`, ticket2 `#109090`, ticket3 `#236A97`, ticket4 `#CC6600`, ticket5 `#000000` (terminal adapted), ticket6 `#777777`, ticket7 `#A040C0`, ticket8 `#3C763D`, ticket9 `#808000`, ticket10/11/13/15/16/17/18 also present (some gradients). No safe catalog item-ID mapping was established for these in current local evidence; colors are recorded as evidence only.

### Unresolved / intentionally not guessed
- No direct game color evidence for generic "Arena tickets" inventory item icon (ticket-pack SVG path referenced in JS was not retrievable as SVG asset in this check; only 404 page seen).
- No evidence-backed mapping from arbitrary stat/modifier names to specific colors (except explicit item identities above).
- No badge/emblem/league icon palette extracted as authoritative identity colors (no stable local asset mapping found in inspected assets).
- Quality percentage / boost / price values use semantic terminal colors only (not claimed as game-source identity colors).

## M29 refinement (audit + UX fixes, uncommitted work)

### Exact UX fixes
- Equipment formatting: removed redundant `type <slot>` label; switched to concise metadata labels (`q21%`, `u1/5`); moved metadata/modifiers to indented continuation lines (consistent 4-space continuation indent via renderer); removed artificial parenthesized metadata blob that produced malformed punctuation (fixes cases like `Unknown gem (ID: 11))`).
- Unknown resource presentation: compact `profile show` now aggregates unresolved resource entries as `Unknown items: N entries`; `--detailed` preserves each unresolved item with explicit ID and quantity (`Unknown item (ID: ...) xN`). Equipment unknown IDs remain explicit where applicable.
- Terminal color/styling: `_styled_line` now keeps semantic coloring for meaningful distinctions (rank/trophy/league/season and explicit unknown/unavailable) and uses neutral foreground for ordinary numeric/stat values (removes prior performance/league semantic emphasis on ordinary stats). Hint text `+more items (use --detailed)` remains plain/muted (no emphasized semantic color).
- Renderer: supports metadata continuation lines (`    `-prefixed section lines rendered with continuation indent) while preserving width wrapping.

### Width / wrapping verification
- Narrow-width rendering verified at 40, 50, 80, 120 columns (pytest): no rendered line exceeds the configured width, no broken ANSI sequences when styling is enabled, long model codes/metadata wrap via continuation indentation.

### Color changes rationale
- Source-backed rarity/item identity colors were kept (M28 extension evidence unchanged).
- Ordinary numerical stats moved to neutral foreground to reduce visual noise and avoid low-contrast/prominent cyan/green emphasis on non-semantic values.
- Semantic emphasis retained only for meaningful distinctions (rank/league/season, unknown/unavailable) to preserve scanability.

### Tests / validation run (M29)
Commands:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
```
Results:
- Targeted CLI/profile tests: `54 passed`
- Full suite: `331 passed, 1 skipped`
- Ruff (touched CLI/tests): `All checks passed!`
- Compileall (touched): pass

### Remaining limitations
- Equipment stat-name/unit semantics remain unresolved by local evidence; decoded prop values/names are not guessed.
- Source color evidence is build-1064 static (CSS/JS/SVG) and terminal-adapted for dark backgrounds; not a runtime theme extraction.
- Compact unknown-resource aggregation is presentation-only in human output; JSON preserves full raw IDs/data/redaction.

### Git state
- Branch: `main` (ahead of `origin/main`; local M28 commits already present: `93de1ca`, `cd52613`).
- M29 changes are local working-tree changes (not committed in this turn).
- Unrelated dirty/untracked files preserved: `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`.


## M29 (profile field parity + season/best-time refinement)

### Repository / branch / HEAD
- Repo: `/data/data/com.termux/files/home/msw-online-sdk` (git root)
- Branch: `main` (`main...origin/main [ahead 18]`)
- HEAD at start: `cd52613 feat(cli): source-backed color inventory and item identity colors for M28 extension`
- Working tree was dirty before this task and remains mixed with unrelated files; this task did not revert/reset them.

### Dirty/unrelated files preserved (not committed by M29)
- Modified (preexisting/unrelated or user-owned): `docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `examples/auth/authenticated_quickstart.py`
- Untracked (preexisting): `docs/dev/CLI_CAPABILITY_MATRIX.md`, `docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `output.txt` (local redacted runtime snapshot used as evidence)

### Task scope completed
- Audited actual runtime/profile payload shape from local redacted snapshot (`output.txt`) and existing SDK model/parser code.
- Implemented profile field parity for compact `profile show`: `Trophies`, `Best time`, `Efficiency`, `Mastery`, `Win streak`, `Arena points`, `Max difficulty`, `Endurance` (guarded), `Season ...` line.
- Kept compact/detailed separation: compact is one-line overview; detailed keeps records/wins/bio and mode-best details (clearly labeled) without polluting compact Mastery/Win-streak lines.
- Kept unknown-resource aggregation in compact output (`Unknown items: N entries`) and full unknown IDs/qty in `--detailed`.
- Kept equipment formatting fixes (no redundant `type <slot>`, concise `q..%`/`u..` metadata, continuation indentation, no malformed punctuation).
- Kept terminal readability rules (neutral ordinary stats, semantic only for rank/league/season/unknown; rarity/item identity colors unchanged and source-backed).

### Field mapping (verified)

| UI field | Source (verified path) | Formatting / notes |
|---|---|---|
| Name / country / online | `profile.username`, `profile.country`, `profile.online` | Identity header/subtitle |
| Trophies / Global rank | `profile.user_stat.score`, `profile.user_stat.scoreRank` | `Trophies: <score> (TOP <scoreRank>)` |
| Best time (3 values) | `profile.time_results["1".."3"].duration` (ms) | Rendered as whole seconds: `4 / 43 / 130`. Omitted when missing/partial. No unit guessing. |
| Efficiency (3 values) | `profile.eff_results["1".."3"].eff100` (percent*100) | Rendered as whole percent: `133% / 116% / 103%`. Omitted when missing/partial. |
| Experience | `profile.user_stat.exp` + `profile.all_talent_points` (fallback: `expAll` when different) | Compact: `Experience: 191,039 / 16` when talent points present. |
| Mastery | `profile.user_stat.mastery1/2/3` | Single line: `Mastery: 80 / 31 / 8`. No time values appended. |
| Win streak | `profile.user_stat.ws1/2/3` | Single line: `Win streak: 18 / 3 / 2`. No time values appended. |
| Arena points | `profile.user_stat.arenaPoints` | Numeric value only. |
| Max difficulty | `profile.user_stat.diff` | Numeric value only. |
| Endurance | `profile.user_stat.endurance` or `endBestDuration` (duration-ms only) | Shown only when explicit duration field exists. `endBestPoints/end1` are **not** rendered as time (units/semantics not evidenced as ms). |
| League | `profile.user_stat.leagueName` (or `league`) | Only shown when field exists; not fabricated. |
| Season | `profile.season_user_stat.season` (fallback `user_stat.season`) + `season_user_stat.score` + `season_user_stat.eventItems` | Raw ID fallback: `Season 24,323: 353 / 57`. Both values preserved, order preserved. |

### Best time investigation / decision
- Confirmed `GetUserDetailDataWS` runtime-verified schema exposes `timeResults`/`effResults` as top-level fields (schema marks them unknown|null, but payload exists in real profile responses).
- Local redacted snapshot (`output.txt`, user 36688562 / Anzuno) confirms structure: `time_results.{1,2,3}.duration` (ms) = 4710/43855/130478 and `eff_results.{1,2,3}.eff100` = 13333/11644/10299.
- Chosen authoritative source for CLI Best time: `profile.time_results[level].duration` (ms), formatted to UI-style whole seconds. This matches reference values 4/43/130.
- Not used: `timeDuration/timeLevel/...` (single selected mode record) because it does not provide the 3-value per-level best-time row.

### Season investigation / decision
- Raw payload contains `season_user_stat.season = 24323` (numeric/internal ID) and no `seasonCode`/`S###` field.
- Local protocol/schema/assets/catalog search found no authoritative mapping from season numeric ID to display code like `S132`.
- Therefore M29 **does not** resolve `24323 -> S132`. CLI shows raw ID fallback: `Season 24,323: 353 / 57`.
- Implemented `resolve_season_code()` + `VERIFIED_SEASON_CODE_BY_ID` (empty by default) so a future verified mapping can be added without guessing; tests cover mapped/unmapped behavior via explicit test mapping.

### Tests / validation run (M29)
Commands:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
```
Results:
- Profile presentation tests: `28 passed`
- Targeted CLI/profile tests: `61 passed`
- Full suite: `338 passed, 1 skipped`
- Ruff (touched CLI/tests): `All checks passed!`
- Compileall (touched): pass

### Remaining limitations / next safe steps
- Season code mapping remains unresolved (no authoritative local evidence). Keep raw ID fallback until a verified mapping source is captured.
- Endurance duration is only shown when explicit duration-ms fields exist; `endBestPoints` semantics are not guessed as time.
- `leagueName` is rendered only when present; no league-number formatting is invented.
- Equipment stat-name/unit semantics remain unresolved by local evidence; decoded prop names/units are still not guessed.

## M30 (final audit + refinement, local, uncommitted before commit)

### Repository / branch / HEAD (verified before commit)
- Repo: `/data/data/com.termux/files/home/msw-online-sdk`
- Branch: `main` (`main...origin/main [ahead 18]` at inspection)
- HEAD before M30 commit: `3a1be76` (`fix(cli): align profile show with verified UI field parity`)
- Dirty/untracked files preserved (not part of M30 commit): `M docs/dev/HANDOFF_CLI_UX_VALIDATION.md`, `M docs/dev/HANDOFF_PROFILE_IDENTITY_RESOLUTION.md`, `M examples/auth/authenticated_quickstart.py`, `?? docs/dev/CLI_CAPABILITY_MATRIX.md`, `?? docs/dev/HANDOFF_CLI_CAPABILITY_AUDIT.md`, `?? output.txt`

### M30 audit result (kept / reverted / unknown)

| Mapping / field | Source -> Field -> Type/Unit -> Transform -> Output | Evidence | Status |
|---|---|---|---|
| Season code | `profile.season_user_stat.season` (int/string) -> season code string -> `S + (season_id - 24192 + 1)` -> `Season S132: 353 / 57` | Verified: `assets/index-1064.js` `g254(t){return"S"+(t-24192+1)}`; observed payload `output.txt` `season_user_stat.season=24323` | Verified (kept) |
| Endurance points -> time | `profile.user_stat.endBestPoints/end1` (points/score units in 24h window) -> remaining ms `86400000 - points` (`g230`) -> `Endurance: 3h 4m` (compact) / `best 3:04:27 remaining` (detailed) | Verified: `assets/index-1064.js` `g230(t,...)` uses `864e5-t`; observed `output.txt` `endBestPoints=75,333,000` -> 3h4m27s | Verified (kept, guarded to `0 < points < 86400000`) |
| Explicit endurance duration precedence | `profile.user_stat.endurance/endBestDuration` (duration-ms when present) -> `format_duration_ms` -> `Endurance: ...` | Verified by code contract/test + existing M29 rule; explicit duration wins over points fallback | Verified (kept) |
| MMR -> PvP league | `profile.user_stat.mmr` (int) -> `m71(mmr)` rating, tier=`floor(rating/100)` -> `pvp_league_{tier}` label -> `League: Iron (95)` | Verified: `assets/index-1064.js` `m71(t)` and league UI uses `pvp_league_` + `m71`; `assets/en-1064.js` `pvp_league_0..6=Iron..Grandmaster`; observed `output.txt` `mmr=1190` | Verified (kept; shown only when `mmr>3` like UI gate) |
| Rank (Captain etc.) | `profile.user_stat.score` (trophies) -> threshold lookup `R21/g298` -> `rank_*` label -> `Rank: Captain` | Verified: `assets/index-1064.js` `R21` + `g298`; `assets/en-1064.js` `rank_1..13` (Captain = rank_5, threshold 400) | Verified (kept) |
| Best game per mode (detailed) | `profile.time_results[level].duration` (ms) + `user_stat.wins*` counts -> truncate ms to whole seconds for best display -> `Beginner: 640 wins (best 4s)` | Verified source/units: `time_results.*.duration` ms (same as Best time). Level IDs evidenced in bundle/stats (`1..4,11..15,50`) | Verified (kept, detailed only) |
| Equipment upgrade/quality from decoded itemType | `eq` equipped itemType int -> `i152/g286` decode -> `upgrade`, `quality`, `gem_id` -> `Upgraded: 1 of 5`, `Quality: 21%` | Verified: `assets/index-1064.js` `i152`/`g286`; existing decoder tests/evidence in repo | Verified (kept) |
| Equipment max upgrade fallback | decoded `gem_id` -> `g289(gem)` => `gem>=10?10:5` | Verified: `assets/index-1064.js` `g289`; UI uses same for max | Verified (kept; only when payload max missing) |
| Boost timestamp per item | `profile.user_stat.boosts[itemType]` epoch-ms timestamp (observed) -> UTC date -> `Boosted: until YYYY-MM-DD UTC` | Verified: `assets/index-1064.js` compares `boosts[itemType] > Date.now()` and displays boost expiry; observed `output.txt` per-item timestamps differ (Engine 1803883465739, Hull 1798701553289 etc.) | Observed/Verified format (kept; per-item, no hardcoded 85d) |
| Bio | `profile.info` string -> rendered as Bio section in detailed only | Observed in payload/schema/model; screenshot evidence also showed bio text in game profile | Observed (kept, detailed only) |
| Equipment model code (`RE-...`) | not present in observed profile/equipment payload | `output.txt` has no model code fields; decoder gives type/rarity/gem/quality/upgrade only | Unknown (not fabricated) |
| Modifier names/units/slot percentages | decoded prop indices (`props[0..4]`) exist but no local mapping to stat names/units/percent slots for equipped profile payload | `i152` only yields numeric prop values; no verified local mapping | Unknown (not fabricated) |
| Estimated price | no price field in observed profile snapshot | `output.txt` has no est price field | Unknown (not fabricated) |
| `endDuration` | raw numeric present (`9454`/`15663` observed) | no local code/schema proof of unit/semantics | Unknown (kept as raw labeled `unit unknown` in detailed) |
| `tr` / TOP semantics beyond shown fields | `user_stat.tr` and `scoreRank` present | no local proof that `tr` is UI "Rank" label; screenshot needed separate verification; rank label is derived from score thresholds instead | Partially unknown (no guessed relabeling) |
| Gem `11` / item `161` names | raw IDs present in resources | no catalog/locale evidence in build-1064 metadata | Unknown (kept as `Unknown item (ID: ...)`) |

### M30 code/test changes (this turn)
- `src/minesweeper_sdk/cli/profile_presentation.py`: added verified season formula, MMR->league derivation, score->rank derivation, endurance g230 fallback (guarded), per-mode best-game in detailed Records, equipment decoded quality/gem enrichment, boost timestamp per item, model-code-prefix name fallback for unresolved equipment when type/rarity prefix is evidenced, no fake modifiers/price/model code.
- `tests/unit/test_cli_profile_presentation_m28.py`: restored after accidental truncation during patching, then updated for M30 mappings; added regressions for rank, per-item boost timestamps, no-fake modifiers/price, gem11 unknown.

### Validation (M30 final)
Commands:
```bash
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m pytest -q
ruff check src/minesweeper_sdk/cli tests/unit/test_cli_msw_sdk.py tests/unit/test_cli_architecture_m27.py tests/unit/test_cli_profile_presentation_m28.py
PYTHONPATH=src python -m compileall -q src/minesweeper_sdk/cli src/minesweeper_sdk/profile_metadata.py src/minesweeper_sdk/equipment_codec.py tests/unit/test_cli_profile_presentation_m28.py
```
Results:
- Profile presentation: `33 passed`
- Targeted CLI/profile: `66 passed`
- Full suite: `341 passed, 1 skipped`
- Ruff: `All checks passed!`
- Compileall: pass

### Remaining unknowns / next safe steps
- Do not guess equipment model codes (`RE-*`) or modifier names/units/slot percentages/estimated prices without payload+UI evidence.
- Do not guess gem 11 / item 161 names without catalog evidence.
- Do not interpret `endDuration` unit; keep raw labeled unknown.
- If a live payload later exposes `leagueName`/equipment modifier fields/model codes/prices, render them with evidence labels and add regression tests.
- If screenshot/tooltip evidence is promoted to raw payload evidence, map fields only with `Source -> Field -> Unit -> Transform -> Output`.
