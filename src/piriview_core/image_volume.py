"""Shared scalar image volume and bounded DICOM stack conversion.

Array indexing is (z, y, x). A known affine maps (x, y, z, 1) voxel
indices to DICOM patient LPS coordinates in millimetres. An unknown or
irregular geometry is represented by None, never by an invented affine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True, eq=False)
class ImageVolume:
    """One read-only scalar voxel array, with optional physical geometry."""

    data_zyx: np.ndarray
    affine_lps: np.ndarray | None = None
    series_uid: str | None = None
    modality: str = ""
    photometric_interpretation: str = "MONOCHROME2"

    def __post_init__(self):
        data = self.data_zyx
        if (
            not isinstance(data, np.ndarray)
            or data.ndim != 3
            or any(size < 1 for size in data.shape)
            or data.dtype != np.float32
            or not data.flags.c_contiguous
        ):
            raise ValueError("Volume requires a nonempty contiguous float32 ZYX array")

        if self.affine_lps is not None:
            affine = np.array(self.affine_lps, dtype=np.float64, copy=True)
            if (
                affine.shape != (4, 4)
                or not np.all(np.isfinite(affine))
                or not np.array_equal(affine[3], [0, 0, 0, 1])
                or np.linalg.matrix_rank(affine[:3, :3]) != 3
            ):
                raise ValueError("Invalid voxel-to-LPS affine")
            affine.setflags(write=False)
            object.__setattr__(self, "affine_lps", affine)

        # Transfer ownership of the supplied array; no full-volume copy.
        data.setflags(write=False)

    @property
    def shape_zyx(self) -> tuple[int, int, int]:
        return self.data_zyx.shape

    @property
    def slice_count(self) -> int:
        return self.shape_zyx[0]

    @property
    def spacing_xyz(self) -> tuple[float, float, float] | None:
        """Lengths of the three voxel axes in mm (not a shear correction)."""
        if self.affine_lps is None:
            return None
        return tuple(float(x) for x in np.linalg.norm(self.affine_lps[:3, :3], axis=0))

    def native_slice(self, index: int) -> np.ndarray:
        """Return a read-only 2D view without copying voxel data."""
        if not 0 <= index < self.slice_count:
            raise IndexError("Slice index outside volume")
        return self.data_zyx[index]


def _decode_pixels(dataset):
    """Decode without retaining a second decoded array in each Dataset."""
    from pydicom.pixels import pixel_array

    return pixel_array(dataset)


def read_dicom_slice(dataset) -> np.ndarray:
    """Decode one scalar frame and apply its own linear modality rescale."""
    if int(getattr(dataset, "NumberOfFrames", 1) or 1) != 1:
        raise ValueError("Only single-frame images are supported")
    if int(getattr(dataset, "SamplesPerPixel", 1) or 1) != 1:
        raise ValueError("Only scalar images are supported")
    stored = _decode_pixels(dataset)
    if stored.ndim != 2 or not stored.size:
        raise ValueError("Expected a nonempty two-dimensional image")
    if getattr(dataset, "ModalityLUTSequence", None):
        raise ValueError("Nonlinear modality LUTs are not yet supported")

    slope = float(getattr(dataset, "RescaleSlope", 1.0))
    intercept = float(getattr(dataset, "RescaleIntercept", 0.0))
    if not np.isfinite(slope) or not np.isfinite(intercept) or slope == 0:
        raise ValueError("Invalid linear DICOM rescale")
    values = np.array(stored, dtype=np.float32, order="C", copy=True)
    with np.errstate(over="ignore", invalid="ignore"):
        values *= slope
        values += intercept
    if not np.all(np.isfinite(values)):
        raise ValueError("Nonfinite rescaled image values")
    return values


def _geometry(dataset):
    """Return valid per-frame direction cosines, spacing and origin."""
    try:
        orientation = np.asarray(dataset.ImageOrientationPatient, dtype=float)
        spacing = np.asarray(dataset.PixelSpacing, dtype=float)
        position = np.asarray(dataset.ImagePositionPatient, dtype=float)
    except (AttributeError, TypeError, ValueError):
        return None
    if orientation.shape != (6,) or spacing.shape != (2,) or position.shape != (3,):
        return None
    if not all(np.all(np.isfinite(x)) for x in (orientation, spacing, position)):
        return None
    if np.any(spacing <= 0):
        return None
    row, column = orientation[:3], orientation[3:]
    if (
        not np.isclose(np.linalg.norm(row), 1, atol=1e-3, rtol=0)
        or not np.isclose(np.linalg.norm(column), 1, atol=1e-3, rtol=0)
        or not np.isclose(np.dot(row, column), 0, atol=1e-3, rtol=0)
    ):
        return None
    return orientation, spacing, position


def _regular_affine(datasets: Sequence) -> np.ndarray | None:
    """Represent a regular stack in its existing source order, or return None."""
    if len(datasets) < 2:
        # A single slice does not establish through-plane voxel spacing.
        return None
    first = _geometry(datasets[0])
    if first is None:
        return None
    orientation, spacing, origin = first
    positions = [origin]
    reference_frame = str(getattr(datasets[0], "FrameOfReferenceUID", "") or "")
    for dataset in datasets[1:]:
        geometry = _geometry(dataset)
        if geometry is None:
            return None
        other_orientation, other_spacing, position = geometry
        frame = str(getattr(dataset, "FrameOfReferenceUID", "") or "")
        if (
            frame != reference_frame
            or not np.allclose(other_orientation, orientation, atol=1e-4, rtol=0)
            or not np.allclose(other_spacing, spacing, atol=1e-4, rtol=0)
        ):
            return None
        positions.append(position)

    positions = np.asarray(positions)
    step = (positions[-1] - positions[0]) / (len(positions) - 1)
    row, column = orientation[:3], orientation[3:]
    normal = np.cross(row, column)
    normal /= np.linalg.norm(normal)
    separation = float(np.dot(step, normal))
    if abs(separation) < 1e-5:
        return None
    # Retain a possible constant in-plane shift (e.g. a sheared stack),
    # but never pretend an irregular or repeated-position stack is regular.
    deltas = np.diff(positions, axis=0)
    if np.any((deltas @ normal) * separation <= 0):
        return None
    tolerance = min(0.05, abs(separation) * 0.1)
    expected = origin + np.arange(len(positions))[:, None] * step
    if not np.allclose(positions, expected, atol=tolerance, rtol=0):
        return None

    affine = np.eye(4, dtype=np.float64)
    affine[:3, 0] = row * spacing[1]     # x: increasing column index
    affine[:3, 1] = column * spacing[0]  # y: increasing row index
    affine[:3, 2] = step                # z: increasing source slice index
    affine[:3, 3] = origin
    return affine


def volume_from_dicom_series(datasets: Sequence) -> ImageVolume:
    """Build the selected series as one scalar volume in existing slice order.

    Decode into one preallocated float32 array, one slice at a time. Missing or
    inconsistent spatial geometry disables physical operations but not native
    slice viewing. Mixed image matrices or display polarity cannot form a
    homogeneous scalar stack and are rejected.
    """
    if not len(datasets):
        raise ValueError("Cannot build a volume from an empty series")
    first = datasets[0]
    uid = str(getattr(first, "SeriesInstanceUID", "") or "")
    modality = str(getattr(first, "Modality", "") or "")
    polarity = str(getattr(first, "PhotometricInterpretation", "MONOCHROME2"))
    if polarity not in ("MONOCHROME1", "MONOCHROME2"):
        raise ValueError("Only monochrome image volumes are supported")

    values = read_dicom_slice(first)
    data = np.empty((len(datasets), *values.shape), dtype=np.float32)
    data[0] = values
    for index, dataset in enumerate(datasets[1:], 1):
        if str(getattr(dataset, "SeriesInstanceUID", "") or "") != uid:
            raise ValueError("Cannot combine different DICOM series")
        if str(getattr(dataset, "Modality", "") or "") != modality:
            raise ValueError("Cannot combine different image modalities")
        if str(getattr(dataset, "PhotometricInterpretation", "MONOCHROME2")) != polarity:
            raise ValueError("Inconsistent grayscale display polarity")
        values = read_dicom_slice(dataset)
        if values.shape != data.shape[1:]:
            raise ValueError("Image matrix sizes differ between slices")
        data[index] = values

    return ImageVolume(
        data_zyx=data,
        affine_lps=_regular_affine(datasets),
        series_uid=uid or None,
        modality=modality,
        photometric_interpretation=polarity,
    )
