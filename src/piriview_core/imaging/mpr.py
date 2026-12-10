"""Native orthogonal MPR support for PiriView Nav2.

This module is deliberately independent of legacy collage navigation state.
It extends the stable Nav2 axial data engine with axial/coronal/sagittal plane
access, per-series volume caching, and patient-space geometry helpers.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from statistics import median
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from piriview_core.imaging.axial import Nav2AxialEngine, Nav2AxialError, Nav2AxialFrame
from piriview_core.navigation.geometry import Nav2PlaneGeometry, dot, normalize_vector, normals_compatible


_ORIENTATIONS = {"axial", "coronal", "sagittal"}


def _orientation(value: Any) -> str:
    result = str(value or "axial").strip().lower()
    if result not in _ORIENTATIONS:
        raise Nav2AxialError("Unsupported Nav2 orientation: " + result)
    return result


def _vec3(value: Sequence[float]) -> np.ndarray:
    result = np.asarray(value, dtype=np.float64).reshape(-1)
    if result.size < 3:
        raise Nav2AxialError("geometry mismatch: expected a patient-space 3-vector")
    return result[:3]


def _first_number(value: Any, default: float) -> float:
    if value is None:
        return float(default)
    try:
        if isinstance(value, (str, bytes)):
            return float(value)
        if hasattr(value, "__len__") and not np.isscalar(value):
            if len(value) <= 0:
                return float(default)
            return float(value[0])
        return float(value)
    except Exception:
        return float(default)


@dataclass(frozen=True)
class Nav2MprBasis:
    row_direction: Tuple[float, float, float]
    column_direction: Tuple[float, float, float]
    slice_normal: Tuple[float, float, float]
    row_spacing: float
    column_spacing: float
    rows: int
    columns: int
    frame_of_reference_uid: str
    series_uid: str


class Nav2MprEngine:
    """Orthogonal Nav2 renderer/cache with no global viewer navigation state."""

    def __init__(self) -> None:
        self._volume_cache: Dict[str, Dict[str, Any]] = {}
        self._volume_cache_order: List[str] = []
        self._volume_cache_limit = 2
        self._geometry_cache: Dict[Tuple[str, str], Tuple[Nav2PlaneGeometry, ...]] = {}

    def clear(self) -> None:
        self._volume_cache.clear()
        self._volume_cache_order.clear()
        self._geometry_cache.clear()

    def _series_uid(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        series_dict: Mapping[str, Any],
    ) -> str:
        return axial._series_uid(series_index, series_dict)

    def _source_type(
        self,
        axial: Nav2AxialEngine,
        uid: str,
        source_types: Mapping[str, Any],
    ) -> str:
        return axial._source_type(uid, source_types)

    def _volume_entry(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Dict[str, Any]:
        uid = self._series_uid(axial, series_index, series_dict)
        source_type = self._source_type(axial, uid, source_types)

        if source_type in {"NRRD", "NIFTI"}:
            entry = volume_cache.get(uid, {}) or {}
            volume = np.asarray(entry.get("volume"))
            if volume.ndim < 3:
                raise Nav2AxialError("Nav2 MPR volume is not 3D")
            return {
                "uid": uid,
                "source_type": source_type,
                "volume": volume,
                "slopes": np.ones(int(volume.shape[0]), dtype=np.float32),
                "intercepts": np.zeros(int(volume.shape[0]), dtype=np.float32),
                "dataset": (entry.get("slices") or [None])[0],
            }

        entries = axial._ordered_dicom_entries(uid, series_dict)
        signature = axial._entry_signature(entries)
        cached = self._volume_cache.get(uid)
        if cached is not None and cached.get("signature") == signature:
            return cached

        if len(entries) == 1:
            dataset = axial._read_dataset(entries[0])
            pixels = np.asarray(dataset.pixel_array)
            frames = int(getattr(dataset, "NumberOfFrames", 1) or 1)
            if frames > 1:
                if pixels.ndim < 3:
                    raise Nav2AxialError("Multi-frame DICOM pixel data is not 3D")
                volume = np.asarray(pixels[:frames])
            else:
                plane = np.asarray(pixels)
                if plane.ndim != 2:
                    raise Nav2AxialError("DICOM MPR expected a 2D source image")
                volume = plane[np.newaxis, ...]
            parameters = [axial.rescale_parameters(dataset, i if frames > 1 else None)
                          for i in range(int(volume.shape[0]))]
            slopes = np.asarray([p[0] for p in parameters], dtype=np.float32)
            intercepts = np.asarray([p[1] for p in parameters], dtype=np.float32)
        else:
            planes: List[np.ndarray] = []
            slopes_list: List[float] = []
            intercepts_list: List[float] = []
            dataset = None
            expected_shape = None
            for entry in entries:
                current = axial._read_dataset(entry)
                if dataset is None:
                    dataset = current
                plane = np.asarray(current.pixel_array)
                if plane.ndim != 2:
                    raise Nav2AxialError("DICOM MPR currently requires a 2D slice stack")
                if expected_shape is None:
                    expected_shape = tuple(plane.shape)
                if tuple(plane.shape) != expected_shape:
                    raise Nav2AxialError("DICOM MPR source slices have inconsistent dimensions")
                planes.append(plane)
                slopes_list.append(_first_number(getattr(current, "RescaleSlope", 1.0), 1.0))
                intercepts_list.append(_first_number(getattr(current, "RescaleIntercept", 0.0), 0.0))
            if not planes or dataset is None:
                raise Nav2AxialError("The selected DICOM series contains no readable MPR planes")
            volume = np.stack(planes, axis=0)
            slopes = np.asarray(slopes_list, dtype=np.float32)
            intercepts = np.asarray(intercepts_list, dtype=np.float32)

        result = {
            "uid": uid,
            "source_type": source_type,
            "volume": volume,
            "slopes": slopes,
            "intercepts": intercepts,
            "dataset": dataset,
            "signature": signature,
        }
        self._volume_cache[uid] = result
        if uid in self._volume_cache_order:
            self._volume_cache_order.remove(uid)
        self._volume_cache_order.append(uid)
        while len(self._volume_cache_order) > self._volume_cache_limit:
            old_uid = self._volume_cache_order.pop(0)
            self._volume_cache.pop(old_uid, None)
            for key in list(self._geometry_cache.keys()):
                if key[0] == old_uid:
                    self._geometry_cache.pop(key, None)
        return result

    @staticmethod
    def _rescale_cross_plane(raw: np.ndarray, slopes: np.ndarray, intercepts: np.ndarray) -> np.ndarray:
        image = np.asarray(raw, dtype=np.float32)
        if image.ndim != 2:
            raise Nav2AxialError("Nav2 MPR expected a 2D extracted plane")
        if image.shape[0] != len(slopes):
            return image
        return image * slopes[:, np.newaxis] + intercepts[:, np.newaxis]

    def plane_count(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> int:
        orientation = _orientation(orientation)
        if orientation == "axial":
            return int(axial.plane_count(series_index, series_dict, source_types, volume_cache))
        entry = self._volume_entry(axial, series_index, series_dict, source_types, volume_cache)
        volume = np.asarray(entry["volume"])
        if volume.ndim < 3:
            return 0
        if orientation == "coronal":
            return int(volume.shape[1])
        return int(volume.shape[2])

    def frame(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        slice_index: int,
        series_dict: Mapping[str, Any],
        series_info: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Nav2AxialFrame:
        orientation = _orientation(orientation)
        if orientation == "axial":
            return axial.frame(
                series_index,
                slice_index,
                series_dict,
                series_info,
                source_types,
                volume_cache,
            )

        entry = self._volume_entry(axial, series_index, series_dict, source_types, volume_cache)
        volume = np.asarray(entry["volume"])
        count = int(volume.shape[1] if orientation == "coronal" else volume.shape[2])
        if count <= 0:
            raise Nav2AxialError("The selected series has no planes for this orientation")
        index = max(0, min(int(slice_index), count - 1))

        if orientation == "coronal":
            raw = np.asarray(volume[:, index, :])
        else:
            raw = np.asarray(volume[:, :, index])

        slopes = np.asarray(entry.get("slopes"), dtype=np.float32)
        intercepts = np.asarray(entry.get("intercepts"), dtype=np.float32)
        image = self._rescale_cross_plane(raw, slopes, intercepts)
        image = np.ascontiguousarray(np.flipud(image), dtype=np.float32)

        uid = str(entry.get("uid", "") or "")
        info = series_info.get(uid, {}) or {}
        dataset = entry.get("dataset")
        modality = str(info.get("modality", getattr(dataset, "Modality", "CT")) or "CT").upper()
        frame = Nav2AxialFrame(
            image=image,
            series_uid=uid,
            source_type=str(entry.get("source_type", "DICOM") or "DICOM"),
            modality=modality,
            photometric=str(getattr(dataset, "PhotometricInterpretation", "") or ""),
            window_center=axial._first_number(getattr(dataset, "WindowCenter", None)) if dataset is not None else None,
            window_width=axial._first_number(getattr(dataset, "WindowWidth", None)) if dataset is not None else None,
            dataset=dataset,
        )

        try:
            basis = self._dicom_basis(axial, series_index, series_dict, source_types, volume_cache)
            axial_planes = axial.patient_plane_geometries(series_index, series_dict, source_types, volume_cache)
            if len(axial_planes) >= 2:
                coordinates = sorted(float(dot(basis.slice_normal, p.patient_point)) for p in axial_planes)
                diffs = [coordinates[i] - coordinates[i - 1] for i in range(1, len(coordinates)) if coordinates[i] - coordinates[i - 1] > 1.0e-6]
                z_spacing = float(median(diffs)) if diffs else 1.0
            else:
                z_spacing = float(getattr(dataset, "SliceThickness", 1.0) or 1.0)
            frame.display_row_spacing = abs(float(z_spacing))
            frame.display_column_spacing = (
                float(basis.column_spacing) if orientation == "coronal" else float(basis.row_spacing)
            )
            frame.nav2_orientation = orientation
        except Exception:
            frame.display_row_spacing = 1.0
            frame.display_column_spacing = 1.0
            frame.nav2_orientation = orientation
        return frame

    def _dicom_basis(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Nav2MprBasis:
        uid = self._series_uid(axial, series_index, series_dict)
        source_type = self._source_type(axial, uid, source_types)
        if source_type in {"NRRD", "NIFTI"}:
            entries = (volume_cache.get(uid, {}) or {}).get("slices", [])
        else:
            entries = axial._ordered_dicom_entries(uid, series_dict)
        if not entries:
            raise Nav2AxialError("geometry mismatch: DICOM stack is empty")
        dataset = axial._read_header(entries[0])
        orientation_value = getattr(dataset, "ImageOrientationPatient", None)
        spacing_value = getattr(dataset, "PixelSpacing", None)
        try:
            shared = dataset.SharedFunctionalGroupsSequence[0]
            if orientation_value is None:
                orientation_value = shared.PlaneOrientationSequence[0].ImageOrientationPatient
            if spacing_value is None:
                spacing_value = shared.PixelMeasuresSequence[0].PixelSpacing
        except (AttributeError, IndexError):
            pass
        if orientation_value is None:
            try:
                orientation_value = dataset.PerFrameFunctionalGroupsSequence[0].PlaneOrientationSequence[0].ImageOrientationPatient
            except (AttributeError, IndexError):
                pass
        orientation = np.asarray(orientation_value, dtype=np.float64).reshape(-1)
        spacing = np.asarray(spacing_value, dtype=np.float64).reshape(-1)
        if orientation.size < 6 or spacing.size < 2:
            raise Nav2AxialError("geometry mismatch: DICOM orientation or PixelSpacing missing")
        row_direction = normalize_vector(orientation[:3])
        column_direction = normalize_vector(orientation[3:6])
        slice_normal_array = np.cross(np.asarray(row_direction), np.asarray(column_direction))
        norm = float(np.linalg.norm(slice_normal_array))
        if norm <= 1.0e-12:
            raise Nav2AxialError("geometry mismatch: invalid DICOM orientation")
        slice_normal = tuple(float(v) for v in (slice_normal_array / norm))
        if source_type in {"NRRD", "NIFTI"}:
            slice_normal = tuple(float(v) for v in volume_cache[uid]["direction_matrix"][:, 2])
        frame_uid = str(getattr(dataset, "FrameOfReferenceUID", "") or "").strip()
        rows = int(getattr(dataset, "Rows", 0) or 0)
        columns = int(getattr(dataset, "Columns", 0) or 0)
        if rows <= 0 or columns <= 0:
            raise Nav2AxialError("geometry mismatch: DICOM Rows/Columns missing")
        return Nav2MprBasis(
            row_direction=tuple(float(v) for v in row_direction),
            column_direction=tuple(float(v) for v in column_direction),
            slice_normal=slice_normal,
            row_spacing=float(spacing[0]),
            column_spacing=float(spacing[1]),
            rows=rows,
            columns=columns,
            frame_of_reference_uid=frame_uid,
            series_uid=uid,
        )

    def plane_geometries(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> List[Nav2PlaneGeometry]:
        orientation = _orientation(orientation)
        if orientation == "axial":
            return axial.patient_plane_geometries(series_index, series_dict, source_types, volume_cache)

        uid = self._series_uid(axial, series_index, series_dict)
        key = (uid, orientation)
        cached = self._geometry_cache.get(key)
        if cached:
            return list(cached)

        basis = self._dicom_basis(axial, series_index, series_dict, source_types, volume_cache)
        axial_planes = axial.patient_plane_geometries(series_index, series_dict, source_types, volume_cache)
        if not axial_planes:
            raise Nav2AxialError("geometry mismatch: axial patient geometry unavailable")
        origin = _vec3(axial_planes[0].patient_point)
        result: List[Nav2PlaneGeometry] = []

        if orientation == "coronal":
            direction = _vec3(basis.column_direction)
            count = basis.rows
            step = float(basis.row_spacing)
        else:
            direction = _vec3(basis.row_direction)
            count = basis.columns
            step = float(basis.column_spacing)

        for index in range(int(count)):
            point = origin + direction * (float(index) * step)
            result.append(
                Nav2PlaneGeometry(
                    slice_index=int(index),
                    patient_point=tuple(float(v) for v in point),
                    normal=tuple(float(v) for v in direction),
                    frame_of_reference_uid=str(basis.frame_of_reference_uid or ""),
                    series_uid=uid,
                )
            )
        self._geometry_cache[key] = tuple(result)
        return list(result)

    def plane_geometry(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        slice_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Nav2PlaneGeometry:
        planes = self.plane_geometries(axial, series_index, orientation, series_dict, source_types, volume_cache)
        if not planes:
            raise Nav2AxialError("geometry mismatch: patient geometry unavailable")
        index = max(0, min(int(slice_index), len(planes) - 1))
        return planes[index]

    def plane_center(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        slice_index: int,
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> Tuple[float, float, float]:
        orientation = _orientation(orientation)
        basis = self._dicom_basis(axial, series_index, series_dict, source_types, volume_cache)
        axial_planes = axial.patient_plane_geometries(series_index, series_dict, source_types, volume_cache)
        if not axial_planes:
            raise Nav2AxialError("geometry mismatch: axial patient geometry unavailable")
        first_origin = _vec3(axial_planes[0].patient_point)
        last_origin = _vec3(axial_planes[-1].patient_point)
        stack_mid = 0.5 * (first_origin + last_origin)
        row_dir = _vec3(basis.row_direction)
        col_dir = _vec3(basis.column_direction)
        x_mid = 0.5 * float(max(0, basis.columns - 1)) * float(basis.column_spacing)
        y_mid = 0.5 * float(max(0, basis.rows - 1)) * float(basis.row_spacing)

        if orientation == "axial":
            index = max(0, min(int(slice_index), len(axial_planes) - 1))
            base = _vec3(axial_planes[index].patient_point)
            point = base + row_dir * x_mid + col_dir * y_mid
        elif orientation == "coronal":
            index = max(0, min(int(slice_index), basis.rows - 1))
            point = stack_mid + col_dir * (float(index) * basis.row_spacing) + row_dir * x_mid
        else:
            index = max(0, min(int(slice_index), basis.columns - 1))
            point = stack_mid + row_dir * (float(index) * basis.column_spacing) + col_dir * y_mid
        return tuple(float(v) for v in point)

    def nearest_plane_to_point(
        self,
        axial: Nav2AxialEngine,
        series_index: int,
        orientation: str,
        patient_point: Sequence[float],
        series_dict: Mapping[str, Any],
        source_types: Mapping[str, Any],
        volume_cache: Mapping[str, Any],
    ) -> int:
        planes = self.plane_geometries(axial, series_index, orientation, series_dict, source_types, volume_cache)
        if not planes:
            raise Nav2AxialError("geometry mismatch: target patient geometry unavailable")
        point = tuple(float(v) for v in patient_point[:3])
        best = min(
            (
                abs(float(dot(normalize_vector(plane.normal), np.asarray(point) - np.asarray(plane.patient_point)))),
                int(plane.slice_index),
            )
            for plane in planes
        )
        return int(best[1])


def nearest_patient_plane_verified_cross_frame_mpr(
    source: Nav2PlaneGeometry,
    source_planes: Sequence[Nav2PlaneGeometry],
    target_planes: Sequence[Nav2PlaneGeometry],
    minimum_absolute_dot: float = 0.995,
    minimum_overlap_fraction: float = 0.90,
) -> Tuple[Optional[int], Optional[float], str]:
    """Verify different-FoR CT/PT MPR planes without assuming equal resolution.

    Coronal/sagittal CT and PET commonly have different in-plane sampling, so
    unlike axial v346d verification this helper does not require equal plane
    spacing. It still requires parallel plane families, strong physical
    coverage overlap, and nearest-patient-plane mapping only.
    """
    source_list = list(source_planes or [])
    target_list = list(target_planes or [])
    if len(source_list) < 2 or len(target_list) < 2:
        return None, None, "geometry mismatch: insufficient MPR planes for cross-frame verification"

    reference_normal = normalize_vector(source.normal)
    for plane in source_list + target_list:
        if not normals_compatible(reference_normal, plane.normal, minimum_absolute_dot=minimum_absolute_dot):
            return None, None, "geometry mismatch: CT/PET MPR orientations are incompatible"

    source_rows = sorted((float(dot(reference_normal, p.patient_point)), int(p.slice_index)) for p in source_list)
    target_rows = sorted((float(dot(reference_normal, p.patient_point)), int(p.slice_index)) for p in target_list)
    source_span = float(source_rows[-1][0] - source_rows[0][0])
    target_span = float(target_rows[-1][0] - target_rows[0][0])
    smaller_span = min(source_span, target_span)
    if smaller_span <= 1.0e-6:
        return None, None, "geometry mismatch: MPR patient-coordinate coverage is degenerate"
    overlap = max(0.0, min(source_rows[-1][0], target_rows[-1][0]) - max(source_rows[0][0], target_rows[0][0]))
    if overlap / smaller_span < float(minimum_overlap_fraction):
        return None, None, "geometry mismatch: CT/PET MPR coverage does not overlap enough"

    target_differences = [
        target_rows[i][0] - target_rows[i - 1][0]
        for i in range(1, len(target_rows))
        if target_rows[i][0] - target_rows[i - 1][0] > 1.0e-6
    ]
    target_spacing = float(median(target_differences)) if target_differences else None
    if target_spacing is None:
        return None, None, "geometry mismatch: target MPR spacing unavailable"

    source_coordinate = float(dot(reference_normal, source.patient_point))
    distance, slice_index = min(
        (abs(source_coordinate - coordinate), int(index))
        for coordinate, index in target_rows
    )
    if float(distance) > max(3.0, 1.5 * float(target_spacing)):
        return None, None, "geometry mismatch: nearest CT/PET MPR plane is too far away"
    return int(slice_index), float(distance), "ok: verified cross-frame CT/PET MPR geometry"

