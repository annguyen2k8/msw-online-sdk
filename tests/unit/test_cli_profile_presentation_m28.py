from __future__ import annotations

import io
import json

from minesweeper_sdk.cli.output import emit_human_profile_aware
from minesweeper_sdk.cli.profile_presentation import (
    build_profile_presentation,
    format_duration_ms,
)
from minesweeper_sdk.cli.terminal import (
    RARITY_COLOR_SPECS,
    Style,
    nearest_ansi256,
    terminal_width,
    visible_len,
)


def _sample_profile_data() -> dict:
    return {
        "user_id": 36688562,
        "profile": {
            "id": 36688562,
            "username": "Anzuno",
            "country": "VN",
            "online": False,
            "info": "I often play msw online cuz its fun",
            "all_talent_points": 16,
            "user_stat": {
                "tr": 16,
                "score": 494,
                "scoreRank": 42524,
                "games": 5752,
                "winsAll": 1012,
                "exp": 191039,
                "timeAll": 12345678,
                "timePoints": 500,
                "timeDuration": 4710,
                "effPoints": 300,
                "nfPoints": 100,
                "diff": 1012,
                "diffBbbv": 222,
                "endBestPoints": 999,
                "mastery1": 80,
                "mastery2": 31,
                "mastery3": 8,
                "mastery1Time": 16060,
                "mastery2Time": 75585,
                "mastery3Time": 224938,
                "ws1": 18,
                "ws2": 3,
                "ws3": 2,
                "ws1Time": 22834,
                "ws2Time": 60249,
                "ws3Time": 255001,
                "arenaPoints": 6,
                "arenaDuration": 8307807,
                "leagueName": "Iron",
                "season": 24323,
                "coinsSeason": 9765,
                "items": {"1": 3, "17": 3, "32": 2},
                "eq": {"0": 456382710, "4": None},
                "wins1": 640,
                "wins2": 117,
                "wins3": 31,
            },
            "season_user_stat": {
                "season": 24323,
                "score": 353,
                "eventItems": 57,
                "winsAll": 367,
                "coinsSeason": 3191,
            },
            "time_results": {
                "1": {"duration": 4710},
                "2": {"duration": 43855},
                "3": {"duration": 130478},
            },
            "eff_results": {
                "1": {"eff100": 13333},
                "2": {"eff100": 11644},
                "3": {"eff100": 10299},
            },
        },
    }


def test_profile_compact_view_hides_raw_payload_and_internal_noise() -> None:
    data = _sample_profile_data()
    data["profile"]["raw_payload"] = {"session_token": "SECRET"}
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    assert view["kind"] == "profile_show"
    titles = [s["title"] for s in view["sections"]]
    assert "Identity" in titles
    assert "Profile" in titles
    assert "Competition" in titles
    assert "Resources" in titles
    # compact should not include raw/details sections
    assert "Raw details (redacted)" not in titles
    assert "Bio" not in titles  # compact hides bio
    all_lines = [line for s in view["sections"] for line in s["lines"]]
    assert any(line == "Best time: 4 / 43 / 130" for line in all_lines)
    assert any(line == "Efficiency: 133% / 116% / 103%" for line in all_lines)
    assert any(line == "Mastery: 80 / 31 / 8" for line in all_lines)
    assert any(line == "Win streak: 18 / 3 / 2" for line in all_lines)
    # mastery/win streak lines must not include time values
    for line in all_lines:
        if line.startswith(("Mastery:", "Win streak:")):
            assert "ms" not in line.lower()
            assert "(" not in line


def test_profile_detailed_view_includes_records_and_bio() -> None:
    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=True)
    assert view is not None
    assert view["kind"] == "profile_show_detailed"
    titles = [s["title"] for s in view["sections"]]
    assert "Records & Wins" in titles
    assert "Bio" in titles
    assert "Details" in titles
    all_lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    assert "Beginner: 640 wins" in all_lines
    assert "I often play msw online cuz its fun" in all_lines
    # Detailed keeps mode best-times, but only in Details section (not in compact mastery/win-streak lines)
    assert "Mastery beginner best:" in all_lines
    assert "Win streak beginner best:" in all_lines


def test_detailed_records_include_best_game_time_from_time_results() -> None:
    data = _sample_profile_data()
    # add NG/PvP sample levels (verified level IDs in observed payloads)
    data["profile"]["time_results"]["11"] = {"duration": 5628}
    data["profile"]["time_results"]["50"] = {"duration": 102647}
    data["profile"]["user_stat"]["wins11"] = 52
    data["profile"]["user_stat"]["wins50"] = 80
    view = build_profile_presentation("profile.show", data, detailed=True)
    lines = [line for s in view["sections"] if s["title"] == "Records & Wins" for line in s["lines"]]
    assert "Beginner: 640 wins (best 4s)" in lines
    assert "Easy NG: 52 wins (best 5s)" in lines
    assert "PvP: 80 wins (best 102s)" in lines
    assert "Total: 1,012 wins" in lines


