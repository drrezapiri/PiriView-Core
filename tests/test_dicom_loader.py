"""Regression tests for DICOM loading and slice ordering."""

import math
import tempfile
import unittest
from pathlib import Path

from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

from piriview_core.dicom_loader import _sort_series, load_dicom_series


AXIAL = [1, 0, 0, 0, 1, 0]
CORONAL = [1, 0, 0, 0, 0, -1]
SAGITTAL = [0, 1, 0, 0, 0, 1]


def make_slice(instance, position=None, orientation=AXIAL):
    """Create a synthetic slice with the requested geometry."""
    dataset = Dataset()
    dataset.InstanceNumber = instance
    if position is not None:
        dataset.ImagePositionPatient = position
    if orientation is not None:
        dataset.ImageOrientationPatient = orientation
    return dataset


def write_slice(path, series_uid, instance, z):
    """Write a small, uncompressed synthetic CT DICOM file."""
    sop_uid = generate_uid()
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = CTImageStorage
    meta.MediaStorageSOPInstanceUID = sop_uid
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    dataset = FileDataset(str(path), {}, file_meta=meta,
                          preamble=b"\0" * 128)
    dataset.SOPClassUID = CTImageStorage
    dataset.SOPInstanceUID = sop_uid
    dataset.SeriesInstanceUID = series_uid
    dataset.Modality = "CT"
    dataset.InstanceNumber = instance
    dataset.ImageOrientationPatient = AXIAL
    dataset.ImagePositionPatient = [0, 0, z]
    dataset.Rows = 2
    dataset.Columns = 2
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.BitsAllocated = 16
    dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 0
    dataset.PixelData = b"\0" * 8
    dataset.save_as(str(path), enforce_file_format=True)


def instance_numbers(datasets):
    return [int(ds.InstanceNumber) for ds in datasets]


class TestDicomSliceOrdering(unittest.TestCase):
    def test_axial_order_uses_position_not_instance(self):
        datasets = [make_slice(1, [0, 0, 20]),
                    make_slice(3, [0, 0, 0]),
                    make_slice(2, [0, 0, 10])]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [3, 2, 1])

    def test_coronal_order(self):
        datasets = [make_slice(1, [0, 20, 0], CORONAL),
                    make_slice(3, [0, 0, 0], CORONAL),
                    make_slice(2, [0, 10, 0], CORONAL)]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [3, 2, 1])

    def test_sagittal_order(self):
        datasets = [make_slice(1, [20, 0, 0], SAGITTAL),
                    make_slice(3, [0, 0, 0], SAGITTAL),
                    make_slice(2, [10, 0, 0], SAGITTAL)]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [3, 2, 1])

    def test_oblique_order(self):
        s = round(math.sqrt(0.5), 8)
        orientation = [0, 0, 1, s, -s, 0]
        datasets = [make_slice(1, [20, 20, 0], orientation),
                    make_slice(3, [0, 0, 0], orientation),
                    make_slice(2, [10, 10, 0], orientation)]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [3, 2, 1])

    def test_missing_geometry_uses_instance_order_for_entire_series(self):
        datasets = [make_slice(3, [0, 0, 0]),
                    make_slice(1, [0, 0, 20]),
                    make_slice(2)]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [1, 2, 3])

    def test_inconsistent_orientation_uses_instance_order(self):
        datasets = [make_slice(3, [0, 0, 0]),
                    make_slice(1, [0, 0, 20]),
                    make_slice(2, [10, 0, 0], SAGITTAL)]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [1, 2, 3])

    def test_equal_positions_use_instance_order(self):
        datasets = [make_slice(2, [0, 0, 10]),
                    make_slice(1, [0, 0, 10])]
        self.assertEqual(instance_numbers(_sort_series(datasets)), [1, 2])

    def test_empty_series(self):
        self.assertEqual(_sort_series([]), [])


class TestDicomFolderLoading(unittest.TestCase):
    def test_recursive_loading_grouping_and_sorting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            uid_a = generate_uid()
            uid_b = generate_uid()

            write_slice(root / "a.dcm", uid_a, 1, 20)
            write_slice(nested / "b.dcm", uid_a, 2, 0)
            write_slice(nested / "c.dcm", uid_b, 1, 5)
            (root / "notes.txt").write_text("Not a DICOM file.")

            series = load_dicom_series(root)
            self.assertEqual(set(series), {uid_a, uid_b})
            self.assertEqual(instance_numbers(series[uid_a]), [2, 1])
            self.assertEqual(instance_numbers(series[uid_b]), [1])

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_dicom_series(directory), {})

    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                load_dicom_series(Path(directory) / "missing")


if __name__ == "__main__":
    unittest.main()
