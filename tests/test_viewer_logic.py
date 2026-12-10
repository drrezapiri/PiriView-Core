
"""Regression tests for navigation and Window/Level."""

import unittest

import numpy as np

from piriview_core.navigation import NavigationService
from piriview_core.window_level import apply_window_level


class TestNavigation(unittest.TestCase):

    def setUp(self):
        self.navigation = NavigationService()
        self.navigation.set_series(10)

    def test_initial_state(self):
        self.assertEqual(self.navigation.state.slice_index, 0)
        self.assertEqual(self.navigation.state.slice_count, 10)

    def test_move_forward(self):
        self.assertEqual(self.navigation.move_slice(1), 1)

    def test_move_backward(self):
        self.navigation.set_slice(5)
        self.assertEqual(self.navigation.move_slice(-1), 4)

    def test_upper_boundary(self):
        self.assertEqual(self.navigation.set_slice(100), 9)

    def test_lower_boundary(self):
        self.assertEqual(self.navigation.set_slice(-10), 0)

    def test_new_series_resets_navigation(self):
        self.navigation.set_slice(5)
        self.navigation.set_series(20)

        self.assertEqual(self.navigation.state.slice_index, 0)
        self.assertEqual(self.navigation.state.slice_count, 20)

    def test_empty_series_rejected(self):
        with self.assertRaises(ValueError):
            self.navigation.set_series(0)

    def test_navigation_without_series(self):
        navigation = NavigationService()

        with self.assertRaises(ValueError):
            navigation.move_slice(1)


class TestWindowLevel(unittest.TestCase):

    def test_window_mapping(self):
        pixels = np.array([-100, 0, 100])

        result = apply_window_level(pixels, 0, 200)

        np.testing.assert_array_equal(
            result,
            [0, 127, 255],
        )

    def test_lower_clipping(self):
        pixels = np.array([-1000, -500, -100])

        result = apply_window_level(pixels, 0, 200)

        np.testing.assert_array_equal(result, [0, 0, 0])

    def test_upper_clipping(self):
        pixels = np.array([100, 500, 1000])

        result = apply_window_level(pixels, 0, 200)

        np.testing.assert_array_equal(result, [255, 255, 255])

    def test_output_dtype(self):
        pixels = np.array([0, 50, 100])

        result = apply_window_level(pixels, 50, 100)

        self.assertEqual(result.dtype, np.uint8)

    def test_invalid_window_width(self):
        pixels = np.array([0, 50, 100])

        for width in [0, -100]:
            with self.subTest(width=width):
                with self.assertRaises(ValueError):
                    apply_window_level(pixels, 50, width)

    def test_original_pixels_preserved(self):
        pixels = np.array([-1000, 0, 1000])
        original = pixels.copy()

        apply_window_level(pixels, 0, 200)

        np.testing.assert_array_equal(pixels, original)


if __name__ == "__main__":
    unittest.main()
