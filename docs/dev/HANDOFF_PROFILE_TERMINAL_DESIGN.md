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
