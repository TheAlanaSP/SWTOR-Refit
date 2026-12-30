<p align="center">
  <img src="docs/banner.svg" width="100%" alt="SWTOR Refit · GR2 tools for Blender 4.5 and newer">
</p>

<p align="center">
  <strong>Fit an outfit to seven other body types, position jetpack effects and edit weapon attachments in Blender.</strong>
</p>
<p align="center">
  <a href="docs/guide.md">User guide</a> &nbsp; · &nbsp;
  <a href="https://github.com/SWTOR-Slicers/WikiPedia/wiki">SWTOR Slicers Wiki</a> &nbsp; · &nbsp;
  <a href="https://discord.gg/NZadazQAcH">Slicers Discord</a> &nbsp; · &nbsp;
  <a href="https://github.com/TheAlanaSP/SWTOR-Refit/issues">Report a bug</a>
</p>

## Install SWTOR Refit

**Blender 4.5 or newer** · Use SWTOR IO Tools for GR2 import and export.

If you already have the legacy SWTOR Edit or Refit add-on enabled, disable it and restart Blender before installing the extension. Both versions register the same tools.

[![Drag and drop into Blender](docs/install.svg)][install]

Drag the button or [drag this text link][install] into Blender's 3D Viewport. If Blender asks to add the repository, confirm it and drag the link a second time to install Refit. Allow online access for downloads and update checks.

**Prefer a manual install?** [Download the extension ZIP][download] and choose **Edit → Preferences → Add-ons → ▾ → Install from Disk**. Select the ZIP without extracting it.

Open the 3D Viewport, press **N** and choose **SWTOR → Refit**.

<details>
<summary><strong>Updates and manual repository setup</strong></summary>

If you installed from disk or dragging a link is unavailable, open **Preferences → Get Extensions → Repositories → + → Add Remote Repository**. Paste the [repository URL][repository] below, then install SWTOR Refit from that repository.

```text
https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/index.json
```

Enable **Check for Updates on Startup** for the repository to get notifications. Install available updates in **Get Extensions**. An isolated ZIP install does not subscribe you to this feed.

</details>

## What can I do with Refit?

| Sidebar tab | Tools |
| --- | --- |
| **Data** | Copy selected GR2 properties from one source to multiple meshes. Review the overwrite setting before applying. |
| **Weapon** | Preview five weapon presets, move the handles or create custom points. Cancel to keep the original records. |
| **Creature** | Edit attachments relative to rest bones. Missing bones preview at the root so you can fix their parent. |
| **Outfits** | Position single, dual or quad thrusters. Refit copies to one or all other body types. |

**Outfit Refit is in beta.** Check cloth, seams and clipping in game. To generate seven sets of copies, enable **Show All Body Types** under the cog, then select **All Body Types** as your target.

**Weapon presets** include Blaster Pistol, Assault Cannon, Lightsaber, Dualsaber and Vibrosword. Blaster Rifle, Sniper Rifle and Double-Bladed Vibrosword support manual editing while their presets are pending.

---

Created by **AlanaSP** · [GPL-3.0-or-later](LICENSE) for the add-on code · [Source guide](docs/source.md) · [Build and publish](docs/publishing.md)

[install]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/swtor_refit-1.0.0.zip?repository=https%3A%2F%2Fraw.githubusercontent.com%2FTheAlanaSP%2FSWTOR-Refit%2Fmain%2Fextensions%2Findex.json&blender_version_min=4.5.0
[download]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/swtor_refit-1.0.0.zip
[repository]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/index.json
