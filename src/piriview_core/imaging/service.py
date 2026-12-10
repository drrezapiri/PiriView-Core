"""Nav2 image/geometry boundary. No presentation or navigation state."""
from dataclasses import replace
import numpy as np
from .axial import Nav2AxialEngine
from .mpr import Nav2MprEngine


class ImagingService:
    def __init__(self, repository):
        self.repository = repository
        self.axial = Nav2AxialEngine()
        self.mpr = Nav2MprEngine()

    def invalidate(self):
        self.axial.clear()
        self.mpr.clear()

    def _args(self):
        r = self.repository
        return r.series, r.source_types, r.volumes

    def count(self, series, orientation='axial'):
        return self.mpr.plane_count(self.axial, series, orientation, *self._args())

    def frame(self, series, orientation, index, context=None):
        r = self.repository
        frame = self.mpr.frame(self.axial, series, orientation, index, r.series, r.info, r.source_types, r.volumes)
        context = context or {}
        mode = context.get('projection_mode', 'single')
        if mode != 'single':
            # v360 get_standard_projection_bounds and reduce_projection_stack,
            # now fed from the same authoritative Nav2 orientation and index.
            planes = self.planes(series, orientation)
            step = abs(float(np.dot(np.array(planes[1].patient_point) - planes[0].patient_point, planes[0].normal))) if len(planes) > 1 else 1.0
            radius = int(np.floor(float(context.get('projection_thickness_mm', 10.0)) / 2.0 / max(step, 1e-12)))
            start, end = max(0, index - radius), min(self.count(series, orientation), index + radius + 1)
            stack = np.stack([self.mpr.frame(self.axial, series, orientation, i, r.series, r.info, r.source_types, r.volumes).image for i in range(start, end)])
            reducer = {'mip': np.nanmax, 'minip': np.nanmin, 'stddev': np.nanstd, 'average': np.nanmean}[mode]
            frame.image = reducer(stack, axis=0).astype(np.float32)
        return frame

    def planes(self, series, orientation):
        return self.mpr.plane_geometries(self.axial, series, orientation, *self._args())

    def center(self, series, orientation, index):
        return self.mpr.plane_center(self.axial, series, orientation, index, *self._args())

    def nearest(self, series, orientation, point):
        return self.mpr.nearest_plane_to_point(self.axial, series, orientation, point, *self._args())

    def geometry(self, series):
        basis = self.mpr._dicom_basis(self.axial, series, *self._args())
        planes = self.planes(series, 'axial')
        return basis, [p.patient_point for p in planes]

    def modality(self, series):
        r = self.repository
        return str(r.info[r.uid(series)].get('modality', '')).upper()
