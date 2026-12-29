"""Unit tests verifying M34 write-API assessment artifacts."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JSON_PATH = ROOT / "discovery" / "WRITE_API_ASSESSMENT.json"
MD_PATH = ROOT / "docs" / "WRITE_API_ASSESSMENT.md"

TRADING_CONTROLLERS = {
    "BuyTradeWS",
    "SaveTradeWS",
    "CancelTradeWS",
    "CollectTradeWS",
    "SaveExchangeWS",
    "CancelExchangeWS",
    "ConfirmExchangeWS",
}

REQUIRED_CONTROLLER_KEYS = {
    "controller",
    "role",
    "category",
    "safety_class",
    "communication_class",
    "mapping_completeness",
    "request_kind",
    "request_fields",
    "risk_tier",
    "reversibility",
    "retry_safe",
    "recommended_sdk_status",
    "required_gates",
}


def _load_assessment() -> dict[str, object]:
    assert JSON_PATH.exists(), f"Missing {JSON_PATH}"
    return json.loads(JSON_PATH.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_assessment_json_covers_all_155_non_read_controllers() -> None:
    data = _load_assessment()
    assert data["milestone"] == "M34"

    summary = data["summary"]
    assert isinstance(summary, dict)
    assert summary["total_controllers"] == 254
    assert summary["safe_read_and_session"] == 99
    assert summary["non_read_controllers"] == 155
    assert summary["unknown_after"] == 0

    by_class = summary["by_safety_class"]
    assert by_class == {
        "PublicReadOnly": 78,
        "SessionScoped": 21,
        "StateChanging": 86,
        "Sensitive": 21,
        "Administrative": 48,
        "Unknown": 0,
    }

    controllers = data["controllers"]
    assert isinstance(controllers, list)
    assert len(controllers) == 155

    names = [c["controller"] for c in controllers]
    assert len(names) == len(set(names)), "Duplicate controller entries found"

    for entry in controllers:
        assert REQUIRED_CONTROLLER_KEYS.issubset(entry.keys())
        assert entry["safety_class"] in {"StateChanging", "Sensitive", "Administrative"}


def test_all_7_trading_controllers_are_high_risk_and_not_retry_safe() -> None:
    data = _load_assessment()
    by_name = {c["controller"]: c for c in data["controllers"]}  # type: ignore[attr-defined]

    for name in TRADING_CONTROLLERS:
        entry = by_name[name]
        assert entry["risk_tier"] == "high_risk_financial", name
        assert entry["retry_safe"] is False, name
        assert entry["safety_class"] == "StateChanging", name

    assert by_name["ConfirmExchangeWS"]["previous_safety_class"] == "Unknown"


def test_all_48_administrative_plus_delete_account_are_permanently_forbidden() -> None:
    data = _load_assessment()
    controllers = data["controllers"]
    assert isinstance(controllers, list)

    forbidden = [c for c in controllers if c["risk_tier"] == "permanently_forbidden"]
    admin = [c for c in controllers if c["safety_class"] == "Administrative"]
    forbidden_names = {c["controller"] for c in forbidden}
    admin_names = {c["controller"] for c in admin}

    assert len(admin) == 48
    assert len(forbidden) == 49
    assert forbidden_names == admin_names | {"DeleteAccountWS"}


def test_reclassified_unknown_and_caution_reads_documented() -> None:
    data = _load_assessment()
    reclassified = data["reclassified_former_unknown"]
    assert isinstance(reclassified, list)
    assert len(reclassified) == 16
    assert sum(1 for item in reclassified if item["new_safety_class"] == "StateChanging") == 12
    assert sum(1 for item in reclassified if item["new_safety_class"] == "PublicReadOnly") == 2
    assert sum(1 for item in reclassified if item["new_safety_class"] == "SessionScoped") == 2

    caution_reads = data["side_effect_caution_reads"]
    assert isinstance(caution_reads, list)
    assert {c["controller"] for c in caution_reads} == {
        "CheckArenaFinishedWS",
        "CheckEventCompensationWS",
        "CheckPvpSeasonRewardWS",
        "CheckSeasonRewardWS",
        "CheckChampRewardWS",
    }

    caution_flags = data["caution_flag_reads"]
    assert isinstance(caution_flags, list)
    assert len(caution_flags) == 2
    assert {(f["controller"], f["sdk_parameter"]) for f in caution_flags} == {
        ("GetTradeDetailDataWS", "visit"),
        ("GetNftWS", "isUpdate"),
    }


def test_write_api_assessment_markdown_exists_and_links_resolve() -> None:
    assert MD_PATH.exists(), f"Missing {MD_PATH}"
    text = MD_PATH.read_text(encoding="utf-8")
    assert len(text.strip()) > 0
    assert "ConfirmExchangeWS" in text
    assert "SaveTradeWS" in text
    assert "WritePolicyConfig" in text
    assert "unexposed by default" in text

    import re

    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (MD_PATH.parent / target).resolve()
        assert resolved.exists(), f"Broken relative link in {MD_PATH}: {target} -> {resolved}"


def test_assessment_matches_write_policy_classify_write_risk() -> None:
    from minesweeper_sdk.config import _default_protocol_root
    from minesweeper_sdk.schemas.loader import SchemaLoader
    from minesweeper_sdk.write_policy import classify_write_risk

    data = _load_assessment()
    ctrls = SchemaLoader(_default_protocol_root()).load_controllers()

    for entry in data["controllers"]:  # type: ignore[attr-defined]
        name = entry["controller"]
        meta = ctrls[name]
        assert entry["safety_class"] == meta.safety_class.value, name
        assert entry["risk_tier"] == classify_write_risk(name, meta.safety_class).value, name
