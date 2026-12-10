import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
import pytest
from pydicom.dataset import FileDataset,FileMetaDataset,Dataset
from pydicom.uid import ExplicitVRLittleEndian,CTImageStorage,generate_uid
from piriview_core.application.controller import ViewerController
from piriview_core.imaging.loading import ImageRepository,discover


def write_dicom(path,series_uid,study_uid,frame_uid,z,pixels,modality='CT',slope=1,intercept=-1000,spacing=(1.5,.75),orientation=(1,0,0,0,1,0)):
    meta=FileMetaDataset();meta.TransferSyntaxUID=ExplicitVRLittleEndian;meta.MediaStorageSOPClassUID=CTImageStorage;meta.MediaStorageSOPInstanceUID=generate_uid()
    ds=FileDataset(str(path),{},file_meta=meta,preamble=b'\0'*128)
    ds.SOPClassUID=meta.MediaStorageSOPClassUID;ds.SOPInstanceUID=meta.MediaStorageSOPInstanceUID
    ds.SeriesInstanceUID=series_uid;ds.StudyInstanceUID=study_uid;ds.FrameOfReferenceUID=frame_uid
    ds.PatientName='SYNTHETIC^TEST';ds.PatientID='SYNTHETIC';ds.StudyDescription='Synthetic imaging verification'
    ds.SeriesDescription='Synthetic '+modality;ds.SeriesNumber=1;ds.Modality=modality
    ds.InstanceNumber=int(z+1);ds.ImagePositionPatient=[0,0,float(z)];ds.ImageOrientationPatient=list(orientation);ds.PixelSpacing=list(spacing)
    ds.Rows,ds.Columns=pixels.shape;ds.SamplesPerPixel=1;ds.PhotometricInterpretation='MONOCHROME2'
    ds.BitsAllocated=16;ds.BitsStored=16;ds.HighBit=15;ds.PixelRepresentation=1
    ds.RescaleSlope=slope;ds.RescaleIntercept=intercept;ds.WindowCenter=40;ds.WindowWidth=400;ds.Units='BQML' if modality=='PT' else 'HU'
    ds.PixelData=np.asarray(pixels,dtype='<i2').tobytes();ds.save_as(path,enforce_file_format=True)
    return ds


@pytest.fixture
def image_case(tmp_path):
    study,frame=generate_uid(),generate_uid()
    uids=[generate_uid() for _ in range(3)]
    raw=np.arange(12*10*8,dtype=np.int16).reshape(12,10,8)
    for number,uid in enumerate(uids):
        folder=tmp_path/str(number);folder.mkdir()
        for index in reversed(range(12)):
            write_dicom(folder/f'{11-index:03}.dcm',uid,study,frame,index*2,raw[index],modality='PT' if number==2 else 'CT',intercept=0 if number==2 else -1000)
    controller=ViewerController()
    candidate,errors=controller.repository.prepare(discover([tmp_path]))
    assert not errors
    controller.commit_open(candidate,True)
    return controller,raw,tmp_path


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
