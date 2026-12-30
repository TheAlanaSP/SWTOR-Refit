"""Selection-wide fitting in reference coordinates. No changes to the input meshes."""

import json
from functools import lru_cache

import numpy as np
from mathutils.bvhtree import BVHTree

from ..core.paths import OUTFIT_DATA
from .deform import (
    OutfitFit,
    cloth_weights,
    fit_diagonal_harness,
    local_coordinates,
    reference_points,
    smoothstep,
)


@lru_cache(maxsize=1)
def limb_profiles():
    return json.loads((OUTFIT_DATA / "limbs.json").read_text(encoding="utf8"))


def limb_adjustment(obj, x, y, fit, cloth):
    # give things like gauntlets a bit of room so they keep some
    # thickness when the arm gets smaller
    body = fit.body
    # leave male to female and female to male conversions on the existing limb fit
    if body.source[1] != body.target[1]:
        return
    src, dst = (limb_profiles()[tag] for tag in (body.source, body.target))
    weights = {}
    for group in obj.vertex_groups:
        name = group.name.lower().replace("twist1", "").replace("ulna", "elbow")
        if name in src:
            weights[group.index] = name
    if not weights:
        return
    influence = {key: np.zeros(len(x)) for key in set(weights.values())}
    for i, vertex in enumerate(obj.data.vertices):
        for g in vertex.groups:
            if g.group in weights:
                influence[weights[g.group]][i] += g.weight
    h = body.points[:, 2].max()
    offset = np.zeros_like(x)
    for key in sorted(influence):
        a, b, radius = src[key]
        c, d, target_radius = dst[key]
        u, v = np.subtract(b, a), np.subtract(d, c)
        along = (x - a) @ u / (u @ u)
        radial = x - a - along[:, None] * u
        u /= np.linalg.norm(u)
        v /= np.linalg.norm(v)
        # turn the armour with the limb without adding any extra twist
        axis = np.cross(u, v)
        turn = np.cross(axis, radial)
        rotated = radial + turn + np.cross(axis, turn) / (1 + u @ v)
        scale = (target_radius / radius) ** 0.65
        projected = c + along[:, None] * np.subtract(d, c) + rotated * scale
        strength = smoothstep((0.65 - abs(along - 0.5)) / 0.3) * influence[key]
        distance = np.linalg.norm(radial, axis=1) / radius
        strength *= smoothstep((distance - 1) / 0.6) * smoothstep((3 - distance) / 1.2)
        offset += (projected - y) * strength[:, None]
    support = np.array([body.tree.find(p)[2] for p in x]) / h
    y += offset * (0.4 * smoothstep((support - 0.002) / 0.01) * (1 - cloth))[:, None]


def boundaries(mesh):
    edges = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("edge_index", edges)
    counts = np.bincount(edges, minlength=len(mesh.edges))
    return {v for i in np.flatnonzero(counts == 1) for v in mesh.edges[int(i)].vertices}


def join_seams(parts, height):
    # check where the open edges met before the refit so we can line
    # the pieces back up without welding them
    shared = {}
    for obj, x, y, cloth in parts:
        for i in sorted(boundaries(obj.data)):
            key = tuple(np.rint(x[i] / (height * 1e-6)).astype(int))
            shared.setdefault(key, []).append((obj, y, i))
    for group in shared.values():
        if len({obj for obj, _, _ in group}) < 2:
            continue
        centre = np.mean([y[i] for _, y, i in group], axis=0)
        for _, y, i in group:
            y[i] = centre


def is_base(obj):
    return any(
        "archetype" in name.casefold() for name in (obj.name, str(obj.get("gr2_original_name", "")))
    )


