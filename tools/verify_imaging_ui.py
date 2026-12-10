"""Reproducible synthetic graphical smoke test; generates no patient data.

Usage: python tools/verify_imaging_ui.py --output /path/to/evidence
Optional --full-source /path/to/PiriView-Full/src compares the donor window too.
"""
from pathlib import Path
import argparse,sys,tempfile
import numpy as np
from pydicom.dataset import FileDataset,FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian,CTImageStorage,generate_uid
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer,QSettings
from piriview_core.ui.main_window import MainWindow
from piriview_core.imaging.loading import discover


def phantom(root):
    z,y,x=np.mgrid[-1:1:48j,-1:1:80j,-1:1:96j]
    body=(x/.86)**2+(y/.78)**2+(z/1.45)**2<1
    lungs=(((x-.34)/.22)**2+(y/.48)**2+(z/.8)**2<1)|(((x+.34)/.22)**2+(y/.48)**2+(z/.8)**2<1)
    bone=(x/.1)**2+((y-.4)/.12)**2<1
    ct=np.full(z.shape,-1000.,dtype=np.float32);ct[body]=45;ct[lungs]=-780;ct[bone&body]=700
    ct += 12*np.sin(7*x)*np.cos(8*y)*body
    pet=5*np.exp(-((x-.3)**2+(y+.2)**2+(z-.1)**2)/.08)+.15*body
    study,frame=generate_uid(),generate_uid()
    paths=[]
    for number,(values,modality) in enumerate(((ct,'CT'),(pet,'PT'))):
        uid=generate_uid();folder=root/modality;folder.mkdir()
        for k in range(48):
            path=folder/f'{k:03}.dcm'
            meta=FileMetaDataset();meta.TransferSyntaxUID=ExplicitVRLittleEndian;meta.MediaStorageSOPClassUID=CTImageStorage;meta.MediaStorageSOPInstanceUID=generate_uid()
            ds=FileDataset(str(path),{},file_meta=meta,preamble=b'\0'*128)
            ds.SOPClassUID=meta.MediaStorageSOPClassUID;ds.SOPInstanceUID=meta.MediaStorageSOPInstanceUID
            ds.StudyInstanceUID=study;ds.SeriesInstanceUID=uid;ds.FrameOfReferenceUID=frame
            ds.PatientName='SYNTHETIC^PHANTOM';ds.PatientID='NO-PATIENT-DATA';ds.StudyDescription='Imaging parity verification';ds.SeriesDescription='Synthetic '+modality;ds.SeriesNumber=number+1
            ds.Modality=modality;ds.InstanceNumber=k+1;ds.ImageOrientationPatient=[1,0,0,0,1,0];ds.ImagePositionPatient=[-36,-50,k*2.0]
            ds.PixelSpacing=[1.25,.75];ds.SliceThickness=2.;ds.Rows=80;ds.Columns=96
            ds.SamplesPerPixel=1;ds.PhotometricInterpretation='MONOCHROME2';ds.BitsAllocated=16;ds.BitsStored=16;ds.HighBit=15;ds.PixelRepresentation=1
            ds.RescaleSlope=.01 if modality=='PT' else 1.;ds.RescaleIntercept=0;ds.Units='BQML' if modality=='PT' else 'HU'
            ds.WindowWidth=1500;ds.WindowCenter=-600
            ds.PixelData=np.round(values[k]/ds.RescaleSlope).astype('<i2').tobytes();ds.save_as(path,enforce_file_format=True);paths.append(str(path))
    return paths


def settle(app):
    for _ in range(5):app.processEvents()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--full-source');args=parser.parse_args()
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    app=QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as temp:
        paths=phantom(Path(temp))
        window=MainWindow(QSettings(str(Path(temp)/"core.ini"),QSettings.Format.IniFormat));window.resize(1600,950);window.set_dark_ui_enabled(False);window.show();settle(app)
        candidate,errors=window.controller.repository.prepare(discover(paths));assert not errors,errors
        window.controller.commit_open(candidate,True)
        window.viewport_layout_combo.setCurrentIndex(window.viewport_layout_combo.findData(4));window.viewport_collage_button.setChecked(True)
        c=window.controller
        for cell,series,orientation in ((0,0,'axial'),(1,0,'coronal'),(2,0,'sagittal'),(3,1,'axial')):
            c.assign(cell,series);c.orientation(cell,orientation)
        c.set_slice(0,24);c.set_slice(1,40);c.set_slice(2,48)
        c.pet_range(3,0,5);c.select_cell(0)
        window.viewport_plane_locator_button.setChecked(True);window.viewport_crosshair_button.setChecked(True)
        c.place_crosshair(0,48,40);settle(app)
        assert all(v.pixmap is not None and not v.error for v in window.viewports)
        window.grab().save(str(out/'core-mpr-light.png'))
        window.set_dark_ui_enabled(True);settle(app);window.grab().save(str(out/'core-mpr-dark.png'))
        c.select_cell(3);window.show_advanced_view_settings_dialog();settle(app);window.grab().save(str(out/'core-pet-controls.png'));window._advanced_view_settings_dialog.grab().save(str(out/'core-pet-dialog.png'));window._advanced_view_settings_dialog.close()
        window.viewport_collage_button.setChecked(False);settle(app)
        assert c.navigation.state(0).series_index==1
        window.grab().save(str(out/'core-pet-single.png'))
        window.close()
        if args.full_source:
            sys.path.insert(0,str(Path(args.full_source).resolve()))
            import PiriView_v360 as full
            donor=full.DicomViewer();donor.resize(1600,950);donor.show();settle(app)
            assert donor.open_dicom_filepaths_unified(paths,append=True)
            donor.viewport_layout_combo.setCurrentIndex(donor.viewport_layout_combo.findData(4));donor.viewport_collage_button.setChecked(True);settle(app)
            for cell,series,orientation in ((0,0,'axial'),(1,0,'coronal'),(2,0,'sagittal'),(3,1,'axial')):
                donor.nav2_assign_series_to_cell(cell,series);donor.nav2_set_orientation(cell,orientation)
            donor.nav2_set_slice(0,24);donor.nav2_set_slice(1,40);donor.nav2_set_slice(2,48)
            donor.nav2_apply_pet_display_range(3,0,5);donor.v337_collage2_select_cell(0)
            donor.set_dark_ui_enabled(False);settle(app);donor.grab().save(str(out/'full-mpr-light.png'))
            donor.set_dark_ui_enabled(True);settle(app);donor.grab().save(str(out/'full-mpr-dark.png'))
            donor.close()
    print('Synthetic GUI smoke passed; screenshots:',out)


if __name__=='__main__':main()
