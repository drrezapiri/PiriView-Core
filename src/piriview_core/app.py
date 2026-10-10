"""Main application window for PiriView Core."""

import sys

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
)

from piriview_core.dicom_loader import load_dicom_series
from piriview_core.navigation import NavigationService
from piriview_core.window_level import apply_window_level


class ImageLabel(QLabel):
    """Image display label with Window/Level mouse interaction."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.window_level_callback = None
        self._window_level_dragging = False
        self._last_mouse_position = None

    def mousePressEvent(self, event):
        """Begin Window/Level adjustment with the right mouse button."""

        if event.button() == Qt.MouseButton.RightButton:
            self._window_level_dragging = True
            self._last_mouse_position = event.position()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Adjust Window/Level while right-dragging."""

        if (
            self._window_level_dragging
            and self._last_mouse_position is not None
            and event.buttons() & Qt.MouseButton.RightButton
        ):
            current_position = event.position()

            delta_x = (
                current_position.x()
                - self._last_mouse_position.x()
            )
            delta_y = (
                current_position.y()
                - self._last_mouse_position.y()
            )

            self._last_mouse_position = current_position

            if self.window_level_callback is not None:
                self.window_level_callback(
                    delta_x,
                    delta_y,
                )

            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """Finish Window/Level adjustment."""

        if event.button() == Qt.MouseButton.RightButton:
            self._window_level_dragging = False
            self._last_mouse_position = None
            event.accept()
            return

        super().mouseReleaseEvent(event)


