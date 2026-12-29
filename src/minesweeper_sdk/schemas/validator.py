"""Request schema validation without silent type coercion."""

import json
from typing import Any

from ..exceptions import ValidationError
from ..models import ControllerMetadata

_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


class SchemaValidator:
    """Validates RPC request payloads against ControllerMetadata."""

    def __init__(self, max_payload_bytes: int = 1_000_000) -> None:
        self._max_payload_bytes = max_payload_bytes

    def validate_request(self, meta: ControllerMetadata, payload: Any, *, strict: bool = False) -> Any:
        """Validate request payload without silently coercing invalid types."""
        if meta.request_kind == "null":
            if payload is not None:
                raise ValidationError(
                    f"Controller '{meta.controller}' expects null request payload (req=null), got {type(payload).__name__}"
                )
            return None

        if meta.request_kind == "table_query_object":
            if not isinstance(payload, dict):
                raise ValidationError(
                    f"Controller '{meta.controller}' expects dict table query payload, got {type(payload).__name__}"
                )
            if "dataType" in payload:
                val = payload["dataType"]
                if not (isinstance(val, int) and not isinstance(val, bool) and val in (1, 2, 3)):
                    raise ValidationError(
                        f"Field 'dataType' on '{meta.controller}' expected int in (1, 2, 3), got {val!r}"
                    )
            for int_field in ("limit", "offset"):
                if int_field in payload:
                    val = payload[int_field]
                    if not (isinstance(val, int) and not isinstance(val, bool) and val >= 0):
                        raise ValidationError(
                            f"Field '{int_field}' on '{meta.controller}' expected non-negative int, got {val!r}"
                        )
            if "params" in payload and not isinstance(payload["params"], dict):
                raise ValidationError(
                    f"Field 'params' on '{meta.controller}' expected dict, got {type(payload['params']).__name__}"
                )
            if "url" in payload and not isinstance(payload["url"], str):
                raise ValidationError(
                    f"Field 'url' on '{meta.controller}' expected str, got {type(payload['url']).__name__}"
                )
        elif meta.request_kind == "object":
            if not isinstance(payload, dict):
                raise ValidationError(
                    f"Controller '{meta.controller}' expects dict request payload, got {type(payload).__name__}"
                )
            if strict and meta.mapping_completeness == "complete":
                for field_name, field_spec in meta.request_fields.items():
                    if field_spec.get("nullable") is False and field_name not in payload:
                        raise ValidationError(
                            f"Missing required field '{field_name}' on '{meta.controller}'"
                        )
            for field_name, field_spec in meta.request_fields.items():
                if field_name not in payload:
                    continue
                val = payload[field_name]
                if val is None:
                    continue
                expected_type = field_spec.get("type")
                checker = _TYPE_CHECKS.get(expected_type)
                if checker is not None and not checker(val):
                    raise ValidationError(
                        f"Field '{field_name}' on '{meta.controller}' expected {expected_type}, got {type(val).__name__}"
                    )
        elif payload is not None and not isinstance(payload, (dict, list, str, int, float, bool)):
            raise ValidationError(f"Unsupported payload type for '{meta.controller}': {type(payload).__name__}")

        if payload is not None:
            try:
                encoded_len = len(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
            except (TypeError, ValueError) as exc:
                raise ValidationError(f"Payload for '{meta.controller}' is not JSON-serializable: {exc}") from exc
            if encoded_len > self._max_payload_bytes:
                raise ValidationError(
                    f"Payload for '{meta.controller}' ({encoded_len} bytes) exceeds max_payload_bytes ({self._max_payload_bytes})"
                )
        return payload
