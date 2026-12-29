"""Server discovery, selection, and endpoint resolution for Minesweeper Online.

Evidence-first redesign based on frontend build 1064 (`fe.a93`, `vt.*`, `ps.h39`,
`js.c176`, `y.g187`). Unknown/ambiguous behaviors are exposed as explicit states
and never guessed.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import random
import statistics
import time
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import aiohttp

from .config import DEFAULT_WS_PATH

ServerSelectionMode = Literal["auto", "manual", "preferred", "best"]
ProbeKind = Literal["http_ping", "ws_handshake"]
Environment = Literal["production", "development"]
CONTINENT_ORDER: tuple[str, ...] = ("EU", "AS", "NA", "SA", "AU", "AF")
BEST_SENTINEL = "_best"

# Frontend-observed ping behavior (STATIC_VERIFIED): GET /ping, timeout 6s, body "OK".
PING_TIMEOUT_SECONDS = 6.0
BEST_PROBE_STAGGER_SECONDS = 5.0
DIALOG_PROBE_STAGGER_SECONDS = 0.1


@dataclass(frozen=True, slots=True)
class GameServerNode:
    """A game-role node from fe.a93 topology."""

    node_id: str
    hostname: str
    role: str
    port: int
    name: str | None = None
    country: str | None = None
    continent: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    use_cache: bool | None = None
    distance_factor: float = 1.0
    cn_distance_factor: float | None = None
    extra_instances: tuple[str, ...] = ()
    is_extra_instance: bool = False
    parent_node_id: str | None = None
    ws_path: str = DEFAULT_WS_PATH
    environment: Environment = "production"

    @property
    def selectable(self) -> bool:
        return self.role == "game" and self.continent is not None

    @property
    def ping_url(self) -> str:
        scheme = "http" if self.environment == "development" or self.hostname.endswith(".localhost") or self.hostname.startswith("127.0.0.1") or self.hostname == "localhost" else "https"
        return f"{scheme}://{self.hostname}/ping"

    @property
    def ws_url(self) -> str:
        scheme = "ws" if self.environment == "development" or self.hostname.endswith(".localhost") or self.hostname.startswith("127.0.0.1") or self.hostname == "localhost" else "wss"
        return f"{scheme}://{self.hostname}{self.ws_path}/?EIO=4&transport=websocket"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["extra_instances"] = list(self.extra_instances)
        d["selectable"] = self.selectable
        return d


@dataclass(frozen=True, slots=True)
class RoleEndpoint:
    """Resolved endpoint for a non-game or explicit game role connection."""

    role: str
    node_id: str
    hostname: str
    ws_url: str
    verified: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ProbeSample:
    ok: bool
    latency_ms: float | None
    error: str | None = None
    stage: str = "http_ping"


@dataclass(frozen=True, slots=True)
class ServerProbeResult:
    """Aggregated probe result for a server node."""

    node_id: str
    hostname: str
    role: str
    ok: bool
    probe_kind: str = "http_ping"
    samples: tuple[float, ...] = ()
    median_latency_ms: float | None = None
    mean_latency_ms: float | None = None
    smoothed_latency_ms: float | None = None
    failure_count: int = 0
    success_count: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["samples"] = list(self.samples)
        return d


@dataclass(frozen=True, slots=True)
class InstanceResolution:
    """Result of resolving a selectable parent node to an actual instance."""

    requested_node_id: str
    resolved_node_id: str | None
    allowed_instances: tuple[str, ...]
    maintenance_excluded: tuple[str, ...]
    reason: str
    verified: bool

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["allowed_instances"] = list(self.allowed_instances)
        d["maintenance_excluded"] = list(self.maintenance_excluded)
        return d


@dataclass(frozen=True, slots=True)
class ServerSelectionDecision:
    """Explainable server selection outcome."""

    selected_node: str | None
    mode: ServerSelectionMode
    reason: str
    candidates: tuple[str, ...] = ()
    probe_results: tuple[ServerProbeResult, ...] = ()
    requested_server: str | None = None
    resolved_instance: str | None = None
    instance_resolution: InstanceResolution | None = None
    fallback_required: bool = False
    unknowns: tuple[str, ...] = ()
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_node": self.selected_node,
            "mode": self.mode,
            "reason": self.reason,
            "candidates": list(self.candidates),
            "probe_results": [r.to_dict() for r in self.probe_results],
            "requested_server": self.requested_server,
            "resolved_instance": self.resolved_instance,
            "instance_resolution": self.instance_resolution.to_dict() if self.instance_resolution else None,
            "fallback_required": self.fallback_required,
            "unknowns": list(self.unknowns),
            "timestamp": self.timestamp,
        }


@dataclass(frozen=True, slots=True)
class FailoverResult:
    """Compatibility result for removed automatic failover."""

    switched: bool
    from_node: str | None
    to_node: str | None
    reason: str
    decision: ServerSelectionDecision | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if self.decision is not None:
            d["decision"] = self.decision.to_dict()
        return d


# Backward-compatible alias used by v1 callers; now represents a catalog node.
@dataclass(frozen=True, slots=True)
class ServerCandidate:
    node_id: str
    hostname: str
    role: str
    port: int
    country: str | None = None
    name: str | None = None
    continent: str | None = None

    @property
    def ws_url(self) -> str:
        scheme = "ws" if self.hostname.endswith(".localhost") or self.hostname.startswith("127.0.0.1") or self.hostname == "localhost" else "wss"
        return f"{scheme}://{self.hostname}{DEFAULT_WS_PATH}/?EIO=4&transport=websocket"

    @property
    def ping_url(self) -> str:
        scheme = "http" if self.hostname.endswith(".localhost") or self.hostname.startswith("127.0.0.1") or self.hostname == "localhost" else "https"
        return f"{scheme}://{self.hostname}/ping"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _host_for_node(node_id: str, *, environment: Environment, base_domain: str) -> str:
    if environment == "development":
        # fe.g306/g307 default: localhost / {node}.localhost. Respect explicit custom base_domain.
        if base_domain in {"localhost", "127.0.0.1"}:
            return f"{node_id}.localhost"
        return f"{node_id}.{base_domain}"
    return f"{node_id}.{base_domain}"


def _ws_url_for_node(node_id: str, *, environment: Environment, base_domain: str, ws_path: str) -> str:
    host = _host_for_node(node_id, environment=environment, base_domain=base_domain)
    scheme = "wss" if environment == "production" else "ws"
    return f"{scheme}://{host}{ws_path}/?EIO=4&transport=websocket"


def _ping_url_for_node(node_id: str, *, environment: Environment, base_domain: str) -> str:
    host = _host_for_node(node_id, environment=environment, base_domain=base_domain)
    scheme = "https" if environment == "production" else "http"
    return f"{scheme}://{host}/ping"


def _load_fe_topology(protocol_root: Path) -> dict[str, dict[str, dict[str, Any]]]:
    fe_path = protocol_root / "protocol" / "websocket" / "fe_topology.json"
    if fe_path.exists():
        raw = json.loads(fe_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            # expected shape: {production:{node:{...}}, development:{...}}
            out: dict[str, dict[str, dict[str, Any]]] = {}
            for env in ("production", "development"):
                env_nodes = raw.get(env)
                if isinstance(env_nodes, dict):
                    typed: dict[str, dict[str, Any]] = {}
                    for k, v in env_nodes.items():
                        if isinstance(k, str) and isinstance(v, dict):
                            typed[k] = v
                    out[env] = typed
            if out:
                return out

    # Fallback: convert legacy topology.json node list to production-only map.
    legacy = protocol_root / "protocol" / "websocket" / "topology.json"
    if not legacy.exists():
        return {"production": {}, "development": {}}
    raw_legacy = json.loads(legacy.read_text(encoding="utf-8"))
    nodes = raw_legacy.get("nodes", []) if isinstance(raw_legacy, dict) else []
    prod: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict) or not isinstance(n.get("id"), str):
            continue
        nid = n["id"]
        prod[nid] = {
            "port": n.get("port"),
            "role": n.get("role"),
            "name": n.get("name"),
            "country": n.get("country"),
            "continent": n.get("continent"),
            "hostname": n.get("hostname"),
        }
    return {"production": prod, "development": {}}


class GameServerCatalog:
    """Selectable game-node catalog derived from fe.a93 topology."""

    def __init__(
        self,
        *,
        protocol_root: Path,
        environment: Environment = "production",
        base_domain: str = "minesweeper.online",
        ws_path: str = DEFAULT_WS_PATH,
    ) -> None:
        self.protocol_root = protocol_root
        self.environment = environment
        self.base_domain = base_domain
        self.ws_path = ws_path
        self._all_nodes = self._load_nodes()

    @property
    def all_nodes(self) -> tuple[GameServerNode, ...]:
        return tuple(self._all_nodes.values())

    @property
    def selectable_nodes(self) -> tuple[GameServerNode, ...]:
        return tuple(n for n in self._all_nodes.values() if n.selectable)

    @property
    def extra_instances(self) -> tuple[GameServerNode, ...]:
        return tuple(n for n in self._all_nodes.values() if n.role == "game" and n.continent is None)

    def get(self, node_id: str) -> GameServerNode | None:
        return self._all_nodes.get(node_id)

    def list_selectable(self, *, continent: str | None = None) -> list[GameServerNode]:
        nodes = [n for n in self._all_nodes.values() if n.selectable]
        if continent is not None:
            nodes = [n for n in nodes if n.continent == continent]
        nodes.sort(key=lambda n: (CONTINENT_ORDER.index(n.continent) if n.continent in CONTINENT_ORDER else 99, n.name or n.node_id))
        return nodes

    def list_continents(self) -> list[str]:
        seen = {n.continent for n in self._all_nodes.values() if n.selectable and n.continent}
        return [c for c in CONTINENT_ORDER if c in seen]

    def resolve_instance(
        self,
        node_id: str,
        *,
        user_id: int | None,
        maintenance_for: set[str] | None = None,
    ) -> InstanceResolution:
        node = self._all_nodes.get(node_id)
        if node is None:
            return InstanceResolution(node_id, None, (), (), f"unknown node '{node_id}'", False)
        if node.role != "game":
            return InstanceResolution(node_id, None, (), (), f"node '{node_id}' is role '{node.role}', not game", True)
        maintenance_for = maintenance_for or set()
        if node.continent is None:
            parent = self._parent_for_instance(node_id)
            if parent is None:
                return InstanceResolution(node_id, None, (), (), f"node '{node_id}' is extra instance (continent=null) with unknown parent; not independently selectable", False)
            return InstanceResolution(
                node_id,
                None,
                (),
                (),
                f"node '{node_id}' is extra instance of selectable parent '{parent.node_id}'; resolve via parent node (not independently selectable)",
                True,
            )

        pool = [node.node_id, *node.extra_instances]
        # only include known game nodes in pool; preserve order
        pool = [nid for nid in pool if (self._all_nodes.get(nid) is not None and self._all_nodes[nid].role == "game")]
        excluded = tuple(nid for nid in pool if nid in maintenance_for)
        allowed = tuple(nid for nid in pool if nid not in maintenance_for)
        if not allowed:
            return InstanceResolution(node_id, None, allowed, excluded, "all instances excluded by maintenanceFor", True)
        if user_id is None:
            return InstanceResolution(
                node_id,
                None,
                allowed,
                excluded,
                "user_id unknown; frontend resolves instance by userId%allowedInstances (UNKNOWN, not guessed)",
                False,
            )
        idx = int(user_id) % len(allowed)
        return InstanceResolution(node_id, allowed[idx], allowed, excluded, f"resolved by userId%{len(allowed)} (STATIC_VERIFIED)", True)

    def _load_nodes(self) -> dict[str, GameServerNode]:
        env_map = _load_fe_topology(self.protocol_root)
        nodes_raw = env_map.get(self.environment, {})
        # Build base nodes first
        out: dict[str, GameServerNode] = {}
        parent_by_extra: dict[str, str] = {}
        for nid, nd in nodes_raw.items():
            extra = nd.get("extraInstances")
            extra_tuple = tuple(x for x in extra if isinstance(x, str)) if isinstance(extra, list) else ()
            for ex in extra_tuple:
                parent_by_extra.setdefault(ex, nid)

        for nid, nd in nodes_raw.items():
            raw_role = nd.get("role")
            role: str = raw_role if isinstance(raw_role, str) else "unknown"
            raw_port = nd.get("port")
            port: int = raw_port if isinstance(raw_port, int) and not isinstance(raw_port, bool) else 443
            raw_hostname = nd.get("hostname")
            hostname: str = (
                raw_hostname
                if isinstance(raw_hostname, str)
                else _host_for_node(nid, environment=self.environment, base_domain=self.base_domain)
            )
            ll = nd.get("ll")
            lat = (
                float(ll[0])
                if isinstance(ll, list)
                and len(ll) == 2
                and isinstance(ll[0], (int, float))
                and not isinstance(ll[0], bool)
                else None
            )
            lon = (
                float(ll[1])
                if isinstance(ll, list)
                and len(ll) == 2
                and isinstance(ll[1], (int, float))
                and not isinstance(ll[1], bool)
                else None
            )
            extra = nd.get("extraInstances")
            extra_tuple = tuple(x for x in extra if isinstance(x, str)) if isinstance(extra, list) else ()
            out[nid] = GameServerNode(
                node_id=nid,
                hostname=hostname,
                role=role,
                port=port,
                name=nd.get("name") if isinstance(nd.get("name"), str) else None,
                country=nd.get("country") if isinstance(nd.get("country"), str) else None,
                continent=nd.get("continent") if isinstance(nd.get("continent"), str) else None,
                latitude=lat,
                longitude=lon,
                use_cache=nd.get("useCache") if isinstance(nd.get("useCache"), bool) else None,
                distance_factor=(
                    float(nd.get("distanceFactor", 1.0))
                    if isinstance(nd.get("distanceFactor"), (int, float))
                    and not isinstance(nd.get("distanceFactor"), bool)
                    else 1.0
                ),
                cn_distance_factor=(
                    float(nd["cnDistanceFactor"])
                    if isinstance(nd.get("cnDistanceFactor"), (int, float))
                    and not isinstance(nd.get("cnDistanceFactor"), bool)
                    else None
                ),
                extra_instances=extra_tuple,
                is_extra_instance=nid in parent_by_extra or (role == "game" and nd.get("continent") is None and nid in parent_by_extra),
                parent_node_id=parent_by_extra.get(nid),
                ws_path=self.ws_path,
                environment=self.environment,
            )
        # Mark extra instances by parent reference even if continent missing in malformed data.
        for nid, parent in parent_by_extra.items():
            node = out.get(nid)
            if node is not None and not node.is_extra_instance:
                out[nid] = GameServerNode(**{**asdict(node), "extra_instances": tuple(node.extra_instances), "is_extra_instance": True, "parent_node_id": parent})
        return out

    def to_legacy_candidates(self, *, role: str | None = None) -> list[ServerCandidate]:
        nodes = list(self._all_nodes.values())
        if role is not None:
            nodes = [n for n in nodes if n.role == role]
        return [ServerCandidate(n.node_id, n.hostname, n.role, n.port, n.country, n.name, n.continent) for n in nodes]

    def _parent_for_instance(self, node_id: str) -> GameServerNode | None:
        node = self._all_nodes.get(node_id)
        if node is None:
            return None
        if node.selectable:
            return node
        if node.parent_node_id:
            return self._all_nodes.get(node.parent_node_id)
        for p in self.selectable_nodes:
            if node_id in p.extra_instances:
                return p
        return None


class RoleEndpointResolver:
    """Resolve role endpoints separately from user-facing game server selection."""

    def __init__(
        self,
        *,
        catalog: GameServerCatalog,
        environment: Environment = "production",
        base_domain: str = "minesweeper.online",
        ws_path: str = DEFAULT_WS_PATH,
    ) -> None:
        self.catalog = catalog
        self.environment = environment
        self.base_domain = base_domain
        self.ws_path = ws_path

    def resolve(
        self,
        role: str,
        *,
        user_id: int | None = None,
        selected_game_node: str | None = None,
    ) -> RoleEndpoint:
        role = role.lower()
        if role == "main":
            if user_id is None:
                return self._unknown(role, "main1", "main endpoint depends on userId%10; user_id unavailable")
            node = "main1" if self.environment == "development" else f"main{1 + (int(user_id) % 10)}"
            return self._verified(role, node, "fe.g302(userId)")
        if role == "hint":
            if user_id is None:
                return self._unknown(role, "hint1", "hint endpoint depends on userId%4; user_id unavailable")
            node = "hint1" if self.environment == "development" else f"hint{1 + (int(user_id) % 4)}"
            return self._verified(role, node, "fe.g304(userId)")
        if role == "chat":
            return self._verified(role, "chat1", "y.g187(chat)->chat1")
        if role == "watcher":
            return self._verified(role, "watcher1", "y.g187(watcher)->watcher1")
        if role == "assist":
            # fe.g303 exists but runtime caller mapping was not fully traced in evidence report.
            if self.environment == "development":
                return self._verified(role, "assist1", "fe.g303 development")
            if user_id is None:
                return self._unknown(role, "assist1", "assist shard uses random/user-based selection in fe.g303; runtime mapping UNKNOWN")
            node = f"assist{1 + (int(user_id) % 10)}"
            return RoleEndpoint(role, node, self._host(node), self._ws(node), False, "fe.g303 formula exists; runtime role routing UNKNOWN")
        if role == "game":
            if not selected_game_node:
                return self._unknown(role, "", "game role requires explicit selected/resolved game node; y.g187(game) returns empty")
            node_obj = self.catalog.get(selected_game_node)
            if node_obj is None or node_obj.role != "game":
                return self._unknown(role, selected_game_node, "selected game node not found in game catalog")
            return self._verified(role, selected_game_node, "explicit selected game server node")
        return self._unknown(role, "", f"no verified endpoint mapping for role '{role}'")

    def _host(self, node_id: str) -> str:
        return _host_for_node(node_id, environment=self.environment, base_domain=self.base_domain)

    def _ws(self, node_id: str) -> str:
        return _ws_url_for_node(node_id, environment=self.environment, base_domain=self.base_domain, ws_path=self.ws_path)

    def _verified(self, role: str, node_id: str, reason: str) -> RoleEndpoint:
        return RoleEndpoint(role, node_id, self._host(node_id), self._ws(node_id), True, reason)

    def _unknown(self, role: str, node_id: str, reason: str) -> RoleEndpoint:
        host = self._host(node_id) if node_id else ""
        ws = self._ws(node_id) if node_id else ""
        return RoleEndpoint(role, node_id, host, ws, False, f"UNKNOWN: {reason}")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float, factor: float = 1.0) -> float:
    # g186 equivalent: 6371km Earth radius, haversine, multiplied by factor.
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a)) * factor


async def probe_http_ping(
    session: aiohttp.ClientSession,
    node: GameServerNode | ServerCandidate,
    *,
    timeout: float = PING_TIMEOUT_SECONDS,
) -> ProbeSample:
    start = time.perf_counter()
    url = node.ping_url
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            body = await resp.text()
            elapsed = (time.perf_counter() - start) * 1000.0
            ok = resp.status == 200 and body.strip() == "OK"
            return ProbeSample(ok=ok, latency_ms=elapsed if ok else None, error=None if ok else f"http_{resp.status}", stage="http_ping")
    except Exception as exc:
        return ProbeSample(ok=False, latency_ms=None, error=type(exc).__name__, stage="http_ping")


async def probe_ws_handshake(
    session: aiohttp.ClientSession,
    node: GameServerNode | ServerCandidate,
    *,
    timeout: float = PING_TIMEOUT_SECONDS,
) -> ProbeSample:
    start = time.perf_counter()
    ws = None
    url = node.ws_url
    try:
        ws = await session.ws_connect(url, timeout=aiohttp.ClientWSTimeout(ws_close=timeout), heartbeat=None)
        msg = await asyncio.wait_for(ws.receive(), timeout=timeout)
        elapsed = (time.perf_counter() - start) * 1000.0
        ok = msg.type == aiohttp.WSMsgType.TEXT and isinstance(msg.data, str) and msg.data.startswith("0")
        return ProbeSample(ok=ok, latency_ms=elapsed if ok else None, error=None if ok else f"ws_{msg.type}", stage="ws_handshake")
    except Exception as exc:
        return ProbeSample(ok=False, latency_ms=None, error=type(exc).__name__, stage="ws_handshake")
    finally:
        if ws is not None and not ws.closed:
            with suppress(Exception):
                await ws.close()


async def probe_node(
    session: aiohttp.ClientSession,
    node: GameServerNode | ServerCandidate,
    *,
    samples: int = 1,
    timeout: float = PING_TIMEOUT_SECONDS,
    probe_kind: ProbeKind = "http_ping",
    previous_smoothed_ms: float | None = None,
) -> ServerProbeResult:
    latencies: list[float] = []
    failures = 0
    errors: list[str] = []
    probe_fn = probe_ws_handshake if probe_kind == "ws_handshake" else probe_http_ping
    for _ in range(max(1, samples)):
        sample = await probe_fn(session, node, timeout=timeout)
        if sample.ok and sample.latency_ms is not None:
            latencies.append(sample.latency_ms)
        else:
            failures += 1
            if sample.error:
                errors.append(sample.error)
    ok = len(latencies) > 0
    median = statistics.median(latencies) if latencies else None
    mean = statistics.fmean(latencies) if latencies else None
    smoothed = median
    if smoothed is not None:
        smoothed = max(1.0, float(smoothed))
        if previous_smoothed_ms is not None and smoothed > previous_smoothed_ms:
            smoothed = round((smoothed + previous_smoothed_ms) / 2.0)
        else:
            smoothed = round(smoothed)
    return ServerProbeResult(
        node_id=node.node_id,
        hostname=node.hostname,
        role=node.role,
        ok=ok,
        probe_kind=probe_kind,
        samples=tuple(latencies),
        median_latency_ms=median,
        mean_latency_ms=mean,
        smoothed_latency_ms=smoothed,
        failure_count=failures,
        success_count=len(latencies),
        error=",".join(dict.fromkeys(errors)) if errors else None,
    )


# Compatibility wrapper
async def probe_candidate(
    session: aiohttp.ClientSession,
    candidate: ServerCandidate,
    *,
    samples: int,
    timeout: float,
    probe: ProbeKind = "http_ping",
) -> ServerProbeResult:
    return await probe_node(session, candidate, samples=samples, timeout=timeout, probe_kind=probe)


class ServerSelectionPolicy:
    """Frontend-aligned game server selection policy (best/manual/preferred)."""

    def __init__(
        self,
        *,
        catalog: GameServerCatalog,
        mode: ServerSelectionMode = "auto",
        preferred_server: str | None = None,
        probe_timeout: float = PING_TIMEOUT_SECONDS,
        probe_kind: ProbeKind = "http_ping",
        best_stagger_seconds: float = BEST_PROBE_STAGGER_SECONDS,
        dialog_stagger_seconds: float = DIALOG_PROBE_STAGGER_SECONDS,
    ) -> None:
        self.catalog = catalog
        self.mode = self._normalize_mode(mode)
        self.preferred_server = preferred_server
        self.probe_timeout = probe_timeout
        self.probe_kind = probe_kind
        self.best_stagger_seconds = best_stagger_seconds
        self.dialog_stagger_seconds = dialog_stagger_seconds
        self._latency_cache: dict[str, float] = {}

    @staticmethod
    def _normalize_mode(mode: str) -> ServerSelectionMode:
        m = (mode or "auto").lower()
        if m == "auto":
            return "best"
        if m in ("best", "manual", "preferred"):
            return m  # type: ignore[return-value]
        return "best"

    def get_cached_latency(self, node_id: str) -> float | None:
        return self._latency_cache.get(node_id)

    def record_latency(self, node_id: str, value_ms: float) -> float:
        prev = self._latency_cache.get(node_id)
        smoothed = max(1.0, float(value_ms))
        smoothed = round((smoothed + prev) / 2.0) if prev is not None and smoothed > prev else round(smoothed)
        self._latency_cache[node_id] = smoothed
        return smoothed

    def rank_best_candidates(
        self,
        *,
        user_lat: float | None,
        user_lon: float | None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
    ) -> list[GameServerNode]:
        maintenance_for = maintenance_for or set()
        if user_lat is None or user_lon is None:
            return []
        candidates: list[tuple[float, GameServerNode]] = []
        for node in self.catalog.selectable_nodes:
            if node.node_id in maintenance_for or not self.catalog.resolve_instance(node.node_id, user_id=None, maintenance_for=maintenance_for).allowed_instances:
                continue
            if node.latitude is None or node.longitude is None:
                continue
            factor = node.distance_factor
            if node.cn_distance_factor is not None and user_country in {"CN", "HK"}:
                factor = node.cn_distance_factor
            dist = haversine_km(user_lat, user_lon, node.latitude, node.longitude, factor=factor)
            candidates.append((dist, node))
        # stable-ish but preserve frontend tie randomization intent
        decorated = []
        for dist, node in candidates:
            decorated.append((dist, random.random(), node))
        decorated.sort(key=lambda t: (t[0], t[1]))
        return [n for _, _, n in decorated]

    async def probe_candidates(
        self,
        session: aiohttp.ClientSession,
        nodes: list[GameServerNode],
        *,
        stagger_seconds: float = 0.0,
    ) -> list[ServerProbeResult]:
        async def _one(idx: int, node: GameServerNode) -> ServerProbeResult:
            if stagger_seconds > 0 and idx > 0:
                await asyncio.sleep(idx * stagger_seconds)
            prev = self._latency_cache.get(node.node_id)
            res = await probe_node(session, node, samples=1, timeout=self.probe_timeout, probe_kind=self.probe_kind, previous_smoothed_ms=prev)
            if res.ok and res.smoothed_latency_ms is not None:
                self._latency_cache[node.node_id] = res.smoothed_latency_ms
            return res

        # Run concurrently; each task applies its own stagger delay for frontend-like behavior.
        tasks = [asyncio.create_task(_one(i, n)) for i, n in enumerate(nodes)]
        return list(await asyncio.gather(*tasks))

    async def select_best(
        self,
        session: aiohttp.ClientSession,
        *,
        user_id: int | None,
        user_lat: float | None = None,
        user_lon: float | None = None,
        user_country: str | None = None,
        maintenance_for: set[str] | None = None,
        current_node: str | None = None,
    ) -> ServerSelectionDecision:
        maintenance_for = maintenance_for or set()
        if user_id is None:
            return ServerSelectionDecision(
                selected_node=None,
                mode="best",
                reason="user_id unavailable; frontend resolves instance via userId%allowedInstances (UNKNOWN, not guessed)",
                requested_server=BEST_SENTINEL,
                fallback_required=True,
                unknowns=("instance resolution requires authenticated user_id",),
            )
        ranked = self.rank_best_candidates(
            user_lat=user_lat, user_lon=user_lon, user_country=user_country, maintenance_for=maintenance_for
        )
        if not ranked:
            return ServerSelectionDecision(
                selected_node=None,
                mode="best",
                reason="no best candidates: geolocation unavailable or no selectable game nodes",
                candidates=(),
                requested_server=BEST_SENTINEL,
                fallback_required=True,
                unknowns=("geolocation source (u.g167/u.g168) is backend-provided; SDK must be given coordinates",),
            )

        # Frontend behavior: stagger probes by 5s; first success wins, later probes no-op after r206 set.
        winner: ServerProbeResult | None = None
        winner_lock = asyncio.Lock()
        probe_results: list[ServerProbeResult] = []

        async def probe_one(idx: int, node: GameServerNode) -> None:
            nonlocal winner
            if idx > 0:
                await asyncio.sleep(idx * self.best_stagger_seconds)
            async with winner_lock:
                if winner is not None:
                    return
            inst = self.catalog.resolve_instance(node.node_id, user_id=user_id, maintenance_for=maintenance_for)
            target_id = inst.resolved_node_id or node.node_id
            target = self.catalog.get(target_id) or node
            prev = self._latency_cache.get(target.node_id)
            res = await probe_node(session, target, samples=1, timeout=self.probe_timeout, probe_kind=self.probe_kind, previous_smoothed_ms=prev)
            if res.ok and res.smoothed_latency_ms is not None:
                self._latency_cache[res.node_id] = res.smoothed_latency_ms
            async with winner_lock:
                probe_results.append(res)
                if winner is None and res.ok:
                    winner = res

        tasks = [asyncio.create_task(probe_one(i, n)) for i, n in enumerate(ranked)]
        # Wait until first success or all done.
        pending = set(tasks)
        while pending and winner is None:
            _done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            # loop continues; winner may be set
            if winner is not None:
                break
            if not pending:
                break
        # Cancel remaining probes once winner found (we already have decision; frontend would no-op on callbacks).
        if winner is not None:
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        else:
            await asyncio.gather(*tasks, return_exceptions=True)

        candidate_ids = tuple(n.node_id for n in ranked)
        if winner is not None:
            # winner is actual instance; map to selectable parent for reporting
            parent = self._parent_for_instance(winner.node_id)
            inst = self.catalog.resolve_instance(parent.node_id, user_id=user_id, maintenance_for=maintenance_for) if parent else None
            return ServerSelectionDecision(
                selected_node=parent.node_id if parent else winner.node_id,
                mode="best",
                reason=f"best: first successful /ping probe selected {winner.node_id}",
                candidates=candidate_ids,
                probe_results=tuple(sorted(probe_results, key=lambda r: r.node_id)),
                requested_server=BEST_SENTINEL,
                resolved_instance=winner.node_id,
                instance_resolution=inst,
                fallback_required=False,
            )

        return ServerSelectionDecision(
            selected_node=None,
            mode="best",
            reason="best: no successful /ping probes; frontend behavior on all-failed is UNKNOWN, explicit fallback required",
            candidates=candidate_ids,
            probe_results=tuple(sorted(probe_results, key=lambda r: r.node_id)),
            requested_server=BEST_SENTINEL,
            fallback_required=True,
            unknowns=("all _best probes failed: frontend stagger loop has no explicit final fallback branch in observed code",),
        )

    def _parent_for_instance(self, node_id: str) -> GameServerNode | None:
        node = self.catalog.get(node_id)
        if node is None:
            return None
        if node.selectable:
            return node
        if node.parent_node_id:
            return self.catalog.get(node.parent_node_id)
        # search parent by extraInstances
        for p in self.catalog.selectable_nodes:
            if node_id in p.extra_instances:
                return p
        return None

    async def select_manual_or_preferred(
        self,
        session: aiohttp.ClientSession,
        *,
        user_id: int | None,
        requested_server: str,
        maintenance_for: set[str] | None = None,
    ) -> ServerSelectionDecision:
        maintenance_for = maintenance_for or set()
        if requested_server == BEST_SENTINEL:
            return ServerSelectionDecision(
                selected_node=None,
                mode=self.mode,
                reason="manual/preferred selection received _best; use mode='best' or pass coordinates to select_best()",
                requested_server=requested_server,
                fallback_required=True,
                unknowns=("best selection requires geolocation coordinates",),
            )

        node = self.catalog.get(requested_server)
        if node is None:
            return ServerSelectionDecision(
                selected_node=None,
                mode=self.mode,
                reason=f"requested server '{requested_server}' not found in game catalog",
                requested_server=requested_server,
                fallback_required=True,
            )
        if node.role != "game":
            return ServerSelectionDecision(
                selected_node=None,
                mode=self.mode,
                reason=f"requested server '{requested_server}' is not a game node (role={node.role})",
                requested_server=requested_server,
                fallback_required=True,
            )
        if node.continent is None:
            parent = self._parent_for_instance(requested_server)
            if parent is None:
                return ServerSelectionDecision(
                    selected_node=None,
                    mode=self.mode,
                    reason=f"requested node '{requested_server}' is an extra instance (continent=null) with no known parent",
                    requested_server=requested_server,
                    fallback_required=True,
                )
            node = parent
        # continent-null extra instances are not independently selectable; resolve via parent above.

        inst = self.catalog.resolve_instance(node.node_id, user_id=user_id, maintenance_for=maintenance_for)
        if inst.resolved_node_id is None:
            return ServerSelectionDecision(
                selected_node=None,
                mode=self.mode,
                reason=f"cannot resolve instance for '{node.node_id}': {inst.reason}",
                requested_server=requested_server,
                instance_resolution=inst,
                fallback_required=True,
                unknowns=() if inst.verified else ("instance resolution requires authenticated user_id",),
            )
        target = self.catalog.get(inst.resolved_node_id)
        if target is None:
            return ServerSelectionDecision(
                selected_node=None,
                mode=self.mode,
                reason=f"resolved instance '{inst.resolved_node_id}' not found in catalog",
                requested_server=requested_server,
                instance_resolution=inst,
                fallback_required=True,
            )
        prev = self._latency_cache.get(target.node_id)
        res = await probe_node(session, target, samples=1, timeout=self.probe_timeout, probe_kind=self.probe_kind, previous_smoothed_ms=prev)
        if res.ok and res.smoothed_latency_ms is not None:
            self._latency_cache[res.node_id] = res.smoothed_latency_ms
        if res.ok:
            return ServerSelectionDecision(
                selected_node=node.node_id,
                mode=self.mode,
                reason=f"probe success for resolved instance {res.node_id}",
                candidates=(node.node_id,),
                probe_results=(res,),
                requested_server=requested_server,
                resolved_instance=res.node_id,
                instance_resolution=inst,
                fallback_required=False,
            )
        return ServerSelectionDecision(
            selected_node=None,
            mode=self.mode,
            reason=f"probe failed for resolved instance {res.node_id}: {res.error}",
            candidates=(node.node_id,),
            probe_results=(res,),
            requested_server=requested_server,
            resolved_instance=res.node_id,
            instance_resolution=inst,
            fallback_required=True,
            unknowns=("manual/preferred explicit selection fallback behavior: frontend opens dialog on probe error; SDK returns fallback_required=True",),
        )


class ServerPreferenceStore:
    """Persist server selection preference without touching session secrets."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (Path.home() / ".config" / "minesweeper-sdk" / "server_preference.json")

    def load(self) -> str:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return BEST_SENTINEL
        except Exception:
            return BEST_SENTINEL
        value = raw.get("server") if isinstance(raw, dict) else None
        if not isinstance(value, str) or not value:
            return BEST_SENTINEL
        return value

    def save(self, server: str) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"server": server, "updated_at": time.time()}
        tmp = self.path.with_name(self.path.name + ".tmp")
        data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            with suppress(Exception):
                os.chmod(self.path, 0o600)
        finally:
            try:
                if tmp.exists():
                    tmp.unlink()
            except Exception:
                pass
        return self.path


