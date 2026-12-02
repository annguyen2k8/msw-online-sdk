"""Server discovery, latency probing, selection, and failover helpers."""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import aiohttp

from .config import DEFAULT_WS_PATH
from .exceptions import ConfigError, TransportError

ServerSelectionMode = Literal["auto", "manual", "preferred"]


@dataclass(frozen=True, slots=True)
class ServerCandidate:
    """A selectable server node discovered from protocol topology."""

    node_id: str
    hostname: str
    role: str
    port: int
    country: str | None = None
    name: str | None = None
    continent: str | None = None

    @property
    def ws_url(self) -> str:
        return f"wss://{self.hostname}{DEFAULT_WS_PATH}/?EIO=4&transport=websocket"

    @property
    def ping_url(self) -> str:
        return f"https://{self.hostname}/ping"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ProbeSample:
    """Single probe measurement for a server candidate."""

    ok: bool
    latency_ms: float | None
    error: str | None = None
    stage: str = "ws_handshake"


@dataclass(frozen=True, slots=True)
class ServerProbeResult:
    """Aggregated probe result for a server candidate."""

    node_id: str
    hostname: str
    role: str
    ok: bool
    probe_kind: str = "ws_handshake"
    samples: tuple[float, ...] = ()
    median_latency_ms: float | None = None
    mean_latency_ms: float | None = None
    failure_count: int = 0
    success_count: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["samples"] = list(self.samples)
        return d


@dataclass(frozen=True, slots=True)
class ServerSelectionDecision:
    """Explainable server selection outcome."""

    selected_node: str | None
    mode: ServerSelectionMode
    reason: str
    candidates: tuple[str, ...] = ()
    probe_results: tuple[ServerProbeResult, ...] = ()
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_node": self.selected_node,
            "mode": self.mode,
            "reason": self.reason,
            "candidates": list(self.candidates),
            "probe_results": [r.to_dict() for r in self.probe_results],
            "timestamp": self.timestamp,
        }


def load_topology_nodes(protocol_root: Path) -> list[ServerCandidate]:
    """Load server candidates from protocol/websocket/topology.json."""
    path = protocol_root / "protocol" / "websocket" / "topology.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    nodes = raw.get("nodes", [])
    out: list[ServerCandidate] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        node_id = n.get("id")
        hostname = n.get("hostname")
        role = n.get("role")
        port = n.get("port")
        if not isinstance(node_id, str) or not isinstance(hostname, str) or not isinstance(role, str):
            continue
        if not isinstance(port, int):
            continue
        out.append(
            ServerCandidate(
                node_id=node_id,
                hostname=hostname,
                role=role,
                port=port,
                country=n.get("country") if isinstance(n.get("country"), str) else None,
                name=n.get("name") if isinstance(n.get("name"), str) else None,
                continent=n.get("continent") if isinstance(n.get("continent"), str) else None,
            )
        )
    return out