class MainWindow(QMainWindow):
    """Main PiriView Core application window."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle("PiriView Core")
        self.resize(1000, 700)

        self.series = {}
        self.active_series = []
        self.navigation = NavigationService()

        self.window_center = None
        self.window_width = None

        self.zoom_factor = 1.0

        self.image_label = ImageLabel()
        self.image_label.setText("No study loaded")
        self.image_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.image_label.setStyleSheet(
            "background-color: black; color: white;"
        )
        self.image_label.window_level_callback = (
            self.adjust_window_level
        )

        self.setCentralWidget(self.image_label)

        self._create_menu()

    def _create_menu(self):
        """Create the application menu."""

        file_menu = self.menuBar().addMenu("&File")

        open_folder_action = QAction(
            "Open Folder...",
            self,
        )
        open_folder_action.setShortcut("Ctrl+O")
        open_folder_action.triggered.connect(
            self.open_folder
        )

        file_menu.addAction(open_folder_action)

    def open_folder(self):
        """Select a folder and load the DICOM series it contains."""

        folder = QFileDialog.getExistingDirectory(
            self,
            "Open DICOM Folder",
        )

        if not folder:
            return

        try:
            self.series = load_dicom_series(folder)
        except (OSError, ValueError) as error:
            QMessageBox.critical(
                self,
                "Unable to open folder",
                str(error),
            )
            return

        if not self.series:
            self.image_label.setText(
                "No DICOM series found"
            )
            return

        self.active_series = next(
            iter(self.series.values())
        )

        if not self.active_series:
            self.image_label.setText("No images found")
            return

        self.navigation.set_series(
            len(self.active_series)
        )

        self.zoom_factor = 1.0

        first_dataset = self.active_series[0]
        self._initialize_window_level(
            first_dataset
        )

        try:
            self.display_dataset(
                self.active_series[
                    self.navigation.state.slice_index
                ]
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Unable to display image",
                str(error),
            )

    def _initialize_window_level(self, dataset):
        """Initialize viewer Window/Level from a DICOM dataset."""

        pixel_array = dataset.pixel_array.astype(
            np.float32
        )

        slope = float(
            getattr(dataset, "RescaleSlope", 1.0)
        )
        intercept = float(
            getattr(dataset, "RescaleIntercept", 0.0)
        )

        pixel_array = (
            pixel_array * slope + intercept
        )

        window_center = getattr(
            dataset,
            "WindowCenter",
            None,
        )
        window_width = getattr(
            dataset,
            "WindowWidth",
            None,
        )

        if (
            window_center is not None
            and window_width is not None
        ):
            try:
                window_center = float(
                    window_center[0]
                )
            except (TypeError, IndexError):
                window_center = float(
                    window_center
                )

            try:
                window_width = float(
                    window_width[0]
                )
            except (TypeError, IndexError):
                window_width = float(
                    window_width
                )

        else:
            minimum = float(pixel_array.min())
            maximum = float(pixel_array.max())

            window_center = (
                minimum + maximum
            ) / 2.0

            window_width = max(
                maximum - minimum,
                1.0,
            )

        self.window_center = window_center
        self.window_width = window_width

    def adjust_window_level(
        self,
        delta_x,
        delta_y,
    ):
        """Adjust Window/Level from mouse movement."""

        if not self.active_series:
            return

        if (
            self.window_center is None
            or self.window_width is None
        ):
            return

        sensitivity = 2.0

        self.window_width = max(
            1.0,
            self.window_width
            + delta_x * sensitivity,
        )

        self.window_center = (
            self.window_center
            - delta_y * sensitivity
        )

        self._display_current_slice()

    def _display_current_slice(self):
        """Display the currently selected slice."""

        if not self.active_series:
            return

        dataset = self.active_series[
            self.navigation.state.slice_index
        ]

        self.display_dataset(dataset)

    def wheelEvent(self, event):
        """Navigate slices or zoom with Ctrl + mouse wheel."""

        if not self.active_series:
            return

        delta = event.angleDelta().y()

        if delta == 0:
            return

        if (
            event.modifiers()
            & Qt.KeyboardModifier.ControlModifier
        ):
            if delta > 0:
                self.zoom_factor *= 1.15
            else:
                self.zoom_factor /= 1.15

            self.zoom_factor = max(
                0.25,
                min(self.zoom_factor, 8.0),
            )

            self._display_current_slice()

            event.accept()
            return

        # Wheel down moves forward through the series.
        steps = 1 if delta < 0 else -1

        slice_index = self.navigation.move_slice(
            steps
        )

        self.display_dataset(
            self.active_series[slice_index]
        )

        event.accept()

    def display_dataset(self, dataset):
        """Display one DICOM dataset as a grayscale image."""

        pixel_array = dataset.pixel_array.astype(
            np.float32
        )

        slope = float(
            getattr(dataset, "RescaleSlope", 1.0)
        )
        intercept = float(
            getattr(dataset, "RescaleIntercept", 0.0)
        )

        pixel_array = (
            pixel_array * slope + intercept
        )

        pixel_array = apply_window_level(
            pixel_array,
            self.window_center,
            self.window_width,
        )

        if (
            getattr(
                dataset,
                "PhotometricInterpretation",
                "",
            )
            == "MONOCHROME1"
        ):
            pixel_array = 255 - pixel_array

        height, width = pixel_array.shape

        image = QImage(
            pixel_array.data,
            width,
            height,
            pixel_array.strides[0],
            QImage.Format.Format_Grayscale8,
        ).copy()

        pixmap = QPixmap.fromImage(image)

        available_width = max(
            1,
            self.image_label.width(),
        )
        available_height = max(
            1,
            self.image_label.height(),
        )

        fit_scale = min(
            available_width / width,
            available_height / height,
        )

        display_scale = (
            fit_scale * self.zoom_factor
        )

        target_width = max(
            1,
            int(width * display_scale),
        )
        target_height = max(
            1,
            int(height * display_scale),
        )

        pixmap = pixmap.scaled(
            target_width,
            target_height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        self.image_label.setText("")
        self.image_label.setPixmap(pixmap)

        slice_number = (
            self.navigation.state.slice_index + 1
        )
        slice_count = (
            self.navigation.state.slice_count
        )

        self.statusBar().showMessage(
            f"Slice {slice_number}/{slice_count}    "
            f"W: {self.window_width:.0f}    "
            f"L: {self.window_center:.0f}    "
            f"Zoom: {self.zoom_factor * 100:.0f}%"
        )


def run():
    """Start the PiriView Core application."""

    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
