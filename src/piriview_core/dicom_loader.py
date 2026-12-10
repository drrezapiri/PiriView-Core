
"""Basic DICOM loading utilities for PiriView Core."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Iterable

import numpy as np
import pydicom
from pydicom.dataset import Dataset
from pydicom.errors import InvalidDicomError


def _instance_number(dataset: Dataset) -> int:
    """Return the instance number, or zero when unavailable."""
    try:
        return int(getattr(dataset, "InstanceNumber", 0))
    except (TypeError, ValueError):
        return 0


def _slice_geometry(dataset: Dataset):
    """Return the slice normal and position when geometry is valid."""
    try:
        orientation = np.asarray(
            dataset.ImageOrientationPatient, dtype=float
        )
        position = np.asarray(
            dataset.ImagePositionPatient, dtype=float
        )
    except (AttributeError, TypeError, ValueError):
        return None

    if orientation.shape != (6,) or position.shape != (3,):
        return None

    if not np.all(np.isfinite(orientation)) or not np.all(np.isfinite(position)):
        return None

    row = orientation[:3]
    column = orientation[3:]

    if (
        not np.isclose(np.linalg.norm(row), 1.0, atol=1e-3, rtol=0)
        or not np.isclose(np.linalg.norm(column), 1.0, atol=1e-3, rtol=0)
        or not np.isclose(np.dot(row, column), 0.0, atol=1e-3, rtol=0)
    ):
        return None

    normal = np.cross(row, column)
    normal /= np.linalg.norm(normal)

    return normal, position


def _sort_series(datasets: list[Dataset]) -> list[Dataset]:
    """Sort by position along a common slice normal."""
    reference_normal = None
    ordered = []

    for dataset in datasets:
        geometry = _slice_geometry(dataset)

        if geometry is None:
            return sorted(datasets, key=_instance_number)

        normal, position = geometry

        if reference_normal is None:
            reference_normal = normal
        elif not np.allclose(normal, reference_normal, atol=1e-3, rtol=0):
            return sorted(datasets, key=_instance_number)

        distance = float(np.dot(position, reference_normal))
        ordered.append((distance, _instance_number(dataset), dataset))

    ordered.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in ordered]


def load_dicom_file(path: str | Path) -> Dataset:
    """Load one DICOM file and return its pydicom dataset."""
    return pydicom.dcmread(str(Path(path)))


def load_dicom_series(folder: str | Path) -> dict[str, list[Dataset]]:
    """Load DICOM files recursively and group them by SeriesInstanceUID.

    Sort each series by physical slice position when consistent geometry
    is available. Otherwise, use InstanceNumber for the entire series.
    """
    root = Path(folder)
    if not root.exists():
        raise FileNotFoundError(f"DICOM folder does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Expected a folder, got: {root}")

    grouped: defaultdict[str, list[Dataset]] = defaultdict(list)

    for file_path in _iter_files(root):
        try:
            dataset = pydicom.dcmread(str(file_path), stop_before_pixels=False)
        except (InvalidDicomError, OSError, PermissionError):
            continue

        series_uid = getattr(dataset, "SeriesInstanceUID", None)
        if not series_uid:
            continue

        grouped[str(series_uid)].append(dataset)

    return {
        series_uid: _sort_series(datasets)
        for series_uid, datasets in grouped.items()
    }


def _iter_files(folder: Path) -> Iterable[Path]:
    """Yield all files below a folder in a stable order."""
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            yield path
