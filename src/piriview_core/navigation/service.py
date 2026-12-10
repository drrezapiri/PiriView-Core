from __future__ import annotations

from typing import Any, Mapping, Optional

# Phase 1 deliberately reuses the proven Nav2 authority from the donor
# application. Nothing outside this module should import it directly.
from .nav2 import Nav2CellState, Nav2NavigationCore


class NavigationService:
    """Small public API around the proven Nav2 navigation authority.

    The rest of modular PiriView depends on this interface, not on Nav2's
    storage details. This lets Nav2 move/refactor later without cascading
    changes through UI, project, rendering, or segmentation modules.
    """

    def __init__(self, cell_count: int = 4):
        self._core = Nav2NavigationCore(cell_count=cell_count)

    @property
    def cell_count(self) -> int:
        return self._core.cell_count

    def active_cell_id(self) -> Optional[int]:
        value = self._core.nav2_active_cell_id
        return None if value is None else int(value)

    def select_cell(self, cell_id: int, reason: str = "UI selection") -> Nav2CellState:
        return self._core.select_cell(cell_id, reason=reason)

    def state(self, cell_id: int) -> Nav2CellState:
        return self._core.cell(cell_id)

    def context(self, cell_id: int) -> Optional[dict[str, Any]]:
        return self._core.context_copy(cell_id)

    def assign_series(
        self,
        cell_id: int,
        series_index: int,
        context: Optional[Mapping[str, Any]] = None,
        reason: str = "series assignment",
    ) -> Nav2CellState:
        context_dict = dict(context) if context is not None else None
        return self._core.assign_series(
            cell_id,
            series_index,
            context=context_dict,
            reason=reason,
        )

    def clear_cell(self, cell_id: int, reason: str = "cell cleared") -> None:
        self._core.clear_cell(cell_id, reason=reason)

    def set_slice(self, cell_id: int, slice_index: int, reason: str = "slice") -> None:
        self._core.set_slice(cell_id, slice_index, reason=reason)

    def set_orientation(
        self,
        cell_id: int,
        orientation: str,
        reason: str = "orientation",
    ) -> None:
        self._core.set_orientation(cell_id, orientation, reason=reason)

    def import_context(
        self,
        cell_id: int,
        context: Mapping[str, Any],
        reason: str = "context import",
    ) -> Nav2CellState:
        return self._core.update_cell_from_context(
            cell_id,
            dict(context),
            reason=reason,
        )

    def snapshot(self) -> dict[str, Any]:
        return self._core.snapshot()


    def ensure_cells(self, count):
        self._core.ensure_cells(count)

    def swap_cells(self, first, second):
        self._core.swap_cells(first, second)

    def update_display(self, cell_id, **values):
        context = self.context(cell_id)
        if context is not None:
            context.update(values)
            self.import_context(cell_id, context, reason='display')

    def remove_series(self, removed_index):
        for cell_id in range(self.cell_count):
            state = self.state(cell_id)
            if not state.assigned:
                continue
            if state.series_index == removed_index:
                self.clear_cell(cell_id, 'series removed')
            elif state.series_index > removed_index:
                context = self.context(cell_id)
                context['series_index'] -= 1
                self.import_context(cell_id, context, 'series index remapped')

    def assign_image(self, cell_id, series_index, imaging):
        # Full nav2_clean_context_for_series: keep only viewport zoom/pan.
        previous = self.context(cell_id) or {}
        context = {'series_index': series_index, 'orientation': 'axial', 'slice': 0,
                   'orientation_indices': {'axial': 0}, 'zoom': previous.get('zoom', 1.0),
                   'pan': previous.get('pan', (0.0, 0.0)), 'projection_mode': 'single',
                   'projection_thickness_mm': 10.0, 'pet_colormap': 'Hot'}
        frame = imaging.frame(series_index, 'axial', 0)
        if frame.modality in ('PT', 'PET'):
            low, high = imaging.axial.default_pet_range(frame)
            context.update(pet_min=low, pet_max=high, pet_display_min=low, pet_display_max=high)
        else:
            center, width = imaging.axial.default_window(frame)
            context.update(window_center=center, window_level=center, window_width=width)
        self.assign_series(cell_id, series_index, context)

    def scroll_to(self, cell_id, index, imaging, visible_count):
        """Adapted v360 nav2_set_slice_v355_base, including CT/PT guards."""
        from .geometry import nearest_patient_plane, nearest_patient_plane_verified_cross_frame
        from ..imaging.mpr import nearest_patient_plane_verified_cross_frame_mpr
        state = self.state(cell_id)
        if not state.assigned:
            return set(), []
        index = max(0, min(int(index), imaging.count(state.series_index, state.orientation) - 1))
        self.set_slice(cell_id, index)
        changed, notices = {cell_id}, []
        for target in self._core.same_series_same_orientation_targets(cell_id, visible_count):
            self.set_slice(target, index, 'same-series exact sync')
            changed.add(target)
        targets = self._core.different_series_same_orientation_targets(cell_id, visible_count)
        if not targets:
            return changed, notices
        try:
            source_planes = imaging.planes(state.series_index, state.orientation)
            source = source_planes[index]
        except Exception as error:
            return changed, [str(error)]
        for target_id in targets:
            target = self.state(target_id)
            try:
                planes = imaging.planes(target.series_index, target.orientation)
                ct_pet = {imaging.modality(state.series_index), imaging.modality(target.series_index)} == {'CT', 'PT'}
                different_frame = bool(source.frame_of_reference_uid and planes[0].frame_of_reference_uid and source.frame_of_reference_uid != planes[0].frame_of_reference_uid)
                if ct_pet and different_frame:
                    mapper = nearest_patient_plane_verified_cross_frame if state.orientation == 'axial' else nearest_patient_plane_verified_cross_frame_mpr
                    mapped, _, reason = mapper(source, source_planes, planes)
                else:
                    mapped, _, reason = nearest_patient_plane(source, planes)
                if mapped is None:
                    notices.append(reason)
                else:
                    self.set_slice(target_id, mapped, 'patient-space sync')
                    changed.add(target_id)
            except Exception as error:
                notices.append(str(error))
        return changed, notices

    def orient_image(self, cell_id, orientation, imaging):
        """Full patient-center transition; remembered target indices survive revisits."""
        state = self.state(cell_id)
        if not state.assigned or state.orientation == orientation:
            return False
        before = self.context(cell_id)
        remembered = orientation in state.orientation_indices
        anchor = None
        if not remembered:
            try:
                anchor = imaging.center(state.series_index, state.orientation, state.slice_index)
            except Exception:
                pass
        try:
            self.set_orientation(cell_id, orientation)
            count = imaging.count(state.series_index, orientation)
            index = state.slice_index
            if anchor is not None:
                index = imaging.nearest(state.series_index, orientation, anchor)
            self.set_slice(cell_id, max(0, min(index, count - 1)))
            imaging.frame(state.series_index, orientation, state.slice_index)
        except Exception:
            self.import_context(cell_id, before, 'orientation rollback')
            raise
        return True

    def compatible(self, source_series, target_series, imaging):
        """Full nav2_v356_series_compatible, without stale catalog-index caches."""
        from ..imaging.mpr import nearest_patient_plane_verified_cross_frame_mpr
        if source_series == target_series:
            return True
        try:
            source = imaging.planes(source_series, 'axial')
            target = imaging.planes(target_series, 'axial')
            if source[0].frame_of_reference_uid and source[0].frame_of_reference_uid == target[0].frame_of_reference_uid:
                return True
            if {imaging.modality(source_series), imaging.modality(target_series)} == {'CT', 'PT'}:
                mapped, _, _ = nearest_patient_plane_verified_cross_frame_mpr(source[len(source)//2], source, target)
                return mapped is not None
        except Exception:
            pass
        return False

    def point_navigation(self, cell_id, point, imaging, visible_count):
        source = self.state(cell_id)
        if not source.assigned:
            return set()
        changed = set()
        for target_id in range(visible_count):
            target = self.state(target_id)
            if target.assigned and self.compatible(source.series_index, target.series_index, imaging):
                index = imaging.nearest(target.series_index, target.orientation, point)
                self.set_slice(target_id, index, 'crosshair patient point')
                changed.add(target_id)
        return changed
