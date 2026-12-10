"""Full display numerics and remote image transport with deterministic inputs."""
import io
import zipfile
import numpy as np
import pytest
from pathlib import Path
from pydicom.uid import generate_uid
from piriview_core.imaging.axial import Nav2AxialEngine,Nav2AxialFrame
from piriview_core.imaging.loading import discover
from piriview_core.application.controller import ViewerController
from piriview_core.imaging.remote import RemoteDataSourceManager,RemoteDownloadCancelled,RemoteDataSourceError
from conftest import write_dicom


def test_full_window_formula_and_monochrome1():
    frame=Nav2AxialFrame(image=np.array([[-100,0,100,200]],np.float32),series_uid='x',source_type='DICOM',modality='CT')
    np.testing.assert_array_equal(Nav2AxialEngine.to_uint8(frame,window_center=50,window_width=200),[[0,64,191,255]])
    frame.photometric='MONOCHROME1'
    np.testing.assert_array_equal(Nav2AxialEngine.to_uint8(frame,window_center=50,window_width=200),[[255,191,64,0]])


def test_full_rgb_luminance_conversion():
    rgb=np.array([[[255,0,0],[0,255,0],[0,0,255]]],np.uint8)
    np.testing.assert_allclose(Nav2AxialEngine._ensure_2d(rgb),[[54.213,182.376,18.411]],atol=1e-4)


def test_oblique_acquisition_pixel_patient_roundtrip(tmp_path):
    # Native A/C/S planes stay aligned to the source acquisition as in Full.
    a=np.pi/6;row=np.array([1.,0,0]);col=np.array([0,np.cos(a),np.sin(a)]);normal=np.cross(row,col)
    uid,study,frame=generate_uid(),generate_uid(),generate_uid()
    for i in range(5):
        path=tmp_path/f'{i}.dcm'
        ds=write_dicom(path,uid,study,frame,i,np.zeros((6,7),dtype=np.int16),orientation=tuple(row)+tuple(col))
        ds.ImagePositionPatient=list(normal*i*2);ds.save_as(path,enforce_file_format=True)
    c=ViewerController();candidate,errors=c.repository.prepare(discover([tmp_path]));assert not errors;c.commit_open(candidate,True)
    c.set_slice(0,2)
    expected=row*.75*3+col*1.5*4+normal*4
    np.testing.assert_allclose(c.pixel_patient(0,3,4),expected,atol=1e-6)
    c.crosshair_enabled=True;c.place_crosshair(0,3,4)
    np.testing.assert_allclose(c.crosshair_pixel(0),(3,4),atol=1e-6)
    c.orientation(0,'coronal')
    assert c.frame(0).image.shape==(5,7)


def test_remote_download_progress_cancel_and_atomic_file(tmp_path,monkeypatch):
    import piriview_core.imaging.remote as module
    class Response(io.BytesIO):
        headers={'Content-Length':'7'}
    monkeypatch.setattr(module,'urlopen',lambda *a,**k:Response(b'example'))
    manager=RemoteDataSourceManager(cache_root=str(tmp_path));progress=[]
    path=manager.download('https://example.test/data.nii',lambda got,total:progress.append((got,total)))
    assert Path(path).read_bytes()==b'example' and progress[-1]==(7,7)
    with pytest.raises(RemoteDownloadCancelled):manager.download('https://example.test/data.nii',cancel_callback=lambda:True)
    assert Path(path).read_bytes()==b'example'
    assert not list(tmp_path.rglob('*.part'))


def test_remote_zip_extraction_and_path_guard(tmp_path):
    manager=RemoteDataSourceManager(cache_root=str(tmp_path/'cache'))
    good=tmp_path/'good.zip'
    with zipfile.ZipFile(good,'w') as archive:archive.writestr('study/image.dcm',b'synthetic')
    result=Path(manager.safely_extract_zip(str(good)))
    assert (result/'study/image.dcm').read_bytes()==b'synthetic'
    bad=tmp_path/'bad.zip'
    with zipfile.ZipFile(bad,'w') as archive:archive.writestr('../outside.dcm',b'unsafe')
    with pytest.raises(RemoteDataSourceError):manager.safely_extract_zip(str(bad))
    assert not (tmp_path/'outside.dcm').exists()
