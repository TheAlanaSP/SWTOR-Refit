"""Fit independent outfit meshes using local regressions on paired body landmarks."""

import json
import re
from functools import lru_cache

import numpy as np
from mathutils.kdtree import KDTree

from ..core.paths import OUTFIT_DATA
from ..core.skeleton import linked_rig


def armour_supported(source, target):
    return {source, target} == {"BMN", "BFN"}


class BodyFit:
    """Estimate motion around each vertex from nearby pairs of body landmarks."""

    def __init__(self, source, target, armour=False):
        self.source = source
        self.target = target
        # each row is the same spot on both reference bodies so the
        # difference tells us how far that spot moved
        with np.load((OUTFIT_DATA / "landmarks.npz"), allow_pickle=False) as data:
            self.points = data[source].astype(float)
            self.delta = data[target] - self.points
        if armour and armour_supported(source, target):
            with np.load((OUTFIT_DATA / "armour.npz"), allow_pickle=False) as outer:
                additional = outer[source].astype(float)
                self.points = np.vstack((self.points, additional))
                self.delta = np.vstack((self.delta, outer[target] - additional))
        self.tree = KDTree(len(self.points))
        for i, point in enumerate(self.points):
            self.tree.insert(point, i)
        self.tree.balance()

    def fit(self, points, broad=False, outer=False):
        result = points.copy()
        # use smaller batches when we need more neighbours per vertex to
        # keep the memory usage down
        count, chunk = (320, 256) if broad else ((60, 1024) if outer else (24, 2048))
        for start in range(0, len(points), chunk):
            batch = points[start : start + chunk]
            # look at how the body changes around this point, including how
            # the nearby points move relative to each other
            ids = np.array([[i for _, i, _ in self.tree.find_n(p, count)] for p in batch])
            offsets = self.points[ids] - batch[:, None]
            moves = self.delta[ids]
            d2 = (offsets**2).sum(axis=2)
            radius = np.maximum(d2.max(axis=1, keepdims=True), 1e-14)
            smoothing = 0.2 * radius if broad else (0.15 * radius if outer else 1e-16)
            w = ((1.01 - d2 / radius) / (d2 + smoothing)) ** 2
            w = (w / w.sum(axis=1, keepdims=True))[:, :, None]
            centre = (w * offsets).sum(axis=1, keepdims=True)
            shift = (w * moves).sum(axis=1, keepdims=True)
            x = offsets - centre
            xt = (w * x).transpose(0, 2, 1)
            # damp the fit where the surface is nearly flat or a small
            # change can get exaggerated further out
            covariance = xt @ x + np.eye(3) * radius[:, :, None] * (
                0.2 if broad else (0.02 if outer else 0.004)
            )
            gradient = np.linalg.solve(covariance, xt @ (moves - shift))
            result[start : start + len(batch)] += (shift - centre @ gradient)[:, 0]
        return result


@lru_cache(maxsize=1)
def base_bones():
    path = OUTFIT_DATA / "base_bones.json"
    return {
        tag: {n.casefold() for n in names}
        for tag, names in json.loads(path.read_text(encoding="utf8")).items()
    }


def cloth_weights(obj, source):
    # an extra vertex group could just be a modifier mask so check
    # which bones actually came from the gr2
    known = base_bones()[source].copy()
    explicit = set()
    rig = linked_rig(obj)
    if rig:
        for bone in rig.data.bones:
            names = {bone.name.casefold(), bone.get("gr2_name", bone.name).casefold()}
            collections = {c.name for c in bone.collections}
            if "Cloth" in collections and "Placeholder" not in collections:
                explicit.update(names)
            else:
                known.update(names)
    imported = {
        row.get("name", "").casefold() for row in obj.get("bone_bounds", ()) if hasattr(row, "get")
    }
    # some imports still have the cloth groups even when we're missing the bone bounds
    if "gr2_original_name" in obj:
        imported.update(
            g.name.casefold()
            for g in obj.vertex_groups
            if re.search(r"(?:^|_)newtonparticle[0-9]+$", g.name, re.IGNORECASE)
        )
    # include cloth marked on the rig as well as imported bones missing from the body skeleton
    candidates = explicit | (imported - known)
    groups = {g.index for g in obj.vertex_groups if g.name.casefold() in candidates}
    return np.array(
        [min(1.0, sum(g.weight for g in v.groups if g.group in groups)) for v in obj.data.vertices]
    )


