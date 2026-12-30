"""Resolve GR2 attachment frames against imported skeleton rest bones."""

import math
from statistics import median

from mathutils import Matrix

from .transforms import decode_matrix, import_frame


def linked_rig(owner):
    """Prefer an armature in the parent chain, then an Armature modifier."""
    if not owner or owner.type != "MESH":
        return None
    parent = owner.parent
    while parent:
        if parent.type == "ARMATURE":
            return parent
        parent = parent.parent
    return owner.find_armature()


def matching_bones(rig, name):
    if not rig or rig.type != "ARMATURE" or not name:
        return []
    # blender can rename a bone on import so check the name from the file as well
    return [bone for bone in rig.data.bones if bone.name == name or bone.get("gr2_name") == name]


def find_bone(rig, name):
    matches = matching_bones(rig, name)
    if len(matches) != 1:
        raise ValueError(f'Cannot resolve a unique reference bone for "{name}".')
    bone = matches[0]
    if "gr2_root_to_bone" not in bone or "gr2_mirror_axis" in bone:
        raise ValueError(f'Bone "{name}" needs an unmirrored GR2 rest transform.')
    return bone


def root_bone_name(rig):
    """Find a usable root without creating or modifying skeleton bones."""
    if not rig or rig.type != "ARMATURE":
        raise ValueError("Choose an imported GR2 reference skeleton.")
    roots = [bone for bone in rig.data.bones if bone.parent is None]
    named = [bone for bone in roots if bone.get("gr2_name", bone.name).lower() == "root"]
    candidates = named if len(named) == 1 else roots
    if len(candidates) != 1:
        raise ValueError("Cannot identify a unique skeleton root for missing attachment bones.")
    name = candidates[0].get("gr2_name", candidates[0].name)
    find_bone(rig, name)
    return name


def attachment_bone(rig, name):
    """Use the root as a preview frame only when the GR2 parent is absent.

    The original parent name remains in the attachment record until the user
    explicitly selects another bone.
    """
    matches = matching_bones(rig, name)
    # only fall back to the root if the bone is missing, guessing
    # between two matches could move the effect
    if matches:
        find_bone(rig, name)
        return name, False
    return root_bone_name(rig), True


def file_bone_name(rig, name):
    """Translate a Blender bone name back to its unique GR2 name."""
    bone = find_bone(rig, name)
    original = bone.get("gr2_name", bone.name)
    if find_bone(rig, original) != bone:
        raise ValueError(f'GR2 bone name "{original}" is ambiguous.')
    return original


def raw_rest(bone):
    values = list(bone.get("gr2_root_to_bone", ()))
    if len(values) != 16:
        raise ValueError(f'Bone "{bone.name}" has no valid GR2 inverse bind matrix.')
    # the file gives us root to bone, we need the other way round to place the attachment
    inverse = decode_matrix(values)
    if abs(inverse.determinant()) < 1e-12:
        raise ValueError(f'Bone "{bone.name}" has a singular GR2 inverse bind matrix.')
    return inverse.inverted()


def baked_scale(rig):
    """Infer uniform scale baked into bone heads, excluding object-level scale.

    Compare distances in the GR2 rest pose with distances in armature-local
    space. No import_scale custom property is used.
    """
    if not rig or rig.type != "ARMATURE":
        raise ValueError("Choose an imported GR2 reference skeleton.")
    pairs = []
    for bone in rig.data.bones:
        if "gr2_root_to_bone" not in bone or "gr2_mirror_axis" in bone:
            continue
        pairs.append((raw_rest(bone).translation, bone.matrix_local.translation.copy()))
    if not pairs:
        raise ValueError("The reference skeleton has no GR2 rest matrices.")
    origin, actual_origin = pairs[0]
    ratios = []
    for point, actual in pairs[1:]:
        distance = (point - origin).length
        if distance > 1e-5:
            ratios.append((actual - actual_origin).length / distance)
    if not ratios:
        # if we've only got one bone away from the origin we can still
        # use its distance from the origin
        for point, actual in pairs:
            if point.length > 1e-5:
                ratios.append(actual.length / point.length)
    if not ratios:
        raise ValueError("Cannot infer the reference skeleton unit scale from its rest bones.")
    # if the bones disagree on the scale we'd end up placing the
    # effects at different distances from the rig
    scale = median(ratios)
    if (
        not math.isfinite(scale)
        or scale <= 1e-8
        or any(abs(r - scale) > scale * 0.01 for r in ratios)
    ):
        raise ValueError("The reference skeleton does not have a consistent uniform rest scale.")
    return scale


def bone_frame(rig, name, scale):
    """Map raw GR2 bone-local coordinates to world space at the rest pose."""
    bone = find_bone(rig, name)
    correction = bone.get("gr2_rest_correction")
    if correction is not None:
        values = list(correction)
        if len(values) != 9:
            raise ValueError(f'Bone "{name}" has an invalid GR2 rest correction.')
        correction = Matrix([values[i : i + 3] for i in range(0, 9, 3)]).to_4x4()
        if abs(correction.determinant()) < 1e-12:
            raise ValueError(f'Bone "{name}" has a singular rest correction.')
        # undo the rotation fix on the bone so the attachment uses the same axes it had in game
        file_axes = bone.matrix_local @ correction.inverted()
    else:
        # older imports can be missing the fix so take the axes from the
        # file and keep the bone where it is in blender
        file_axes = import_frame(rig) @ raw_rest(bone)
        file_axes.translation = bone.matrix_local.translation
    result = rig.matrix_world @ file_axes @ Matrix.Diagonal((scale, scale, scale, 1.0))
    if abs(result.determinant()) < 1e-12:
        raise ValueError("The reference skeleton has a singular transform.")
    return result


def default_bone(rig):
    # when adding a new point try the selected bone first, then look for one we can actually use
    active = rig.data.bones.active
    candidates = ([active] if active else []) + list(rig.data.bones)
    for bone in candidates:
        name = bone.get("gr2_name", bone.name)
        try:
            find_bone(rig, name)
            return name
        except ValueError:
            continue
    raise ValueError("The reference skeleton has no uniquely named GR2 rest bones.")
