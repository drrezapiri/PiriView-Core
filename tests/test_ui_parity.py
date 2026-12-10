"""Real Qt event integration with synthetic data, no patient files or dialogs."""
import json
import numpy as np
import pytest
from PySide6.QtCore import Qt,QPoint,QPointF,QSettings,QMimeData,QEvent
from PySide6.QtGui import QWheelEvent,QMouseEvent,QDropEvent
from PySide6.QtWidgets import QApplication,QComboBox,QDoubleSpinBox
from PySide6.QtTest import QTest
from piriview_core.ui.main_window import MainWindow
from piriview_core.ui.series_panel import SeriesListWidget
from piriview_core.imaging.loading import discover
from piriview_core.rendering.display import pet_colormap_rgb


@pytest.fixture
def window(qapp,image_case,tmp_path):
    settings=QSettings(str(tmp_path/'ui.ini'),QSettings.Format.IniFormat)
    w=MainWindow(settings);w.resize(1400,850);w.show();qapp.processEvents()
    candidate,errors=w.controller.repository.prepare(discover([image_case[2]]));assert not errors
    w.controller.commit_open(candidate,True)
    w.viewport_layout_combo.setCurrentIndex(w.viewport_layout_combo.findData(4));w.viewport_collage_button.setChecked(True)
    c=w.controller
    for cell,series in ((0,0),(1,0),(2,1),(3,2)):c.assign(cell,series)
    c.select_cell(0);qapp.processEvents()
    yield w
    w.close();qapp.processEvents()


def wheel(widget,delta,modifier=Qt.KeyboardModifier.NoModifier):
    event=QWheelEvent(QPointF(100,100),QPointF(widget.mapToGlobal(QPoint(100,100))),QPoint(),QPoint(0,delta),Qt.MouseButton.NoButton,modifier,Qt.ScrollPhase.NoScrollPhase,False)
    QApplication.sendEvent(widget,event)


def drag(widget,button,dx,dy):
    start=QPoint(100,100);end=start+QPoint(dx,dy)
    QTest.mousePress(widget,button,pos=start)
    move=QMouseEvent(QEvent.Type.MouseMove,QPointF(end),QPointF(widget.mapToGlobal(end)),Qt.MouseButton.NoButton,button,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget,move)
    QTest.mouseRelease(widget,button,pos=end)


def test_wheel_hover_sync_and_selected_only_control_zoom(window):
    c=window.controller
    wheel(window.viewports[1],-120)
    assert c.active_cell_id()==0
    assert [c.navigation.state(i).slice_index for i in range(4)]==[1,1,1,1]
    wheel(window.viewports[1],120,Qt.KeyboardModifier.ControlModifier)
    assert c.navigation.state(1).zoom==1
    wheel(window.viewports[0],120,Qt.KeyboardModifier.ControlModifier)
    assert c.navigation.state(0).zoom==pytest.approx(1.2)
    assert c.navigation.state(1).zoom==1


def test_window_level_pan_and_physical_mapping_are_cell_local(window):
    c=window.controller
    drag(window.viewports[1],Qt.MouseButton.LeftButton,20,10)
    assert c.active_cell_id()==1
    assert c.navigation.state(1).window_width==440
    assert c.navigation.state(1).window_center==20
    assert c.navigation.state(0).window_width==400
    drag(window.viewports[1],Qt.MouseButton.RightButton,23,-14)
    assert c.navigation.state(1).pan==(23,-14)
    assert c.navigation.state(0).pan==(0,0)
    sx,sy,*_=window.viewports[1].get_display_geometry()
    assert sy/sx==pytest.approx(2,rel=.02)
    point=QPointF(3,4);mapped=window.viewports[1].image_to_widget(point)
    back=window.viewports[1].widget_to_image(mapped)
    assert (back.x(),back.y())==pytest.approx((3,4))


def test_pet_drag_and_advanced_dialog_stays_on_origin_cell(window):
    c=window.controller;c.pet_range(3,0,10)
    drag(window.viewports[3],Qt.MouseButton.LeftButton,25,10)
    assert c.navigation.state(3).pet_max-c.navigation.state(3).pet_min==pytest.approx(11)
    assert c.navigation.state(0).window_width==400
    window.show_advanced_view_settings_dialog();dialog=window._advanced_view_settings_dialog
    assert dialog.isVisible()
    c.select_cell(0)
    dialog.findChild(QComboBox).setCurrentText('Magenta')
    assert c.navigation.context(3)['pet_colormap']=='Magenta'
    assert c.navigation.context(0)['pet_colormap']=='Hot'
    dialog.close()


def test_slider_orientation_and_keyboard(window):
    c=window.controller;c.select_cell(1)
    window.viewport_orientation_combo.setCurrentText('Coronal')
    assert c.navigation.state(1).orientation=='coronal'
    assert c.navigation.state(0).orientation=='axial'
    window.slice_slider.setValue(3)
    assert c.navigation.state(1).slice_index==3
    QTest.keyClick(window.viewports[1],Qt.Key.Key_Down)
    assert c.navigation.state(1).slice_index==4
    QTest.keyClick(window.viewports[1],Qt.Key.Key_Plus)
    assert c.navigation.state(1).zoom==pytest.approx(1.2)
    QTest.keyClick(window.viewports[1],Qt.Key.Key_R)
    assert c.navigation.state(1).zoom==1


