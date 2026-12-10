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
