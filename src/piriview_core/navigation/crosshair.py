"""Pure patient-space helpers for Nav2 linked crosshair and locator planes.

This module is intentionally independent of Qt and of PiriView legacy viewer
state.  It works with the DICOM basis already extracted by ``Nav2MprEngine``
and the ordered axial patient origins already cached by ``Nav2AxialEngine``.

The displayed Nav2 orthogonal convention is:
- axial:    image rows x columns
- coronal:  axial-stack rows (flipped vertically) x columns
- sagittal: axial-stack rows (flipped vertically) x DICOM rows

A crosshair point is therefore one patient-space point.  Locator planes are
visual intersections only and never change a target slice.
"""

from __future__ import annotations

from math import floor, sqrt
from statistics import median
from typing import Any, Optional, Sequence, Tuple


Vector3 = Tuple[float, float, float]
Pixel2 = Tuple[float, float]
Line4 = Tuple[float, float, float, float]


def _v3(value: Sequence[float]) -> Vector3:
    if value is None or len(value) < 3:
        raise ValueError("Expected a patient-space 3-vector")
    return (float(value[0]), float(value[1]), float(value[2]))


def _add(a: Sequence[float], b: Sequence[float]) -> Vector3:
    aa, bb = _v3(a), _v3(b)
    return (aa[0] + bb[0], aa[1] + bb[1], aa[2] + bb[2])


def _sub(a: Sequence[float], b: Sequence[float]) -> Vector3:
    aa, bb = _v3(a), _v3(b)
    return (aa[0] - bb[0], aa[1] - bb[1], aa[2] - bb[2])


def _scale(a: Sequence[float], value: float) -> Vector3:
    aa = _v3(a)
    value = float(value)
    return (aa[0] * value, aa[1] * value, aa[2] * value)


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    aa, bb = _v3(a), _v3(b)
    return aa[0] * bb[0] + aa[1] * bb[1] + aa[2] * bb[2]


def _cross(a: Sequence[float], b: Sequence[float]) -> Vector3:
    aa, bb = _v3(a), _v3(b)
    return (
        aa[1] * bb[2] - aa[2] * bb[1],
        aa[2] * bb[0] - aa[0] * bb[2],
        aa[0] * bb[1] - aa[1] * bb[0],
    )


def _unit(a: Sequence[float]) -> Vector3:
    aa = _v3(a)
    length = sqrt(_dot(aa, aa))
    if length <= 1.0e-12:
        raise ValueError("Zero-length patient-space direction")
    return (aa[0] / length, aa[1] / length, aa[2] / length)


def _orientation(value: Any) -> str:
    result = str(value or "axial").strip().lower()
    if result not in {"axial", "coronal", "sagittal"}:
        raise ValueError("Unsupported Nav2 orientation: " + result)
    return result


def _basis_values(basis: Any):
    row = _unit(getattr(basis, "row_direction"))
    column = _unit(getattr(basis, "column_direction"))
    normal = _unit(_cross(row, column))
    row_spacing = abs(float(getattr(basis, "row_spacing")))
    column_spacing = abs(float(getattr(basis, "column_spacing")))
    rows = int(getattr(basis, "rows"))
    columns = int(getattr(basis, "columns"))
    if row_spacing <= 1.0e-12 or column_spacing <= 1.0e-12:
        raise ValueError("Invalid in-plane DICOM spacing")
    if rows <= 0 or columns <= 0:
        raise ValueError("Invalid DICOM image dimensions")
    return row, column, normal, row_spacing, column_spacing, rows, columns


def _points(axial_points: Sequence[Sequence[float]]) -> Tuple[Vector3, ...]:
    result = tuple(_v3(value) for value in axial_points or ())
    if not result:
        raise ValueError("Axial patient origins are unavailable")
    return result


def _axial_rows(basis: Any, axial_points: Sequence[Sequence[float]]):
    _row, _column, normal, _rs, _cs, _rows, _columns = _basis_values(basis)
    points = _points(axial_points)
    rows = sorted(
        (float(_dot(normal, point)), int(index))
        for index, point in enumerate(points)
    )
    return normal, points, rows


def axial_spacing_mm(basis: Any, axial_points: Sequence[Sequence[float]]) -> float:
    _normal, _points_value, rows = _axial_rows(basis, axial_points)
    differences = [
        abs(float(rows[index][0]) - float(rows[index - 1][0]))
        for index in range(1, len(rows))
        if abs(float(rows[index][0]) - float(rows[index - 1][0])) > 1.0e-6
    ]
    return float(median(differences)) if differences else 1.0


