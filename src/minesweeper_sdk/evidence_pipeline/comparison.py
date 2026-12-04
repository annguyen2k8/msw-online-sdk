"""Compare imported fixtures against existing decoder/schema surfaces.

M16 integrates with M14/M15 decoder functions when present. The comparison is
observational only: it never mutates fixture payloads and never upgrades a
fixture to runtime_verified.
"""

from typing import Any, Callable

from .models import ValidationIssue

_DECODER_NAMES = (
    "decode_equipment_item_type",
    "resolve_equipment_item_type",
    "is_probably_encoded_equipment_item_type",
    "classify_inventory_item_id",
)


def discover_decoders() -> dict[str, Callable[..., Any]]:
    """Discover M14/M15 decoder functions from the SDK (read-only)."""
    found: dict[str, Callable[..., Any]] = {}
    # Primary location in main repo.
    try:
        from .. import equipment_codec as _equipment_codec  # type: ignore

        for name in _DECODER_NAMES:
            fn = getattr(_equipment_codec, name, None)
            if callable(fn):
                found[name] = fn
    except Exception:
        pass

    # Fallback: package exports (stable API).
    if len(found) < len(_DECODER_NAMES):
        try:
            import minesweeper_sdk as _sdk  # type: ignore

            for name in _DECODER_NAMES:
                if name in found:
                    continue
                fn = getattr(_sdk, name, None)
                if callable(fn):
                    found[name] = fn
        except Exception:
            pass
    return found


def _walk_item_fields(payload: Any, *, path: str = "payload") -> list[tuple[str, Any]]:
    """Collect candidate item-id fields from known payload shapes."""
    out: list[tuple[str, Any]] = []
    if not isinstance(payload, dict):
        return out

    # Common shapes for GetUserItemsWS/GetEquipmentDataWS.
    for key in ("items", "availableEqItems", "eq", "inventory", "result"):
        value = payload.get(key)
        base = f"{path}.{key}"
        if isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    for id_key in ("itemType", "item_type", "type", "itemId", "item_id", "id"):
                        if id_key in item:
                            out.append((f"{base}[{i}].{id_key}", item[id_key]))
                else:
                    out.append((f"{base}[{i}]", item))
        elif isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, dict):
                    for id_key in ("itemType", "item_type", "type", "itemId", "item_id", "id"):
                        if id_key in v:
                            out.append((f"{base}.{k}.{id_key}", v[id_key]))
                else:
                    # key may itself be an item id
                    out.append((f"{base}.{k}", k))

    # Fallback: shallow scan for obvious itemType fields.
    for k, v in payload.items():
        if str(k).lower() in {"itemtype", "item_type"}:
            out.append((f"{path}.{k}", v))

    seen: set[str] = set()
    deduped: list[tuple[str, Any]] = []
    for p, v in out:
        if p in seen:
            continue
        seen.add(p)
        deduped.append((p, v))
    return deduped


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return _jsonable(to_dict())
        except Exception:
            pass
    # Last resort: stable string form, but never raise.
    try:
        return {"__repr__": repr(value), "__type__": type(value).__name__}
    except Exception:
        return {"__type__": type(value).__name__}


