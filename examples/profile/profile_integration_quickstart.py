"""Pure-data profile integration example (no network, no credentials).

This example combines already-fetched snapshot objects. It uses local-only model
instances to show provenance/conflict/unresolved handling.
"""

from minesweeper_sdk import (
    EquipmentSnapshot,
    PlayerProfile,
    UserItemsInventory,
    UserProfileSummary,
    integrate_profile_data,
)

detail = PlayerProfile(
    id=7,
    username="alice",
    country="VN",
    raw_payload={"user": {"id": 7, "username": "alice", "country": "VN"}},
)
info = UserProfileSummary(id=7, username="bob", country="VN")  # conflicting username candidate
items = UserItemsInventory(user_id=7, user_coins=100, items={"1": 2, "999999": 1}, eq={"0": "352202662"}, tokens_used=None, ct=None, custom_talent_data=None)
equipment = EquipmentSnapshot(slots={"0": {"itemType": "352202662"}}, available_eq_items={"352202662": 1})

integrated = integrate_profile_data(
    detail=detail,
    info=info,
    items=items,
    equipment=equipment,
    resolve_metadata=True,
    source_build="1064",
    source_locale="en",
)

print("username state:", integrated.fields["username"].state.value)
for c in integrated.fields["username"].candidates:
    print(" candidate:", c["source"]["endpoint"], c["path"], "=>", c["value"])

print("conflicts:", [c.field for c in integrated.conflicts])
print("unresolved count:", len(integrated.unresolved))
for u in integrated.unresolved[:3]:
    print(" unresolved:", u.get("path"), u.get("raw_id"), u.get("resolution_status"))