def _axial_fraction_for_patient(
    basis: Any,
    axial_points: Sequence[Sequence[float]],
    patient_point: Sequence[float],
) -> Tuple[float, float]:
    normal, points, rows = _axial_rows(basis, axial_points)
    coordinate = float(_dot(normal, patient_point))
    if len(rows) == 1:
        return float(rows[0][1]), abs(coordinate - float(rows[0][0]))

    if coordinate <= float(rows[0][0]):
        return float(rows[0][1]), abs(coordinate - float(rows[0][0]))
    if coordinate >= float(rows[-1][0]):
        return float(rows[-1][1]), abs(coordinate - float(rows[-1][0]))

    for index in range(1, len(rows)):
        low_coordinate, low_index = rows[index - 1]
        high_coordinate, high_index = rows[index]
        if float(low_coordinate) <= coordinate <= float(high_coordinate):
            span = float(high_coordinate) - float(low_coordinate)
            if abs(span) <= 1.0e-12:
                return float(low_index), abs(coordinate - float(low_coordinate))
            fraction = (coordinate - float(low_coordinate)) / span
            slice_fraction = float(low_index) + fraction * (float(high_index) - float(low_index))
            return float(slice_fraction), 0.0

    nearest = min(
        (abs(coordinate - float(value)), int(slice_index))
        for value, slice_index in rows
    )
    return float(nearest[1]), float(nearest[0])


def _axial_point_at_fraction(
    axial_points: Sequence[Sequence[float]],
    slice_fraction: float,
) -> Vector3:
    points = _points(axial_points)
    if len(points) == 1:
        return points[0]
    value = max(0.0, min(float(slice_fraction), float(len(points) - 1)))
    low = int(floor(value))
    high = min(low + 1, len(points) - 1)
    fraction = value - float(low)
    if high == low or fraction <= 1.0e-12:
        return points[low]
    return _add(_scale(points[low], 1.0 - fraction), _scale(points[high], fraction))


def display_shape(
    basis: Any,
    axial_points: Sequence[Sequence[float]],
    orientation: str,
) -> Tuple[int, int]:
    orientation = _orientation(orientation)
    _row, _column, _normal, _rs, _cs, rows, columns = _basis_values(basis)
    axial_count = len(_points(axial_points))
    if orientation == "axial":
        return int(rows), int(columns)
    if orientation == "coronal":
        return int(axial_count), int(columns)
    return int(axial_count), int(rows)


def plane_reference_point(
    basis: Any,
    axial_points: Sequence[Sequence[float]],
    orientation: str,
    slice_index: int,
) -> Vector3:
    orientation = _orientation(orientation)
    row, column, _normal, row_spacing, column_spacing, rows, columns = _basis_values(basis)
    points = _points(axial_points)
    if orientation == "axial":
        index = max(0, min(int(slice_index), len(points) - 1))
        return points[index]
    if orientation == "coronal":
        index = max(0, min(int(slice_index), rows - 1))
        return _add(points[0], _scale(column, float(index) * row_spacing))
    index = max(0, min(int(slice_index), columns - 1))
    return _add(points[0], _scale(row, float(index) * column_spacing))


def pixel_to_patient(
    basis: Any,
    axial_points: Sequence[Sequence[float]],
    orientation: str,
    slice_index: int,
    x: float,
    y: float,
) -> Optional[Vector3]:
    """Map one raw Nav2 image pixel to patient LPS coordinates."""
    orientation = _orientation(orientation)
    row, column, _normal, row_spacing, column_spacing, rows, columns = _basis_values(basis)
    points = _points(axial_points)
    height, width = display_shape(basis, points, orientation)
    x = float(x)
    y = float(y)
    if x < -0.5 or y < -0.5 or x > float(width) - 0.5 or y > float(height) - 0.5:
        return None
    x = max(0.0, min(x, float(width - 1)))
    y = max(0.0, min(y, float(height - 1)))

    if orientation == "axial":
        index = max(0, min(int(slice_index), len(points) - 1))
        origin = points[index]
        return _add(
            _add(origin, _scale(row, x * column_spacing)),
            _scale(column, y * row_spacing),
        )

    axial_fraction = float(len(points) - 1) - y
    origin = _axial_point_at_fraction(points, axial_fraction)
    if orientation == "coronal":
        index = max(0, min(int(slice_index), rows - 1))
        return _add(
            _add(origin, _scale(column, float(index) * row_spacing)),
            _scale(row, x * column_spacing),
        )

    index = max(0, min(int(slice_index), columns - 1))
    return _add(
        _add(origin, _scale(row, float(index) * column_spacing)),
        _scale(column, x * row_spacing),
    )


