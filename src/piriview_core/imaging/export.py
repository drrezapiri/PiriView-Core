"""Image-only part of Full export_current_image_nifti_unified/build_nifti_affine."""
import numpy as np


def save_nifti(imaging, series, path):
    import nibabel as nib
    basis, points = imaging.geometry(series)
    entry = imaging.mpr._volume_entry(imaging.axial, series, *imaging._args())
    raw = entry['volume']
    if raw.ndim != 3:
        raise ValueError('Save Image requires a scalar image volume.')
    volume = np.asarray(raw, dtype=np.float32)
    if entry['source_type'] == 'DICOM':
        volume = volume * entry['slopes'][:, None, None] + entry['intercepts'][:, None, None]
    points = np.asarray(points, dtype=np.float64)
    if len(points) > 1:
        step = points[1]-points[0]
        # A NIfTI affine cannot describe irregularly spaced planes. Do not
        # silently replace their measured geometry with an average spacing.
        if not np.allclose(points, points[0]+np.arange(len(points))[:, None]*step, atol=1e-3):
            raise ValueError('The slice positions are irregular; image export requires a regular grid.')
    else:
        ds = entry['dataset']
        step = np.asarray(basis.slice_normal)*abs(float(getattr(ds, 'SliceThickness', 1.0)))
    affine_lps = np.eye(4, dtype=np.float64)
    affine_lps[:3, 0] = np.asarray(basis.row_direction)*basis.column_spacing
    affine_lps[:3, 1] = np.asarray(basis.column_direction)*basis.row_spacing
    affine_lps[:3, 2] = step
    affine_lps[:3, 3] = points[0]
    affine = np.diag([-1., -1., 1., 1.]) @ affine_lps
    image = nib.Nifti1Image(np.transpose(volume, (2, 1, 0)), affine)
    image.set_qform(affine, code=1)
    image.set_sform(affine, code=1)
    image.header.set_xyzt_units('mm')
    nib.save(image, path)
