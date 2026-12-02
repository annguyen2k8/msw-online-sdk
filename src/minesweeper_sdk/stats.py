"""Statistics parsing and deterministic player comparison utilities."""

from typing import Any

from .models import (
    PlayerComparison,
    PlayerProfile,
    PlayerStatistics,
    SeasonStatistics,
    StatisticDifference,
)

_ALL_TIME_KEY_MAP = {
    "season": "season",
    "score": "score",
    "exp": "exp",
    "expAll": "exp_all",
    "coins": "coins",
    "coinsAll": "coins_all",
    "coinsSeason": "coins_season",
    "gemsAll": "gems_all",
    "games": "games",
    "winsAll": "wins_all",
    "timeAll": "time_all_ms",
    "bbbvAll": "bbbv_all",
    "arenaCoinsAll": "arena_coins_all",
    "masteryPoints": "mastery_points",
    "wsPoints": "ws_points",
    "timePoints": "time_points",
    "effPoints": "eff_points",
    "arenaPoints": "arena_points",
    "mmr": "mmr",
    "scoreRank": "score_rank",
    "mmrRank": "mmr_rank",
}

_SEASON_KEY_MAP = {
    "season": "season",
    "score": "score",
    "exp": "exp",
    "coinsSeason": "coins_season",
    "games": "games",
    "winsAll": "wins_all",
    "timeAll": "time_all_ms",
    "bbbvAll": "bbbv_all",
    "masteryPoints": "mastery_points",
    "wsPoints": "ws_points",
    "timePoints": "time_points",
    "effPoints": "eff_points",
    "arenaPoints": "arena_points",
    "mmr": "mmr",
}

_COMPARABLE_ALL_TIME_FIELDS = (
    "score",
    "exp",
    "exp_all",
    "coins",
    "coins_all",
    "coins_season",
    "gems_all",
    "games",
    "wins_all",
    "time_all_ms",
    "bbbv_all",
    "arena_coins_all",
    "mastery_points",
    "ws_points",
    "time_points",
    "eff_points",
    "arena_points",
    "mmr",
)

_COMPARABLE_SEASON_FIELDS = (
    "score",
    "exp",
    "coins_season",
    "games",
    "wins_all",
    "time_all_ms",
    "bbbv_all",
    "mastery_points",
    "ws_points",
    "time_points",
    "eff_points",
    "arena_points",
    "mmr",
)


def parse_player_statistics(raw: dict[str, Any] | None) -> PlayerStatistics | None:
    """Parse PlayerProfile.user_stat into PlayerStatistics without coercing None to 0."""
    if not isinstance(raw, dict):
        return None
    kwargs: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for k, v in raw.items():
        mapped = _ALL_TIME_KEY_MAP.get(k)
        if mapped is not None:
            kwargs[mapped] = v
        else:
            extra[k] = v
    kwargs["extra"] = extra
    return PlayerStatistics(**kwargs)


def parse_season_statistics(raw: dict[str, Any] | None) -> SeasonStatistics | None:
    """Parse PlayerProfile.season_user_stat into SeasonStatistics without coercing None to 0."""
    if not isinstance(raw, dict):
        return None
    kwargs: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for k, v in raw.items():
        mapped = _SEASON_KEY_MAP.get(k)
        if mapped is not None:
            kwargs[mapped] = v
        else:
            extra[k] = v
    kwargs["extra"] = extra
    return SeasonStatistics(**kwargs)


def _compute_diff(field_name: str, val_a: int | float, val_b: int | float) -> StatisticDifference:
    diff = val_a - val_b
    pct = None if val_b == 0 else (diff / val_b) * 100.0
    return StatisticDifference(
        field=field_name,
        value_a=val_a,
        value_b=val_b,
        difference=diff,
        percent_difference=pct,
    )


def compare_players(profile_a: PlayerProfile, profile_b: PlayerProfile) -> PlayerComparison:
    """Deterministically compare verified statistics between two PlayerProfile objects."""
    stats_a = parse_player_statistics(profile_a.user_stat)
    stats_b = parse_player_statistics(profile_b.user_stat)

    all_time_diffs: dict[str, StatisticDifference] = {}
    missing: list[str] = []

    for fname in _COMPARABLE_ALL_TIME_FIELDS:
        va = getattr(stats_a, fname) if stats_a is not None else None
        vb = getattr(stats_b, fname) if stats_b is not None else None
        if isinstance(va, (int, float)) and not isinstance(va, bool) and isinstance(vb, (int, float)) and not isinstance(vb, bool):
            all_time_diffs[fname] = _compute_diff(fname, va, vb)
        else:
            missing.append(f"all_time.{fname}")

    # Compare all_talent_points if both are numeric
    if (
        isinstance(profile_a.all_talent_points, (int, float))
        and not isinstance(profile_a.all_talent_points, bool)
        and isinstance(profile_b.all_talent_points, (int, float))
        and not isinstance(profile_b.all_talent_points, bool)
    ):
        all_time_diffs["all_talent_points"] = _compute_diff(
            "all_talent_points",
            profile_a.all_talent_points,
            profile_b.all_talent_points,
        )
    else:
        missing.append("all_time.all_talent_points")

    # Compare seasonal statistics only if both exist and share the same season
    season_a = parse_season_statistics(profile_a.season_user_stat)
    season_b = parse_season_statistics(profile_b.season_user_stat)
    season_diffs: dict[str, StatisticDifference] = {}
    season_mismatch = False

    if season_a is not None and season_b is not None:
        if season_a.season != season_b.season:
            season_mismatch = True
        else:
            for fname in _COMPARABLE_SEASON_FIELDS:
                va = getattr(season_a, fname)
                vb = getattr(season_b, fname)
                if isinstance(va, (int, float)) and not isinstance(va, bool) and isinstance(vb, (int, float)) and not isinstance(vb, bool):
                    season_diffs[fname] = _compute_diff(fname, va, vb)
                else:
                    missing.append(f"season.{fname}")
    elif season_a is not None or season_b is not None:
        season_mismatch = True

    return PlayerComparison(
        player_a_id=profile_a.id,
        player_b_id=profile_b.id,
        player_a_username=profile_a.username,
        player_b_username=profile_b.username,
        all_time=all_time_diffs,
        season=season_diffs,
        missing_fields=tuple(missing),
        season_mismatch=season_mismatch,
    )
