"""Offline example: normalize player statistics and compare two PlayerProfile objects."""

from minesweeper_sdk import PlayerProfile, compare_players


def main() -> None:
    profile_a = PlayerProfile(
        id=5071,
        username="alex",
        country="UA",
        user_stat={"score": 120, "expAll": 5000, "coins": 300, "games": 100, "winsAll": 40, "timeAll": 1800000},
        all_talent_points=10,
    )
    profile_b = PlayerProfile(
        id=336987,
        username="Alex  Freest",
        country="UA",
        user_stat={"score": 70, "expAll": 3288, "coins": 1578, "games": 141, "winsAll": 28, "timeAll": 3026809},
        all_talent_points=0,
    )
    comparison = compare_players(profile_a, profile_b)
    print("Comparison:", comparison.to_dict())


if __name__ == "__main__":
    main()
