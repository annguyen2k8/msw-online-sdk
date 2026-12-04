"""Static-observed metadata resolution example (no network, no credentials)."""

from minesweeper_sdk import (
    classify_inventory_item_id,
    decode_equipment_item_type,
    load_profile_metadata_catalog,
    resolve_inventory_metadata,
)

catalog = load_profile_metadata_catalog()  # bundled en-1064 static catalog
print("catalog:", catalog.provenance.build, catalog.provenance.locale)

# Known static-observed catalog IDs.
for raw_id in ["1", "51"]:
    r = resolve_inventory_metadata(raw_id, catalog=catalog)
    print(raw_id, "=>", r.category, r.resolution_status.value, r.display_name)

# Unknown/ambiguous in requested category context: no fabricated name.
ambiguous = resolve_inventory_metadata("999999", category="gem", catalog=catalog)
print("999999 as gem =>", ambiguous.resolution_status.value, ambiguous.display_name)

decoded = decode_equipment_item_type("352202662")
print("decoded type/gem/rarity:", decoded.type_id, decoded.gem_id, decoded.rarity_id)
print("category hint:", classify_inventory_item_id("352202662"))
