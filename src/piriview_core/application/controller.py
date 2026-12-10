"""Application coordination adapted from Full's modular controller and v360 Nav2.

All persistent per-cell display/navigation values live in NavigationService.
"""
from __future__ import annotations
import numpy as np
from ..imaging.loading import ImageRepository
from ..imaging.service import ImagingService
from ..navigation.service import NavigationService
from ..navigation.crosshair import pixel_to_patient, patient_to_pixel, locator_line_pixels


class ViewerController:
    def __init__(self):
        self.repository = ImageRepository()
        self.imaging = ImagingService(self.repository)
        self.navigation = NavigationService(4)
        self.navigation.select_cell(0)
        self.visible_count = 1
        self.crosshair_enabled = False
        self.locators_enabled = False
        self.crosshair = None
        self.crosshair_series = None
        self.locator_source = 0
        self.listeners = []
        self.notices = []

    def subscribe(self, callback):
        self.listeners.append(callback)

    def emit(self, cells=None, catalog=False):
        for callback in tuple(self.listeners):
            callback(set(range(self.visible_count)) if cells is None else set(cells), catalog)

    def active_cell_id(self):
        return self.navigation.active_cell_id()

    def select_cell(self, cell):
        self.navigation.select_cell(cell)
        self.emit([])

    def set_layout(self, count):
        self.visible_count = count
        if self.active_cell_id() >= count:
            self.navigation.select_cell(0)
        self.emit()

    def assign(self, cell, series):
        self.navigation.assign_image(cell, series, self.imaging)
        self.select_cell(cell)
        self.emit([cell])

    def commit_open(self, candidate, replace):
        changed = self.repository.commit(candidate, replace)
        if not changed:
            return False
        self.imaging.invalidate()
        if replace:
            for i in range(self.navigation.cell_count):
                self.navigation.clear_cell(i)
            self.crosshair = self.crosshair_series = None
        self.emit(catalog=True)
        self.assign(self.active_cell_id(), list(self.repository.series).index(changed[0]))
        return True

    def remove_series(self, uid):
        index = list(self.repository.series).index(uid)
        self.navigation.remove_series(index)
        self.repository.remove(uid)
        self.imaging.invalidate()
        self.crosshair = self.crosshair_series = None
        self.emit(catalog=True)

    def clear_cell(self, cell):
        self.navigation.clear_cell(cell)
        self.emit([cell])

    def frame(self, cell):
        context = self.navigation.context(cell)
        if context is None:
            return None
        return self.imaging.frame(context['series_index'], context['orientation'], context['slice'], context)

    def count(self, cell):
        s = self.navigation.state(cell)
        return self.imaging.count(s.series_index, s.orientation) if s.assigned else 0

    def set_slice(self, cell, index):
        changed, self.notices = self.navigation.scroll_to(cell, index, self.imaging, self.visible_count)
        self.locator_source = cell
        self.emit(changed)

    def scroll(self, cell, steps):
        state = self.navigation.state(cell)
        if state.assigned:
            self.set_slice(cell, state.slice_index + steps)

    def orientation(self, cell, orientation):
        if orientation == 'oblique':
            return
        self.navigation.orient_image(cell, orientation, self.imaging)
        self.locator_source = cell
        self.emit([cell])

    def display(self, cell, **values):
        self.navigation.update_display(cell, **values)
        self.emit([cell])

    def window_level(self, cell, width, level):
        if not np.isfinite(width) or not np.isfinite(level):
            raise ValueError('Window and level must be finite.')
        if self.is_pet(cell):
            width = max(1e-6, float(width))
            self.pet_range(cell, level-width/2, level+width/2)
        else:
            self.display(cell, window_width=max(1.0, float(width)), window_center=float(level), window_level=float(level), window_preset='Custom')

    def pet_range(self, cell, low, high):
        if not np.isfinite(low) or not np.isfinite(high) or high <= low:
            raise ValueError('PET maximum must be greater than minimum.')
        self.display(cell, pet_min=float(low), pet_max=float(high), pet_display_min=float(low), pet_display_max=float(high))

    def is_pet(self, cell):
        s = self.navigation.state(cell)
        return s.assigned and self.imaging.modality(s.series_index) in ('PT', 'PET')

    def auto_window(self, cell):
        frame = self.frame(cell)
        if frame is None:
            return
        if self.is_pet(cell):
            self.pet_range(cell, *self.imaging.axial.default_pet_range(frame))
        else:
            low, high = self.imaging.axial.robust_range(frame.image)
            self.window_level(cell, high-low, (high+low)/2)

    def zoom(self, cell, direction):
        s = self.navigation.state(cell)
        if s.assigned:
            self.display(cell, zoom=max(0.10, min(10.0, s.zoom * (1.20 if direction > 0 else 1/1.20))))

    def pan(self, cell, x, y):
        s = self.navigation.state(cell)
        if s.assigned:
            self.display(cell, pan=(s.pan[0]+x, s.pan[1]+y))

    def reset_view(self, cell):
        self.display(cell, zoom=1.0, pan=(0.0, 0.0))

    def swap(self, source, target):
        self.navigation.swap_cells(source, target)
        if self.locator_source == source:
            self.locator_source = target
        elif self.locator_source == target:
            self.locator_source = source
        self.emit([source, target])

    def pixel_patient(self, cell, x, y):
        state = self.navigation.state(cell)
        if not state.assigned:
            return None
        basis, points = self.imaging.geometry(state.series_index)
        return pixel_to_patient(basis, points, state.orientation, state.slice_index, x, y)

    def place_crosshair(self, cell, x, y):
        point = self.pixel_patient(cell, x, y)
        if point is None:
            return
        self.crosshair = point
        self.crosshair_series = self.navigation.state(cell).series_index
        self.locator_source = cell
        changed = self.navigation.point_navigation(cell, point, self.imaging, self.visible_count)
        self.emit(changed)

    def crosshair_pixel(self, cell):
        if not self.crosshair_enabled or self.crosshair is None:
            return None
        state = self.navigation.state(cell)
        if not state.assigned or not self.navigation.compatible(self.crosshair_series, state.series_index, self.imaging):
            return None
        basis, points = self.imaging.geometry(state.series_index)
        return patient_to_pixel(basis, points, state.orientation, state.slice_index, self.crosshair)

    def locator_line(self, target):
        if not self.locators_enabled or target == self.locator_source:
            return None
        source = self.navigation.state(self.locator_source)
        dest = self.navigation.state(target)
        if not source.assigned or not dest.assigned or not self.navigation.compatible(source.series_index, dest.series_index, self.imaging):
            return None
        sb, sp = self.imaging.geometry(source.series_index)
        tb, tp = self.imaging.geometry(dest.series_index)
        return locator_line_pixels(sb, sp, source.orientation, source.slice_index, tb, tp, dest.orientation, dest.slice_index)
