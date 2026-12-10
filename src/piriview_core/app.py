"""Main application window for PiriView Core."""

import sys

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
)

from piriview_core.dicom_loader import load_dicom_series
from piriview_core.image_volume import read_dicom_slice, volume_from_dicom_series
from piriview_core.navigation import NavigationService
from piriview_core.window_level import apply_window_level


class ImageLabel(QLabel):
    """Image viewport with Window/Level, zoom and pan."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.window_level_callback = None
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        self._image = QImage()
        self._drag_button = None
        self._last_mouse_position = None

    def set_image(self, image):
        """Store the source image and redraw the viewport."""

        self._image = image
        self.setText("")
        self.update()

    def clear_image(self, message):
        """Remove the current image and show a message."""

        self._image = QImage()
        self.setText(message)
        self.reset_view()

    def reset_view(self):
        """Restore fit-to-window zoom and centered position."""

        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._drag_button = None
        self._last_mouse_position = None
        self.update()

    def adjust_zoom(self, delta):
        """Change zoom without modifying the source image."""

        if delta > 0:
            self.zoom_factor *= 1.15
        else:
            self.zoom_factor /= 1.15

        self.zoom_factor = max(
            0.25, min(self.zoom_factor, 8.0)
        )
        self.update()

    def paintEvent(self, event):
        """Draw the image inside a fixed-size viewport."""

        if self._image.isNull():
            super().paintEvent(event)
            return

        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

        area = self.contentsRect()
        width = self._image.width()
        height = self._image.height()

        fit_scale = min(
            area.width() / width,
            area.height() / height,
        )
        scale = fit_scale * self.zoom_factor
