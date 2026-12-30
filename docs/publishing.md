# Publishing SWTOR Refit

Extract the GitHub bundle and upload its contents to the root of the public `TheAlanaSP/SWTOR-Refit` repository on `main`. Keep the ZIP inside `extensions` intact. The [install links](../README.md#install-swtor-refit) use those exact paths.

## Future versions

Update the version in `swtor_refit/blender_manifest.toml` and the matching legacy `bl_info` in `__init__.py`. From the repository root, use Python 3.11 or newer and Blender 4.5 to run

```powershell
python tools/build_extension.py --repository TheAlanaSP/SWTOR-Refit --blender "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
```

Publish the source changes, README, new extension ZIP and generated index together. Repacking the extension changes its checksum and requires a fresh index.