def test_format_duration_ms_human_readable() -> None:
    assert format_duration_ms(4710) == "4.71s"
    assert format_duration_ms(8307807) == "2h 18m 27s"
    assert format_duration_ms(12345678) == "3h 25m 45s"


def test_equipment_rarity_palette_hex_and_ansi256() -> None:
    # Source-backed rarity text colors from assets/styles-1064.css (.equipment-rarity-0..5).
    # Terminal colors are adapted for dark-background readability.
    assert RARITY_COLOR_SPECS["common"].source_hex == "#3C763D"
    assert RARITY_COLOR_SPECS["rare"].source_hex == "#236A97"
    assert RARITY_COLOR_SPECS["unique"].source_hex == "#A040C0"
    assert RARITY_COLOR_SPECS["legendary"].source_hex == "#D05000"
    assert RARITY_COLOR_SPECS["perfect"].source_hex == "#A94442"
    # Terminal-adapted hex (canonical for renderer).
    assert RARITY_COLOR_SPECS["common"].hex == "#5FD75F"
    assert RARITY_COLOR_SPECS["rare"].hex == "#5FAFD7"
    assert RARITY_COLOR_SPECS["unique"].hex == "#D787FF"
    assert RARITY_COLOR_SPECS["legendary"].hex == "#FFAF00"
    assert RARITY_COLOR_SPECS["perfect"].hex == "#FF5F5F"
    # Nearest xterm-256 mapping (computed against real 256-color palette).
    assert RARITY_COLOR_SPECS["common"].ansi256 == nearest_ansi256("#5FD75F")
    assert RARITY_COLOR_SPECS["rare"].ansi256 == nearest_ansi256("#5FAFD7")
    assert RARITY_COLOR_SPECS["unique"].ansi256 == nearest_ansi256("#D787FF")
    assert RARITY_COLOR_SPECS["legendary"].ansi256 == nearest_ansi256("#FFAF00")
    assert RARITY_COLOR_SPECS["perfect"].ansi256 == nearest_ansi256("#FF5F5F")
    # Stable expected values for this palette.
    assert RARITY_COLOR_SPECS["common"].ansi256 == 77
    assert RARITY_COLOR_SPECS["rare"].ansi256 == 74
    assert RARITY_COLOR_SPECS["unique"].ansi256 == 177
    assert RARITY_COLOR_SPECS["legendary"].ansi256 == 214
    assert RARITY_COLOR_SPECS["perfect"].ansi256 == 203


def test_rarity_style_truecolor_and_256_fallback(monkeypatch) -> None:
    monkeypatch.setenv("COLORTERM", "truecolor")
    s_true = Style(enabled=True, truecolor=True)
    out = s_true.rarity("Rare Engine", "rare")
    assert "\x1b[38;2;95;175;215m" in out
    assert "Rare Engine" in out
    assert out.endswith("\x1b[0m")

    s_256 = Style(enabled=True, truecolor=False)
    out2 = s_256.rarity("Perfect Sonar", "perfect", bold=True)
    assert "\x1b[38;5;203m" in out2
    assert "\x1b[1m" in out2


def test_no_color_and_non_tty_disable_ansi(monkeypatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "xterm-256color")
    style = Style.from_env(stream=io.StringIO())  # not a tty
    assert style.enabled is False
    assert style.rarity("Rare Engine", "rare") == "Rare Engine"


def test_unknown_rarity_is_not_mapped_to_known_palette() -> None:
    from minesweeper_sdk.cli.profile_presentation import _rarity_from_code

    assert _rarity_from_code("CE-00001-G0") == "common"
    assert _rarity_from_code("RE-06077-G1") == "rare"
    assert _rarity_from_code("UE-00001-G0") == "unique"
    assert _rarity_from_code("LE-00001-G0") == "legendary"
    assert _rarity_from_code("PE-00001-G0") == "perfect"
    assert _rarity_from_code("XE-00001-G0") is None
    assert _rarity_from_code("") is None