async def probe_http_ping(
    session: aiohttp.ClientSession,
    candidate: ServerCandidate,
    *,
    timeout: float,
) -> ProbeSample:
    start = time.perf_counter()
    try:
        async with session.get(candidate.ping_url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            body = await resp.text()
            elapsed = (time.perf_counter() - start) * 1000.0
            ok = resp.status == 200 and body.strip() == "OK"
            return ProbeSample(ok=ok, latency_ms=elapsed if ok else None, error=None if ok else f"http_{resp.status}", stage="http_ping")
    except Exception as exc:
        return ProbeSample(ok=False, latency_ms=None, error=type(exc).__name__, stage="http_ping")


async def probe_ws_handshake(
    session: aiohttp.ClientSession,
    candidate: ServerCandidate,
    *,
    timeout: float,
) -> ProbeSample:
    """Measure websocket connect + Engine.IO OPEN reception latency."""
    start = time.perf_counter()
    ws = None
    try:
        ws = await session.ws_connect(
            candidate.ws_url,
            timeout=aiohttp.ClientWSTimeout(ws_close=timeout),
            heartbeat=None,
        )
        msg = await asyncio.wait_for(ws.receive(), timeout=timeout)
        elapsed = (time.perf_counter() - start) * 1000.0
        ok = msg.type == aiohttp.WSMsgType.TEXT and isinstance(msg.data, str) and msg.data.startswith("0")
        return ProbeSample(ok=ok, latency_ms=elapsed if ok else None, error=None if ok else f"ws_{msg.type}", stage="ws_handshake")
    except Exception as exc:
        return ProbeSample(ok=False, latency_ms=None, error=type(exc).__name__, stage="ws_handshake")
    finally:
        if ws is not None and not ws.closed:
            try:
                await ws.close()
            except Exception:
                pass


async def probe_candidate(
    session: aiohttp.ClientSession,
    candidate: ServerCandidate,
    *,
    samples: int,
    timeout: float,
    probe: Literal["http_ping", "ws_handshake"] = "ws_handshake",
) -> ServerProbeResult:
    latencies: list[float] = []
    failures = 0
    errors: list[str] = []
    probe_fn = probe_ws_handshake if probe == "ws_handshake" else probe_http_ping
    for _ in range(max(1, samples)):
        sample = await probe_fn(session, candidate, timeout=timeout)
        if sample.ok and sample.latency_ms is not None:
            latencies.append(sample.latency_ms)
        else:
            failures += 1
            if sample.error:
                errors.append(sample.error)
    ok = len(latencies) > 0
    median = statistics.median(latencies) if latencies else None
    mean = statistics.fmean(latencies) if latencies else None
    return ServerProbeResult(
        node_id=candidate.node_id,
        hostname=candidate.hostname,
        role=candidate.role,
        ok=ok,
        probe_kind=probe,
        samples=tuple(latencies),
        median_latency_ms=median,
        mean_latency_ms=mean,
        failure_count=failures,
        success_count=len(latencies),
        error=",".join(dict.fromkeys(errors)) if errors else None,
    )


class ServerSelector:
    """Discovers and probes server candidates, selecting the best node by policy."""

    def __init__(
        self,
        *,
        protocol_root: Path,
        mode: ServerSelectionMode = "auto",
        preferred_server: str | None = None,
        probe_count: int = 2,
        probe_timeout: float = 3.0,
        probe_kind: Literal["http_ping", "ws_handshake"] = "ws_handshake",
        failure_threshold: int = 2,
        switch_margin_ms: float = 75.0,
        cooldown_seconds: float = 30.0,
        max_failovers: int = 3,
    ) -> None:
        self.mode = mode
        self.preferred_server = preferred_server
        self.probe_count = max(1, probe_count)
        self.probe_timeout = probe_timeout
        self.probe_kind = probe_kind
        self.failure_threshold = max(1, failure_threshold)
        self.switch_margin_ms = max(0.0, switch_margin_ms)
        self.cooldown_seconds = max(0.0, cooldown_seconds)
        self.max_failovers = max(0, max_failovers)
        self._protocol_root = protocol_root
        self._nodes = load_topology_nodes(protocol_root)
        self._last_switch_at: dict[str, float] = {}
        self._failure_counts: dict[str, int] = {}
        self._failover_counts: dict[str, int] = {}

    @property
    def nodes(self) -> tuple[ServerCandidate, ...]:
        return tuple(self._nodes)

    def candidates_for_role(self, role: str) -> list[ServerCandidate]:
        return [n for n in self._nodes if n.role == role]

    def get_candidate(self, node_id: str) -> ServerCandidate | None:
        for n in self._nodes:
            if n.node_id == node_id:
                return n
        return None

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

    async def probe_role(
        self,
        session: aiohttp.ClientSession,
        role: str,
        *,
        limit: int | None = None,
    ) -> list[ServerProbeResult]:
        candidates = self.candidates_for_role(role)
        if limit is not None:
            candidates = candidates[: max(0, limit)]
        results = await asyncio.gather(
            *[
                probe_candidate(
                    session,
                    c,
                    samples=self.probe_count,
                    timeout=self.probe_timeout,
                    probe=self.probe_kind,
                )
                for c in candidates
            ]
        )
        return list(results)

    def select_from_probes(
        self,
        role: str,
        probes: list[ServerProbeResult],
        *,
        current_node: str | None = None,
    ) -> ServerSelectionDecision:
        candidates = tuple(p.node_id for p in probes)
        if self.mode == "manual":
            return ServerSelectionDecision(None, self.mode, "manual mode: caller must specify node", candidates, tuple(probes))

        # Preferred mode: try preferred first if healthy, else fall back to auto
        if self.preferred_server:
            pref = next((p for p in probes if p.node_id == self.preferred_server and p.ok), None)
            if pref is not None:
                return ServerSelectionDecision(pref.node_id, self.mode, f"preferred server {pref.node_id} healthy", candidates, tuple(probes))
            if self.mode == "preferred":
                # fall through to auto but note preference miss
                pass

        healthy = [p for p in probes if p.ok and p.median_latency_ms is not None]
        if not healthy:
            return ServerSelectionDecision(None, self.mode, "no healthy candidates", candidates, tuple(probes))

        healthy.sort(key=lambda p: (p.median_latency_ms if p.median_latency_ms is not None else float("inf"), p.failure_count))
        best = healthy[0]

        # Hysteresis: keep current if it's healthy and close enough
        if current_node and current_node != best.node_id:
            cur = next((p for p in healthy if p.node_id == current_node), None)
            if cur is not None and cur.median_latency_ms is not None and best.median_latency_ms is not None:
                if cur.median_latency_ms <= best.median_latency_ms + self.switch_margin_ms:
                    return ServerSelectionDecision(
                        current_node,
                        self.mode,
                        f"keeping {current_node}: within hysteresis margin ({self.switch_margin_ms}ms)",
                        candidates,
                        tuple(probes),
                    )
            if not self.can_switch(role):
                if cur is not None:
                    return ServerSelectionDecision(current_node, self.mode, "cooldown active; keeping current node", candidates, tuple(probes))

        reason = f"selected {best.node_id} median={best.median_latency_ms:.1f}ms"
        if self.mode == "preferred" and self.preferred_server and best.node_id != self.preferred_server:
            reason = f"preferred {self.preferred_server} unavailable; {reason}"
        return ServerSelectionDecision(best.node_id, self.mode, reason, candidates, tuple(probes))

    async def select_best(
        self,
        session: aiohttp.ClientSession,
        role: str,
        *,
        current_node: str | None = None,
        limit: int | None = None,
    ) -> ServerSelectionDecision:
        candidates = self.candidates_for_role(role)
        if not candidates:
            return ServerSelectionDecision(None, self.mode, f"no candidates discovered for role '{role}'", (), ())
        probes = await self.probe_role(session, role, limit=limit)
        return self.select_from_probes(role, probes, current_node=current_node)
