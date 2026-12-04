# Runnable Examples

Examples are organized by domain. All scripts can be run from the repository root using `python3 examples/...`.

## Core / Offline
- [`offline_capabilities.py`](offline_capabilities.py) — Zero-network SDK initialization, protocol capabilities, and controller inspection

## Authentication (`examples/auth/`)
- [`auth/auth_lifecycle.py`](auth/auth_lifecycle.py) — Guest initialization, WebSocket role connection, refresh, logout, and re-initialization
- [`auth/authenticated_quickstart.py`](auth/authenticated_quickstart.py) — Interactive login, 2FA challenge, opt-in session persistence/restoration, and read-only lookups
- [`auth/auth_live_verification.py`](auth/auth_live_verification.py) — Operator-owned live authentication verification CLI (`--guest-only` or full)

## Player & Profiles (`examples/player/`)
- [`player/search_and_profile.py`](player/search_and_profile.py) — Search public players and retrieve a profile
- [`player/batch_player_lookup.py`](player/batch_player_lookup.py) — Concurrent batch profile lookup via `get_player_profiles()`
- [`player/player_comparison.py`](player/player_comparison.py) — Offline statistics normalization and player comparison

## Real-Time Events (`examples/events/`)
- [`events/realtime_events.py`](events/realtime_events.py) — Typed push event and unknown-event subscriptions
- [`events/event_monitor.py`](events/event_monitor.py) — Passive real-time event monitor across domains

## Ecosystem Domains (`examples/domains/`)
- [`domains/ecosystem_overview.py`](domains/ecosystem_overview.py) — Multi-domain public read-only overview (leaderboards, marketplace, quests, arena, equipment, events)
- [`domains/marketplace_and_leaderboards.py`](domains/marketplace_and_leaderboards.py) — Query marketplace trades, best players, and arena leaderboards
- [`domains/server_selection.py`](domains/server_selection.py) — Catalog/role endpoint resolution and safe game server preference selection
- [`domains/server_selection_live_diagnostic.py`](domains/server_selection_live_diagnostic.py) — Read-only live `/ping` diagnostic and optional static `_best` ranking

## Profile / Metadata (`examples/profile/`)
- [`profile/metadata_resolution_quickstart.py`](profile/metadata_resolution_quickstart.py) — Local static-observed metadata resolution/decode (no network/credentials)
- [`profile/profile_integration_quickstart.py`](profile/profile_integration_quickstart.py) — Pure-data profile snapshot integration with provenance/conflict/unresolved states (no network/credentials)