def test_equipment_view_renders_all_tiers_and_preserves_model_codes() -> None:
    data = {
        "equipment": {
            "slots": {
                # Non-decodable IDs avoid gem/decoded-equipment name collisions; name fallback is explicit.
                "0": {"itemId": "eq1", "code": "CE-00001-G0", "quality": 10, "upgradeLevel": 1, "maxUpgradeLevel": 5, "modifiers": {"Minecoins": "+1%"}},
                "1": {"itemId": "eq2", "code": "RH-06077-G1", "quality": 21, "upgradeLevel": 1, "maxUpgradeLevel": 5, "modifiers": {"Minecoins": "+12%", "Arena tickets": "+14%"}},
            },
            "availableEqItems": [
                {"itemId": "eq3", "code": "UT-11111-G2", "quality": 50},
                {"itemId": "eq4", "code": "LR-22222-G3", "quality": 99},
                {"itemId": "eq5", "code": "PS-33333-G4", "quality": 200},
            ],
        }
    }
    view = build_profile_presentation("profile.equipment", data)
    assert view is not None
    lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    for code in ("CE-00001-G0", "RH-06077-G1", "UT-11111-G2", "LR-22222-G3", "PS-33333-G4"):
        assert code in lines
    # Rarity derived from verified model-code prefix (no bracket duplication).
    assert "Common Engine (CE-00001-G0)" in lines
    assert "Rare Hull (RH-06077-G1)" in lines
    assert "Unique Torpedoes (UT-11111-G2)" in lines
    assert "Legendary Radar (LR-22222-G3)" in lines
    assert "Perfect Sonar (PS-33333-G4)" in lines
    assert "Modifiers:" in lines
    assert "Minecoins: +12%" in lines


def test_equipment_unknown_prefix_does_not_fake_rarity() -> None:
    data = {"equipment": {"availableEqItems": [{"itemId": "eqx", "code": "XE-99999-G0", "quality": 1}]}}
    view = build_profile_presentation("profile.equipment", data)
    assert view is not None
    text = "\n".join(line for s in view["sections"] for line in s["lines"])
    # Unknown model prefix => no rarity guessed. Type prefix E is evidence-backed (terminal.py map).
    assert "(XE-99999-G0)" in text
    assert "Engine (XE-99999-G0)" in text
    assert "Common " not in text
    assert "Rare " not in text
    assert "Unique " not in text
    assert "Legendary " not in text
    assert "Perfect " not in text


def test_human_output_narrow_width_wraps_and_has_no_ansi_when_not_tty(monkeypatch, capsys) -> None:
    monkeypatch.setenv("COLUMNS", "40")
    monkeypatch.delenv("NO_COLOR", raising=False)
    data = _sample_profile_data()
    data["presentation"] = build_profile_presentation("profile.show", data, detailed=True)
    emit_human_profile_aware("profile.show", data)
    out = capsys.readouterr().out
    assert "Anzuno" in out
    # not a tty in tests => no ANSI escape codes
    assert "\x1b[" not in out
    # wrapped/compact enough for narrow terminals (no super-long lines)
    assert max(visible_len(line) for line in out.splitlines()) <= 40


def test_terminal_width_respects_columns_env(monkeypatch) -> None:
    monkeypatch.setenv("COLUMNS", "50")
    assert terminal_width() == 50


def test_profile_cli_detailed_flag_and_json_compat(capsys, monkeypatch, tmp_path) -> None:
    import json

    from minesweeper_sdk.auth.persistence import save_session_file
    from minesweeper_sdk.auth.session import SessionInfo
    from minesweeper_sdk.cli.main import main as cli_main

    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "username": "Anzuno",
                "country": "VN",
                "user_stat": {"games": 10, "winsAll": 5, "wins1": 5, "items": {"32": 1}},
                "raw_payload": {"token": "SECRET"},
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 7, "u", "abc1234", None, False, False, None, None, None, None, 1)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def close(self): return None
        async def connect_role(self, role="main"): return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))
    monkeypatch.setenv("COLUMNS", "50")
    code = cli_main(["profile", "--session-file", str(session_file), "--detailed"])
    out = capsys.readouterr()
    assert code == 0
    assert "Anzuno" in out.out
    assert "Records & Wins" in out.out
    assert "SECRET" not in out.out
    assert "raw_payload" not in out.out

    code = cli_main(["profile", "--session-file", str(session_file), "--detailed", "--json"])
    out = capsys.readouterr()
    assert code == 0
    payload = json.loads(out.out)
    assert payload["ok"] is True
    assert payload["data"]["profile"]["raw_payload"]["token"] == "[REDACTED]"
    assert payload["data"]["profile"]["user_stat"]["items"]["32"] == 1
    assert payload["data"]["presentation"]["kind"] == "profile_show_detailed"


