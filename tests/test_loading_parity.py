"""Synthetic format/geometry tests, including integration changes to donor code."""
import numpy as np
import pytest
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.uid import generate_uid
from piriview_core.imaging.loading import ImageRepository,discover,read_volume,LoadCancelled
from piriview_core.application.controller import ViewerController
from conftest import write_dicom


def test_recursive_multiple_series_and_patient_metadata(image_case):
    c,raw,root=image_case
    assert len(c.repository.series)==3
    assert c.repository.info[c.repository.uid(0)]['patient_id']=='SYNTHETIC'
    np.testing.assert_array_equal(c.frame(0).image,raw[0]-1000)
    assert c.frame(0).display_row_spacing==1.5
    assert c.frame(0).display_column_spacing==.75


def test_nifti_axes_affine_mpr_and_shared_owner(tmp_path):
    import nibabel as nib
    raw=np.arange(6*7*8,dtype=np.float32).reshape(6,7,8)-100
    affine=np.diag([.8,1.4,2.2,1.]);affine[:3,3]=[10,20,30]
    path=tmp_path/'image.nii.gz';nib.save(nib.Nifti1Image(raw,affine),path)
    c=ViewerController();plan=discover([path]);candidate,errors=c.repository.prepare(plan);assert not errors
    c.commit_open(candidate,True)
    volume=next(iter(c.repository.volumes.values()))
    np.testing.assert_array_equal(volume['volume'],raw.transpose(2,1,0))
    assert np.shares_memory(volume['slices'][0].pixel_array,volume['volume'])
    np.testing.assert_allclose(c.pixel_patient(0,2,3),[-11.6,-24.2,30])
    c.orientation(0,'coronal');c.set_slice(0,3)
    np.testing.assert_array_equal(c.frame(0).image,np.flipud(raw[:,3,:].T))
    assert c.frame(0).display_row_spacing==pytest.approx(2.2)
    assert c.frame(0).display_column_spacing==pytest.approx(.8)
    assert not c.imaging.mpr._volume_cache  # no second NIfTI volume owner


def test_nrrd_orientation_and_spacing(tmp_path):
    import SimpleITK as sitk
    raw=np.arange(4*5*6,dtype=np.float32).reshape(4,5,6)
    image=sitk.GetImageFromArray(raw);image.SetSpacing((.6,1.4,2.));image.SetOrigin((10,20,30))
    image.SetDirection((0.,-1.,0.,1.,0.,0.,0.,0.,1.))
    path=tmp_path/'image.nrrd';sitk.WriteImage(image,str(path))
    c=ViewerController();candidate,errors=c.repository.prepare(discover([path]));assert not errors;c.commit_open(candidate,True)
    np.testing.assert_array_equal(c.frame(0).image,raw[0])
    np.testing.assert_allclose(c.pixel_patient(0,2,3),(5.8,21.2,30))
    c.orientation(0,'sagittal');c.set_slice(0,2)
    np.testing.assert_array_equal(c.frame(0).image,np.flipud(raw[:,:,2]))
    assert c.frame(0).display_row_spacing==2.
    assert c.frame(0).display_column_spacing==1.4


def test_nifti_shear_rejected(tmp_path):
    import nibabel as nib
    affine=np.eye(4);affine[0,1]=.5
    path=tmp_path/'bad.nii';nib.save(nib.Nifti1Image(np.zeros((3,4,5)),affine),path)
    with pytest.raises(ValueError,match='Sheared'):read_volume(str(path),'NIFTI')


def test_cancelled_and_failed_replacement_preserves_catalog(image_case,tmp_path):
    c,_,_=image_case;before=list(c.repository.series)
    with pytest.raises(LoadCancelled):discover([tmp_path],cancelled=lambda:True)
    with pytest.raises(LoadCancelled):c.repository.prepare(discover([tmp_path]),cancelled=lambda:True)
    assert list(c.repository.series)==before
    empty=ImageRepository();assert not c.commit_open(empty,True)
    assert list(c.repository.series)==before


