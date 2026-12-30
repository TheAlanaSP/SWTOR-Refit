# SWTOR Refit user guide

[Installation](../README.md#install-swtor-refit)

## Attachment display

Click the cog beside Wiki to adjust the shape, size, name labels and visibility through meshes for Weapon and Creature handles. Size 1 uses the automatic mesh-relative size. These settings update the viewport immediately and are stored in Blender's add-on preferences. They do not alter the exported attachment data.

## Data transfer

1. Select the source mesh and click **Use Active Mesh**, or choose it with the source picker.
2. Choose the metadata categories using the checkboxes.
3. Select the target meshes in the viewport. The source is excluded if it is also selected.
4. Click **Transfer to Selected Meshes** and review the confirmation.

By default, **Attachment records** is the only selected category and **Overwrite existing data** is on. The **Refit** panel can be collapsed using its native Blender header. Tool Tabs and GR2 Data Transfer remain visible while it is open.

Existing entries are kept unless **Overwrite existing data** is enabled. Only properties present on the source are copied. The transfer supports flags and LOD, attachment records, material metadata, bone bounds, the original mesh name and other GR2 properties. Copying a mesh name changes the name used by the exporter. Bone bounds may need updating for changed geometry.

**Source grouping** is off by default. The new IO Tools use source IDs and mesh indices to group exports. Copying these identifiers can group targets with the source or create duplicate indices. Enable it only when deliberately rebuilding a source group.

The tool leaves mesh geometry, Blender material slots, vertex groups and weights unchanged. Material metadata and collision summaries do not contain the underlying materials or collision payload.

## Outfit Refit (BETA)

Fitting is automatic. Points close to the body follow local shape changes. Outer layers sample a wider area. The tool recognises separate shoulder plates from their position, geometry and skin weights. Weighted Cloth bones and additional GR2 bones absent from the base and linked skeletons indicate possible cloth. Long hanging pieces ease towards the hem. Check custom rigs, as extra bones may have other uses. This changes rest geometry only and leaves weights and .clo files intact.

BMN and BFN conversions can also use 2,484 paired outer landmarks from the original Havoc sets. The tool measures how closely the mesh matches these points before blending the additional data. Other body pairs use the body landmarks, shoulder and cloth handling alone.

Select the outfit meshes in Object Mode and open **Outfits**. Check the detected source body type or select it manually, then choose the target. Align the outfit with the original body at the world origin in its unposed state. Reference scale 1 matches Character Body Type Reference.blend. Use 10 if the actual scene geometry is ten times larger. The import_scale property does not set this value.

Optionally choose the matching target skeleton in the same position and scale. Leave this blank for unbound copies. **Fit Selected Copies** creates a new collection and selects the results. Hide the originals to inspect the fit. Existing vertex groups and weights are copied. The tool does not create weights, retarget animations or regenerate GR2 bone bounds. It clears source grouping IDs on copies and replaces matching body tags in GR2 mesh names. Check material names, bounds, attachments, custom normals and clipping before exporting individual pieces. Shape keys, bone parenting, object animation and constraints are unsupported.

Enable **Show All Body Types** in the cog menu to reveal **All Body Types** in the target dropdown. Each of the other seven bodies gets its own hidden collection. Use the Outliner eye to show a result. This keeps the originals selected and leaves copies unbound. Legacy Scaling uses the 0.8.8 fit.

The tool estimates local changes from 2,865 paired points derived from the eight reference bodies. It uses body UVs during reference preparation only. Custom outfit meshes can use their own topology and UVs. Heads, rigid details, loose cloth and overlapping layers may need manual adjustments.

## Weapon attachments

Select an editable mesh in Object Mode and open **Weapon**.

- **Modify Attachments** opens a temporary session with any existing records, or an empty session if the mesh has no attachment data.
- Move or rotate the viewport handles. Select a handle to edit its GR2 name and parent bone. **Add** places a new handle at the 3D cursor. **Remove** removes the selected handle from the session.
- **Apply Attachments** writes the records to the mesh after confirmation. **Cancel Editing** discards the session and leaves the source data unchanged.

Weapon previews use the mesh file frame. The import-scale custom property is ignored. The actual object transform and the imported axis-conversion setting are used.

### Presets

Select a preset and click **Preview Preset**. Adjust the handles to the weapon before applying. **Apply Attachments** replaces the existing list. **Cancel Editing** keeps the original records.

| Preset | Attachment points |
| --- | ---: |
| Blaster Pistol | 9 |
| Assault Cannon | 13 |
| Lightsaber | 3 |
| Dualsaber | 6 |
| Vibrosword | 3 |

Blaster Rifle, Sniper Rifle and Double-Bladed Vibrosword remain disabled until references are available. **Modify Attachments** still works for these weapons. All five included presets use the original GR2 transforms relative to `character_attach`. The ZIP contains the data, so no reference scene is needed for installation.

The add-on changes GR2 metadata in Blender. Use SWTOR IO Tools to export the mesh and verify the result in game.

## Creature attachments

Select a mesh and open **Creature**. A parent armature or armature modifier takes priority. For an unparented mesh, choose a reference skeleton. This choice is remembered in the scene. Editing a rigged mesh from Weapon automatically opens Creature.

Creature handles use the named bone's rest frame, including the IO Tools bone rotation correction. The editor derives any uniform baked skeleton scale from the imported bone data and actual rest positions. It ignores the import-scale custom property and current pose. Align a manually selected reference skeleton with the mesh before editing. Ambiguous bone names or an indeterminate scale prevent editing until the rig is corrected.

If an attachment's parent bone is absent, the editor previews it relative to the skeleton root. This assumes the stored matrix can be interpreted in root space. The original parent name is retained on Apply unless you choose another bone in the editor. Select a real bone to reparent the handle while keeping its local GR2 transform, or leave the missing name intact. The armature itself is unchanged. A unique usable root is required for this fallback.

Changing a handle's parent bone moves the handle with the new bone while keeping its local GR2 transform. Apply writes the records after confirmation. Cancel leaves the original records unchanged. Creature presets are reserved in the code until coordinates are supplied.

## Jetpack attachments

Select one editable outfit mesh and check the body type on **Outfits**. Choose **Single**, **Dual** or **Quad**, then **Position Thrusters**. Single writes both primary records at the same point. Quad adds a secondary pair. Move or rotate the guides and choose the parent bones. **Both** selects a pair together.

**Overwrite existing attachments** is on by default and replaces the entire attachment list, including unrelated effects. Turn it off to update matching thrusters and preserve other records. Refitting retargets jetpack points on the copies.