def test_profile_equipment_human_command(capsys, monkeypatch, tmp_path) -> None:
    from minesweeper_sdk.auth.persistence import save_session_file
    from minesweeper_sdk.auth.session import SessionInfo
    from minesweeper_sdk.cli.main import main as cli_main

    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakeEquipment:
        async def get_equipment_data(self, timeout=None):
            return {
                "slots": {"0": {"itemId": "456382710", "code": "RE-06077-G1", "quality": 21, "upgradeLevel": 1, "maxUpgradeLevel": 5, "modifiers": {"Minecoins": "+12%"}}},
                "availableEqItems": [{"itemId": "999999999", "code": "PS-33333-G4", "quality": 200}],
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 7, "u", "abc1234", None, False, False, None, None, None, None, 1)})()
        equipment = FakeEquipment()
        async def close(self): return None
        async def connect_role(self, role="main"): return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))
    monkeypatch.setenv("COLUMNS", "50")
    code = cli_main(["profile", "equipment", "--session-file", str(session_file)])
    out = capsys.readouterr()
    assert code == 0
    assert "RE-06077-G1" in out.out
    assert "PS-33333-G4" in out.out
    # name comes from decoded itemType (Rare Engine) + model code from payload
    assert "Rare Engine (RE-06077-G1)" in out.out
    # available item is a real encoded itemType in this test; renderer shows decoded name truthfully.
    assert "(PS-33333-G4)" in out.out
    assert "Sonar (PS-33333-G4)" in out.out
    assert "Modifiers:" in out.out


def test_item_identity_color_evidence_is_source_backed() -> None:
    from minesweeper_sdk.cli.terminal import ITEM_COLOR_SPECS, color_inventory

    # Minecoin icon fill from /img/item/coin.svg
    assert ITEM_COLOR_SPECS["minecoin"].source_hex == "#FFD578"
    # Gem icon fills from /img/gems/{id}.svg
    assert ITEM_COLOR_SPECS["gem_topaz"].source_hex == "#FF8844"
    assert ITEM_COLOR_SPECS["gem_ruby"].source_hex == "#FF6677"
    assert ITEM_COLOR_SPECS["gem_sapphire"].source_hex == "#33BBFF"
    # Arena coin icon fills from /img/arena-coins/{id}.svg
    assert ITEM_COLOR_SPECS["arena_coin_gold"].source_hex == "#FFAA44"
    assert ITEM_COLOR_SPECS["arena_coin_copper"].source_hex == "#FF9977"

    inv = color_inventory()
    keys = {row["key"] for row in inv}
    assert "common" in keys
    assert "minecoin" in keys
    assert "gem_topaz" in keys
    assert all(row["source"] for row in inv)


def test_narrow_terminal_widths_render_without_overflow(monkeypatch) -> None:
    from minesweeper_sdk.cli.output import _render_presentation

    data = _sample_profile_data()
    # Long, but wrapable (spaces) so width enforcement is meaningful.
    data["profile"]["username"] = "Avery very long player name for narrow terminal width wrapping test"
    data["profile"]["user_stat"]["eq"] = {
        "0": {
            "itemId": "456382710",
            "code": "RE-06077-G1-VERY-LONG-MODEL-CODE",
            "quality": 21,
            "upgradeLevel": 1,
            "maxUpgradeLevel": 5,
            "modifiers": {"Minecoins": "+12%", "Arena tickets": "+14%", "Daily quests": "+2"},
        }
    }
    view = build_profile_presentation("profile.show", data, detailed=True)
    assert view is not None

    import re as _re
    ansi_re = _re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

    for width in (40, 50, 80, 120):
        monkeypatch.setenv("COLUMNS", str(width))
        style = Style(enabled=False, truecolor=False)
        lines = _render_presentation(view, style=style, width=terminal_width())
        assert lines, f"no lines for width {width}"
        for line in lines:
            assert visible_len(line) <= width, f"line exceeds width {width}: {visible_len(line)} > {width}: {line!r}"
        # no ANSI when style disabled
        for line in lines:
            assert not ansi_re.search(line)

    # Now with style forced on to check escape sequence integrity and wrapping.
    style = Style(enabled=True, truecolor=False)
    lines = _render_presentation(view, style=style, width=50)
    for line in lines:
        # no broken ANSI: every ESC[ must start a complete sequence
        for m in _re.finditer(r"\x1b\[", line):
            assert ansi_re.match(line, m.start()) is not None, f"broken ANSI at {m.start()}: {line[m.start():m.start()+12]!r}"
        assert visible_len(line) <= 50, f"line exceeds width 50: {visible_len(line)}: {line!r}"


