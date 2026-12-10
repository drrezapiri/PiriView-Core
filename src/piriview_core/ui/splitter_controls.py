"""Full v360 splitter collapse controls, unchanged callbacks and behavior."""
from .qt import *

class SplitterControls:
    def _install_main_workstation_side_toggle_buttons(self):
        """Install persistent collapse/expand buttons in the two splitter handles."""
        splitter = getattr(self, 'main_workstation_splitter', None)
        if splitter is None:
            return
        specifications = ((1, 0, 'series_panel_toggle_button', 'SeriesPanelToggleButton', 'Collapse or expand the Series panel'), (2, 2, 'tools_panel_toggle_button', 'ToolsPanelToggleButton', 'Collapse or expand the Tools panel'))
        for handle_index, panel_index, attribute_name, object_name, tooltip in specifications:
            if getattr(self, attribute_name, None) is not None:
                continue
            try:
                handle = splitter.handle(handle_index)
            except Exception:
                handle = None
            if handle is None:
                continue
            button = QToolButton(handle)
            button.setObjectName(object_name)
            button.setAutoRaise(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setFixedSize(20, 44)
            button.setToolTip(tooltip)
            button.clicked.connect(lambda checked=False, index=panel_index: self._toggle_main_workstation_side_panel(index))
            handle_layout = handle.layout()
            if handle_layout is None:
                handle_layout = QVBoxLayout(handle)
                handle_layout.setContentsMargins(1, 1, 1, 1)
                handle_layout.setSpacing(0)
                handle_layout.addStretch(1)
                handle_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)
                handle_layout.addStretch(1)
            else:
                handle_layout.addWidget(button)
            setattr(self, attribute_name, button)
        self._update_main_workstation_side_toggle_buttons()

    def _toggle_main_workstation_side_panel(self, panel_index):
        """Collapse or restore one side pane without imposing a minimum width."""
        splitter = getattr(self, 'main_workstation_splitter', None)
        if splitter is None:
            return
        sizes = list(splitter.sizes())
        if len(sizes) < 3 or panel_index not in (0, 2):
            return
        current_width = int(sizes[panel_index])
        if panel_index == 0:
            memory_attribute = '_main_splitter_last_series_width'
            default_width = 200
        else:
            memory_attribute = '_main_splitter_last_tools_width'
            default_width = 320
        if current_width > 0:
            setattr(self, memory_attribute, current_width)
            sizes[panel_index] = 0
        else:
            restore_width = int(getattr(self, memory_attribute, default_width) or default_width)
            sizes[panel_index] = max(1, restore_width)
        splitter.setSizes(sizes)
        self.save_main_workstation_splitter_state()
        QTimer.singleShot(0, self._update_main_workstation_side_toggle_buttons)

    def _update_main_workstation_side_toggle_buttons(self, *args):
        splitter = getattr(self, 'main_workstation_splitter', None)
        if splitter is None:
            return
        sizes = list(splitter.sizes())
        if len(sizes) < 3:
            return
        if int(sizes[0]) > 0:
            self._main_splitter_last_series_width = int(sizes[0])
        if int(sizes[2]) > 0:
            self._main_splitter_last_tools_width = int(sizes[2])
        series_button = getattr(self, 'series_panel_toggle_button', None)
        if series_button is not None:
            series_expanded = int(sizes[0]) > 0
            series_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowLeft if series_expanded else QStyle.StandardPixmap.SP_ArrowRight))
            series_button.setToolTip('Collapse Series panel' if series_expanded else 'Expand Series panel')
        tools_button = getattr(self, 'tools_panel_toggle_button', None)
        if tools_button is not None:
            tools_expanded = int(sizes[2]) > 0
            tools_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowRight if tools_expanded else QStyle.StandardPixmap.SP_ArrowLeft))
            tools_button.setToolTip('Collapse Tools panel' if tools_expanded else 'Expand Tools panel')

    def save_main_workstation_splitter_state(self, *args):
        """Persist the three-pane layout whenever a splitter handle moves."""
        splitter = getattr(self, 'main_workstation_splitter', None)
        settings = getattr(self, 'app_settings', None)
        if splitter is None or settings is None:
            return
        try:
            settings.setValue('ui/main_workstation_splitter_state', splitter.saveState())
            settings.sync()
        except Exception:
            pass

