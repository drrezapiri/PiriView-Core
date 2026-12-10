"""Core workstation: Full v360 presentation wired to modular application services."""
from __future__ import annotations
import json
from .qt import *
from .resources import create_medical_imaging_app_icon,create_viewport_control_icon
from .theme import DARK_STYLE,LIGHT_STYLE
from .series_panel import SeriesListWidget,SeriesBrowserPresentation
from .full_controls import build_viewport_toolbar
from .view_palette import ViewToolPalette
from .viewport import ViewportWidget
from .open_dialog import OpenWorkflow
from .display_controls import DisplayControls,PRESETS
from .splitter_controls import SplitterControls
from .workspace_state import WorkspaceState
from .save_dialog import SaveWorkflow
from ..application.controller import ViewerController


class MainWindow(QMainWindow,OpenWorkflow,SaveWorkflow,DisplayControls,SeriesBrowserPresentation,SplitterControls,WorkspaceState):
    def __init__(self, settings=None):
        super().__init__()
        self.controller=ViewerController()
        self.setWindowTitle('PiriView Core');self.resize(1400,850)
        self.setWindowIcon(create_medical_imaging_app_icon())
        self.app_settings=settings if settings is not None else QSettings('PiriView','PiriView-Core')
        self.projection_mode='single';self.projection_thickness_mm=10.0
        self.oblique_interactive_enabled=False;self.oblique_base_plane='axial'
        self.oblique_horizontal_tilt=0.;self.oblique_vertical_tilt=0.
        self.maximized_cell=None
        self._building=True
        self._menu()
        self._series_panel()
        self._palette_primitives()
        build_viewport_toolbar(self)
        self.viewport_orientation_combo.model().item(3).setEnabled(False)
        self.viewport_orientation_combo.setToolTip('Orientation of the active Nav2 cell. Oblique is disabled in Full v360 Nav2.')
        self.viewport_window_combo.addItems(list(PRESETS)+['Custom'])
        self.view_palette=ViewToolPalette(self)
        self.view_scroll=QScrollArea();self.view_scroll.setWidgetResizable(True);self.view_scroll.setWidget(self.view_palette)
        self.view_scroll.setObjectName('RightPaletteContainer');self.view_scroll.setMinimumWidth(0)
        self.viewports=[];self.viewport_frames=[]
        self.collage_host=QWidget();self.collage_host.setObjectName('ReferenceCollage')
        self.collage_layout=QVBoxLayout(self.collage_host);self.collage_layout.setContentsMargins(0,0,0,0);self.collage_layout.setSpacing(0)
        self.collage_splitters=[]
        for cell in range(4):
            widget=ViewportWidget(cell,self.controller)
            widget.maximized.connect(self.toggle_maximized)
            widget.hovered.connect(lambda text:self.statusBar().showMessage(text))
            widget.failed.connect(lambda text:self.statusBar().showMessage(text,10000))
            frame=QFrame();frame.setObjectName('CollageViewportFrame')
            layout=QVBoxLayout(frame);layout.setContentsMargins(1,1,1,1);layout.setSpacing(0);layout.addWidget(widget)
            self.viewports.append(widget);self.viewport_frames.append(frame)
        self.slice_slider=QSlider(Qt.Orientation.Vertical)
        self.slice_slider.setRange(0,0);self.slice_slider.setInvertedAppearance(True);self.slice_slider.setInvertedControls(True);self.slice_slider.setMinimumWidth(28)
        self.slice_slider.valueChanged.connect(lambda value:self.safe(lambda:self.controller.set_slice(self.controller.active_cell_id(),value)))
        self.slice_label=QLabel('')
        tabs=QTabWidget();tabs.setObjectName('ImageTabs');tabs.addTab(self.collage_host,'Reference')
        image_row=QHBoxLayout();image_row.setContentsMargins(0,0,0,0);image_row.addWidget(tabs,1);image_row.addWidget(self.slice_slider)
        center=QWidget();center.setObjectName('ViewportPanel');center.setMinimumWidth(0)
        layout=QVBoxLayout(center);layout.setContentsMargins(4,0,4,4);layout.setSpacing(4)
        layout.addWidget(self.viewport_toolbar);layout.addLayout(image_row,1)
        self.main_workstation_splitter=QSplitter(Qt.Orientation.Horizontal)
        self.main_workstation_splitter.setObjectName('MainWorkstationSplitter');self.main_workstation_splitter.setHandleWidth(22)
        for item in (self.series_panel,center,self.view_scroll):self.main_workstation_splitter.addWidget(item)
        for index in (0,2):self.main_workstation_splitter.setCollapsible(index,True)
        self.main_workstation_splitter.setCollapsible(1,False);self.main_workstation_splitter.setStretchFactor(1,1)
        central=QWidget();central.setObjectName('WorkstationCentral')
        outer=QVBoxLayout(central);outer.setContentsMargins(4,4,4,4);outer.addWidget(self.main_workstation_splitter)
        self.setCentralWidget(central)
        # Full's default right palette contains excluded analysis tools. Keep
        # its existing imaging-only palette available, initially collapsed.
        self.main_workstation_splitter.setSizes([200,1200,0])
        self._install_main_workstation_side_toggle_buttons()
        self.main_workstation_splitter.splitterMoved.connect(self._update_main_workstation_side_toggle_buttons)
        self.main_workstation_splitter.splitterMoved.connect(self.save_main_workstation_splitter_state)
        saved=self.app_settings.value('ui/main_workstation_splitter_state')
        if saved is not None:self.main_workstation_splitter.restoreState(saved)
        self._build_layout(1)
        self.controller.subscribe(self._refresh)
        self._building=False
        saved_count=int(self.app_settings.value('ui/collage/layout_count',2))
        self.viewport_layout_combo.setCurrentIndex(max(0,self.viewport_layout_combo.findData(saved_count)))
        self.viewport_collage_button.setChecked(bool(self.app_settings.value('ui/collage/enabled',False,type=bool)))
        self.set_dark_ui_enabled(bool(self.app_settings.value('appearance/dark_ui',False,type=bool)))
        self._refresh(set(),False)
        self.statusBar().addPermanentWidget(self.slice_label)
        self.statusBar().showMessage('Open File (Ctrl+O) or File > Open Directory')

    @property
    def series_source_types(self):return self.controller.repository.source_types

    def _menu(self):
        file=self.menuBar().addMenu('&File')
        for label,shortcut,callback in [('Open File...','Ctrl+O',self.open_file_unified),('Open Directory...','',self.open_directory_unified),('Open from URL...','',self.open_remote_url)]:
            action=QAction(label,self)
            if shortcut:action.setShortcut(shortcut)
            action.triggered.connect(callback);file.addAction(action)
        file.addSeparator()
        save_as=file.addMenu('Save As')
        action=QAction('Image...',self);action.triggered.connect(self.save_image_unified);save_as.addAction(action)
        file.addSeparator()
        action=QAction('Exit',self);action.setShortcut('Ctrl+Q');action.triggered.connect(self.close);file.addAction(action)
        view=self.menuBar().addMenu('&View')
        planes=view.addMenu('Plane')
        for label in ('Axial','Coronal','Sagittal','Oblique / Custom MPR'):
            action=QAction(label,self);action.setEnabled(not label.startswith('Oblique'))
            action.triggered.connect(lambda checked=False,label=label:self.nav2_v347_orientation_combo_changed(label))
            planes.addAction(action)
        view.addSeparator()
        presets=view.addMenu('Window / Level Presets')
        for label,preset in [('Auto',None),('Lung',(1500,-600)),('Mediastinum',(350,40)),('Bone',(2000,300))]:
            action=QAction(label,self)
            action.triggered.connect(lambda checked=False,preset=preset:self.controller.auto_window(self.controller.active_cell_id()) if preset is None else self.controller.window_level(self.controller.active_cell_id(),*preset))
            presets.addAction(action)
        view.addSeparator()
        for label,callback in [('Zoom In',self.zoom_active_image),('Zoom Out',self.zoom_out_active_image)]:
            action=QAction(label,self);action.triggered.connect(callback);view.addAction(action)
        self.dark_action=QAction('Dark UI',self);self.dark_action.setCheckable(True);self.dark_action.toggled.connect(self.set_dark_ui_enabled);view.addAction(self.dark_action)
        reset=QAction('Reset View',self);reset.setShortcut('Ctrl+0');reset.triggered.connect(self.reset_active_image_view);view.addAction(reset)
        for label,callback in [('Studies / Series',lambda:self._toggle_main_workstation_side_panel(0)),('View Tools',lambda:self._toggle_main_workstation_side_panel(2))]:
            action=QAction(label,self);action.triggered.connect(callback);view.addAction(action)
        tools=self.menuBar().addMenu('&Tools');action=QAction('Window / Level Tool',self)
        action.triggered.connect(lambda checked=False:self.set_tool_mode('wl'));tools.addAction(action)
        help_menu=self.menuBar().addMenu('&Help');action=QAction('Navigation Controls',self)
        action.triggered.connect(lambda:QMessageBox.information(self,'Navigation Controls','Wheel: scroll hovered viewport\nLeft drag: Window / Level, or linked crosshair when enabled\nRight / middle drag: pan\nCtrl + wheel: zoom selected viewport\nArrows / Page Up / Page Down: slice\nR: fit; + / −: zoom\nDouble-click: maximize / restore viewport\nClick a series or drag it to the selected viewport.'))
        help_menu.addAction(action)

    def _series_panel(self):
        self.series_list=SeriesListWidget(self)
        self.series_list.setObjectName('SeriesBrowser');self.series_list.setMinimumWidth(0)
        self.series_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.series_list.setIconSize(QSize(128,128));self.series_list.setSpacing(5)
        self.series_list.setWordWrap(False);self.series_list.setUniformItemSizes(True)
        self.series_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection);self.series_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.series_list.setStyleSheet('QListWidget::item { padding: 5px; font-size: 10px; margin: 2px 0px; border: 1px solid rgba(128,128,128,55); border-radius: 6px; } QListWidget::item:selected {font-weight:600; border:1px solid rgba(45,135,245,210);}')
        self.series_list.itemClicked.connect(lambda item:self.safe(lambda:self.controller.assign(self.controller.active_cell_id(),self.series_list.row(item))))
        self.series_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.series_list.customContextMenuRequested.connect(self.series_context_menu)
        self.series_panel=QWidget();self.series_panel.setObjectName('SeriesPanel');self.series_panel.setMinimumWidth(0)
        layout=QVBoxLayout(self.series_panel);layout.setContentsMargins(4,4,4,4);layout.setSpacing(4)
        title=QLabel('Studies / Series');title.setObjectName('SectionTitle');layout.addWidget(title);layout.addWidget(self.series_list,1)
        row=QHBoxLayout();row.setContentsMargins(0,2,0,0);row.setSpacing(6)
        self.open_button=QPushButton();self.open_button.setObjectName('SeriesActionButton');self.open_button.setProperty('primary',True);self.open_button.setProperty('compact',True)
        self.open_button.setIcon(create_viewport_control_icon('open',20));self.open_button.setIconSize(QSize(20,20));self.open_button.setFixedSize(36,36)
        self.open_button.setAccessibleName('Open File');self.open_button.setToolTip('Open File (Ctrl+O). Use File > Open Directory for folders.')
        self.open_button.clicked.connect(self.open_file_unified);row.addWidget(self.open_button)
        self.save_image_button=QPushButton();self.save_image_button.setObjectName('SeriesActionButton');self.save_image_button.setProperty('compact',True)
        self.save_image_button.setIcon(create_viewport_control_icon('export',20));self.save_image_button.setIconSize(QSize(20,20));self.save_image_button.setFixedSize(36,36)
        self.save_image_button.setAccessibleName('Save Image');self.save_image_button.setToolTip('Save Image');self.save_image_button.clicked.connect(self.save_image_unified)
        row.addWidget(self.save_image_button);row.addStretch(1);layout.addLayout(row)

    def _palette_primitives(self):
        self.window_group=QGroupBox('Window / Level');layout=QVBoxLayout(self.window_group);layout.setContentsMargins(6,8,6,6);layout.setSpacing(5)
        entries=[('Auto',None),('Lung',(1500,-600)),('Mediastinum',(350,40)),('Bone',(2000,300)),('Abdomen',(400,50)),('Vascular Liver',(350,50)),('CNS',(80,40)),('Stroke',(40,40)),('Hemorrhage',(80,40))]
        for start in range(0,9,3):
            row=QHBoxLayout();row.setSpacing(4)
            for label,preset in entries[start:start+3]:
                button=QPushButton(label)
                button.clicked.connect(lambda checked=False,preset=preset:self.controller.auto_window(self.controller.active_cell_id()) if preset is None else self.controller.window_level(self.controller.active_cell_id(),*preset))
                row.addWidget(button)
            layout.addLayout(row)
        self.width_input=QLineEdit();self.width_input.setPlaceholderText('Width');self.width_input.setFixedWidth(85)
        self.level_input=QLineEdit();self.level_input.setPlaceholderText('Level');self.level_input.setFixedWidth(85)
        apply=QPushButton('Apply');apply.clicked.connect(self.apply_manual_window)
        self.width_input.returnPressed.connect(self.apply_manual_window);self.level_input.returnPressed.connect(self.apply_manual_window)
        row=QHBoxLayout();row.addWidget(QLabel('W'));row.addWidget(self.width_input);row.addWidget(QLabel('L'));row.addWidget(self.level_input);row.addWidget(apply);layout.addLayout(row)
        for name in ('axial','coronal','sagittal','oblique'):
            button=QPushButton(name.capitalize());button.setCheckable(True)
            button.clicked.connect(lambda checked=False,name=name:self.nav2_v347_orientation_combo_changed(name))
            setattr(self,name+'_button',button)
        self.oblique_button.setEnabled(False)
        self.zoom_out_button=QPushButton('Zoom -');self.zoom_out_button.clicked.connect(self.zoom_out_active_image)
        self.zoom_in_button=QPushButton('Zoom +');self.zoom_in_button.clicked.connect(self.zoom_active_image)
        self.reset_view_button=QPushButton('Reset View');self.reset_view_button.clicked.connect(self.reset_active_image_view)

    def safe(self,callback):
        try:return callback()
        except Exception as error:self.show_error(str(error))
    def show_error(self,message):
        self.statusBar().showMessage(message,10000)
        QMessageBox.warning(self,'Image Viewer',message)

    def _refresh(self,cells,catalog=False):
        if catalog:self.refresh_series_browser()
        for cell in cells:
            self.viewports[cell].render()
        active=self.controller.active_cell_id()
        for cell,frame in enumerate(self.viewport_frames):
            frame.setProperty('activeViewport',cell==active);frame.style().unpolish(frame);frame.style().polish(frame);frame.update();self.viewports[cell].update()
        state=self.controller.navigation.state(active)
        if state.assigned:
            self.series_list.setCurrentRow(state.series_index)
        else:
            self.series_list.clearSelection();self.series_list.setCurrentRow(-1)
        self.sync_controls()
        if self.controller.notices:self.statusBar().showMessage(self.controller.notices[0],8000)

    def refresh_series_browser(self):
        self.series_list.clear()
        repo=self.controller.repository
        for index,uid in enumerate(repo.series):
            try:
                count=self.controller.imaging.count(index)
                frame=self.controller.imaging.frame(index,'axial',count//2)
                thumbnail=self.create_series_thumbnail_from_array(frame.image,photometric=frame.photometric,window_center=frame.window_center,window_width=frame.window_width,target_size=128)
            except Exception:
                count=len(repo.series[uid]);thumbnail=None
            self.add_series_browser_item(uid,repo.info[uid],count,thumbnail)

    def series_context_menu(self,position):
        item=self.series_list.itemAt(position)
        if item is None:return
        uid=item.data(Qt.ItemDataRole.UserRole)
        menu=QMenu(self);details=menu.addAction('Series Details…');remove=menu.addAction('Remove Series')
        action=menu.exec(self.series_list.viewport().mapToGlobal(position))
        if action==details:self.show_series_details(uid)
        elif action==remove:self.controller.remove_series(uid)

    def show_series_details(self,uid):
        repo=self.controller.repository;index=list(repo.series).index(uid)
        text=[f'Series UID: {uid}',f'Source: {repo.source_types[uid]}']
        text += [f'{key.replace("_"," ").title()}: {value}' for key,value in repo.info[uid].items()]
        try:
            frame=self.controller.imaging.frame(index,'axial',0)
            text.append(f'Matrix: {frame.image.shape[1]} × {frame.image.shape[0]} × {self.controller.imaging.count(index)}')
            text.append(f'In-plane spacing: {getattr(frame,"display_row_spacing",1):g} × {getattr(frame,"display_column_spacing",1):g} mm')
            if frame.dataset is not None:text.extend(['','DICOM metadata',str(frame.dataset)])
        except Exception as error:text.append(str(error))
        dialog=QDialog(self);dialog.setWindowTitle('Series Details');dialog.resize(720,580)
        layout=QVBoxLayout(dialog);edit=QPlainTextEdit('\n'.join(text));edit.setReadOnly(True);layout.addWidget(edit)
        close=QPushButton('Close');close.clicked.connect(dialog.accept);layout.addWidget(close);dialog.exec()

    def toggle_collage_mode(self,enabled):
        self.save_collage_splitter_sizes()
        count=int(self.viewport_layout_combo.currentData() or 2) if enabled else 1
        if not enabled:
            active=self.controller.active_cell_id()
            if active!=0:self.controller.swap(0,active)
            self.controller.navigation.select_cell(0)
        for widget in (self.viewport_layout_combo,self.viewport_crosshair_button,self.viewport_plane_locator_button):widget.setVisible(enabled)
        self.maximized_cell=None;self._build_layout(count);self.controller.set_layout(count)

    def collage_layout_combo_changed(self,*args):
        if self.viewport_collage_button.isChecked():self.toggle_collage_mode(True)

    def _build_layout(self,count):
        # Full apply_collage_layout splitter topology and equal initial sizes.
        for frame in self.viewport_frames:frame.setParent(self.collage_host);frame.hide()
        while self.collage_layout.count():
            item=self.collage_layout.takeAt(0)
            if item.widget() not in self.viewport_frames:item.widget().deleteLater()
        self.collage_splitters=[]
        def split(orientation,widgets):
            obj=QSplitter(orientation);obj.setChildrenCollapsible(False);obj.setHandleWidth(5)
            for item in widgets:obj.addWidget(item)
            obj.setSizes([600]*len(widgets));self.collage_splitters.append(obj)
            return obj
        f=self.viewport_frames
        if count==1:root=f[0]
        elif count==2:root=split(Qt.Orientation.Horizontal,f[:2])
        elif count==3:root=split(Qt.Orientation.Horizontal,[f[0],split(Qt.Orientation.Vertical,f[1:3])])
        else:root=split(Qt.Orientation.Vertical,[split(Qt.Orientation.Horizontal,f[:2]),split(Qt.Orientation.Horizontal,f[2:4])])
        self.collage_layout.addWidget(root,1)
        for frame in f[:count]:frame.show()
        self.restore_collage_splitter_sizes(count)

    def toggle_maximized(self,cell):
        if self.maximized_cell is not None:
            self.maximized_cell=None
            for frame in self.viewport_frames[:self.controller.visible_count]:frame.show()
        else:
            self.maximized_cell=cell
            for index,frame in enumerate(self.viewport_frames[:self.controller.visible_count]):frame.setVisible(index==cell)
        self.controller.select_cell(cell)

    def set_collage_crosshair_enabled(self,enabled):
        self.controller.crosshair_enabled=enabled;self.viewport_wl_button.setChecked(not enabled);self.controller.emit([])
    def set_collage_plane_locator_enabled(self,enabled):
        self.controller.locators_enabled=enabled;self.controller.emit([])

    def set_dark_ui_enabled(self,enabled):
        self.setStyleSheet(DARK_STYLE if enabled else LIGHT_STYLE)
        self.app_settings.setValue('appearance/dark_ui',enabled)
        self._set(self.dark_action,'setChecked',enabled)

    def keyPressEvent(self,event):
        key=event.key();cell=self.controller.active_cell_id()
        if key in (Qt.Key.Key_Up,Qt.Key.Key_Left,Qt.Key.Key_PageUp):self.safe(lambda:self.controller.scroll(cell,-1))
        elif key in (Qt.Key.Key_Down,Qt.Key.Key_Right,Qt.Key.Key_PageDown):self.safe(lambda:self.controller.scroll(cell,1))
        elif key==Qt.Key.Key_R:self.controller.reset_view(cell)
        elif key in (Qt.Key.Key_Plus,Qt.Key.Key_Equal):self.controller.zoom(cell,1)
        elif key==Qt.Key.Key_Minus:self.controller.zoom(cell,-1)
        else:super().keyPressEvent(event)

    def closeEvent(self,event):
        self.save_collage_workspace_state()
        self.app_settings.setValue('ui/main_workstation_splitter_state',self.main_workstation_splitter.saveState())
        self.app_settings.setValue('ui/collage/layout_count',self.viewport_layout_combo.currentData())
        self.app_settings.sync()
        super().closeEvent(event)
