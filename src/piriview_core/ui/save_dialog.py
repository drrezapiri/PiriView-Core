"""Full Save Image dialog, restricted to the scalar image portion."""
from .qt import *
from ..imaging.export import save_nifti


class SaveWorkflow:
    def save_image_unified(self):
        state = self.controller.navigation.state(self.controller.active_cell_id())
        if not state.assigned:
            QMessageBox.information(self, 'Save Image', 'Open an image/reference dataset before saving an image.')
            return False
        dialog = QDialog(self)
        dialog.setWindowTitle('Save Image'); dialog.setModal(True); dialog.setMinimumWidth(520)
        layout = QVBoxLayout(dialog)
        row = QHBoxLayout(); row.addWidget(QLabel('Image format:'))
        formats = QComboBox(); formats.addItem('NIfTI (.nii.gz)'); row.addWidget(formats, 1)
        layout.addLayout(row)
        row = QHBoxLayout(); row.addStretch(1)
        cancel, save = QPushButton('Cancel'), QPushButton('Save')
        save.setDefault(True); row.addWidget(cancel); row.addWidget(save); layout.addLayout(row)
        cancel.clicked.connect(dialog.reject); save.clicked.connect(dialog.accept)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        uid = self.controller.repository.uid(state.series_index)
        description = self.controller.repository.info[uid].get('description', 'image_volume')
        slug = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in description.replace('^', '_')).strip('_')[:80] or 'image_volume'
        path, _ = QFileDialog.getSaveFileName(self, 'Save Image as NIfTI', slug+'.nii.gz', 'NIfTI (*.nii.gz *.nii);;All Files (*)')
        if not path:
            return False
        if not path.lower().endswith(('.nii', '.nii.gz')):
            path += '.nii.gz'
        try:
            save_nifti(self.controller.imaging, state.series_index, path)
            QMessageBox.information(self, 'Image Saved', 'The current image was saved as NIfTI.\n\n'+path)
            return True
        except Exception as error:
            QMessageBox.critical(self, 'Save Image Error', 'Could not save the current image as NIfTI.\n\n'+str(error))
            return False
