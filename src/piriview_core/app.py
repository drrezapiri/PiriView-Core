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

        display_width = width * scale
        display_height = height * scale

        x = (
            area.x() + (area.width() - display_width) / 2
            + self.pan_x
        )
        y = (
            area.y() + (area.height() - display_height) / 2
            + self.pan_y
        )

        target = QRectF(x, y, display_width, display_height)
        painter.drawImage(target, self._image, QRectF(self._image.rect()))
        painter.end()

    def mousePressEvent(self, event):
        """Start Window/Level or pan interaction."""

        if (
            not self._image.isNull()
            and self._drag_button is None
            and event.button() in (
                Qt.MouseButton.RightButton,
                Qt.MouseButton.MiddleButton,
            )
        ):
            self._drag_button = event.button()
            self._last_mouse_position = event.position()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Adjust Window/Level or move the displayed image."""

        if (
            self._drag_button is not None
            and self._last_mouse_position is not None
            and event.buttons() & self._drag_button
        ):
            position = event.position()
            delta = position - self._last_mouse_position
            self._last_mouse_position = position

            if self._drag_button == Qt.MouseButton.MiddleButton:
                self.pan_x += delta.x()
                self.pan_y += delta.y()
                self.update()

            elif self.window_level_callback is not None:
                self.window_level_callback(delta.x(), delta.y())

            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """Finish the active mouse interaction."""

        if event.button() == self._drag_button:
            self._drag_button = None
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

        self.image_label = ImageLabel()
        self.image_label.setText("No study loaded")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet(
            "background-color: black; color: white;"
        )
        self.image_label.window_level_callback = self.adjust_window_level

        self.setCentralWidget(self.image_label)
        self._create_menu()
        self._create_series_toolbar()

    def _create_menu(self):
        """Create the application menus."""

        file_menu = self.menuBar().addMenu("&File")
        open_folder_action = QAction("Open Folder...", self)
        open_folder_action.setShortcut("Ctrl+O")
        open_folder_action.triggered.connect(self.open_folder)
        file_menu.addAction(open_folder_action)

        view_menu = self.menuBar().addMenu("&View")
        reset_view_action = QAction("Reset Zoom and Pan", self)
        reset_view_action.setShortcut("Ctrl+0")
        reset_view_action.triggered.connect(self.reset_view)
        view_menu.addAction(reset_view_action)

    def _create_series_toolbar(self):
        """Provide a persistent selector for series in the loaded folder."""

        toolbar = self.addToolBar("Series")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.addWidget(QLabel("Series: "))

        self.series_selector = QComboBox()
        self.series_selector.setPlaceholderText("No series loaded")
        self.series_selector.setMinimumContentsLength(32)
        self.series_selector.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.series_selector.setEnabled(False)
        self.series_selector.currentIndexChanged.connect(self._select_series)
        toolbar.addWidget(self.series_selector)

    def open_folder(self):
        """Select a folder and load its DICOM series."""

        folder = QFileDialog.getExistingDirectory(self, "Open DICOM Folder")
        if not folder:
            return

        try:
            series = load_dicom_series(folder)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Unable to open folder", str(error))
            return

        self.series = {
            uid: datasets for uid, datasets in series.items() if datasets
        }
        self._populate_series_selector()

    @staticmethod
    def _series_metadata(dataset, name, default):
        """Return readable optional DICOM metadata."""

        value = getattr(dataset, name, None)
        if value is None:
            return default
        return str(value).strip() or default

    def _populate_series_selector(self):
        """List available series without triggering partial selections."""

        selector = self.series_selector
        previous = selector.blockSignals(True)
        try:
            selector.clear()
            for index, (uid, datasets) in enumerate(self.series.items(), 1):
                dataset = datasets[0]
                modality = self._series_metadata(dataset, "Modality", "Unknown")
                description = self._series_metadata(
                    dataset, "SeriesDescription", "Unnamed series"
                )
                number = self._series_metadata(dataset, "SeriesNumber", "?")
                study_date = self._series_metadata(dataset, "StudyDate", "")
                patient_id = self._series_metadata(dataset, "PatientID", "")

                # The ordinal distinguishes even identical descriptions.
                label = f"{index}. {modality} | #{number} | {description} | {len(datasets)} slices"
                if study_date:
                    label += f" | {study_date}"

                selector.addItem(label, uid)
                tooltip = f"{label}\nSeries UID: {uid}"
                if patient_id:
                    tooltip += f"\nPatient ID: {patient_id}"
                selector.setItemData(
                    selector.count() - 1, tooltip, Qt.ItemDataRole.ToolTipRole
                )

            selector.setEnabled(selector.count() > 0)
            selector.setCurrentIndex(0 if selector.count() else -1)
        finally:
            selector.blockSignals(previous)

        if selector.count():
            self._select_series(selector.currentIndex())
        else:
            selector.setToolTip("")
            self._clear_active_series("No DICOM images found")

    def _clear_active_series(self, message):
        """Clear the viewer so an old image cannot represent a new selection."""

        self.active_series = []
        self.navigation = NavigationService()
        self.window_center = None
        self.window_width = None
        self.image_label.clear_image(message)
        self.statusBar().clearMessage()

    def _select_series(self, index):
        """Switch to the exact selected series and reset its viewer state."""

        if index < 0:
            self.series_selector.setToolTip("")
            self._clear_active_series("No DICOM images found")
            return

        uid = self.series_selector.itemData(index)
        tooltip = self.series_selector.itemData(index, Qt.ItemDataRole.ToolTipRole)
        self.series_selector.setToolTip(tooltip or "")
        datasets = self.series.get(uid, [])

        self._clear_active_series("Loading series...")
        if not datasets:
            self.image_label.clear_image("No DICOM images found")
            return

        self.active_series = datasets
        self.navigation.set_series(len(datasets))

        try:
            self._initialize_window_level(datasets[0])
            self._display_current_slice()
        except Exception as error:
            self._clear_active_series("Unable to display selected series")
            QMessageBox.critical(self, "Unable to display series", str(error))

    def _initialize_window_level(self, dataset):
        """Initialize viewer Window/Level from a DICOM dataset."""

        pixel_array = dataset.pixel_array.astype(np.float32)
        slope = float(getattr(dataset, "RescaleSlope", 1.0))
        intercept = float(getattr(dataset, "RescaleIntercept", 0.0))
        pixel_array = pixel_array * slope + intercept

        window_center = getattr(dataset, "WindowCenter", None)
        window_width = getattr(dataset, "WindowWidth", None)

        if window_center is not None and window_width is not None:
            try:
                window_center = float(window_center[0])
            except (TypeError, IndexError):
                window_center = float(window_center)

            try:
                window_width = float(window_width[0])
            except (TypeError, IndexError):
                window_width = float(window_width)
        else:
            minimum = float(pixel_array.min())
            maximum = float(pixel_array.max())
            window_center = (minimum + maximum) / 2.0
            window_width = max(maximum - minimum, 1.0)

        self.window_center = window_center
        self.window_width = window_width

    def adjust_window_level(self, delta_x, delta_y):
        """Adjust Window/Level from mouse movement."""

        if not self.active_series:
            return

        sensitivity = 2.0
        self.window_width = max(
            1.0, self.window_width + delta_x * sensitivity
        )
        self.window_center -= delta_y * sensitivity
        self._display_current_slice()

    def reset_view(self):
        """Reset zoom and pan without changing Window/Level."""

        self.image_label.reset_view()
        self._update_status()

    def _display_current_slice(self):
        """Display the currently selected slice."""

        if self.active_series:
            dataset = self.active_series[self.navigation.state.slice_index]
            self.display_dataset(dataset)

    def wheelEvent(self, event):
        """Navigate slices or zoom with Ctrl + mouse wheel."""

        if not self.active_series:
            return

        delta = event.angleDelta().y()
        if delta == 0:
            return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.image_label.adjust_zoom(delta)
            self._update_status()
        else:
            steps = 1 if delta < 0 else -1
            self.navigation.move_slice(steps)
            self._display_current_slice()

        event.accept()

    def display_dataset(self, dataset):
        """Convert one DICOM dataset into a grayscale image."""

        pixel_array = dataset.pixel_array.astype(np.float32)
        slope = float(getattr(dataset, "RescaleSlope", 1.0))
        intercept = float(getattr(dataset, "RescaleIntercept", 0.0))
        pixel_array = pixel_array * slope + intercept

        pixel_array = apply_window_level(
            pixel_array, self.window_center, self.window_width
        )

        if getattr(dataset, "PhotometricInterpretation", "") == "MONOCHROME1":
            pixel_array = 255 - pixel_array

        height, width = pixel_array.shape

        image = QImage(
            pixel_array.data,
            width,
            height,
            pixel_array.strides[0],
            QImage.Format.Format_Grayscale8,
        ).copy()

        self.image_label.set_image(image)
        self._update_status()

    def _update_status(self):
        """Show the current slice, Window/Level and zoom."""

        if not self.active_series:
            return

        slice_number = self.navigation.state.slice_index + 1
        slice_count = self.navigation.state.slice_count
        zoom = self.image_label.zoom_factor * 100

        self.statusBar().showMessage(
            f"Slice {slice_number}/{slice_count}    "
            f"W: {self.window_width:.0f}    "
            f"L: {self.window_center:.0f}    "
            f"Zoom: {zoom:.0f}%"
        )


def run():
    """Start the PiriView Core application."""

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
