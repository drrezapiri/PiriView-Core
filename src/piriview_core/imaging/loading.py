"""Transactional imaging I/O adapted from Full v360 unified Open and volume loaders.

The repository owns source metadata and volume-format arrays. Nav2 MPR alone
owns the bounded decoded DICOM volume cache; viewports only hold 2D frames.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os
import uuid
import numpy as np
import pydicom

from .discovery import is_nifti_path, is_nrrd_path, inspect_nifti_file
from .models import NrrdSliceProxy


class LoadCancelled(Exception):
    pass


@dataclass
class OpenPlan:
    dicom: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)
    nifti: list = field(default_factory=list)
    nrrd: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    ignored: list = field(default_factory=list)


def _check(cancelled):
    if cancelled and cancelled():
        raise LoadCancelled()


def discover(paths, progress=None, cancelled=None):
    """Full's mixed-path discovery, with cancellable recursive traversal."""
    normalized, seen = [], set()
    for value in paths:
        path = Path(value).expanduser().resolve()
        if path.is_dir():
            for parent, directories, files in os.walk(path):
                directories.sort()
                _check(cancelled)
                for name in sorted(files):
                    candidate = str(Path(parent) / name)
                    key = os.path.normcase(candidate)
                    if key not in seen:
                        seen.add(key)
                        normalized.append(candidate)
                if progress:
                    progress(len(normalized), 0, 'Discovering image files…')
        elif path.is_file():
            key = os.path.normcase(str(path))
            if key not in seen:
                seen.add(key)
                normalized.append(str(path))
    plan = OpenPlan()
    for index, path in enumerate(normalized):
        _check(cancelled)
        if progress:
            progress(index, len(normalized), 'Inspecting ' + Path(path).name)
        try:
            if is_nifti_path(path):
                plan.nifti.append(inspect_nifti_file(path))
            elif is_nrrd_path(path):
                plan.nrrd.append(path)
            else:
                ds = pydicom.dcmread(path, stop_before_pixels=True)
                if not all(hasattr(ds, key) for key in ('SeriesInstanceUID', 'Rows', 'Columns')):
                    plan.ignored.append(path)
                    continue
                uid = str(ds.SeriesInstanceUID)
                plan.dicom.setdefault(uid, []).append(path)
                plan.info.setdefault(uid, {
                    'description': str(getattr(ds, 'SeriesDescription', 'Unnamed Series')),
                    'number': str(getattr(ds, 'SeriesNumber', '?')),
                    'modality': str(getattr(ds, 'Modality', '')),
                    'patient_name': str(getattr(ds, 'PatientName', '')),
                    'patient_id': str(getattr(ds, 'PatientID', '')),
                    'study_uid': str(getattr(ds, 'StudyInstanceUID', '')),
                    'study_description': str(getattr(ds, 'StudyDescription', '')),
                    'study_date': str(getattr(ds, 'StudyDate', '')),
                    'frame_uid': str(getattr(ds, 'FrameOfReferenceUID', '')),
                })
        except pydicom.errors.InvalidDicomError:
            plan.ignored.append(path)
        except Exception as error:
            plan.errors.append(f'{Path(path).name}: {error}')
    _check(cancelled)
    return plan


def deterministic_uid(namespace_text, source_path):
    # Full DicomViewer.deterministic_nrrd_uid, unchanged UID convention.
    resolved = os.path.abspath(str(source_path))
    generated = uuid.uuid5(uuid.NAMESPACE_URL, 'dicom-viewer-nrrd:' + str(namespace_text) + ':' + resolved)
    return '2.25.' + str(generated.int)