def test_color_inventory_contains_expected_source_backed_entries() -> None:
    from minesweeper_sdk.cli.terminal import color_inventory

    inv = color_inventory()
    keys = {row["key"] for row in inv}
    # equipment rarities incl. Ascended
    for k in ("common", "rare", "unique", "legendary", "perfect", "ascended"):
        assert k in keys
    # item identity colors
    for k in ("minecoin", "vip_coin", "gem_topaz", "gem_ruby", "gem_sapphire", "gem_amethyst", "gem_onyx", "gem_aquamarine", "gem_emerald", "gem_garnet", "gem_jade", "gem_diamond", "arena_coin_old", "arena_coin_gold", "arena_coin_copper", "arena_coin_silver", "arena_coin_nickel", "arena_coin_steel", "arena_coin_iron", "arena_coin_palladium", "arena_coin_titanium", "arena_coin_zinc", "arena_coin_platinum", "parts_rare", "parts_unique", "parts_legendary"):
        assert k in keys
    # arena ticket level evidence
    for i in range(10):
        assert f"ticket_{i}" in keys
    # source_hex values are preserved (not guessed)
    by_key = {row["key"]: row for row in inv}
    assert by_key["common"]["source_hex"] == "#3C763D"
    assert by_key["perfect"]["source_hex"] == "#A94442"
    assert by_key["minecoin"]["source_hex"] == "#FFD578"
    assert by_key["gem_topaz"]["source_hex"] == "#FF8844"
    # Ascended is separate
    assert by_key["ascended"]["source_hex"] == "#CC5555"
    # ticket colors are verified CSS values
    assert by_key["ticket_1"]["source_hex"] == "#CC2233"
    assert by_key["ticket_8"]["source_hex"] == "#3C763D"


def test_item_identity_color_keys_cover_catalog_names() -> None:
    from minesweeper_sdk.cli.terminal import ITEM_NAME_COLOR_KEYS

    # Known catalog display names for gems, arena coins, parts, coins
    for name in (
        "Topaz", "Ruby", "Sapphire", "Amethyst", "Onyx", "Aquamarine", "Emerald", "Garnet", "Jade", "Diamond",
        "Old arena coins", "Gold arena coins", "Copper arena coins", "Silver arena coins", "Nickel arena coins",
        "Steel arena coins", "Iron arena coins", "Palladium arena coins", "Titanium arena coins", "Zinc arena coins",
        "Platinum arena coins",
        "Rare parts", "Unique parts", "Legendary parts",
        "Perfect topaz parts", "Perfect ruby parts", "Perfect sapphire parts", "Perfect amethyst parts",
        "Perfect onyx parts", "Perfect aquamarine parts", "Perfect emerald parts", "Perfect garnet parts",
        "Perfect jade parts", "Perfect diamond parts",
    ):
        assert name in ITEM_NAME_COLOR_KEYS, f"missing color key for {name}"
    # unknown/generic are not mapped
    assert "Arena tickets" not in ITEM_NAME_COLOR_KEYS
    assert "Unknown item" not in ITEM_NAME_COLOR_KEYS


def test_equipment_formatter_no_redundant_type_and_wrapped_metadata(monkeypatch) -> None:
    from minesweeper_sdk.cli.output import _render_presentation

    data = {"equipment": {"slots": {"0": {"itemId": "999001", "code": "XE-99999-G0", "quality": 21, "upgradeLevel": 1, "maxUpgradeLevel": 5, "boosted": True, "estimatedPrice": 12345, "modifiers": {"Minecoins": "+12%", "Arena tickets": "+14%"}}}}}
    view = build_profile_presentation("profile.equipment", data)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    joined = "\n".join(lines)
    assert "type Engine" not in joined
    assert "type Torpedo" not in joined
    assert "Quality: 21%" in joined
    assert "Upgraded: 1 of 5" in joined
    assert "Boosted:" in joined
    assert "Modifiers:" in joined
    # primary + metadata continuation split (metadata starts with spaces)
    assert any(line.startswith("    ") for line in lines)

    monkeypatch.setenv("COLUMNS", "40")
    style = Style(enabled=False, truecolor=False)
    rendered = _render_presentation(view, style=style, width=terminal_width())
    for line in rendered:
        assert visible_len(line) <= 40
        # no broken ANSI when disabled
        assert "\x1b[" not in line