def _compare_value(
    *,
    field_path: str,
    raw_value: Any,
    decoders: dict[str, Callable[..., Any]],
) -> list[dict[str, Any]]:
    comparisons: list[dict[str, Any]] = []
    if not decoders:
        comparisons.append(
            {
                "field_path": field_path,
                "decoder": "(none)",
                "status": "no_decoder_available",
                "raw_value": raw_value,
                "decoded_value": None,
                "notes": ["No M14/M15 decoder functions were found in this repository."],
            }
        )
        return comparisons

    # Only run decoders on plausible item id contexts.
    if not isinstance(raw_value, (str, int)) or isinstance(raw_value, bool):
        return [
            {
                "field_path": field_path,
                "decoder": "(context)",
                "status": "unsupported",
                "raw_value": raw_value,
                "decoded_value": None,
                "notes": ["Field is not a supported item identifier type for decoder comparison."],
            }
        ]

    raw_str = str(raw_value)

    classify = decoders.get("classify_inventory_item_id")
    if classify is not None:
        try:
            classified = classify(raw_str)
            classified_norm = str(classified).strip().lower() if isinstance(classified, str) else ""
            if isinstance(classified, dict):
                category = str(classified.get("category", "")).strip().lower()
                classified_norm = category
            if classified is None or classified_norm in {"unknown", "unresolved", "none", ""}:
                status = "unknown"
            elif classified_norm in {"invalid", "mismatch", "malformed", "error"}:
                status = "mismatch"
            else:
                status = "match"
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "classify_inventory_item_id",
                    "status": status,
                    "raw_value": raw_value,
                    "decoded_value": _jsonable(classified),
                    "notes": ["Classification is observational; unknown/mismatch does not auto-modify source data."],
                }
            )
        except Exception as exc:
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "classify_inventory_item_id",
                    "status": "error",
                    "raw_value": raw_value,
                    "decoded_value": None,
                    "notes": [f"Decoder raised {exc.__class__.__name__}."],
                }
            )

    is_encoded = decoders.get("is_probably_encoded_equipment_item_type")
    decode = decoders.get("decode_equipment_item_type")
    resolve = decoders.get("resolve_equipment_item_type")

    encoded_flag: Any = None
    if is_encoded is not None:
        try:
            encoded_flag = is_encoded(raw_str)
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "is_probably_encoded_equipment_item_type",
                    "status": "match" if isinstance(encoded_flag, bool) else "unknown",
                    "raw_value": raw_value,
                    "decoded_value": _jsonable(encoded_flag),
                    "notes": ["Boolean probe only; does not verify semantic correctness."],
                }
            )
        except Exception as exc:
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "is_probably_encoded_equipment_item_type",
                    "status": "error",
                    "raw_value": raw_value,
                    "decoded_value": None,
                    "notes": [f"Decoder raised {exc.__class__.__name__}."],
                }
            )

    should_decode = encoded_flag is True or (encoded_flag is None and (decode is not None or resolve is not None))
    if decode is not None:
        if should_decode:
            try:
                decoded = decode(raw_str)
                if decoded is None:
                    comparisons.append(
                        {
                            "field_path": field_path,
                            "decoder": "decode_equipment_item_type",
                            "status": "unknown",
                            "raw_value": raw_value,
                            "decoded_value": None,
                            "notes": ["Decoder returned no result; this is unresolved, not proof of mismatch."],
                        }
                    )
                else:
                    comparisons.append(
                        {
                            "field_path": field_path,
                            "decoder": "decode_equipment_item_type",
                            "status": "match",
                            "raw_value": raw_value,
                            "decoded_value": _jsonable(decoded),
                            "notes": ["Decoded output observed; semantic correctness not independently verified."],
                        }
                    )
            except Exception as exc:
                comparisons.append(
                    {
                        "field_path": field_path,
                        "decoder": "decode_equipment_item_type",
                        "status": "error",
                        "raw_value": raw_value,
                        "decoded_value": None,
                        "notes": [f"Decoder raised {exc.__class__.__name__}."],
                    }
                )
        else:
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "decode_equipment_item_type",
                    "status": "unsupported",
                    "raw_value": raw_value,
                    "decoded_value": None,
                    "notes": ["Skipped: value not identified as encoded equipment item type by probe."],
                }
            )

    if resolve is not None:
        if should_decode:
            try:
                resolved = resolve(raw_str)
                if resolved is None:
                    comparisons.append(
                        {
                            "field_path": field_path,
                            "decoder": "resolve_equipment_item_type",
                            "status": "unknown",
                            "raw_value": raw_value,
                            "decoded_value": None,
                            "notes": ["Resolver returned no result; unresolved."],
                        }
                    )
                else:
                    comparisons.append(
                        {
                            "field_path": field_path,
                            "decoder": "resolve_equipment_item_type",
                            "status": "match",
                            "raw_value": raw_value,
                            "decoded_value": _jsonable(resolved),
                            "notes": ["Resolved output observed; semantic correctness not independently verified."],
                        }
                    )
            except Exception as exc:
                comparisons.append(
                    {
                        "field_path": field_path,
                        "decoder": "resolve_equipment_item_type",
                        "status": "error",
                        "raw_value": raw_value,
                        "decoded_value": None,
                        "notes": [f"Decoder raised {exc.__class__.__name__}."],
                    }
                )
        else:
            comparisons.append(
                {
                    "field_path": field_path,
                    "decoder": "resolve_equipment_item_type",
                    "status": "unsupported",
                    "raw_value": raw_value,
                    "decoded_value": None,
                    "notes": ["Skipped: value not identified as encoded equipment item type by probe."],
                }
            )

    if not comparisons:
        comparisons.append(
            {
                "field_path": field_path,
                "decoder": "(none)",
                "status": "no_decoder_available",
                "raw_value": raw_value,
                "decoded_value": None,
                "notes": ["No applicable M14/M15 decoder was available for this field."],
            }
        )
    return comparisons


def compare_fixture_to_decoders(imported: Any) -> tuple[dict[str, Any], ...]:
    """Compare fixture payload fields to M14/M15 decoders when available.

    The imported payload is never mutated. Raw values are preserved in results.
    """
    endpoint = getattr(imported, "endpoint", None)
    payload = getattr(imported, "payload", None)
    decoders = discover_decoders()

    item_fields = _walk_item_fields(payload)
    comparisons: list[dict[str, Any]] = []
    if not item_fields:
        comparisons.append(
            {
                "field_path": "payload",
                "decoder": "(none)",
                "status": "unsupported",
                "raw_value": None,
                "decoded_value": None,
                "notes": ["No equipment/item-id fields with supported context were found for decoder comparison."],
            }
        )
    else:
        for field_path, raw_value in item_fields:
            comparisons.extend(_compare_value(field_path=field_path, raw_value=raw_value, decoders=decoders))

    available = tuple(sorted(decoders.keys()))
    missing = tuple(name for name in _DECODER_NAMES if name not in decoders)
    notes = [
        "Decoder comparison is observational only; it does not verify runtime correctness.",
        "Raw fixture payload values are preserved; comparison does not mutate payload.",
    ]
    if missing:
        notes.append("Missing M14/M15 decoder functions: " + ", ".join(missing))
    if endpoint not in {"GetUserItemsWS", "GetEquipmentDataWS", "GetCustomTalentsDataWS", "GetCustomTalentDetailDataWS", "GetEqQualityWS", "GetTalentsDataWS", "GetMercySystemWS", "GetTalentPointsTableWS", "GetSkillPointsTableWS"}:
        notes.append("Endpoint has no equipment item-id decoder context; decoder comparison may be limited.")

    comparisons.append(
        {
            "field_path": "__summary__",
            "decoder": "comparison_summary",
            "status": "summary",
            "raw_value": None,
            "decoded_value": {
                "available_decoders": list(available),
                "missing_decoders": list(missing),
            },
            "notes": notes,
        }
    )
    return tuple(comparisons)
