"""Conversion between GR2's row-major, row-vector matrices and Blender matrices."""

import math

from mathutils import Matrix


def validate_record(record):
    if (
        not isinstance(record, dict)
        or not isinstance(record.get("name"), str)
        or not isinstance(record.get("bone"), str)
    ):
        raise ValueError("Attachment records need string name and bone fields.")
    values = record.get("matrix")
    if (
        not isinstance(values, list)
        or len(values) != 16
        or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            for v in values
        )
    ):
        raise ValueError("Attachment matrices must contain 16 finite numbers.")
    # in the file the last column should be 0, 0, 0, 1 and the position sits in the last row
    if any(abs(values[i]) > 1e-5 for i in (3, 7, 11)) or abs(values[15] - 1) > 1e-5:
        raise ValueError("Only affine GR2 attachment matrices can be edited.")


# blender expects the position in the last column so we
# transpose the matrix on the way in and back out
def decode_matrix(values):
    return Matrix([values[i : i + 4] for i in range(0, 16, 4)]).transposed()


def encode_matrix(matrix):
    return [float(v) for row in matrix.transposed() for v in row]


def import_frame(obj):
    """Map raw GR2 coordinates to the mesh's local coordinates.

    IO Tools normally leaves the 90-degree import rotation on the object.
    If Apply Axis Conversion was used, that rotation is baked into the mesh.
    The object's world transform is handled separately by the editor.
    """
    if obj.get("import_axis_conversion", False):
        return Matrix.Rotation(math.pi / 2, 4, "X")
    return Matrix.Identity(4)


def matrix_close(a, b, tolerance=1e-5):
    return all(abs(a[r][c] - b[r][c]) <= tolerance for r in range(4) for c in range(4))