def test_series_click_drop_remove_and_empty_cell_input(window):
    c=window.controller;c.select_cell(2)
    item=window.series_list.item(2)
    QTest.mouseClick(window.series_list.viewport(),Qt.MouseButton.LeftButton,pos=window.series_list.visualItemRect(item).center())
    assert c.navigation.state(2).series_index==2
    mime=QMimeData();mime.setData(SeriesListWidget.MIME_TYPE,b'1')
    event=QDropEvent(QPointF(50,50),Qt.DropAction.CopyAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    window.viewports[1].dropEvent(event)
    assert event.isAccepted() and c.navigation.state(1).series_index==1
    removed=c.repository.uid(2);c.remove_series(removed)
    assert window.viewports[2].pixmap is None and window.viewports[3].pixmap is None
    assert c.crosshair is None
    QTest.mouseClick(window.viewports[3],Qt.MouseButton.LeftButton)
    wheel(window.viewports[3],-120)
    assert not c.navigation.state(3).assigned
    assert not window.slice_slider.isEnabled()
    assert window.series_list.currentRow()==-1


def test_doubleclick_layout_and_single_mode_swap(window,qapp):
    c=window.controller
    QTest.mouseDClick(window.viewports[2],Qt.MouseButton.LeftButton,pos=QPoint(100,100));qapp.processEvents()
    assert window.maximized_cell==2 and window.viewport_frames[0].isHidden()
    QTest.mouseDClick(window.viewports[2],Qt.MouseButton.LeftButton,pos=QPoint(100,100));qapp.processEvents()
    assert window.maximized_cell is None and not window.viewport_frames[0].isHidden()
    c.select_cell(3);c.pet_range(3,2,7);c.zoom(3,1)
    window.viewport_collage_button.setChecked(False)
    assert c.visible_count==1 and c.active_cell_id()==0
    assert c.navigation.state(0).series_index==2
    assert c.navigation.state(0).pet_min==2 and c.navigation.state(0).zoom==pytest.approx(1.2)
    window.viewport_collage_button.setChecked(True)
    assert c.navigation.state(3).series_index==0
    for count in (2,3,4):
        window.viewport_layout_combo.setCurrentIndex(window.viewport_layout_combo.findData(count))
        assert c.visible_count==count


def test_crosshair_mouse_and_locator_do_not_change_assignment(window):
    c=window.controller;c.orientation(1,'coronal');c.orientation(2,'sagittal')
    assignments=[c.navigation.state(i).series_index for i in range(4)]
    window.viewport_crosshair_button.setChecked(True);window.viewport_plane_locator_button.setChecked(True)
    point=window.viewports[0].image_to_widget(QPointF(2,3)).toPoint()
    QTest.mouseClick(window.viewports[0],Qt.MouseButton.LeftButton,pos=point)
    assert c.crosshair is not None
    assert c.navigation.state(1).slice_index==3
    assert c.navigation.state(2).slice_index==2
    assert [c.navigation.state(i).series_index for i in range(4)]==assignments
    assert c.locator_line(1) is not None


def test_settings_restore_by_uid_and_empty_assignment(window,qapp):
    c=window.controller;c.orientation(1,'coronal');c.set_slice(1,3);c.zoom(1,1);c.clear_cell(2);c.select_cell(1)
    window.save_collage_workspace_state()
    saved=json.loads(window.app_settings.value('ui/collage/contexts'))
    assert saved[2] is None
    c.assign(1,2);c.assign(2,0)
    assert window.restore_collage_workspace_state()
    assert c.navigation.state(1).series_index==0
    assert c.navigation.state(1).orientation=='coronal' and c.navigation.state(1).slice_index==3
    assert c.navigation.state(1).zoom==pytest.approx(1.2)
    assert not c.navigation.state(2).assigned
    assert c.active_cell_id()==1


def test_unified_open_cancel_does_not_change_loaded_state(window,image_case,monkeypatch):
    before=window.controller.navigation.snapshot()
    monkeypatch.setattr(window,'choose_unified_open_mode',lambda:None)
    assert not window.open_unified_paths([image_case[2]])
    assert window.controller.navigation.snapshot()==before


def test_all_exposed_pet_maps_are_colored_except_grayscale():
    gray=np.array([[80,140,200]],dtype=np.uint8)
    for name in ('Hot','Rainbow','Viridis','Green','Magenta'):
        rgb=pet_colormap_rgb(gray,name)
        assert not np.array_equal(rgb[:,:,0],rgb[:,:,1]),name
    rgb=pet_colormap_rgb(gray,'Grayscale')
    np.testing.assert_array_equal(rgb[:,:,0],gray)
    np.testing.assert_array_equal(rgb[:,:,1],gray)
