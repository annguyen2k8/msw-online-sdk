"""Official CLI entry point for minesweeper-sdk."""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from . import __version__
from .auth.persistence import load_session_file
from .client import MinesweeperClient
from .config import _default_protocol_root
from .exceptions import MinesweeperSDKError
from .inspection.protocol_inspector import OfflineProtocolInspector


def _emit(data: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, default=str))
    elif isinstance(data, dict):
        for k, v in data.items():
            print(f"{k}: {v}")
    else:
        print(data)


async def _cmd_auth_status(args: argparse.Namespace) -> int:
    if args.session_file is not None:
        client = await MinesweeperClient.from_session_file(args.session_file)
        async with client:
            info = client.auth.get_session_info()
            _emit(asdict(info), as_json=args.json)
            return 0
    async with MinesweeperClient() as client:
        info = client.auth.get_session_info()
        _emit(asdict(info), as_json=args.json)
        return 0


async def _cmd_session_inspect(args: argparse.Namespace) -> int:
    stored = load_session_file(args.path)
    out: dict[str, Any] = {
        "device_id": stored.device_id,
        "has_session_token": bool(stored._session_token),
    }
    if args.live:
        client = await MinesweeperClient.from_session_file(args.path)
        async with client:
            out["session_info"] = asdict(client.auth.get_session_info())
    _emit(out, as_json=args.json)
    return 0


async def _cmd_players_search(args: argparse.Namespace) -> int:
    async with MinesweeperClient() as client:
        await client.connect()
        results = await client.player.search(args.query, limit=args.limit, exact=args.exact)
        if args.json:
            _emit([asdict(r) for r in results], as_json=True)
        else:
            for r in results:
                print(f"{r.id}\t{r.username}\tcountry={r.country}")
        return 0


async def _cmd_player_profile(args: argparse.Namespace) -> int:
    async with MinesweeperClient() as client:
        await client.connect()
        prof = await client.player.get_profile(args.user_id)
        if prof is None:
            print(f"Player {args.user_id} not found.", file=sys.stderr)
            return 1
        _emit(prof.to_dict(), as_json=args.json)
        return 0


async def _cmd_leaderboards_online(args: argparse.Namespace) -> int:
    async with MinesweeperClient() as client:
        await client.connect()
        count = await client.leaderboards.get_players_online_count()
        _emit({"players_online": count}, as_json=args.json)
        return 0


