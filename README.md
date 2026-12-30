<p align="center">
  <img src="docs/logo.png" width="480" alt="SWTOR Refit">
</p>

<p align="center">
  Refit outfits across all eight SWTOR body types, edit attachments and transfer GR2 data.<br>
  <strong>Built for Blender 4.5+</strong>
</p>

<p align="center">
  <a href="#key-features">Key Features</a> &nbsp;•&nbsp;
  <a href="#requirements">Requirements</a> &nbsp;•&nbsp;
  <a href="#installation">Installation</a> &nbsp;•&nbsp;
  <a href="#support">Support</a> &nbsp;•&nbsp;
  <a href="#report-a-bug">Report a Bug</a>
</p>
<br />

<a name="key-features"></a>
## Key Features

- **Outfit Refit (BETA)**<p>Fit a single piece or a complete outfit to another body type. Create copies for all seven other body types in one go and keep the originals intact. Outfit fitting is still in beta. Check cloth, seams and armour for clipping in game. Some pieces may need a little manual adjustment.</p>
- **Jetpack thrusters**<p>Position single, dual or quad thrusters with visual guides. Refit carries their attachment points over to the new body type.</p>
- **Weapon attachments**<p>Add custom points or start with a Blaster Pistol, Assault Cannon, Lightsaber, Dualsaber or Vibrosword preset.</p>
- **Creature attachments**<p>Move effects between bones and repair attachments that reference missing bones.</p>
- **GR2 data transfer**<p>Copy attachment records, material metadata, bone bounds and other GR2 properties from one mesh to several others.</p>
<br />

<a name="requirements"></a>
## Requirements

- [Blender](https://www.blender.org/download/) 4.5 or newer.
- **SWTOR IO Tools** for importing and exporting GR2 files.
<br />

<a name="installation"></a>
## Installation
<br />

[![Drag and drop into Blender](docs/install.svg)][install]

1. Drag the button or [this install link][install] into Blender’s 3D Viewport.
2. If Blender asks to add the Refit repository, confirm it and drag the link in again.
3. Confirm the installation. Allow online access in Blender for downloads and update checks.

### Manual install

1. [Download the Refit extension ZIP][download] and leave it zipped.
2. In Blender, open **Edit → Preferences → Add-ons**.
3. Open the **▾** menu, choose **Install from Disk** and select the downloaded ZIP.

<details>
<summary>Set up update notifications</summary>

If you installed from disk, add the [Refit repository][repository] under **Preferences → Get Extensions → Repositories → + → Add Remote Repository**. Paste the URL below and install Refit from that repository.

```text
https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/index.json
```

Enable **Check for Updates on Startup** for the repository. You can install available updates under **Get Extensions**.

</details>
<br />

<a name="support"></a>
## Support

- [Refit User Guide](docs/guide.md) – Learn how to fit outfits, position thrusters and edit attachments.
- [SWTOR Slicers Wiki](https://github.com/SWTOR-Slicers/WikiPedia/wiki) – Find guides for working with SWTOR game assets.
- [SWTOR Slicers Discord](https://discord.gg/NZadazQAcH) – Ask questions and share your work with the community.
<br />

<a name="report-a-bug"></a>
## Report a Bug

[Open a GitHub issue](https://github.com/TheAlanaSP/SWTOR-Refit/issues/new) with your Blender and Refit versions, the steps to reproduce the problem and what you expected to happen. For fitting issues, include the source and target body types and a screenshot if possible.

---

Created by **AlanaSP** · [GPL-3.0-or-later](LICENSE) · [Source guide](docs/source.md) · [Build and publish](docs/publishing.md)

[install]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/swtor_refit-1.0.0.zip?repository=https%3A%2F%2Fraw.githubusercontent.com%2FTheAlanaSP%2FSWTOR-Refit%2Fmain%2Fextensions%2Findex.json&blender_version_min=4.5.0
[download]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/swtor_refit-1.0.0.zip
[repository]: https://raw.githubusercontent.com/TheAlanaSP/SWTOR-Refit/main/extensions/index.json
