"""Presentation callbacks for the extracted Full toolbar and View palette."""
from .qt import *

PRESETS={'Abdomen':(400.,50.),'Lung':(1500.,-600.),'Bone':(2000.,300.),'Liver':(350.,50.),'CNS':(80.,40.),'Stroke':(40.,40.)}

class DisplayControls:
    def set_tool_mode(self,mode):
        self.viewport_crosshair_button.setChecked(False)
        self.viewport_wl_button.setChecked(True)

    def zoom_out_active_image(self):self.controller.zoom(self.controller.active_cell_id(),-1)
    def zoom_active_image(self):self.controller.zoom(self.controller.active_cell_id(),1)
    def reset_active_image_view(self):self.controller.reset_view(self.controller.active_cell_id())
    def nav2_v347_orientation_combo_changed(self,text):
        self.safe(lambda:self.controller.orientation(self.controller.active_cell_id(),text.lower()))

    def viewport_window_preset_changed(self,name):
        if name in PRESETS:
            self.controller.window_level(self.controller.active_cell_id(),*PRESETS[name])
            self.controller.display(self.controller.active_cell_id(),window_preset=name)
        self.viewport_custom_wl_container.setVisible(name=='Custom')

    def apply_viewport_custom_window(self):
        self.safe(lambda:self.controller.window_level(self.controller.active_cell_id(),float(self.viewport_custom_width_input.text()),float(self.viewport_custom_level_input.text())))

    def apply_manual_window(self):
        self.safe(lambda:self.controller.window_level(self.controller.active_cell_id(),float(self.width_input.text()),float(self.level_input.text())))

    def set_pet_display_colormap(self,name):self.controller.display(self.controller.active_cell_id(),pet_colormap=name)
    def viewport_pet_range_changed(self,*args):
        self.safe(lambda:self.controller.pet_range(self.controller.active_cell_id(),self.viewport_pet_min_spin.value(),self.viewport_pet_max_spin.value()))
    def pet_display_range_changed(self,*args):
        self.safe(lambda:self.controller.pet_range(self.controller.active_cell_id(),self.view_palette.pet_min_spin.value(),self.view_palette.pet_max_spin.value()))
    def set_pet_display_auto_range(self):self.controller.auto_window(self.controller.active_cell_id())

    def projection_settings_changed(self,*args):
        sender=self.sender()
        palette=getattr(self,'view_palette',None)
        if palette is not None and sender in (palette.projection_mode_combo,palette.projection_thickness_spin):
            mode=palette.projection_mode_combo.currentData();thickness=palette.projection_thickness_spin.value()
        else:
            mode=self.viewport_projection_mode_combo.currentData();thickness=self.viewport_projection_thickness_spin.value()
        self.safe(lambda:self.controller.display(self.controller.active_cell_id(),projection_mode=mode,projection_thickness_mm=thickness))

    def reset_projection_settings(self):self.controller.display(self.controller.active_cell_id(),projection_mode='single')
    def update_projection_palette_controls(self):
        # Called while the donor palette is being constructed. Refresh happens
        # after it has been attached, through the controller event boundary.
        if hasattr(self,'view_palette'):self.sync_controls()

    def show_advanced_view_settings_dialog(self):
        """Full v360's on-demand PET dialog, bound to its originating Nav2 cell."""
        cell = self.controller.active_cell_id()
        if not self.controller.is_pet(cell):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Advanced View Settings')
        dialog.setModal(False)
        dialog.setMinimumWidth(360)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        group = QGroupBox('PET Display')
        pet_layout = QVBoxLayout(group)
        pet_layout.addWidget(QLabel('PET source: Reference'))
        row = QHBoxLayout()
        row.addWidget(QLabel('Color map'))
        color = QComboBox()
        color.addItems(['Hot', 'Rainbow', 'Viridis', 'Green', 'Magenta', 'Grayscale'])
        context = self.controller.navigation.context(cell)
        color.setCurrentText(context.get('pet_colormap', 'Hot'))
        row.addWidget(color, 1)
        pet_layout.addLayout(row)
        row = QHBoxLayout()
        low, high = QDoubleSpinBox(), QDoubleSpinBox()
        for spin in (low, high):
            spin.setRange(-1e12, 1e12)
            spin.setDecimals(3)
            spin.setKeyboardTracking(False)
        state = self.controller.navigation.state(cell)
        low.setValue(state.pet_min)
        high.setValue(state.pet_max)
        row.addWidget(QLabel('Min')); row.addWidget(low, 1)
        row.addWidget(QLabel('Max')); row.addWidget(high, 1)
        pet_layout.addLayout(row)
        auto = QPushButton('Auto Range')
        pet_layout.addWidget(auto)
        original_uid = self.controller.repository.uid(state.series_index)

        def valid():
            state = self.controller.navigation.state(cell)
            return self.controller.is_pet(cell) and self.controller.repository.uid(state.series_index) == original_uid

        def apply_range():
            if valid() and low.value() < high.value():
                self.controller.pet_range(cell, low.value(), high.value())

        def auto_range():
            if valid():
                self.controller.auto_window(cell)
                state = self.controller.navigation.state(cell)
                low.setValue(state.pet_min); high.setValue(state.pet_max)

        color.currentTextChanged.connect(lambda value: self.controller.display(cell, pet_colormap=value) if valid() else None)
        low.editingFinished.connect(apply_range)
        high.editingFinished.connect(apply_range)
        auto.clicked.connect(auto_range)
        layout.addWidget(group)
        close = QPushButton('Close'); close.clicked.connect(dialog.close)
        layout.addWidget(close)
        self._advanced_view_settings_dialog = dialog
        dialog.show()

    def unsupported_oblique(self,*args):
        self.statusBar().showMessage('Oblique is disabled in the reference Full v360 Nav2 viewer.',6000)
    center_oblique_plane=reset_oblique_settings=set_oblique_interactive_enabled=oblique_settings_changed=unsupported_oblique

    @staticmethod
    def _set(widget,method,value):
        old=widget.blockSignals(True)
        try:getattr(widget,method)(value)
        finally:widget.blockSignals(old)

    def sync_controls(self):
        cell=self.controller.active_cell_id();state=self.controller.navigation.state(cell)
        context=self.controller.navigation.context(cell) or {}
        assigned=state.assigned
        pet=self.controller.is_pet(cell)
        count=self.controller.count(cell) if assigned else 0
        blocked=self.slice_slider.blockSignals(True)
        self.slice_slider.setRange(0,max(0,count-1));self.slice_slider.setValue(state.slice_index or 0);self.slice_slider.setEnabled(assigned)
        self.slice_slider.blockSignals(blocked)
        self.slice_label.setText(f'{(state.slice_index or 0)+1} / {count}' if assigned else '')
        self._set(self.viewport_orientation_combo,'setCurrentText',state.orientation.capitalize())
        self.viewport_orientation_combo.setEnabled(assigned)
        self.viewport_window_combo.setVisible(not pet)
        self.viewport_window_combo.setEnabled(assigned)
        preset=context.get('window_preset','Custom')
        self._set(self.viewport_window_combo,'setCurrentText',preset)
        self.viewport_custom_wl_container.setVisible(assigned and not pet and preset=='Custom')
        self.viewport_pet_controls_container.setVisible(assigned and pet)
        self._set(self.viewport_projection_mode_combo,'setCurrentIndex',self.viewport_projection_mode_combo.findData(context.get('projection_mode','single')))
        self._set(self.viewport_projection_thickness_spin,'setValue',context.get('projection_thickness_mm',10.0))
        self.viewport_projection_thickness_spin.setVisible(context.get('projection_mode','single')!='single')
        if assigned:
            for widget,value in ((self.viewport_custom_width_input,state.window_width),(self.width_input,state.window_width),(self.viewport_custom_level_input,state.window_center),(self.level_input,state.window_center)):
                self._set(widget,'setText','' if value is None else f'{value:g}')
        palette=self.view_palette
        palette.pet_display_group.setVisible(assigned and pet)
        self.window_group.setEnabled(assigned and not pet)
        for orientation,button in [('axial',self.axial_button),('coronal',self.coronal_button),('sagittal',self.sagittal_button)]:
            button.setEnabled(assigned);self._set(button,'setChecked',state.orientation==orientation)
        self._set(palette.projection_mode_combo,'setCurrentIndex',palette.projection_mode_combo.findData(context.get('projection_mode','single')))
        self._set(palette.projection_thickness_spin,'setValue',context.get('projection_thickness_mm',10.0))
        if assigned and pet:
            for widget,value in ((self.viewport_pet_min_spin,state.pet_min),(palette.pet_min_spin,state.pet_min),(self.viewport_pet_max_spin,state.pet_max),(palette.pet_max_spin,state.pet_max)):
                self._set(widget,'setValue',value)
            for widget in (self.viewport_pet_colormap_combo,palette.pet_colormap_combo):self._set(widget,'setCurrentText',context.get('pet_colormap','Hot'))
            uid=self.controller.repository.uid(state.series_index)
            palette.pet_target_label.setText('PET source: '+self.controller.repository.info[uid].get('description',''))
            frame=self.viewports[cell].frame
            unit=str(getattr(getattr(frame,'dataset',None),'Units','Native DICOM units'))
            palette.pet_unit_label.setText('Unit: '+unit)
