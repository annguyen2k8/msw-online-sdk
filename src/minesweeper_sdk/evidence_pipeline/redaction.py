"""Redaction utilities for user-supplied runtime profile fixtures.

This module redacts sensitive field values by key/path rules before a fixture is
saved as evidence. It is intentionally conservative and key-based; it cannot
guarantee removal of all sensitive data. Users must review redacted output
before sharing.
"""

import re
from copy import deepcopy
from typing import Any

from .models import RedactionSummary

REDACTED_VALUE = "<REDACTED>"

# Keys are matched case-insensitively after normalization.
DEFAULT_SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "session",
        "sessionid",
        "session_id",
        "sessiontoken",
        "session_token",
        "ticket",
        "accesstoken",
        "access_token",
        "refreshtoken",
        "refresh_token",
        "token",
        "authorization",
        "cookie",
        "set-cookie",
        "password",
        "passwd",
        "secret",
        "otp",
        "2fa",
        "twofactor",
        "two_factor",
        "email",
        "phone",
        "phone_number",
        "phonenumber",
        "ip",
        "ip_address",
        "ipaddress",
        "deviceid",
        "device_id",
        "fingerprint",
        "csrf",
        "xsrf",
        "bearer",
        "auth",
        "credential",
        "credentials",
    }
)

# Value-level patterns are best-effort only and intentionally narrow to avoid
# mutating non-sensitive gameplay/profile data.
_SENSITIVE_VALUE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("jwt_like", re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")),
    ("bearer_like", re.compile(r"(?i)^bearer\s+\S+")),
)


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", key.lower())


def _is_sensitive_key(key: str, sensitive_keys: frozenset[str]) -> bool:
    norm = _normalize_key(key)
    if not norm:
        return False
    if norm in sensitive_keys:
        return True
    # Conservative suffix/prefix matches for common credential forms.
    for candidate in sensitive_keys:
        if norm.endswith(candidate) and candidate in {"token", "secret", "password", "sessionid", "ticket"}:
            return True
    return False