def smoothstep(x):
    t = np.clip(x, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def adaptive_fit(body, points):
    # close to the skin we want the detail, further out we want a
    # wider area of the body influencing the fit
    # use body height for the distances so this still works if we've scaled the reference
    height = body.points[:, 2].max()
    distances = np.array([body.tree.find(p)[2] for p in points]) / height
    blend = smoothstep((distances - 0.006) / 0.010)
    result = body.fit(points)
    outer = blend > 0
    if outer.any():
        wide = body.fit(points[outer], outer=True)
        result[outer] += (wide - result[outer]) * blend[outer, None]
    return result


def components(mesh, points, height, active=None):
    # treat split uvs and normals as joined while we work out which
    # bits belong together, leave the mesh alone
    parent = list(range(len(points)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, key in enumerate(map(tuple, np.rint(points / (height * 1e-6)).astype(int))):
        if active is None or active[i]:
            parent[i] = seen.setdefault(key, i)
    for edge in mesh.edges:
        a, b = edge.vertices
        if active is None or (active[a] and active[b]):
            parent[root(a)] = root(b)
    groups = {}
    for i in range(len(points)):
        if active is None or active[i]:
            groups.setdefault(root(i), []).append(i)
    return groups.values()


def stabilise_parts(obj, points, result, body, cloth):
    """Reduce shear on independently weighted shells without moving their centres."""
    if len(obj.data.vertices) != len(points) or not obj.vertex_groups:
        return
    if any(
        name.casefold().startswith("face_")
        for name in (obj.name, str(obj.get("gr2_original_name", "")))
    ):
        return
    height = body.points[:, 2].max()
    bones = base_bones()[body.source]
    supports = {g.index for g in obj.vertex_groups if g.name.casefold() in bones}
    if not supports:
        return
    for ids in components(obj.data, points, height):
        if len(ids) < 6 or cloth[ids].any():
            continue
        part = points[ids]
        span = np.ptp(part, axis=0).max() / height
        if span > 0.35:
            continue
        # if this bends over several joints we probably want it to move with them
        support = np.zeros(len(obj.vertex_groups))
        for i in ids:
            for group in obj.data.vertices[i].groups:
                if group.group in supports:
                    support[group.group] += group.weight
        dominance = support.max() / len(ids)
        strength = smoothstep((dominance - 0.75) / 0.2)
        if not strength:
            continue
        distance = np.array([body.tree.find(p)[2] for p in part]) / height
        if distance.min() < 1e-5:
            continue
        # give pieces with mixed weights near a joint a bit more room
        # before treating them as rigid armour
        clearance = np.median(distance)
        strength *= smoothstep((clearance - 0.005) / 0.006)
        strength *= max(
            smoothstep((dominance - 0.90) / 0.08), smoothstep((clearance - 0.015) / 0.010)
        )
        if not strength:
            continue

        # move and rotate the whole piece together with one scale so we don't squash or mirror it
        target = result[ids]
        centre = target.mean(axis=0)
        x = part - part.mean(axis=0)
        u, s, vt = np.linalg.svd(x.T @ (target - centre))
        if s[1] < height * height * 1e-12:
            continue
        if np.linalg.det(u @ vt) < 0:
            u[:, -1] *= -1
            s[-1] *= -1
        scale = s.sum() / (x * x).sum()
        rigid = centre + scale * (x @ (u @ vt))
        result[ids] += strength * (rigid - target)


@lru_cache(maxsize=1)
def canonical_body():
    with np.load((OUTFIT_DATA / "landmarks.npz"), allow_pickle=False) as data:
        return data["BMN"].astype(float)


def accessory_frames(body):
    # use the same points on both bodies so we don't accidentally
    # measure the torso instead of the arm
    ref = canonical_body()
    ref = ref / ref[:, 2].max()
    frames = []
    for p in (body.points, body.points + body.delta):
        h = p[:, 2].max()
        torso = p[(abs(ref[:, 0]) < 0.08) & (ref[:, 2] > 0.68) & (ref[:, 2] < 0.83)]
        back = torso[:, 1].max()
        depth = np.ptp(torso[:, 1])
        width = np.ptp(p[(p[:, 2] > h * 0.78) & (p[:, 2] < h * 0.83), 0])
        size = np.sqrt(width * depth)
        pack = (np.array([0.0, back, h * 0.76]), np.array([size, size, np.sqrt(size * h)]))
        arm = []
        for x, z, radius in ((0.176, 0.68, 0.04), (0.127, 0.75, 0.04), (0.122, 0.81, 0.05)):
            region = p[np.hypot(abs(ref[:, 0]) - x, ref[:, 2] - z) < radius]
            region[:, 0] = abs(region[:, 0])
            centre = (region.max(0) + region.min(0)) * 0.5
            arm.append((centre, np.ptp(region[:, 1])))
        frames.append((pack, arm))
    return frames


def fit_accessories(obj, points, result, body, cloth):
    if not obj.vertex_groups or len(points) != len(obj.data.vertices):
        return
    height = body.points[:, 2].max()
    if points[:, 2].max() < height * 0.65 or points[:, 2].min() > height * 0.84:
        return
    torso = {g.index for g in obj.vertex_groups if g.name.lower().startswith("chest")}
    arms = {
        g.index
        for g in obj.vertex_groups
        if any(word in g.name.lower() for word in ("shoulder", "elbow", "ulna", "collar"))
    }
    if not torso and not arms:
        return
    # a pack or plate on a single joint already has its own fit so
    # only split up pieces with several supports
    low, high = points[:, 2].min() / height, points[:, 2].max() / height
    harness = bool(torso) and points[:, 1].min() < 0 and points[:, 1].max() > 0.10 * height
    articulated = (
        bool(arms)
        and low < 0.70
        and high > 0.79
        and any("elbow" in g.name.lower() for g in obj.vertex_groups)
    )
    if not harness and not articulated:
        return
    if not hasattr(body, "accessory_frames"):
        body.accessory_frames = accessory_frames(body)
    (back, src), (dest, dst) = body.accessory_frames
    for ids in components(obj.data, points, height):
        if len(ids) < 6 or cloth[ids].any():
            continue
        part = points[ids]
        centre = part.mean(0)
        if not 0.57 < centre[2] / height < 0.96:
            continue
        weights = [g for i in ids for g in obj.data.vertices[i].groups]
        if (
            harness
            and abs(centre[0]) < height * 0.12
            and centre[1] > back[0][1]
            and part[:, 1].min() > back[0][1] - height * 0.035
            and sum(g.weight for g in weights if g.group in torso) > 0.55 * len(ids)
        ):
            rigid = dest[0] + (part - back[0]) * (dest[1] / back[1])
            # stick with the local fit for smaller changes in proportion
            change = abs(np.log(dest[1][0] / back[1][0]))
            result[ids] += 0.6 * smoothstep((change - 0.2) / 0.1) * (rigid - result[ids])
        elif (
            articulated
            and abs(centre[0]) > height * 0.07
            and np.ptp(part[:, 2]) < height * 0.16
            and sum(g.weight for g in weights if g.group in arms) > 0.65 * len(ids)
        ):
            side = np.array([np.sign(centre[0]), 1.0, 1.0])
            distances = [np.linalg.norm(centre - a * side) for a, _ in src]
            index = np.argmin(distances)
            if distances[index] > height * 0.065:
                continue
            anchor, width = src[index]
            target, new_width = dst[index]
            motion = 0.4 * (target - anchor) * side + 0.6 * (result[ids].mean(0) - centre)
            rigid = centre + motion + (part - centre) * (new_width / width) ** 0.85
            result[ids] += 0.6 * (rigid - result[ids])


def fit_hanging_panels(obj, points, result, body, weight, body_fit):
    """Keep the fall of hanging fabric independent of the legs beneath it."""
    h = body.points[:, 2].max()
    if len(points) != len(obj.data.vertices) or not weight.any():
        return
    for part in components(obj.data, points, h, weight > 0):
        ids = np.asarray(part)
        if len(ids) < 8:
            continue
        panel = points[ids]
        low, high = panel[:, 2].min(), panel[:, 2].max()
        # we're after cloth hanging from the waist here, capes, sleeves
        # and hair get the general cloth fit
        floor_length = low < 0.12 * h and high - low > 0.35 * h and high < 0.64 * h
        if not ((0.40 if floor_length else 0.48) < high / h < 0.76 and (high - low) / h > 0.12):
            continue
        if abs(panel[:, 0].mean()) > h * 0.10:
            continue
        ref = canonical_body()
        z = ref[:, 2] / ref[:, 2].max()
        waist = (z > 0.62) & (z < 0.69) & (abs(ref[:, 0]) < ref[:, 2].max() * 0.08)
        upper = (z > 0.77) & (z < 0.82)

        def frame(p):
            height = p[:, 2].max()
            width = np.ptp(p[upper, 0])
            middle = p[waist]
            depth = np.ptp(middle[:, 1])
            # tone down the changes in shoulder and waist depth for the loose cloth
            size = width / height
            width /= max(1.0, (size / 0.28) ** 0.48)
            depth /= max(1.0, (depth / height / 0.13) ** 0.4)
            return np.array([height, width, depth])

        height, width, depth = frame(body.points + body.delta) / frame(body.points)
        t = ((panel[:, 2] - low) / (high - low))[:, None]
        drape = panel.copy()
        long_panel = (high - low) > 0.30 * h and low < 0.30 * h
        transition = 0.38
        if long_panel:
            # taper the whole panel so we keep the folds without the robe following each knee
            drape[:, :1] *= width ** (1.08 - 0.58 * t)
            centre = h * 0.032
            drape[:, 1] = (
                centre * height + (panel[:, 1] - centre) * (width * depth * height**2) ** 0.25
            )
            drape[:, 2] *= height
            if floor_length:
                # fit the waistband and leave some room in the skirt while
                # keeping the hem clear of the ground
                top = t[:, 0] > 0.9
                motion = (result[ids[top]] - panel[top]).mean(0)
                # keep more of the body fit if the waist changes a lot
                ease = 1 - smoothstep((abs(np.log(depth)) - 0.30) / 0.35)
                if high > 0.55 * h:
                    relaxed = panel.copy()
                    relaxed[:, 2] += t[:, 0] * motion[2]
                    relaxed[:, 0] *= width**0.66
                    relaxed[:, 1] = centre + (panel[:, 1] - centre) * depth**0.35 + 0.45 * motion[1]
                    drape += ease * (relaxed - drape)
                else:
                    drape[:, 2] += 0.6 * (panel[:, 2] - drape[:, 2]) * (1 - t[:, 0])
                    drape[:, 1] += 0.35 * motion[1]
        else:
            # carry the belt movement down the loin cloth so we don't lose the pleats
            top = t[:, 0] > 0.9
            anchor = panel[top].mean(0)
            target = result[ids[top]].mean(0)
            drape = target + (panel - anchor) * width
            # a narrower waist doesn't mean we need a shorter loin cloth
            # back this off on bigger changes or the end can hang past the knees
            ratio = min(width, width / height)
            ease = smoothstep((ratio - 0.70) / 0.07) * smoothstep((1 - ratio) / 0.15)
            ease *= 1 - smoothstep((np.ptp(body.points[upper, 0]) / h - 0.29) / 0.06)
            scale = width + ease * (np.sqrt(width * height) - width)
            drape[:, 0] = target[0] + (panel[:, 0] - anchor[0]) * scale
            drape[:, 2] = target[2] + (panel[:, 2] - anchor[2]) * scale
            transition = 0.25 + 0.25 * ease
        blend = smoothstep(weight[ids, None]) * smoothstep((1 - t) / transition)
        result[ids] += blend * (drape - result[ids])
        if long_panel:
            # only push out over the seat where we need the room then let
            # the robe hang freely below it
            z = panel[:, 2] / h
            rear = smoothstep((panel[:, 1] / h - 0.005) / 0.022)
            seat = smoothstep((z - 0.38) / 0.10) * smoothstep((0.69 - z) / 0.07)
            delta = body_fit[ids] - result[ids]
            delta[:, 0] = 0.0
            delta[:, 1] = np.maximum(delta[:, 1], 0.0)
            result[ids] += (rear * seat)[:, None] * delta


def fit_outer_layers(obj, points, result, body):
    height = body.points[:, 2].max()
    weight = cloth_weights(obj, body.source)
    # look for a separate pauldron by where it sits and how much of
    # it is weighted to the shoulder or collar
    supports = {
        g.index
        for g in obj.vertex_groups
        if "shoulder" in g.name.lower() or "collar" in g.name.lower()
    }
    if (
        supports
        and not weight.any()
        and points[:, 2].min() > height * 0.60
        and points[:, 2].max() > height * 0.80
        and np.median(abs(points[:, 0])) > height * 0.08
        and np.mean(
            [sum(g.weight for g in v.groups if g.group in supports) for v in obj.data.vertices]
        )
        > 0.5
    ):
        # keep plates that go across the middle of the back in one piece
        sides = points[:, 0] > 0
        bridged = np.min(abs(points[:, 0])) < height * 0.01 or any(
            sides[e.vertices[0]] != sides[e.vertices[1]] for e in obj.data.edges
        )
        width_ratio = np.ptp((body.points + body.delta)[:, 0]) / np.ptp(body.points[:, 0])
        for mask in () if bridged else (sides, ~sides):
            if mask.any():
                part = points[mask]
                centre = part.mean(axis=0)
                # go off the shoulder underneath as the middle of a big pauldron
                # can be miles away from the actual arm
                band = body.points[abs(body.points[:, 0] - centre[0]) < height * 0.025]
                if not len(band):
                    continue
                peak = band[:, 2].max()
                top = band[band[:, 2] > peak - height * 0.05]
                anchor = np.array([[centre[0], np.median(top[:, 1]), peak]])
                motion = body.fit(anchor, broad=True) - anchor
                # on wider plates we can end up measuring the arm so check the
                # shoulder movement against the local fit first
                local_motion = (result[mask] - part).mean(axis=0)
                mismatch = np.linalg.norm(motion - local_motion) / height
                confidence = 1 - smoothstep((mismatch - 0.0042) / 0.001)
                plate = centre + motion + width_ratio * (part - centre)
                result[mask] += confidence * (plate - result[mask])
    stabilise_parts(obj, points, result, body, weight)
    fit_accessories(obj, points, result, body, weight)
    if not weight.any() and len(points) >= 12:
        # keep the angle of the belt as it wraps around the hips
        lo, hi = points.min(0) / height, points.max(0) / height
        if (
            0.42 < lo[2] < hi[2] < 0.66
            and 0.045 < hi[2] - lo[2] < 0.105
            and lo[0] < -0.07
            and hi[0] > 0.07
            and hi[1] - lo[1] > 0.11
            and np.median([body.tree.find(p)[2] for p in points]) > 0.008 * height
            and len(obj.data.vertices) == len(points)
            and len(components(obj.data, points, height)) == 1
        ):
            centre = points.mean(0)
            local = points - centre
            ratio = (local * (result - result.mean(0))).sum(0) / (local * local).sum(0)
            strength = 0.45 * (1 - smoothstep((max(abs(ratio[:2] - 1)) - 0.2) / 0.25))
            result += strength * (result.mean(0) + local * ratio - result)
    if weight.any():
        body_fit = result.copy()
        mask = weight > 0
        cloth = points[mask]
        span = np.ptp(cloth[:, 2])
        # ease off towards the hem on long robes so the bottom stays put
        # without doing the same to short sleeves
        shift = body.fit(cloth, broad=True) - cloth
        blend = weight[mask, None]
        if span > height * 0.2 and cloth[:, 2].min() < height * 0.3:
            t = (cloth[:, 2:3] - cloth[:, 2].min()) / span
            shift *= np.sqrt(t)
            blend *= np.clip((1 - t) / 0.10, 0, 1)
        result[mask] += blend * (cloth + shift - result[mask])
        fit_hanging_panels(obj, points, result, body, weight, body_fit)


def hood_frame(points):
    # keep the shoulders out of the measurements even on the thicker necks
    crown = points[:, 2].max()
    ref = canonical_body()
    head = points[ref[:, 2] > 0.90 * ref[:, 2].max()]
    width, depth = np.ptp(head[:, :2], axis=0)
    origin = np.array([0.0, head[:, 1].max(), crown])
    size = np.array([width, depth, np.sqrt(width * crown)])
    return origin, size


def fit_diagonal_harness(obj, points, result, body, min_correlation=0.7):
    """Keep a one-sided shoulder assembly and its diagonal straps together."""
    if (body.source, body.target) != ("BMN", "BFN") or not len(points):
        return
    height = body.points[:, 2].max()
    side = np.sign(np.median(points[:, 0]))
    lateral = side * points[:, 0] / height
    z = points[:, 2] / height
    if (
        lateral.min() < 0
        or lateral.max() < 0.12
        or z.max() < 0.80
        or not 0.55 < z.min() < 0.70
        or cloth_weights(obj, body.source).any()
    ):
        return
    # check for a narrow diagonal strip on both sides of the torso
    # so we don't catch a sleeve or pauldron
    bands = set()
    for ids in components(obj.data, points, height):
        if np.ptp(z[ids]) < 0.12 or not 0.025 < np.ptp(lateral[ids]) < 0.11:
            continue
        if lateral[ids].min() > 0.04 or np.corrcoef(lateral[ids], z[ids])[0, 1] < min_correlation:
            continue
        y = points[ids, 1]
        if y.max() < 0:
            bands.add("front")
        elif y.min() > 0:
            bands.add("back")
    if len(bands) != 2:
        return
    # the strap wants to dip in under the bust if we follow the body too closely
    # lift the buckles along with the strap and ease off as we go over the shoulder
    h = (body.points + body.delta)[:, 2].max()
    at_belt = smoothstep((0.69 - z) / 0.06)
    result[:, 0] += side * (0.011 - 0.004 * at_belt) * h
    front = smoothstep((0.05 - points[:, 1] / height) / 0.06)
    result[:, 1] -= 0.006 * h * front * (1 - at_belt)
    result[:, 2] -= 0.008 * h


def fit_hood(obj, points, body):
    # following the jaw and neck pulls the hood opening in so use
    # the head as a whole for bmn and bfn
    # keep the usual shoulder fit for the other body types
    if {body.source, body.target} != {"BMN", "BFN"} or not len(points):
        return None
    if not any(
        re.search(r"(?:^|_)hood_?up(?:[_. ]|$)", name, re.IGNORECASE)
        for name in (obj.name, str(obj.get("gr2_original_name", "")))
    ):
        return None
    origin, size = hood_frame(body.points)
    if points[:, 2].max() < 0.96 * origin[2] or points[:, 2].min() < 0.75 * origin[2]:
        return None
    destination, target_size = hood_frame(body.points + body.delta)
    return destination + (points - origin) * (target_size / size)


def fit_headgear(obj, points, result, body):
    # use the same measurements for all the face pieces so the shape
    # of the lips and nose doesn't distort the mask
    if not any(
        name.casefold().startswith("face_")
        for name in (obj.name, str(obj.get("gr2_original_name", "")))
    ):
        return
    head = {g.index for g in obj.vertex_groups if g.name.casefold() == "head"}
    if not head:
        return
    weights = np.array(
        [sum(g.weight for g in v.groups if g.group in head) for v in obj.data.vertices]
    )
    weights *= 1 - cloth_weights(obj, body.source)
    if not weights.any():
        return
    source = body.points
    target = source + body.delta
    # use the same points whichever way we're converting
    upper = (source[:, 2] > source[:, 2].max() * 0.88) & (target[:, 2] > target[:, 2].max() * 0.88)
    a, b = source[upper], target[upper]
    origin = (a.min(0) + a.max(0)) * 0.5
    destination = (b.min(0) + b.max(0)) * 0.5
    scale = np.linalg.norm(np.ptp(b, axis=0)) / np.linalg.norm(np.ptp(a, axis=0))
    rigid = destination + scale * (points - origin)
    # blend through the neck so we keep the existing fit at the collar
    result += smoothstep(weights)[:, None] * (rigid - result)


# start with each mesh here, scaling.py checks the pieces
# together unless we're using legacy scaling
class OutfitFit:
    """One fit for a selection. Reference support is assessed per mesh."""

    def __init__(self, source, target):
        self.body = BodyFit(source, target)
        self.detail = None
        if armour_supported(source, target):
            self.detail = BodyFit(source, target, True)
            extra = self.detail.points[len(self.body.points) :]
            self.outer_tree = KDTree(len(extra))
            for i, p in enumerate(extra):
                self.outer_tree.insert(p, i)
            self.outer_tree.balance()

    def deform(self, obj, points):
        """Fit one mesh in reference space before checking its neighbours."""
        body = self.body
        hood = fit_hood(obj, points, body)
        if hood is not None:
            return hood
        result = adaptive_fit(body, points)
        fit_outer_layers(obj, points, result, body)
        if self.detail is not None:
            # a few points lining up by chance shouldn't pull a completely
            # different chestpiece into the reference shape
            height = body.points[:, 2].max()
            d = np.array([self.outer_tree.find(p)[2] for p in points]) / height
            coverage = np.mean(smoothstep(1 - d / 0.004))
            confidence = smoothstep((coverage - 0.25) / 0.5)
            if confidence > 0:
                blend = confidence * smoothstep(1 - d / 0.025)
                result += (self.detail.fit(points) - result) * blend[:, None]
        fit_headgear(obj, points, result, body)
        fit_diagonal_harness(obj, points, result, body)
        return result


def reference_points(obj, scale):
    """Read a static mesh as an N x 3 array in the reference body's units."""
    if obj.data.shape_keys:
        raise ValueError(f"{obj.name} has shape keys. Fit a copy with the keys baked first.")
    if obj.constraints or obj.animation_data or obj.parent_type == "BONE":
        raise ValueError(f"{obj.name} needs a static object transform.")
    matrix = np.array(obj.matrix_world)
    xyz = np.empty(len(obj.data.vertices) * 3, dtype="f")
    obj.data.vertices.foreach_get("co", xyz)
    world = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]

    return matrix, world / scale


def local_coordinates(matrix, points, scale):
    """Return a flat float buffer ready for Blender's vertices.foreach_set."""
    # undo the import scale and world transform so each copy keeps its own origin
    local = (points * scale - matrix[:3, 3]) @ np.linalg.inv(matrix[:3, :3]).T
    if not np.isfinite(local).all():
        raise ValueError("Invalid fitted coordinates.")
    return local.astype("f").ravel()


def fitted_coords(obj, fit, scale):
    """Legacy scaling fits each piece independently."""
    matrix, points = reference_points(obj, scale)
    return local_coordinates(matrix, fit.deform(obj, points), scale)
