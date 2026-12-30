"""Weapon attachment presets. Populate only from verified GR2 records."""

import json
from copy import deepcopy
from functools import lru_cache

from ..core.paths import ATTACHMENT_DATA

# keep the old keys and order so saved selections still point to the same weapons
PRESET_ITEMS = (
    ("PISTOL", "Blaster Pistol", "Blaster pistol attachment preset"),
    ("RIFLE", "Blaster Rifle", "Blaster rifle attachment preset"),
    ("SNIPER", "Sniper Rifle", "Sniper rifle attachment preset"),
    ("ASSAULT_CANNON", "Assault Cannon", "Assault cannon attachment preset"),
    ("LIGHT_SABER", "Lightsaber", "Lightsaber attachment preset"),
    ("DUAL_SABER", "Dualsaber", "Dualsaber attachment preset"),
    ("ELECTRO_BLADE", "Vibrosword", "Vibrosword attachment preset"),
    ("ELECTRO_STAFF", "Double-Bladed Vibrosword", "Double-bladed vibrosword attachment preset"),
)
LABELS = {key: label for key, label, _ in PRESET_ITEMS}


@lru_cache(maxsize=1)
def library():
    return json.loads((ATTACHMENT_DATA / "weapon_presets.json").read_text(encoding="utf8"))


def get_records(key):
    # give the editor its own copy so moving a point doesn't change the preset for the next weapon
    records = library().get(key)
    return deepcopy(records) if records is not None else None
