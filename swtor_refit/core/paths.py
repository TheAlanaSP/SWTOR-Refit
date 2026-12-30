"""Paths inside the installed extension, independent of the open blend file."""

from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
IMAGES = ASSETS / "images"
ATTACHMENT_DATA = ASSETS / "attachments"
OUTFIT_DATA = ASSETS / "outfits"