def read_volume(path, source_format):
    """Full's scalar-volume conversion, separated from workspace/UI mutation."""
    if source_format == 'NIFTI':
        import nibabel as nib
        image = nib.load(path)
        if len(image.shape) != 3 or any(int(v) <= 0 for v in image.shape):
            raise ValueError('Only non-empty scalar 3D NIfTI files are supported.')
        affine_ras = np.asarray(image.affine, dtype=np.float64)
        if affine_ras.shape != (4, 4) or not np.all(np.isfinite(affine_ras)):
            raise ValueError('Invalid NIfTI spatial affine.')
        affine_lps = np.diag([-1.0, -1.0, 1.0, 1.0]) @ affine_ras
        axes = affine_lps[:3, :3]
        spacing = tuple(float(np.linalg.norm(axes[:, axis])) for axis in range(3))
        if any(not np.isfinite(v) or v <= 0 for v in spacing):
            raise ValueError('Invalid NIfTI voxel spacing.')
        direction = np.column_stack([axes[:, axis] / spacing[axis] for axis in range(3)])
        if not np.allclose(direction.T @ direction, np.eye(3), rtol=1e-4, atol=1e-3):
            raise ValueError('Sheared NIfTI grids are not supported by the Full Nav2 plane model.')
        origin = affine_lps[:3, 3].copy()
        volume = np.ascontiguousarray(np.transpose(np.asarray(image.dataobj, dtype=np.float32), (2, 1, 0)))
        # Full interprets standalone NIfTI as CT/HU. Preserve that default,
        # explicitly exposed in metadata rather than guessing another modality.
        modality, unit = 'CT', 'HU'
    else:
        import SimpleITK as sitk
        image = sitk.ReadImage(path)
        if image.GetDimension() != 3 or image.GetNumberOfComponentsPerPixel() != 1:
            raise ValueError('Only scalar 3D NRRD volumes are supported.')
        volume = sitk.GetArrayFromImage(image).astype(np.float32, copy=False)
        spacing = tuple(float(v) for v in image.GetSpacing())
        origin = np.asarray(image.GetOrigin(), dtype=np.float64)
        direction = np.asarray(image.GetDirection(), dtype=np.float64).reshape(3, 3)
        modality, unit = 'NRRD', 'Value'
        lookup = {str(k).strip().lower(): str(image.GetMetaData(k)).strip() for k in image.GetMetaDataKeys()}
        for key in ('intensity unit', 'intensity units', 'value unit', 'value units', 'unit', 'units'):
            value = lookup.get(key)
            if value and '[' not in value and ']' not in value and value.lower() not in ('mm', 'millimeter', 'millimeters', 'millimetre', 'millimetres'):
                unit = value
                break
    if volume.ndim != 3 or min(volume.shape) <= 0:
        raise ValueError('Empty or non-scalar volume.')
    if any(not np.isfinite(v) or v <= 0 for v in spacing) or not np.all(np.isfinite(origin)) or not np.all(np.isfinite(direction)):
        raise ValueError('Invalid image physical geometry.')
    if not np.allclose(direction.T @ direction, np.eye(3), rtol=1e-4, atol=1e-3):
        raise ValueError('Image directions must be orthonormal for Nav2.')
    prefix = 'nifti-' if source_format == 'NIFTI' else ''
    uid = deterministic_uid(prefix + 'series', path)
    study_uid = deterministic_uid(prefix + 'study', path)
    frame_uid = deterministic_uid(prefix + 'frame', path)
    volume.flags.writeable = False
    slices = [NrrdSliceProxy(volume, index, series_uid=uid, study_uid=study_uid,
              frame_uid=frame_uid, sop_uid=deterministic_uid(prefix + f'slice-{index}', path),
              description=Path(path).name, source_path=path, spacing_xyz=spacing,
              origin_lps=origin, direction_matrix=direction, value_unit=unit,
              source_format=source_format, modality=modality,
              window_center=40.0 if modality == 'CT' else None,
              window_width=400.0 if modality == 'CT' else None)
              for index in range(volume.shape[0])]
    return uid, {'path': path, 'volume': volume, 'slices': slices, 'spacing': spacing,
                 'origin_lps': origin, 'direction_matrix': direction, 'value_unit': unit,
                 'source_format': source_format}, {
                     'description': Path(path).name, 'number': 'NIfTI' if source_format == 'NIFTI' else 'NRRD',
                     'modality': modality, 'study_uid': study_uid, 'frame_uid': frame_uid,
                     'patient_name': '—', 'patient_id': '—', 'study_description': source_format + ' Volume',
                     'value_unit': unit}


class ImageRepository:
    """One loaded study/series catalog; image-format volumes have one owner."""
    def __init__(self):
        self.series = {}
        self.info = {}
        self.source_types = {}
        self.volumes = {}
        self.revision = 0

    def uid(self, index):
        return list(self.series)[index]

    def prepare(self, plan, progress=None, cancelled=None):
        """Build a candidate catalog without mutating the currently loaded data."""
        candidate = ImageRepository()
        candidate.series = {uid: list(paths) for uid, paths in plan.dicom.items()}
        candidate.info = {uid: dict(info) for uid, info in plan.info.items()}
        candidate.source_types = {uid: 'DICOM' for uid in plan.dicom}
        errors = list(plan.errors)
        paths = [(c['path'], 'NIFTI') for c in plan.nifti if c.get('role') == 'image']
        paths += [(p, 'NRRD') for p in plan.nrrd]
        for i, (path, kind) in enumerate(paths):
            _check(cancelled)
            if progress:
                progress(i, len(paths), 'Loading ' + Path(path).name)
            try:
                uid, volume, info = read_volume(path, kind)
                candidate.series[uid] = [path]
                candidate.info[uid] = info
                candidate.source_types[uid] = kind
                candidate.volumes[uid] = volume
            except Exception as error:
                errors.append(f'{Path(path).name}: {error}')
        # Decode a representative plane before committing a replacement. A
        # bad transfer syntax or corrupt pixels must not clear a working study.
        from .service import ImagingService
        probe = ImagingService(candidate)
        for uid in list(candidate.series):
            _check(cancelled)
            if progress:
                progress(0, 0, 'Checking ' + candidate.info[uid].get('description', uid))
            try:
                index = list(candidate.series).index(uid)
                probe.frame(index, 'axial', 0)
            except Exception as error:
                errors.append(f"{candidate.info[uid].get('description', uid)}: {error}")
                candidate.remove(uid)
                probe.invalidate()
        _check(cancelled)
        return candidate, errors

    def commit(self, candidate, replace=False):
        if not candidate.series:
            return []
        if replace:
            self.series.clear(); self.info.clear(); self.source_types.clear(); self.volumes.clear()
        changed = []
        for uid, paths in candidate.series.items():
            if uid in self.series and candidate.source_types[uid] == 'DICOM':
                self.series[uid] = list(dict.fromkeys(self.series[uid] + paths))
            else:
                self.series[uid] = paths
            self.info[uid] = candidate.info[uid]
            self.source_types[uid] = candidate.source_types[uid]
            if uid in candidate.volumes:
                self.volumes[uid] = candidate.volumes[uid]
            changed.append(uid)
        self.revision += 1
        return changed

    def remove(self, uid):
        for mapping in (self.series, self.info, self.source_types, self.volumes):
            mapping.pop(uid, None)
        self.revision += 1
