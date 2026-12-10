"""Focused tests for shared image data and physical stack geometry."""

import importlib.util
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from piriview_core.image_volume import ImageVolume, volume_from_dicom_series


def make_slice(position=(0, 0, 0), *, pixels=None, slope=1, intercept=0,
               orientation=(1, 0, 0, 0, 1, 0), spacing=(2, 0.5),
               uid="series-A", frame="frame-A", polarity="MONOCHROME2"):
    if pixels is None:
        pixels = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int16)
    return SimpleNamespace(
        stored=pixels,
        RescaleSlope=slope,
        RescaleIntercept=intercept,
        ImageOrientationPatient=orientation,
        ImagePositionPatient=position,
        PixelSpacing=spacing,
        SeriesInstanceUID=uid,
        FrameOfReferenceUID=frame,
        Modality="CT",
        PhotometricInterpretation=polarity,
    )


class TestImageVolume(unittest.TestCase):
    def setUp(self):
        decoder = patch(
            "piriview_core.image_volume._decode_pixels",
            side_effect=lambda dataset: dataset.stored,
        )
        decoder.start()
        self.addCleanup(decoder.stop)

    def test_stack_order_and_per_slice_rescale(self):
        first = make_slice((0, 0, 0), slope=2, intercept=-1000)
        second = make_slice((0, 0, 3), slope=3, intercept=-100)
        volume = volume_from_dicom_series([first, second])
        self.assertEqual(volume.shape_zyx, (2, 2, 3))
        self.assertEqual(volume.data_zyx.dtype, np.float32)
        np.testing.assert_array_equal(volume.native_slice(0), first.stored * 2 - 1000)
        np.testing.assert_array_equal(volume.native_slice(1), second.stored * 3 - 100)
        np.testing.assert_array_equal(first.stored, [[0, 1, 2], [3, 4, 5]])

    def test_read_only_slice_shares_volume_memory(self):
        volume = volume_from_dicom_series([make_slice()])
        view = volume.native_slice(0)
        self.assertTrue(np.shares_memory(view, volume.data_zyx))
        with self.assertRaises(ValueError):
            view[0, 0] = 100
        for index in (-1, 1):
            with self.subTest(index=index), self.assertRaises(IndexError):
                volume.native_slice(index)

    def test_affine_axis_order_and_spacing(self):
        volume = volume_from_dicom_series([
            make_slice((10, 20, 30)), make_slice((10, 20, 33)),
        ])
        np.testing.assert_allclose(volume.affine_lps, [
            [0.5, 0, 0, 10], [0, 2, 0, 20],
            [0, 0, 3, 30], [0, 0, 0, 1],
        ])
        np.testing.assert_allclose(volume.affine_lps @ [2, 1, 1, 1], [11, 22, 33, 1])
        self.assertEqual(volume.spacing_xyz, (0.5, 2.0, 3.0))
        self.assertFalse(volume.affine_lps.flags.writeable)

    def test_oblique_geometry_and_shear(self):
        s = math.sqrt(0.5)
        orientation = (s, s, 0, 0, 0, 1)
        positions = [(0, 0, 0), (3, -3, 0.2), (6, -6, 0.4)]
        volume = volume_from_dicom_series([
            make_slice(position, orientation=orientation) for position in positions
        ])
        np.testing.assert_allclose(volume.affine_lps[:3, 0], [0.5*s, 0.5*s, 0])
        np.testing.assert_allclose(volume.affine_lps[:3, 1], [0, 0, 2])
        np.testing.assert_allclose(volume.affine_lps @ [0, 0, 2, 1], [6, -6, 0.4, 1])

    def test_single_slice_and_missing_geometry(self):
        self.assertIsNone(volume_from_dicom_series([make_slice()]).affine_lps)
        ds = make_slice((0, 0, 2))
        del ds.PixelSpacing
        volume = volume_from_dicom_series([make_slice(), ds])
        self.assertIsNone(volume.affine_lps)
        self.assertIsNone(volume.spacing_xyz)
        self.assertEqual(volume.slice_count, 2)

    def test_irregular_and_duplicate_positions(self):
        for z_positions in ([0, 2, 5], [0, 0, 3], [0, 3, 2]):
            with self.subTest(z_positions=z_positions):