def test_unknown_gem_punctuation_and_unknown_resource_aggregation() -> None:
    data = {
        "profile": {
            "username": "u",
            "user_stat": {
                "items": {"32": 2, "59": 1},
                "eq": {"0": None},
            },
        }
    }
    compact = build_profile_presentation("profile.show", data, detailed=False)
    detailed = build_profile_presentation("profile.show", data, detailed=True)
    assert compact and detailed
    compact_text = "\n".join(line for s in compact["sections"] for line in s["lines"])
    detailed_text = "\n".join(line for s in detailed["sections"] for line in s["lines"])
    assert "Unknown items: 2 entries" in compact_text
    assert "(ID: 32)" not in compact_text
    assert "Unknown item (ID: 32) x2" in detailed_text
    assert "Unknown item (ID: 59) x1" in detailed_text

    # Unknown gem in details should not produce malformed double paren.
    card_data = {"equipment": {"slots": {"0": {"itemId": "1", "code": "CE-00001-G0", "quality": 1, "modifiers": {"gem": "Unknown gem (ID: 11)"}}}}}
    view = build_profile_presentation("profile.equipment", card_data)
    assert view is not None
    txt = "\n".join(line for s in view["sections"] for line in s["lines"])
    assert "Unknown gem (ID: 11)" in txt
    assert "ID: 11))" not in txt


def test_styled_line_neutral_for_ordinary_stats(monkeypatch) -> None:
    from minesweeper_sdk.cli.output import _render_presentation

    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    # ensure ordinary stats are not colorized with performance/league semantics
    style = Style(enabled=True, truecolor=False)
    lines = _render_presentation(view, style=style, width=120)
    joined = "\n".join(lines)
    # rank/league/season and unknown may still be semantic; ordinary stat values should be neutral (value color)
    assert "\x1b[38;5;" in joined  # has some styling
    from minesweeper_sdk.cli.terminal import SEMANTIC_COLOR_SPECS
    perf = str(SEMANTIC_COLOR_SPECS["performance"].ansi256)
    league = str(SEMANTIC_COLOR_SPECS["league"].ansi256)
    # performance/league semantic colors should not be used for ordinary numeric stats
    assert f"38;5;{perf}m" not in joined
    # league color only appears if a league-specific label is semantically styled; "Arena points" is ordinary now
    assert f"38;5;{league}m" not in joined


def test_profile_json_redaction_and_completeness_preserved(capsys, monkeypatch, tmp_path) -> None:
    from minesweeper_sdk.auth.persistence import save_session_file
    from minesweeper_sdk.auth.session import SessionInfo
    from minesweeper_sdk.cli.main import main as cli_main

    session_file = tmp_path / "s.json"
    save_session_file(session_file, device_id="abc1234", session_token="SECRET")

    class FakePlayer:
        async def get_profile(self, user_id, timeout=None):
            return {
                "id": user_id,
                "username": "X",
                "user_stat": {"items": {"1": 3, "32": 1}},
                "raw_payload": {"token": "SECRET", "nested": {"accessToken": "SECRET2"}},
            }

    class FakeClient:
        auth = type("A", (), {"get_session_info": lambda self: SessionInfo(True, True, False, 7, "u", "abc1234", None, False, False, None, None, None, None, 1)})()
        player = FakePlayer()
        equipment = type("E", (), {})()
        async def close(self): return None
        async def connect_role(self, role="main"): return None

    async def fake_from_session_file(path):
        return FakeClient()

    import minesweeper_sdk.cli.main as cli_main_mod

    monkeypatch.setattr(cli_main_mod, "MinesweeperClient", type("X", (), {"from_session_file": staticmethod(fake_from_session_file)}))
    code = cli_main(["profile", "show", "--json", "--session-file", str(session_file)])
    out = capsys.readouterr()
    assert code == 0
    payload = json.loads(out.out)
    assert payload["ok"] is True
    # JSON remains complete and redacted
    assert payload["data"]["profile"]["raw_payload"]["token"] == "[REDACTED]"
    assert payload["data"]["profile"]["raw_payload"]["nested"]["accessToken"] == "[REDACTED]"
    assert payload["data"]["profile"]["user_stat"]["items"]["32"] == 1
    assert "presentation" in payload["data"]


def test_best_time_efficiency_mastery_win_streak_from_verified_payload() -> None:
    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    assert "Best time: 4 / 43 / 130" in lines
    assert "Efficiency: 133% / 116% / 103%" in lines
    assert "Mastery: 80 / 31 / 8" in lines
    assert "Win streak: 18 / 3 / 2" in lines
    # order preserved
    idx_bt = lines.index("Best time: 4 / 43 / 130")
    idx_eff = lines.index("Efficiency: 133% / 116% / 103%")
    idx_m = lines.index("Mastery: 80 / 31 / 8")
    idx_ws = lines.index("Win streak: 18 / 3 / 2")
    assert idx_bt < idx_eff < idx_m < idx_ws