def combined_surface(parts, index):
    vertices, faces = [], []
    for part in parts:
        start = len(vertices)
        vertices.extend(part[index])
        faces.extend(tuple(start + v for v in p.vertices) for p in part[0].data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def relax(obj, move, x, height):
    # smooth out how far we're moving each point so we keep the actual detail on the armour
    # points split for uvs or normals need to move together or we'll open up a seam
    _, ids = np.unique(np.rint(x / (height * 1e-6)), axis=0, return_inverse=True)
    ids = ids.ravel()
    count = np.bincount(ids)
    field = np.zeros((len(count), 3))
    np.add.at(field, ids, move)
    field /= count[:, None]
    edges = np.empty(len(obj.data.edges) * 2, dtype=np.int32)
    obj.data.edges.foreach_get("vertices", edges)
    a, b = ids[edges.reshape(-1, 2)].T
    degree = np.bincount(ids[edges], minlength=len(count))
    for _ in range(3):
        total = field * 3
        np.add.at(total, a, field[b])
        np.add.at(total, b, field[a])
        field = total / (3 + degree[:, None])
    return field[ids]


def clearance(part, original, fitted, h, ratio):
    obj, x, y, cloth = part
    delta = np.zeros_like(x)
    # we only want some of the original gap back, otherwise we can end up pushing things like
    # recessed fittings through the front of the armour
    for i in np.flatnonzero(cloth < 0.01):
        p, n, _, dist = original.find_nearest(x[i], 0.025 * h)
        if p is None or dist < 0.0002 * h:
            continue
        gap = (x[i] - p) @ n
        if gap < 0.7 * dist:
            continue
        # make sure we're still looking at the same side of the surface
        # before pushing anything out
        q, m, _, _ = fitted.find_nearest(y[i], 0.025 * h * ratio)
        if q is None or n.dot(m) < 0.65:
            continue
        missing = min(0.003 * h, 0.65 * gap) * ratio - (y[i] - q) @ m
        if missing > 0:
            delta[i] = np.asarray(m) * min(missing, 0.004 * h * ratio)
    if np.any(delta):
        y += relax(obj, delta, x, h) * (1 - cloth[:, None])


def refine(objects, points, results, fit, expansion=0.0):
    body = fit.body
    h = body.points[:, 2].max()
    ratio = (body.points + body.delta)[:, 2].max() / h
    parts = [(o, x, y, cloth_weights(o, body.source)) for o, x, y in zip(objects, points, results)]
    # use the archetype meshes as the surface to check the extra pieces against
    bases = [part for part in parts if is_base(part[0]) and part[0].data.polygons]
    outer = [part for part in parts if not is_base(part[0])]
    reverse = None
    for obj, x, y, cloth in outer:
        if (body.source, body.target) == ("BFN", "BMN") and y[:, 2].max() > 0.8 * h * ratio:
            # work out how far we'd lift the strap going the other way and take that back off
            if reverse is None:
                reverse = OutfitFit("BMN", "BFN").body
            motion = np.zeros_like(x)
            fit_diagonal_harness(obj, y, motion, reverse, min_correlation=0.6)
            y -= motion * ratio
        limb_adjustment(obj, x, y, fit, cloth)
    if expansion:
        for obj, x, y, cloth in parts:
            if not obj.data.polygons:
                continue
            tree = combined_surface([(obj, y)], 1)
            shift = np.zeros_like(y)
            for i, p in enumerate(y):
                normal = tree.find_nearest(p)[1]
                if normal is not None:
                    shift[i] = normal
            shift = relax(obj, shift, x, h)
            # leave the open edges alone so adding clearance doesn't pull
            # the cuffs away from the gloves
            shift[list(boundaries(obj.data))] = 0
            y += shift * (h * ratio * expansion)
    if bases and outer:
        join_seams(bases, h)
        original, fitted = combined_surface(bases, 1), combined_surface(bases, 2)
        for part in outer:
            # skip the automatic push if we've already got a close match to the armour reference
            if fit.detail is not None and not expansion:
                d = np.array([fit.outer_tree.find(p)[2] for p in part[1]])
                if np.median(d) < h * 0.0001:
                    continue
            clearance(part, original, fitted, h, ratio)
    join_seams(parts, h)
    return results


# some conversions came out better going through the normal body first
# for instance bmn to bfb goes through bfn but bmn to bfs still goes straight there
VIA = {("BMN", "BFA"): "BFN", ("BMN", "BFB"): "BFN", ("BFN", "BMF"): "BMN", ("BFN", "BMS"): "BMN"}


def use_intermediate(obj, x):
    if not obj.vertex_groups:
        return False
    # going through two body types can shift a single pauldron sideways twice
    return x[:, 0].min() < 0 < x[:, 0].max()


def fit_selection(objects, fit, scale, expansion=0.0):
    """Fit the pieces together and return local coordinates in selection order."""
    body = fit.body
    via = VIA.get((body.source, body.target))
    if via:
        first = OutfitFit(body.source, via)
        last = OutfitFit(via, body.target)

    matrices, originals, fitted = [], [], []
    for obj in objects:
        matrix, points = reference_points(obj, scale)
        matrices.append(matrix)
        originals.append(points)
        if via and use_intermediate(obj, points):
            intermediate = first.deform(obj, points)
            fitted.append(last.deform(obj, intermediate))
        else:
            fitted.append(fit.deform(obj, points))

    # we need the whole outfit in the same space to check seams and clearance
    refine(objects, originals, fitted, fit, expansion)
    return [local_coordinates(matrix, points, scale) for matrix, points in zip(matrices, fitted)]
