"""M36 tests for build-1089 metadata catalog and dynamic metadata sync."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from minesweeper_sdk import (
    LATEST_BUNDLED_CATALOG,
    SUPPORTED_LOCALES,
    ClientConfig,
    MetadataCatalog,
    MetadataRecord,
    MetadataResolutionStatus,
    MinesweeperClient,
    build_metadata_catalog_from_messages,
    classify_inventory_item_category,
    default_metadata_cache_dir,
    load_cached_metadata_catalog,
    load_latest_profile_metadata_catalog,
    load_profile_metadata_catalog,
    parse_locale_messages_js,
    resolve_inventory_metadata,
    save_cached_metadata_catalog,
    sync_metadata_catalog,
)
from minesweeper_sdk.transport.http import HttpBootstrapClient

ANZUNO_BUILD_1089_EXPECTED: dict[str, tuple[str, str]] = {
    "32": ("gem_variant", "Jade"),
    "95": ("talent_name", "Tactician"),
    "478": ("event_item", "Pomegranate"),
    "482": ("event_item", "Plum"),
    "493": ("event_item", "Pumpkin"),
    "498": ("event_item", "Pumpkin"),
    "508": ("event_item", "Strawberry cake"),
    "509": ("event_item", "Blackberry cake"),
    "510": ("event_item", "Blueberry cake"),
    "511": ("event_item", "Tiramisu"),
    "512": ("event_item", "Plum cake"),
    "513": ("event_item", "Ice cream cake"),
    "514": ("event_item", "Raspberry cake"),
    "515": ("event_item", "Cupcake"),
    "521": ("event_item", "Yellow candy"),
    "522": ("event_item", "Orange candy"),
    "523": ("event_item", "Red candy"),
    "524": ("event_item", "Blue candy"),
    "525": ("event_item", "Purple candy"),
    "526": ("event_item", "Black candy"),
    "527": ("event_item", "Cyan candy"),
    "528": ("event_item", "Green candy"),
    "529": ("event_item", "Pink candy"),
    "530": ("event_item", "Lime candy"),
    "532": ("event_item", "Secret candy"),
    "546": ("event_item", "Candy"),
    "111": ("arena_ticket", "L1 Speed"),
    "343": ("wheel_bonus", "Minimalism"),
}


def test_latest_and_default_bundled_catalogs() -> None:
    default_cat = load_profile_metadata_catalog()
    latest_cat = load_latest_profile_metadata_catalog()

    assert default_cat.provenance.build == "1064"
    assert default_cat.provenance.locale == "en"
    assert LATEST_BUNDLED_CATALOG == "profile_metadata_catalog.en-1089.json"
    assert latest_cat.provenance.build == "1089"
    assert latest_cat.provenance.locale == "en"
    assert latest_cat.provenance.source_assets
    asset = latest_cat.provenance.source_assets[0]
    assert asset["path"] == "js/en-1089.js"
    assert len(asset["sha256"]) == 64
    assert asset["bytes"] > 100_000
    assert latest_cat.stats["total_records"] == len(latest_cat.records)

    with pytest.raises(FileNotFoundError):
        load_latest_profile_metadata_catalog(locale="de")


def test_build_1089_resolves_anzuno_ids_and_keeps_59_unresolved() -> None:
    cat_1089 = load_latest_profile_metadata_catalog()
    for item_id, (expected_cat, expected_name) in ANZUNO_BUILD_1089_EXPECTED.items():
        cls = classify_inventory_item_category(item_id)
        assert cls["category"] == expected_cat, item_id
        assert cls["build"] == "1089", item_id

        res = resolve_inventory_metadata(item_id, catalog=cat_1089)
        assert res.resolution_status == MetadataResolutionStatus.RESOLVED, item_id
        assert res.category == expected_cat, item_id
        assert res.display_name == expected_name, item_id
        assert res.build == "1089", item_id
        assert res.locale == "en", item_id

    unresolved_59 = resolve_inventory_metadata("59", catalog=cat_1089)
    assert unresolved_59.resolution_status == MetadataResolutionStatus.UNRESOLVED
    assert unresolved_59.display_name is None

    # Backward compatibility: build-1064 catalog does not fabricate build-1089-only categories.
    cat_1064 = load_profile_metadata_catalog()
    assert resolve_inventory_metadata("32", catalog=cat_1064).resolution_status == MetadataResolutionStatus.UNKNOWN_CATEGORY
    assert resolve_inventory_metadata("111", catalog=cat_1064).resolution_status == MetadataResolutionStatus.UNKNOWN_CATEGORY
    assert resolve_inventory_metadata("343", catalog=cat_1064).resolution_status == MetadataResolutionStatus.UNKNOWN_CATEGORY
    assert resolve_inventory_metadata("521", catalog=cat_1064).resolution_status == MetadataResolutionStatus.UNKNOWN_CATEGORY
    res_95_1064 = resolve_inventory_metadata("95", catalog=cat_1064)
    assert res_95_1064.resolution_status == MetadataResolutionStatus.RESOLVED
    assert res_95_1064.display_name == "Tactician"


def test_parse_locale_messages_js_valid_and_invalid() -> None:
    raw = '  window.messages = {"gem_1": "Topaz", "num": 42, "flag": true, "nested": {"x": 1}, "arr": [1, 2], "nil": null};  '
    parsed = parse_locale_messages_js(raw)
    assert parsed == {"gem_1": "Topaz", "num": "42", "flag": "True"}

    with pytest.raises(ValueError, match=r"Could not find window\.messages"):
        parse_locale_messages_js("const other = {};")

    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_locale_messages_js("window.messages = {bad json};")

    with pytest.raises(ValueError, match=r"Could not find window\.messages"):
        parse_locale_messages_js("window.messages = [1, 2, 3];")

    with pytest.raises(ValueError, match="must be a string"):
        parse_locale_messages_js(123)  # type: ignore[arg-type]


def test_future_build_dynamic_lookup_without_static_classifier_update() -> None:
    js_1150 = (
        'window.messages = {'
        '"candy_599": "Starlight cake",'
        '"talent_99": "Oracle",'
        '"arena_type_19": "Void arena",'
        '"gem_9": "Jade",'
        '"equipment_item_0": "Engine",'
        '"equipment_rarity_0": "Common",'
        '"equipment_item_0_0": "Common Engine"'
        '};'
    )
    cat_1150 = build_metadata_catalog_from_messages(
        parse_locale_messages_js(js_1150),
        build="1150",
        locale="en",
    )
    assert cat_1150.provenance.build == "1150"

    r_candy = resolve_inventory_metadata("599", catalog=cat_1150)
    assert r_candy.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r_candy.category == "event_item"
    assert r_candy.display_name == "Starlight cake"
    assert r_candy.source["dynamic_lookup"] is True

    r_talent = resolve_inventory_metadata("99", catalog=cat_1150)
    assert r_talent.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r_talent.category == "talent_name"
    assert r_talent.display_name == "Oracle"
    assert r_talent.source["dynamic_lookup"] is True

    r_ticket = resolve_inventory_metadata("291", catalog=cat_1150)
    assert r_ticket.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r_ticket.category == "arena_ticket"
    assert r_ticket.display_name == "L1 Void arena"
    assert r_ticket.source["dynamic_lookup"] is True


def test_ambiguous_dynamic_lookup_returns_ambiguous_mapping() -> None:
    cat = build_metadata_catalog_from_messages({"candy_700": "Mystery sweet"}, build="1200", locale="en")
    extra = MetadataRecord(
        entity_type="wheel_bonus",
        entity_id="700",
        display_name="Mystery wheel",
        locale="en",
        localization_key="wheel_bonus_700",
        evidence_level="observed",
        confidence="high",
    )
    ambiguous_cat = MetadataCatalog.from_dict(
        {
            **cat.to_dict(),
            "records": [*cat.to_dict()["records"], extra.to_dict()],
        }
    )
    res = resolve_inventory_metadata("700", catalog=ambiguous_cat)
    assert res.resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert res.display_name is None
    assert len(res.candidates) == 2


class _FakeHttpClient:
    def __init__(self, responses: dict[tuple[int, str], str | None], *, fail: bool = False) -> None:
        self._base_url = "https://minesweeper.online"
        self.responses = responses
        self.fail = fail
        self.calls: list[tuple[int, str]] = []

    async def fetch_locale_messages_js(self, session: Any, *, build: int, locale: str = "en") -> str | None:
        self.calls.append((build, locale))
        if self.fail:
            raise RuntimeError("offline")
        return self.responses.get((build, locale))


def test_sync_metadata_catalog_tiers_and_fallbacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def _run() -> None:
        # Bundled short-circuit (0 HTTP calls)
        http = _FakeHttpClient({})
        cat_1089 = await sync_metadata_catalog(http, object(), build=1089, locale="en", cache_dir=tmp_path)
        assert cat_1089.provenance.build == "1089"
        assert http.calls == []

        cat_1064 = await sync_metadata_catalog(http, object(), build=1064, locale="en", cache_dir=tmp_path)
        assert cat_1064.provenance.build == "1064"
        assert http.calls == []

        # Cache write + hit for future build (1 HTTP call total)
        js_1150 = 'window.messages = {"candy_599": "Starlight cake", "gem_1": "Topaz"};'
        http_future = _FakeHttpClient({(1150, "en"): js_1150})
        first = await sync_metadata_catalog(http_future, object(), build=1150, locale="en", cache_dir=tmp_path)
        assert first.provenance.build == "1150"
        assert first.provenance.source_assets[0]["path"] == "js/en-1150.js"
        assert len(http_future.calls) == 1
        second = await sync_metadata_catalog(http_future, object(), build=1150, locale="en", cache_dir=tmp_path)
        assert second.provenance.build == "1150"
        assert second.lookup("event_item", "599") is not None
        assert len(http_future.calls) == 1

        # Non-en locale fetch (de, ja)
        http_locales = _FakeHttpClient(
            {
                (1089, "de"): 'window.messages = {"gem_1": "Topas", "candy_521": "Gelbes Bonbon"};',
                (1089, "ja"): 'window.messages = {"gem_1": "トパーズ"};',
            }
        )
        cat_de = await sync_metadata_catalog(http_locales, object(), build=1089, locale="de", cache_dir=tmp_path)
        assert cat_de.provenance.locale == "de"
        assert cat_de.lookup("gem", "1").display_name == "Topas"  # type: ignore[union-attr]
        cat_ja = await sync_metadata_catalog(http_locales, object(), build=1089, locale="ja", cache_dir=tmp_path)
        assert cat_ja.provenance.locale == "ja"
        assert cat_ja.lookup("gem", "1").display_name == "トパーズ"  # type: ignore[union-attr]

        # Fallback to bundled en-1089 on HTTP failure
        http_fail = _FakeHttpClient({}, fail=True)
        fallback = await sync_metadata_catalog(http_fail, object(), build=1999, locale="en", cache_dir=tmp_path)
        assert fallback.provenance.build == "1089"
        assert fallback.provenance.locale == "en"

        # Path traversal rejection
        with pytest.raises(ValueError):
            await sync_metadata_catalog(http, object(), build="../1" , locale="en", cache_dir=tmp_path)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            load_cached_metadata_catalog(build=1089, locale="../../etc", cache_dir=tmp_path)
        with pytest.raises(ValueError):
            load_cached_metadata_catalog(build="1089/..", locale="en", cache_dir=tmp_path)

        # Env override for default cache dir
        monkeypatch.setenv("MSW_METADATA_CACHE_DIR", str(tmp_path / "custom"))
        assert default_metadata_cache_dir() == tmp_path / "custom"

        # Direct save/load roundtrip
        saved = save_cached_metadata_catalog(cat_de, cache_dir=tmp_path)
        assert saved.is_file()
        reloaded = load_cached_metadata_catalog(build=1089, locale="de", cache_dir=tmp_path)
        assert reloaded is not None
        assert reloaded.provenance.locale == "de"

    asyncio.run(_run())


def test_http_fetch_locale_messages_js_validation() -> None:
    assert "en" in SUPPORTED_LOCALES
    assert "ja" in SUPPORTED_LOCALES
    client = HttpBootstrapClient("https://minesweeper.online", "test-agent")

    async def _run() -> None:
        with pytest.raises(ValueError):
            await client.fetch_locale_messages_js(object(), build=0, locale="en")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            await client.fetch_locale_messages_js(object(), build=True, locale="en")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            await client.fetch_locale_messages_js(object(), build=1089, locale="xx")  # type: ignore[arg-type]

    asyncio.run(_run())


def test_client_refresh_metadata_catalog_updates_active_catalog(tmp_path: Path) -> None:
    async def _run() -> None:
        client = MinesweeperClient(ClientConfig(base_url="http://127.0.0.1:1"))
        try:
            assert client.metadata_catalog.provenance.build == "1089"
            fake_http = _FakeHttpClient({(1150, "en"): 'window.messages = {"candy_599": "Starlight cake"};'})
            client._http_client = fake_http  # type: ignore[assignment]
            synced = await client.refresh_metadata_catalog(build=1150, locale="en", cache_dir=tmp_path)
            assert synced.provenance.build == "1150"
            assert client.metadata_catalog is synced
            res = resolve_inventory_metadata("599", catalog=client.metadata_catalog)
            assert res.resolution_status == MetadataResolutionStatus.RESOLVED
            assert res.display_name == "Starlight cake"
        finally:
            await client.close()

    asyncio.run(_run())