def test_best_time_missing_when_results_absent_or_partial() -> None:
    # No time_results/eff_results => omit those lines (no fake data)
    data = _sample_profile_data()
    data["profile"].pop("time_results", None)
    data["profile"].pop("eff_results", None)
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    assert not any(line.startswith("Best time:") for line in lines)
    assert not any(line.startswith("Efficiency:") for line in lines)
    # mastery/streak still present from user_stat
    assert any(line.startswith("Mastery:") for line in lines)
    assert any(line.startswith("Win streak:") for line in lines)

    # Partial best-time (missing level 3) => omit rather than guess
    data2 = _sample_profile_data()
    data2["profile"]["time_results"] = {"1": {"duration": 4710}, "2": {"duration": 43855}}
    view2 = build_profile_presentation("profile.show", data2, detailed=False)
    assert view2 is not None
    lines2 = [line for s in view2["sections"] for line in s["lines"]]
    assert not any(line.startswith("Best time:") for line in lines2)


def test_mastery_win_streak_do_not_include_time_values() -> None:
    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    for line in [line for s in view["sections"] for line in s["lines"]]:
        if line.startswith(("Mastery:", "Win streak:")):
            assert "16.06s" not in line
            assert "22.834s" not in line
            assert "ms" not in line.lower()
            assert "time" not in line.lower()

    # detailed keeps times only in Details as labeled best records
    detailed = build_profile_presentation("profile.show", data, detailed=True)
    assert detailed is not None
    mastery_line = [line for s in detailed["sections"] for line in s["lines"] if line.startswith("Mastery:")]
    streak_line = [line for s in detailed["sections"] for line in s["lines"] if line.startswith("Win streak:")]
    assert mastery_line == ["Mastery: 80 / 31 / 8"]
    assert streak_line == ["Win streak: 18 / 3 / 2"]
    detail_lines = [line for s in detailed["sections"] if s["title"] == "Details" for line in s["lines"]]
    assert any("Mastery beginner best:" in line and "time" in line for line in detail_lines)
    assert any("Win streak beginner best:" in line and "time" in line for line in detail_lines)


def test_season_mapping_known_and_unknown_fallback(monkeypatch) -> None:
    from minesweeper_sdk.cli.profile_presentation import (
        _resolve_season_display,
        resolve_season_code,
    )

    # Verified build-1064 formula (g254): S + (season_id - 24192 + 1)
    profile = {"season_user_stat": {"season": 24323, "score": 353, "eventItems": 57}}
    label, meta = _resolve_season_display(profile, {})
    assert label == "Season S132"
    assert meta["season_id"] == 24323
    assert meta["season_code"] == "S132"
    assert meta["season_code_mapped"] is True
    assert meta["season_score"] == 353
    assert meta["season_event_items"] == 57

    # explicit mapping override takes precedence
    assert resolve_season_code(24323, mapping={"24323": "S999"}) == "S999"
    # explicit mapping table provided => no formula fallback
    assert resolve_season_code(24323, mapping={}) is None
    assert resolve_season_code(None, mapping={"24323": "S132"}) is None
    # invalid/non-numeric id => no guessed code
    assert resolve_season_code("not-a-season", mapping={}) is None

    # monkeypatch explicit override
    import minesweeper_sdk.cli.profile_presentation as pp
    monkeypatch.setattr(pp, "VERIFIED_SEASON_CODE_BY_ID", {"24323": "S999"})
    label2, meta2 = pp._resolve_season_display(profile, {})
    assert label2 == "Season S999"
    assert meta2["season_code"] == "S999"
    assert meta2["season_code_mapped"] is True


def test_season_line_uses_verified_formula_and_keeps_values() -> None:
    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    # Verified formula 24323 -> S132; score/eventItems preserved.
    assert "Season S132: 353 / 57" in lines
    assert not any("Season 24,323" in line for line in lines)


def test_league_line_uses_payload_or_mmr_derived_fallback() -> None:
    data = _sample_profile_data()
    # explicit leagueName preserved when present
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    assert "League: Iron" in lines

    # no leagueName: derive from mmr using verified build-1064 formula (m71)
    data2 = _sample_profile_data()
    us = data2["profile"]["user_stat"]
    us.pop("leagueName", None)
    us["mmr"] = 1190  # m71 => 95, tier 0 => Iron
    view2 = build_profile_presentation("profile.show", data2, detailed=False)
    lines2 = [line for s in view2["sections"] for line in s["lines"]]
    assert "League: Iron (95)" in lines2

    data3 = _sample_profile_data()
    us3 = data3["profile"]["user_stat"]
    us3.pop("leagueName", None)
    us3.pop("mmr", None)
    view3 = build_profile_presentation("profile.show", data3, detailed=False)
    lines3 = [line for s in view3["sections"] for line in s["lines"]]
    assert not any(line.startswith("League:") for line in lines3)


