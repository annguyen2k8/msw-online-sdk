"""RPC request dispatcher with schema validation, safety gating, and serialized rate limiting."""

import asyncio
import time
from typing import Any

from ..exceptions import RPCTimeoutError, UnsafeControllerError
from ..models import RPCResponse, SafetyClass
from ..schemas.validator import SchemaValidator
from ..transport.websocket import SocketIOWebSocketTransport
from ..write_policy import WritePolicyConfig, WriteRiskTier, evaluate_write_policy
from .correlation import PendingRequestTracker, RequestIdAllocator
from .registry import ControllerRegistry
from .request import build_rpc_wire_payload


class RPCDispatcher:
    """Dispatches validated WebSocket RPC calls and correlates responses."""

    def __init__(
        self,
        *,
        registry: ControllerRegistry,
        validator: SchemaValidator,
        client_version: int,
        request_timeout: float = 10.0,
        rate_limit_interval: float = 0.125,
        allow_state_changing: bool = False,
        allow_unsafe: bool = False,
        write_policy: WritePolicyConfig | None = None,
    ) -> None:
        self._registry = registry
        self._validator = validator
        self._client_version = client_version
        self._request_timeout = request_timeout
        self._rate_limit_interval = rate_limit_interval
        self._allow_state_changing = allow_state_changing
        self._allow_unsafe = allow_unsafe
        self._write_policy = write_policy

        self._allocator = RequestIdAllocator()
        self.tracker = PendingRequestTracker()
        self._last_sent_at: dict[str, float] = {}
        self._rate_locks: dict[str, asyncio.Lock] = {}

    @property
    def client_version(self) -> int:
        return self._client_version

    def set_client_version(self, version: int) -> None:
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ValueError("client_version must be a positive integer")
        self._client_version = version

    def _get_rate_lock(self, node: str) -> asyncio.Lock:
        lock = self._rate_locks.get(node)
        if lock is None:
            lock = asyncio.Lock()
            self._rate_locks[node] = lock
        return lock

    def _check_safety(self, controller: str, safety_class: SafetyClass) -> None:
        if self._allow_unsafe:
            return
        if safety_class in (SafetyClass.ADMINISTRATIVE, SafetyClass.SENSITIVE, SafetyClass.UNKNOWN):
            raise UnsafeControllerError(
                f"Controller '{controller}' is blocked (safety_class={safety_class.value})"
            )
        if safety_class == SafetyClass.STATE_CHANGING and not self._allow_state_changing:
            raise UnsafeControllerError(
                f"Controller '{controller}' is state-changing; set allow_state_changing=True to enable"
            )

    async def call(
        self,
        *,
        controller: str,
        params: Any,
        node: str,
        transport: SocketIOWebSocketTransport,
        expect_response: bool = True,
        timeout: float | None = None,
    ) -> RPCResponse | None:
        """Validate, rate-limit, send, and optionally await an RPC response."""
        meta = self._registry.get(controller)
        if self._write_policy is not None:
            decision = evaluate_write_policy(
                meta,
                self._write_policy,
                allow_state_changing=self._allow_state_changing,
                allow_unsafe=self._allow_unsafe,
            )
            if not decision.allowed:
                raise UnsafeControllerError(decision.reason)
            is_write_tier = decision.risk_tier not in (
                WriteRiskTier.READ_ONLY,
                WriteRiskTier.SIDE_EFFECT_CAUTION,
            )
            strict = bool(self._write_policy.strict_validation) if is_write_tier else False
            validated_params = self._validator.validate_request(meta, params, strict=strict)
            if is_write_tier:
                if self._write_policy.audit_hook is not None:
                    self._write_policy.audit_hook(
                        {
                            "controller": meta.controller,
                            "role": meta.role,
                            "risk_tier": decision.risk_tier.value,
                            "dry_run": decision.dry_run,
                            "param_keys": sorted(validated_params.keys()) if isinstance(validated_params, dict) else [],
                        }
                    )
                if self._write_policy.dry_run:
                    return None
        else:
            self._check_safety(controller, meta.safety_class)
            validated_params = self._validator.validate_request(meta, params)

        if meta.role != "game" and not meta.skip_rate_limit and self._rate_limit_interval > 0:
            async with self._get_rate_lock(node):
                now = time.monotonic()
                last = self._last_sent_at.get(node, 0.0)
                wait_s = self._rate_limit_interval - (now - last)
                if wait_s > 0:
                    await asyncio.sleep(wait_s)
                self._last_sent_at[node] = time.monotonic()

        if not expect_response:
            wire = build_rpc_wire_payload(controller, validated_params, 0, self._client_version)
            await transport.send_event("request", wire)
            return None

        req_id, fut = self.tracker.allocate_and_register(self._allocator, node, controller)
        wire = build_rpc_wire_payload(controller, validated_params, req_id, self._client_version)
        eff_timeout = self._request_timeout if timeout is None else timeout
        try:
            await transport.send_event("request", wire)
            return await asyncio.wait_for(fut, timeout=eff_timeout)
        except TimeoutError as exc:
            self.tracker.cancel(node, req_id)
            raise RPCTimeoutError(f"RPC '{controller}' (req_id={req_id}) timed out after {eff_timeout}s") from exc
        except BaseException:
            self.tracker.cancel(node, req_id)
            raise