async def _cmd_events_monitor(args: argparse.Namespace) -> int:
    if args.session_file is not None:
        client = await MinesweeperClient.from_session_file(args.session_file)
        await client.connect_role("main")
    else:
        client = MinesweeperClient()
        await client.__aenter__()
        await client.connect()

    async with client:
        def _on_event(ev: Any) -> None:
            if args.json:
                print(json.dumps(ev.to_dict(), default=str))
            else:
                print(f"[{ev.domain}] {ev.event_name} known={ev.known}")

        unsub = (
            client.events.subscribe_domain(args.domain, _on_event)
            if args.domain
            else client.events.subscribe_all(_on_event)
        )
        try:
            await asyncio.sleep(max(0.1, args.duration))
        finally:
            unsub()
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="minesweeper-sdk",
        description="Minesweeper Online Python SDK & Offline Protocol Inspector",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # info
    p_info = sub.add_parser("info", help="Show SDK version and offline capability summary")
    p_info.add_argument("--json", action="store_true", help="Output structured JSON")

    # auth status
    p_auth = sub.add_parser("auth", help="Authentication status commands")
    auth_sub = p_auth.add_subparsers(dest="auth_cmd", required=True)
    p_auth_st = auth_sub.add_parser("status", help="Show non-secret authentication status")
    p_auth_st.add_argument("--session-file", type=Path, default=None, help="Optional opt-in session file to verify")
    p_auth_st.add_argument("--json", action="store_true", help="Output structured JSON")

    # session inspect
    p_sess = sub.add_parser("session", help="Session metadata commands")
    sess_sub = p_sess.add_subparsers(dest="session_cmd", required=True)
    p_sess_in = sess_sub.add_parser("inspect", help="Inspect non-secret session file metadata")
    p_sess_in.add_argument("path", type=Path, help="Path to opt-in session JSON file")
    p_sess_in.add_argument("--live", action="store_true", help="Verify session live via /authorize")
    p_sess_in.add_argument("--json", action="store_true", help="Output structured JSON")

    # players search
    p_players = sub.add_parser("players", help="Player search commands")
    players_sub = p_players.add_subparsers(dest="players_cmd", required=True)
    p_ps = players_sub.add_parser("search", help="Search public players")
    p_ps.add_argument("query", type=str, help="Player name prefix/query")
    p_ps.add_argument("--limit", type=int, default=10, help="Max results (1-10)")
    p_ps.add_argument("--exact", action="store_true", help="Exact match only")
    p_ps.add_argument("--json", action="store_true", help="Output structured JSON")

    # player profile
    p_player = sub.add_parser("player", help="Player profile commands")
    player_sub = p_player.add_subparsers(dest="player_cmd", required=True)
    p_pp = player_sub.add_parser("profile", help="Fetch public player profile")
    p_pp.add_argument("user_id", type=int, help="Numeric Minesweeper Online user ID")
    p_pp.add_argument("--json", action="store_true", help="Output structured JSON")

    # leaderboards online
    p_lb = sub.add_parser("leaderboards", help="Leaderboards & online stats commands")
    lb_sub = p_lb.add_subparsers(dest="lb_cmd", required=True)
    p_lbo = lb_sub.add_parser("online", help="Show current online player count")
    p_lbo.add_argument("--json", action="store_true", help="Output structured JSON")

    # events monitor
    p_ev = sub.add_parser("events", help="Real-time read-only event monitoring")
    ev_sub = p_ev.add_subparsers(dest="events_cmd", required=True)
    p_evm = ev_sub.add_parser("monitor", help="Monitor push events in read-only mode")
    p_evm.add_argument("--duration", type=float, default=2.0, help="Seconds to listen")
    p_evm.add_argument("--domain", type=str, default=None, help="Filter by domain")
    p_evm.add_argument("--session-file", type=Path, default=None, help="Optional opt-in session file")
    p_evm.add_argument("--json", action="store_true", help="Output NDJSON events")

    # inspect (existing offline inspector)
    insp = sub.add_parser("inspect", help="Offline protocol inspection (no network or credentials required)")
    insp.add_argument("--root", type=Path, default=_default_protocol_root(), help="Protocol catalog root directory")
    insp.add_argument("--list-controllers", action="store_true", help="List controllers")
    insp.add_argument("--search", type=str, default=None, help="Search controller names")
    insp.add_argument("--role", type=str, default=None, help="Filter by role (main, chat, game, watcher, hint)")
    insp.add_argument("--status", type=str, default=None, help="Filter by runtime status")
    insp.add_argument("--controller", type=str, default=None, help="Show full schema/metadata for one controller")
    insp.add_argument("--list-events", action="store_true", help="List typed and protocol events")
    insp.add_argument("--frames", action="store_true", help="Summarize captured redacted runtime frames")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    print(
        "DeprecationWarning: The 'minesweeper-sdk' CLI is deprecated and will be removed in a future release. "
        "Use 'msw-sdk' instead (e.g., 'msw-sdk info', 'msw-sdk inspect').",
        file=sys.stderr,
    )

    try:
        if args.command == "info":
            inspector = OfflineProtocolInspector(_default_protocol_root())
            summary = inspector.summary()
            out = {
                "sdk_version": __version__,
                "python_version": sys.version.split()[0],
                **summary,
            }
            _emit(out, as_json=args.json)
            return 0

        if args.command == "inspect":
            inspector = OfflineProtocolInspector(args.root)
            if args.controller:
                meta = inspector.controllers.get(args.controller)
                print(json.dumps(asdict(meta), indent=2))
                return 0
            if args.list_events:
                out = {
                    "typed_events": [asdict(e) for e in inspector.events.list_typed()],
                    "protocol_events": [asdict(e) for e in inspector.events.list_protocol()],
                }
                print(json.dumps(out, indent=2))
                return 0
            if args.frames:
                print(json.dumps(inspector.inspect_frames(), indent=2))
                return 0
            if args.list_controllers or args.search or args.role or args.status:
                items = inspector.controllers.list_all(
                    role=args.role, runtime_status=args.status, search=args.search
                )
                print(json.dumps([asdict(c) for c in items], indent=2))
                return 0
            print(json.dumps(inspector.summary(), indent=2))
            return 0

        if args.command == "auth" and args.auth_cmd == "status":
            return asyncio.run(_cmd_auth_status(args))
        if args.command == "session" and args.session_cmd == "inspect":
            return asyncio.run(_cmd_session_inspect(args))
        if args.command == "players" and args.players_cmd == "search":
            return asyncio.run(_cmd_players_search(args))
        if args.command == "player" and args.player_cmd == "profile":
            return asyncio.run(_cmd_player_profile(args))
        if args.command == "leaderboards" and args.lb_cmd == "online":
            return asyncio.run(_cmd_leaderboards_online(args))
        if args.command == "events" and args.events_cmd == "monitor":
            return asyncio.run(_cmd_events_monitor(args))
    except MinesweeperSDKError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
