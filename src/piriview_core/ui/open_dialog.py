"""Full unified Open dialogs, separated from image discovery and data ownership."""
from .qt import *
from ..imaging.loading import discover, LoadCancelled


class OpenWorkflow:
    def open_file_unified(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Open File','',
            'Supported Imaging Files (*.dcm *.dicom *.nii *.nii.gz *.nrrd *.nhdr);;NIfTI (*.nii *.nii.gz);;NRRD (*.nrrd *.nhdr);;DICOM (*.dcm *.dicom);;All Files (*)')
        if paths:self.open_unified_paths(paths)

    def open_directory_unified(self):
        folder=QFileDialog.getExistingDirectory(self,'Open Directory')
        if folder:self.open_unified_paths([folder])

    def choose_unified_open_mode(self):
        if not self.controller.repository.series:return 'replace'
        dialog=QMessageBox(self)
        dialog.setWindowTitle('Open Data')
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setText('How should the selected data be opened?')
        dialog.setInformativeText('Add keeps the currently loaded data. Replace clears the current data list after the new images have loaded.')
        add=dialog.addButton('Add to Current List',QMessageBox.ButtonRole.AcceptRole)
        replace=dialog.addButton('Replace Current List',QMessageBox.ButtonRole.DestructiveRole)
        dialog.addButton('Cancel',QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(add)
        dialog.exec()
        return 'add' if dialog.clickedButton() is add else 'replace' if dialog.clickedButton() is replace else None

    def review_nifti_roles(self,candidates):
        review=[c for c in candidates if c['role']!='image']
        if not review:return True
        dialog=QDialog(self);dialog.setWindowTitle('Review NIfTI Files');dialog.resize(720,350)
        layout=QVBoxLayout(dialog)
        message=QLabel('Review these label-like files. Core can open them as intensity images; segmentation attachment requires the later segmentation phase.')
        message.setWordWrap(True);layout.addWidget(message)
        table=QTableWidget(len(review),3);table.setHorizontalHeaderLabels(['File','Detected content','Open as'])
        choices=[]
        for row,candidate in enumerate(review):
            table.setItem(row,0,QTableWidgetItem(candidate['filename']))
            item=QTableWidgetItem(candidate['role']);item.setToolTip(candidate['reason']);table.setItem(row,1,item)
            combo=QComboBox();combo.addItems(['Skip','Image']);table.setCellWidget(row,2,combo);choices.append(combo)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return False
        for candidate,choice in zip(review,choices):candidate['role']='image' if choice.currentText()=='Image' else 'skip'
        return True

    def open_unified_paths(self,paths):
        if getattr(self,'_opening',False):return False
        self._opening=True
        progress=QProgressDialog('Inspecting selected data…','Cancel',0,0,self)
        progress.setWindowTitle('Open Data');progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0);progress.setAutoClose(False);progress.show()
        def update(value,total,message):
            progress.setMaximum(total);progress.setValue(value);progress.setLabelText(message)
            QApplication.processEvents()
        try:
            plan=discover(paths,update,progress.wasCanceled)
            progress.hide()
            if not (plan.dicom or plan.nifti or plan.nrrd):
                QMessageBox.warning(self,'No Supported Imaging Data','No readable DICOM, NIfTI or NRRD images were found.\n\n'+'\n'.join(plan.errors[:8]))
                return False
            mode=self.choose_unified_open_mode()
            if mode is None or not self.review_nifti_roles(plan.nifti):return False
            progress.show()
            candidate,errors=self.controller.repository.prepare(plan,update,progress.wasCanceled)
            if progress.wasCanceled():return False
            progress.close()
            was_empty=not self.controller.repository.series
            loaded=self.controller.commit_open(candidate,mode=='replace')
            if loaded and (was_empty or mode=='replace'):
                self.restore_collage_workspace_state()
            if errors:QMessageBox.warning(self,'Open Completed with Warnings' if loaded else 'Open Failed','\n'.join(errors[:16]))
            self.statusBar().showMessage('Open completed' if loaded else 'No images were selected for loading.',8000)
            return loaded
        except LoadCancelled:
            self.statusBar().showMessage('Open cancelled; loaded data retained.',5000)
            return False
        except Exception as error:
            self.show_error(str(error))
            return False
        finally:
            progress.close();self._opening=False

    def open_remote_url(self,url=None):
        """Adapted Full open_remote_url; authenticated Drive is outside Core scope."""
        from ..imaging.remote import RemoteDataSourceManager,RemoteDownloadCancelled,RemoteDataSourceError
        if isinstance(url,bool):url=None
        if url is None:
            url,accepted=QInputDialog.getText(self,'Open from URL','Direct imaging-data URL:')
            if not accepted:return False
        url=str(url or '').strip()
        if not url:return False
        manager=RemoteDataSourceManager('Core')
        if manager.is_google_drive_folder_url(url):
            QMessageBox.information(self,'Google Drive Folder','Authenticated cloud-folder browsing depends on the Full authentication/provider subsystem. Open downloaded files or use a direct imaging-data URL.')
            return False
        progress=QProgressDialog('Downloading remote imaging data…','Cancel',0,0,self)
        progress.setWindowTitle('Open from URL');progress.setWindowModality(Qt.WindowModality.WindowModal);progress.setMinimumDuration(0);progress.setAutoClose(False);progress.show()
        def update(received,total):
            progress.setRange(0,1000 if total else 0)
            if total:progress.setValue(min(1000,round(1000*received/total)))
            QApplication.processEvents()
        try:
            path=manager.download(url,update,progress.wasCanceled)
            kind=manager.classify_path(path)
            if kind=='nhdr':raise RemoteDataSourceError('A detached .nhdr may reference additional files. Use an embedded .nrrd for direct URL loading.')
            if kind=='dicom_zip':path=manager.safely_extract_zip(path)
            progress.close()
            return self.open_unified_paths([path])
        except RemoteDownloadCancelled:
            self.statusBar().showMessage('Remote data download cancelled.',4000);return False
        except Exception as error:
            self.show_error(str(error));return False
        finally:progress.close()