def test_invalid_pixel_data_does_not_replace_loaded_images(image_case,tmp_path):
    c,_,_=image_case;before=list(c.repository.series)
    folder=tmp_path/'bad';folder.mkdir();path=folder/'bad.dcm'
    ds=write_dicom(path,generate_uid(),generate_uid(),generate_uid(),0,np.zeros((2,2),dtype=np.int16));ds.PixelData=b'xx';ds.save_as(path,enforce_file_format=True)
    candidate,errors=c.repository.prepare(discover([folder]));assert errors and not candidate.series
    assert not c.commit_open(candidate,True);assert list(c.repository.series)==before


def test_enhanced_multiframe_per_frame_rescale_and_geometry(tmp_path):
    path=tmp_path/'enhanced.dcm';raw=np.arange(4*5*6,dtype=np.int16).reshape(4,5,6)
    ds=write_dicom(path,generate_uid(),generate_uid(),generate_uid(),0,raw[0])
    ds.NumberOfFrames=4;ds.PixelData=raw.astype('<i2').tobytes()
    del ds.ImagePositionPatient;del ds.ImageOrientationPatient;del ds.PixelSpacing
    shared=Dataset();orientation=Dataset();orientation.ImageOrientationPatient=[1,0,0,0,1,0]
    shared.PlaneOrientationSequence=Sequence([orientation]);measures=Dataset();measures.PixelSpacing=[1.5,.75];measures.SliceThickness=2
    shared.PixelMeasuresSequence=Sequence([measures]);ds.SharedFunctionalGroupsSequence=Sequence([shared])
    groups=[]
    for i in range(4):
        g=Dataset();position=Dataset();position.ImagePositionPatient=[0,0,i*2.];g.PlanePositionSequence=Sequence([position])
        transform=Dataset();transform.RescaleSlope=i+1;transform.RescaleIntercept=-1000+i*10
        g.PixelValueTransformationSequence=Sequence([transform]);groups.append(g)
    ds.PerFrameFunctionalGroupsSequence=Sequence(groups);ds.save_as(path,enforce_file_format=True)
    c=ViewerController();candidate,errors=c.repository.prepare(discover([path]));assert not errors;c.commit_open(candidate,True)
    assert c.count(0)==4;c.set_slice(0,2)
    np.testing.assert_array_equal(c.frame(0).image,raw[2]*3-980)
    np.testing.assert_allclose(c.pixel_patient(0,2,3),(1.5,4.5,4))
    c.orientation(0,'coronal');c.set_slice(0,1)
    expected=np.stack([raw[i,1]*(i+1)-1000+i*10 for i in range(4)])
    np.testing.assert_array_equal(c.frame(0).image,np.flipud(expected))


def test_projection_uses_full_reducers(image_case):
    c,raw,_=image_case;c.set_slice(0,5)
    c.display(0,projection_mode='mip',projection_thickness_mm=8)
    np.testing.assert_array_equal(c.frame(0).image,np.max(raw[3:8]-1000,axis=0))
    c.display(0,projection_mode='average')
    np.testing.assert_allclose(c.frame(0).image,np.mean(raw[3:8]-1000,axis=0))


def test_duplicate_paths_do_not_duplicate_frames(image_case):
    c,_,root=image_case;counts=[len(p) for p in c.repository.series.values()]
    candidate,errors=c.repository.prepare(discover([root,root]));assert not errors;c.commit_open(candidate,False)
    assert [len(p) for p in c.repository.series.values()]==counts


def test_image_only_nifti_save_roundtrip_preserves_intensity_and_patient_geometry(image_case,tmp_path):
    from piriview_core.imaging.export import save_nifti
    import nibabel as nib
    c,raw,_=image_case
    path=tmp_path/'saved.nii.gz';save_nifti(c.imaging,0,str(path))
    image=nib.load(path)
    np.testing.assert_array_equal(np.asarray(image.dataobj),np.transpose(raw-1000,(2,1,0)))
    np.testing.assert_allclose(image.affine,np.diag([-.75,-1.5,2.,1.]))
    uid,volume,info=read_volume(str(path),'NIFTI')
    np.testing.assert_array_equal(volume['volume'],raw-1000)
    assert image.header.get_xyzt_units()[0]=='mm'