def test_endurance_uses_verified_points_formula_and_explicit_duration() -> None:
    data = _sample_profile_data()
    # endBestPoints=999 => remaining 86399001ms ~ 23h 59m (formula: 86400000-points)
    view = build_profile_presentation("profile.show", data, detailed=False)
    assert view is not None
    lines = [line for s in view["sections"] for line in s["lines"]]
    assert "Endurance: 23h 59m" in lines

    data2 = _sample_profile_data()
    data2["profile"]["user_stat"]["endBestDuration"] = 11040000  # explicit duration field wins
    view2 = build_profile_presentation("profile.show", data2, detailed=False)
    lines2 = [line for s in view2["sections"] for line in s["lines"]]
    assert "Endurance: 3h 4m" in lines2

    # Real observed sample: 75,333,000 points => 3h 4m 27s remaining (display short as 3h 4m)
    data3 = _sample_profile_data()
    data3["profile"]["user_stat"]["endBestPoints"] = 75333000
    view3 = build_profile_presentation("profile.show", data3, detailed=False)
    lines3 = [line for s in view3["sections"] for line in s["lines"]]
    assert "Endurance: 3h 4m" in lines3
    view3d = build_profile_presentation("profile.show", data3, detailed=True)
    detail_lines = [line for s in view3d["sections"] if s["title"] == "Details" for line in s["lines"]]
    assert any("Endurance points: 75,333,000" in line and "3:04:27 remaining" in line for line in detail_lines)



def test_rank_is_derived_from_score_via_verified_thresholds() -> None:
    # Verified build-1064: R21/g298 in assets/index-1064.js, labels in assets/en-1064.js.
    # score 494 -> rank_5 (>=400, <500) => Captain.
    data = _sample_profile_data()
    data["profile"]["user_stat"]["score"] = 494
    view = build_profile_presentation("profile.show", data, detailed=False)
    lines = [line for s in view["sections"] for line in s["lines"]]
    assert "Rank: Captain" in lines

    data2 = _sample_profile_data()
    data2["profile"]["user_stat"]["score"] = 99  # below 100 => Rookie
    view2 = build_profile_presentation("profile.show", data2, detailed=False)
    lines2 = [line for s in view2["sections"] for line in s["lines"]]
    assert "Rank: Rookie" in lines2

    data3 = _sample_profile_data()
    del data3["profile"]["user_stat"]["score"]
    view3 = build_profile_presentation("profile.show", data3, detailed=False)
    lines3 = [line for s in view3["sections"] for line in s["lines"]]
    assert not any(line.startswith("Rank:") for line in lines3)


def test_gem_11_remains_unknown_without_evidence() -> None:
    from minesweeper_sdk.cli.profile_presentation import resolve_item_display
    from minesweeper_sdk.profile_metadata import load_profile_metadata_catalog
    cat = load_profile_metadata_catalog()
    entry = resolve_item_display('11', catalog=cat, context='item')
    assert entry['resolved'] is False
    assert entry['name'] == 'Unknown item (ID: 11)'


def test_profile_equipment_does_not_fake_modifiers_or_price_from_decoded_props() -> None:
    data = _sample_profile_data()
    data["profile"]["user_stat"]["eq"] = {"0": 456382710}
    data["profile"]["user_stat"]["boosts"] = {"456382710": 1803883465739}
    view = build_profile_presentation("profile.show", data, detailed=True)
    lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    # Decoded prop indices have no verified stat-name/unit mapping in local evidence.
    assert "Minecoins" not in lines
    assert "Arena tickets" not in lines
    assert "Daily quests" not in lines
    assert "Est. price" not in lines
    assert "Modifiers:" not in lines  # omitted when unavailable (no fake)


def test_boost_timestamp_and_max_upgrade_derivation() -> None:
    data = _sample_profile_data()
    data["profile"]["user_stat"]["eq"] = {"0": 456382710}
    data["profile"]["user_stat"]["boosts"] = {"456382710": 1803883465739}
    view = build_profile_presentation("profile.show", data, detailed=True)
    lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    # g289: gem 8 => max 5; boost timestamp rendered as date (UTC)
    assert "Upgraded: 1 of 5" in lines
    assert "Boosted: until 2027-03-01 UTC" in lines
    assert "Quality: 21%" in lines
    assert "Gem: Garnet (ID 8)" in lines

    # Different item gets its own timestamp (no shared hardcoded duration).
    data2 = _sample_profile_data()
    data2["profile"]["user_stat"]["eq"] = {"1": 456382711}
    data2["profile"]["user_stat"]["boosts"] = {"456382711": 1798702800000}  # 2026-12-31 05:00:00Z
    view2 = build_profile_presentation("profile.show", data2, detailed=True)
    lines2 = "\n".join(line for s in view2["sections"] for line in s["lines"])
    assert "Boosted: until 2026-12-31 UTC" in lines2