class ServerSelector:
    """Backward-compatible wrapper over GameServerCatalog + ServerSelectionPolicy.

    This is a compatibility facade, not a second selection implementation.
    Game selection uses ServerSelectionPolicy; role endpoint resolution is separate.
    """

    def __init__(
        self,
        *,
        protocol_root: Path,
        mode: ServerSelectionMode = "auto",
        preferred_server: str | None = None,
        probe_count: int = 1,
        probe_timeout: float = PING_TIMEOUT_SECONDS,
        probe_kind: ProbeKind = "http_ping",
        failure_threshold: int = 1,
        switch_margin_ms: float = 0.0,
        cooldown_seconds: float = 0.0,
        max_failovers: int = 0,
        environment: Environment = "production",
        base_domain: str = "minesweeper.online",
    ) -> None:
        self.catalog = GameServerCatalog(protocol_root=protocol_root, environment=environment, base_domain=base_domain)
        self.policy = ServerSelectionPolicy(
            catalog=self.catalog,
            mode=mode,
            preferred_server=preferred_server,
            probe_timeout=probe_timeout,
            probe_kind=probe_kind,
        )
        self.mode = self.policy.mode
        self.preferred_server = preferred_server
        self.probe_count = max(1, probe_count)
        self.probe_timeout = probe_timeout
        self.probe_kind = probe_kind
        # v1 failover fields retained as inert metadata for compatibility.
        self.failure_threshold = max(1, failure_threshold)
        self.switch_margin_ms = max(0.0, switch_margin_ms)
        self.cooldown_seconds = max(0.0, cooldown_seconds)
        self.max_failovers = max(0, max_failovers)
        self._failure_counts: dict[str, int] = {}
        self._last_switch_at: dict[str, float] = {}
        self._failover_counts: dict[str, int] = {}

    @property
    def nodes(self) -> tuple[ServerCandidate, ...]:
        return tuple(self.catalog.to_legacy_candidates())

    def candidates_for_role(self, role: str) -> list[ServerCandidate]:
        return self.catalog.to_legacy_candidates(role=role)

    def get_candidate(self, node_id: str) -> ServerCandidate | None:
        n = self.catalog.get(node_id)
        if n is None:
            return None
        return ServerCandidate(n.node_id, n.hostname, n.role, n.port, n.country, n.name, n.continent)

    # v1 failover counters kept for compatibility but automatic failover is disabled.
    def mark_failure(self, node_id: str) -> int:
        self._failure_counts[node_id] = self._failure_counts.get(node_id, 0) + 1
        return self._failure_counts[node_id]

    def clear_failure(self, node_id: str) -> None:
        self._failure_counts.pop(node_id, None)

    def should_failover(self, node_id: str) -> bool:
        return self._failure_counts.get(node_id, 0) >= self.failure_threshold

    def can_switch(self, role: str, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        last = self._last_switch_at.get(role)
        return last is None or (ts - last) >= self.cooldown_seconds

    def note_switch(self, role: str, now: float | None = None) -> None:
        self._last_switch_at[role] = time.monotonic() if now is None else now
        self._failover_counts[role] = self._failover_counts.get(role, 0) + 1

    def failover_count(self, role: str) -> int:
        return self._failover_counts.get(role, 0)

    def can_failover(self, role: str) -> bool:
        return self.failover_count(role) < self.max_failovers

    async def probe_role(self, session: aiohttp.ClientSession, role: str, *, limit: int | None = None) -> list[ServerProbeResult]:
        nodes = [n for n in self.catalog.all_nodes if n.role == role]
        if role == "game":
            nodes = self.catalog.list_selectable()
        if limit is not None:
            nodes = nodes[: max(0, limit)]
        return await self.policy.probe_candidates(session, nodes, stagger_seconds=0.0)

    def select_from_probes(self, role: str, probes: list[ServerProbeResult], *, current_node: str | None = None) -> ServerSelectionDecision:
        candidates = tuple(p.node_id for p in probes)
        mode = self.policy.mode
        if mode == "manual":
            return ServerSelectionDecision(None, mode, "manual mode: caller must specify node", candidates, tuple(probes), requested_server=current_node)
        preferred = self.preferred_server
        if preferred:
            pref = next((p for p in probes if p.node_id == preferred and p.ok), None)
            if pref is not None:
                return ServerSelectionDecision(pref.node_id, mode, f"preferred server {pref.node_id} healthy", candidates, tuple(probes), requested_server=preferred, resolved_instance=pref.node_id)
        healthy = [p for p in probes if p.ok and p.median_latency_ms is not None]
        if not healthy:
            return ServerSelectionDecision(None, mode, "no healthy candidates", candidates, tuple(probes), requested_server=current_node, fallback_required=True)
        healthy.sort(key=lambda p: (p.median_latency_ms if p.median_latency_ms is not None else float("inf"), p.failure_count))
        best = healthy[0]
        if current_node and current_node != best.node_id:
            cur = next((p for p in healthy if p.node_id == current_node), None)
            if (
                cur is not None
                and cur.median_latency_ms is not None
                and best.median_latency_ms is not None
                and cur.median_latency_ms <= best.median_latency_ms + self.switch_margin_ms
            ):
                    return ServerSelectionDecision(current_node, mode, f"keeping {current_node}: within hysteresis margin ({self.switch_margin_ms}ms)", candidates, tuple(probes), requested_server=current_node, resolved_instance=current_node)
        reason = f"selected {best.node_id} median={best.median_latency_ms:.1f}ms"
        if mode == "preferred" and preferred and best.node_id != preferred:
            reason = f"preferred {preferred} unavailable; {reason}"
        return ServerSelectionDecision(best.node_id, mode, reason, candidates, tuple(probes), requested_server=current_node, resolved_instance=best.node_id)

    async def select_best(self, session: aiohttp.ClientSession, role: str, *, current_node: str | None = None, limit: int | None = None) -> ServerSelectionDecision:
        probes = await self.probe_role(session, role, limit=limit)
        if not probes:
            return ServerSelectionDecision(None, self.policy.mode, f"no candidates discovered for role '{role}'", (), (), requested_server=current_node, fallback_required=True)
        return self.select_from_probes(role, probes, current_node=current_node)


def load_topology_nodes(protocol_root: Path) -> list[ServerCandidate]:
    """Legacy helper: load all nodes from topology (all roles)."""
    catalog = GameServerCatalog(protocol_root=protocol_root)
    return catalog.to_legacy_candidates()
