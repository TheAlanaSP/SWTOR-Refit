"""Build the Blender extension, its matching index and GitHub install links."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--blender", default="blender")
parser.add_argument("--repository", required=True, help="GitHub owner/repository")
parser.add_argument("--branch", default="main")
args = parser.parse_args()
if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repository):
    parser.error("Use owner/repository")
source = root / "swtor_refit"
info = tomllib.loads((source / "blender_manifest.toml").read_text("utf8"))
base = (
    f"https://raw.githubusercontent.com/{args.repository}/{quote(args.branch, safe='')}/extensions/"
)
index = base + "index.json"


def blender(*cmd):
    subprocess.run(
        [
            args.blender,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--command",
            "extension",
            *cmd,
        ],
        check=True,
    )


# build in an empty folder so the index only advertises the new version
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    package = stage / "source"
    shutil.copytree(source, package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # the legacy zip still needs bl_info but extension installs read the manifest
    shutil.copyfile(root / "LICENSE", package / "LICENSE")
    init = package / "__init__.py"
    code = re.sub(
        r"^bl_info = \{.*?^\}\s*",
        "",
        init.read_text("utf8"),
        count=1,
        flags=re.MULTILINE | re.DOTALL,
    )
    init.write_text(code, encoding="utf8")
    dest = stage / "extensions"
    dest.mkdir()
    blender("validate", str(package))
    blender("build", "--source-dir", str(package), "--output-dir", str(dest))
    (archive,) = dest.glob("*.zip")
    blender("validate", str(archive))
    blender("server-generate", "--repo-dir", str(dest))
    listing = dest / "index.json"
    (entry,) = json.loads(listing.read_text("utf8"))["data"]
    binary = archive.read_bytes()
    assert entry["archive_size"] == len(binary)
    assert entry["archive_hash"] == "sha256:" + hashlib.sha256(binary).hexdigest()
    assert entry["id"] == info["id"] and entry["version"] == info["version"]
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        # check every module and bundled asset made it into the extension
        expected = {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file()}
        missing = expected.difference(z.namelist())
        if missing:
            raise ValueError(f"Missing extension files: {sorted(missing)}")
    url = urljoin(index, entry["archive_url"])
    assert url == base + archive.name
    drop = (
        url
        + "?"
        + urlencode(dict(repository=index, blender_version_min=info["blender_version_min"]))
    )
    readme = root / "README.md"
    page = readme.read_text("utf8")
    for key, link in [("install", drop), ("download", url), ("repository", index)]:
        page, n = re.subn(r"^\[" + key + r"\]: .*$", f"[{key}]: {link}", page, flags=re.MULTILINE)
        assert n == 1, key
    out = root / "extensions"
    out.mkdir(exist_ok=True)
    shutil.copyfile(archive, out / archive.name)
    shutil.copyfile(listing, out / listing.name)
    readme.write_text(page, encoding="utf8")
    print(drop)
