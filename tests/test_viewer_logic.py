
"""Regression tests for navigation and Window/Level."""

import unittest

import numpy as np

from piriview_core.window_level import apply_window_level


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
