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