def patient_to_pixel(
    basis: Any,
    axial_points: Sequence[Sequence[float]],
    orientation: str,
    slice_index: int,
    patient_point: Sequence[float],
    plane_tolerance_mm: Optional[float] = None,
) -> Optional[Pixel2]:
    """Project a patient point to the currently displayed raw Nav2 plane."""
    orientation = _orientation(orientation)
    row, column, normal, row_spacing, column_spacing, rows, columns = _basis_values(basis)
    points = _points(axial_points)
    point = _v3(patient_point)
    height, width = display_shape(basis, points, orientation)
    axial_spacing = axial_spacing_mm(basis, points)

    if orientation == "axial":
        index = max(0, min(int(slice_index), len(points) - 1))
        origin = points[index]
        distance = abs(_dot(normal, _sub(point, origin)))
        tolerance = max(2.5, 1.5 * axial_spacing) if plane_tolerance_mm is None else float(plane_tolerance_mm)
        if distance > tolerance:
            return None
        x = _dot(_sub(point, origin), row) / column_spacing
        y = _dot(_sub(point, origin), column) / row_spacing
    else:
        axial_fraction, outside_distance = _axial_fraction_for_patient(basis, points, point)
        if outside_distance > max(3.0, 1.5 * axial_spacing):
            return None
        origin = _axial_point_at_fraction(points, axial_fraction)
        y = float(len(points) - 1) - float(axial_fraction)
        if orientation == "coronal":
            index = max(0, min(int(slice_index), rows - 1))
            plane_origin = _add(origin, _scale(column, float(index) * row_spacing))
            distance = abs(_dot(column, _sub(point, plane_origin)))
            tolerance = max(2.5, 1.5 * row_spacing) if plane_tolerance_mm is None else float(plane_tolerance_mm)
            if distance > tolerance:
                return None
            x = _dot(_sub(point, origin), row) / column_spacing
        else:
            index = max(0, min(int(slice_index), columns - 1))
            plane_origin = _add(origin, _scale(row, float(index) * column_spacing))
            distance = abs(_dot(row, _sub(point, plane_origin)))
            tolerance = max(2.5, 1.5 * column_spacing) if plane_tolerance_mm is None else float(plane_tolerance_mm)
            if distance > tolerance:
                return None
            x = _dot(_sub(point, origin), column) / row_spacing

    if x < -1.0 or y < -1.0 or x > float(width) or y > float(height):
        return None
    return (
        max(0.0, min(float(x), float(width - 1))),
        max(0.0, min(float(y), float(height - 1))),
    )


def locator_line_pixels(
    source_basis: Any,
    source_axial_points: Sequence[Sequence[float]],
    source_orientation: str,
    source_slice_index: int,
    target_basis: Any,
    target_axial_points: Sequence[Sequence[float]],
    target_orientation: str,
    target_slice_index: int,
) -> Optional[Line4]:
    """Return the visual source-plane intersection on an orthogonal target.

    The returned coordinates are raw target-image pixels.  This function never
    changes a slice and intentionally returns ``None`` for same-orientation
    views.
    """
    source_orientation = _orientation(source_orientation)
    target_orientation = _orientation(target_orientation)
    if source_orientation == target_orientation:
        return None

    source_point = plane_reference_point(
        source_basis,
        source_axial_points,
        source_orientation,
        source_slice_index,
    )
    target_row, target_column, _target_normal, target_rs, target_cs, _rows, _columns = _basis_values(target_basis)
    target_points = _points(target_axial_points)
    target_height, target_width = display_shape(target_basis, target_points, target_orientation)
    target_origin = target_points[0]

    if source_orientation == "axial":
        if target_orientation not in {"coronal", "sagittal"}:
            return None
        axial_fraction, outside_distance = _axial_fraction_for_patient(
            target_basis,
            target_points,
            source_point,
        )
        if outside_distance > max(3.0, 1.5 * axial_spacing_mm(target_basis, target_points)):
            return None
        y = float(len(target_points) - 1) - float(axial_fraction)
        if y < -1.0 or y > float(target_height):
            return None
        y = max(0.0, min(y, float(target_height - 1)))
        return (0.0, y, float(target_width - 1), y)

    if source_orientation == "coronal":
        coordinate = _dot(_sub(source_point, target_origin), target_column) / target_rs
        if target_orientation == "axial":
            y = coordinate
            if y < -1.0 or y > float(target_height):
                return None
            y = max(0.0, min(y, float(target_height - 1)))
            return (0.0, y, float(target_width - 1), y)
        if target_orientation == "sagittal":
            x = coordinate
            if x < -1.0 or x > float(target_width):
                return None
            x = max(0.0, min(x, float(target_width - 1)))
            return (x, 0.0, x, float(target_height - 1))
        return None

    coordinate = _dot(_sub(source_point, target_origin), target_row) / target_cs
    if target_orientation in {"axial", "coronal"}:
        x = coordinate
        if x < -1.0 or x > float(target_width):
            return None
        x = max(0.0, min(x, float(target_width - 1)))
        return (x, 0.0, x, float(target_height - 1))
    return None