def _looks_sensitive_value(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v:
        return None
    for name, pattern in _SENSITIVE_VALUE_PATTERNS:
        if pattern.search(v):
            return name
    return None


def _redact_sensitive_value(
    value: Any,
    *,
    path: str = "",
    redacted_paths: list[str] | None = None,
    rule_names: set[str] | None = None,
) -> Any:
    """Redact a sensitive-key value while preserving container shape for nested secrets."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            child = f"{path}.{k}" if path else str(k)
            if redacted_paths is not None:
                redacted_paths.append(child)
            if rule_names is not None:
                rule_names.add("sensitive_key_nested")
            out[k] = _redact_sensitive_value(v, path=child, redacted_paths=redacted_paths, rule_names=rule_names)
        return out
    if isinstance(value, list):
        items = []
        for idx, v in enumerate(value):
            child = f"{path}[{idx}]"
            if redacted_paths is not None:
                redacted_paths.append(child)
            if rule_names is not None:
                rule_names.add("sensitive_key_nested")
            items.append(_redact_sensitive_value(v, path=child, redacted_paths=redacted_paths, rule_names=rule_names))
        return items
    if isinstance(value, tuple):
        items = []
        for idx, v in enumerate(value):
            child = f"{path}[{idx}]"
            if redacted_paths is not None:
                redacted_paths.append(child)
            if rule_names is not None:
                rule_names.add("sensitive_key_nested")
            items.append(_redact_sensitive_value(v, path=child, redacted_paths=redacted_paths, rule_names=rule_names))
        return items
    return REDACTED_VALUE


def _safe_copy_leaf(value: Any, *, path: str, redacted_paths: list[str], rule_names: set[str]) -> Any:
    # JSON scalars are immutable.
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    try:
        return deepcopy(value)
    except Exception:
        redacted_paths.append(path or "<root>")
        rule_names.add("unsafe_value_copy")
        return REDACTED_VALUE


def _redact(
    value: Any,
    *,
    path: str,
    sensitive_keys: frozenset[str],
    redact_value_patterns: bool,
    redacted_paths: list[str],
    rule_names: set[str],
) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            child_path = f"{path}.{key_str}" if path else key_str
            if _is_sensitive_key(key_str, sensitive_keys):
                # mark the sensitive key path itself and redact descendants/leaf.
                redacted_paths.append(child_path)
                rule_names.add("sensitive_key")
                out[k] = _redact_sensitive_value(v, path=child_path, redacted_paths=redacted_paths, rule_names=rule_names)
                continue
            out[k] = _redact(
                v,
                path=child_path,
                sensitive_keys=sensitive_keys,
                redact_value_patterns=redact_value_patterns,
                redacted_paths=redacted_paths,
                rule_names=rule_names,
            )
        return out
    if isinstance(value, list):
        return [
            _redact(
                item,
                path=f"{path}[{idx}]",
                sensitive_keys=sensitive_keys,
                redact_value_patterns=redact_value_patterns,
                redacted_paths=redacted_paths,
                rule_names=rule_names,
            )
            for idx, item in enumerate(value)
        ]
    if isinstance(value, tuple):
        return [
            _redact(
                item,
                path=f"{path}[{idx}]",
                sensitive_keys=sensitive_keys,
                redact_value_patterns=redact_value_patterns,
                redacted_paths=redacted_paths,
                rule_names=rule_names,
            )
            for idx, item in enumerate(value)
        ]
    if redact_value_patterns:
        pattern_name = _looks_sensitive_value(value)
        if pattern_name is not None:
            redacted_paths.append(path or "<root>")
            rule_names.add(f"value_pattern:{pattern_name}")
            return REDACTED_VALUE
    return _safe_copy_leaf(value, path=path, redacted_paths=redacted_paths, rule_names=rule_names)


def redact_sensitive_data(
    payload: Any,
    *,
    sensitive_keys: frozenset[str] | set[str] | None = None,
    redact_value_patterns: bool = False,
) -> tuple[Any, RedactionSummary]:
    """Return a redacted deep copy and a summary without original sensitive values.

    Args:
        payload: JSON-compatible data structure to redact.
        sensitive_keys: Optional key set override/extension. Matching is case-insensitive.
        redact_value_patterns: Enable narrow value-pattern redaction (best-effort only).

    Notes:
        - This is key-based and cannot guarantee removal of all sensitive data.
        - The original payload is never mutated.
        - If a value cannot be safely copied, fail-closed redaction is applied.
    """
    keys = DEFAULT_SENSITIVE_KEYS if sensitive_keys is None else frozenset(_normalize_key(k) for k in sensitive_keys)
    redacted_paths: list[str] = []
    rule_names: set[str] = set()
    try:
        payload_copy = deepcopy(payload)
        working = payload_copy
    except Exception:
        # Fallback: preserve structure where possible but fail-closed on unsafe leaves.
        # We do not use the original object as working data; we rebuild via _redact which
        # copies safe leaves and redacts unsafe ones.
        rule_names.add("unsafe_value_copy_root_fallback")
        working = payload

    redacted_payload = _redact(
        working,
        path="",
        sensitive_keys=keys,
        redact_value_patterns=redact_value_patterns,
        redacted_paths=redacted_paths,
        rule_names=rule_names,
    )
    notes: tuple[str, ...] = (
        "Key-based redaction is best-effort and cannot guarantee removal of all sensitive data.",
        "Review redacted output manually before sharing.",
    )
    if "unsafe_value_copy_root_fallback" in rule_names:
        notes = (*notes, "Payload could not be fully deep-copied; unsafe values were fail-closed redacted.")
    if redact_value_patterns:
        notes = (*notes, "Narrow value-pattern redaction was enabled; it may miss secrets and avoids broad mutations.")
    summary = RedactionSummary(
        redacted=bool(redacted_paths),
        redacted_field_paths=tuple(redacted_paths),
        redaction_rule_names=tuple(sorted(rule_names)),
        notes=notes,
    )
    return redacted_payload, summary
