from __future__ import annotations

import io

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
            "user_stat": {
                "tr": 494,
                "games": 5752,
                "winsAll": 1012,
                "exp": 191039,
                "score": 12345,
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
                "ws1": 18,
                "ws2": 3,
                "ws3": 2,
                "arenaPoints": 6,
                "arenaDuration": 8307807,
                "leagueName": "Iron",
                "season": 132,
                "coinsSeason": 353,
                "items": {"1": 3, "17": 3, "32": 2},
                "eq": {"0": 456382710, "4": None},
                "wins1": 640,
                "wins2": 117,
                "wins3": 31,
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
    assert "Performance" in titles
    assert "Resources" in titles
    # compact should not include raw/details sections
    assert "Raw details (redacted)" not in titles
    assert "Bio" not in titles  # compact hides bio


def test_profile_detailed_view_includes_records_and_bio() -> None:
    data = _sample_profile_data()
    view = build_profile_presentation("profile.show", data, detailed=True)
    assert view is not None
    assert view["kind"] == "profile_show_detailed"
    titles = [s["title"] for s in view["sections"]]
    assert "Records & Wins" in titles
    assert "Bio" in titles
    all_lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    assert "Beginner: 640 wins" in all_lines
    assert "I often play msw online cuz its fun" in all_lines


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
                "0": {"itemId": "1", "code": "CE-00001-G0", "quality": 10, "upgradeLevel": 1, "maxUpgradeLevel": 5, "modifiers": {"Minecoins": "+1%"}},
                "1": {"itemId": "2", "code": "RH-06077-G1", "quality": 21, "upgradeLevel": 1, "maxUpgradeLevel": 5, "modifiers": {"Minecoins": "+12%", "Arena tickets": "+14%"}},
            },
            "availableEqItems": [
                {"itemId": "3", "code": "UT-11111-G2", "quality": 50},
                {"itemId": "4", "code": "LR-22222-G3", "quality": 99},
                {"itemId": "5", "code": "PS-33333-G4", "quality": 200},
            ],
        }
    }
    view = build_profile_presentation("profile.equipment", data)
    assert view is not None
    lines = "\n".join(line for s in view["sections"] for line in s["lines"])
    for code in ("CE-00001-G0", "RH-06077-G1", "UT-11111-G2", "LR-22222-G3", "PS-33333-G4"):
        assert code in lines
    for tag in ("[COMMON]", "[RARE]", "[UNIQUE]", "[LEGENDARY]", "[PERFECT]"):
        assert tag in lines
    assert "Modifiers:" in lines
    assert "Minecoins: +12%" in lines


def test_equipment_unknown_prefix_does_not_fake_rarity() -> None:
    data = {"equipment": {"availableEqItems": [{"itemId": "9", "code": "XE-99999-G0", "quality": 1}]}}
    view = build_profile_presentation("profile.equipment", data)
    assert view is not None
    text = "\n".join(line for s in view["sections"] for line in s["lines"])
    assert "XE-99999-G0" in text
    assert "[COMMON]" not in text
    assert "[RARE]" not in text
    assert "[UNIQUE]" not in text
    assert "[LEGENDARY]" not in text
    assert "[PERFECT]" not in text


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
                "availableEqItems": [{"itemId": "999999", "code": "PS-33333-G4", "quality": 200}],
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
    assert "[RARE]" in out.out
    assert "[PERFECT]" in out.out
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
