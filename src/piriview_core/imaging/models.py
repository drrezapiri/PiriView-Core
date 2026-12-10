"""Extracted/adapted from PiriView-Full 2d65b648, owner-authorized imaging scope.
See docs/FULL_IMAGING_PARITY.md for provenance and integration changes.
"""
import numpy as np

class NrrdSliceProxy:
    """
    Lightweight DICOM-like slice facade for a scalar 3D NRRD volume.

    It exposes only the attributes the existing viewer expects. The pixel
    array remains backed by the original float32 NRRD volume, so constructing
    the slice list does not duplicate the 3D data.
    """

    def __init__(
        self,
        volume,
        slice_index,
        *,
        series_uid,
        study_uid,
        frame_uid,
        sop_uid,
        description,
        source_path,
        spacing_xyz,
        origin_lps,
        direction_matrix,
        value_unit="Value",
        source_format="NRRD",
        modality="NRRD",
        patient_name="—",
        patient_id="—",
        study_description=None,
        series_number=None,
        window_center=None,
        window_width=None
    ):
        self._volume = volume
        self._slice_index = int(
            slice_index
        )
        self._source_format = str(
            source_format
        ).upper()
        self._source_path = str(
            source_path
        )

        spacing_x, spacing_y, spacing_z = (
            float(
                spacing_xyz[
                    0
                ]
            ),
            float(
                spacing_xyz[
                    1
                ]
            ),
            float(
                spacing_xyz[
                    2
                ]
            )
        )

        direction_matrix = np.asarray(
            direction_matrix,
            dtype=np.float64
        ).reshape(
            3,
            3
        )

        origin_lps = np.asarray(
            origin_lps,
            dtype=np.float64
        ).reshape(
            3
        )

        column_direction = direction_matrix[
            :,
            0
        ]
        row_direction = direction_matrix[
            :,
            1
        ]
        slice_direction = direction_matrix[
            :,
            2
        ]

        slice_origin = (
            origin_lps
            + slice_direction
            * spacing_z
            * float(
                self._slice_index
            )
        )

        self.Rows = int(
            volume.shape[
                1
            ]
        )
        self.Columns = int(
            volume.shape[
                2
            ]
        )

        self.SeriesInstanceUID = str(
            series_uid
        )
        self.StudyInstanceUID = str(
            study_uid
        )
        self.FrameOfReferenceUID = str(
            frame_uid
        )
        self.SOPInstanceUID = str(
            sop_uid
        )

        self.SeriesDescription = str(
            description
        )
        self.StudyDescription = str(
            study_description
            if study_description is not None
            else (
                "NRRD Volume"
                if self._source_format == "NRRD"
                else "NIfTI Volume"
            )
        )
        self.SeriesNumber = str(
            series_number
            if series_number is not None
            else self._source_format
        )
        self.InstanceNumber = int(
            self._slice_index
            + 1
        )
        self.Modality = str(
            modality
        )

        self.PatientName = str(
            patient_name
        )
        self.PatientID = str(
            patient_id
        )

        self.RescaleSlope = 1.0
        self.RescaleIntercept = 0.0
        self.RescaleType = str(
            value_unit
        )
        self.Units = str(
            value_unit
        )

        self.PixelSpacing = [
            spacing_y,
            spacing_x
        ]
        self.SpacingBetweenSlices = spacing_z
        self.SliceThickness = spacing_z

        self.ImageOrientationPatient = [
            float(
                value
            )
            for value in np.concatenate(
                (
                    column_direction,
                    row_direction
                )
            )
        ]
        self.ImagePositionPatient = [
            float(
                value
            )
            for value in slice_origin
        ]
        self.SliceLocation = float(
            np.dot(
                slice_origin,
                slice_direction
            )
        )

        self.PhotometricInterpretation = "MONOCHROME2"

        if window_center is not None:
            self.WindowCenter = float(
                window_center
            )

        if window_width is not None:
            self.WindowWidth = float(
                window_width
            )

        self._volume_geometry = {
            "origin_lps": origin_lps.copy(),
            "column_direction": column_direction.copy(),
            "row_direction": row_direction.copy(),
            "slice_direction": slice_direction.copy(),
            "direction_matrix": direction_matrix.copy(),
            "row_spacing": spacing_y,
            "column_spacing": spacing_x,
            "slice_spacing": spacing_z,
            "frame_of_reference_uid": str(
                frame_uid
            )
        }

        # Backward-compatible alias used by the existing NRRD path.
        self._nrrd_geometry = self._volume_geometry

    @property
    def pixel_array(
        self
    ):
        return self._volume[
            self._slice_index
        ]
