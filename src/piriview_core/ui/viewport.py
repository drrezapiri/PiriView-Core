"""Full DicomImageWidget imaging-only adaptation with cell-local Nav2 state.

Physical fit and coordinate transforms follow Full; the native-render shortcut
that ignored zoom/pan is replaced by the same physical transform for every pane.
"""
import numpy as np
from .qt import *
from .series_panel import SeriesListWidget
from ..rendering.display import pet_colormap_rgb


class ViewportWidget(QWidget):
    maximized = Signal(int)
    hovered = Signal(str)
    failed = Signal(str)

    def __init__(self, cell_id, controller, parent=None):
        super().__init__(parent)
        self.cell_id = cell_id
        self.controller = controller
        self.pixmap = None
        self.frame = None
        self.error = ''
        self.spacing = (1.0, 1.0)
        self.drag_mode = None
        self.start_pos = self.last_pos = None
        self.start_width = self.start_level = 0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    @property
    def state(self):
        return self.controller.navigation.state(self.cell_id)

    def render(self):
        self.error = ''
        try:
            self.frame = self.controller.frame(self.cell_id)
            if self.frame is None:
                self.pixmap = None
            else:
                frame = self.frame
                state = self.state
                context = self.controller.navigation.context(self.cell_id)
                if self.controller.is_pet(self.cell_id):
                    gray = self.controller.imaging.axial.to_uint8(frame, display_min=state.pet_min, display_max=state.pet_max)
                    data = pet_colormap_rgb(gray, context.get('pet_colormap', 'Hot'))
                    form = QImage.Format.Format_RGB888
                else:
                    data = self.controller.imaging.axial.to_uint8(frame, window_center=state.window_center, window_width=state.window_width)
                    form = QImage.Format.Format_Grayscale8
                height, width = data.shape[:2]
                self.pixmap = QPixmap.fromImage(QImage(data.data, width, height, data.strides[0], form).copy())
                self.spacing = (getattr(frame, 'display_row_spacing', 1.0), getattr(frame, 'display_column_spacing', 1.0))
        except Exception as error:
            self.frame = self.pixmap = None
            self.error = str(error)
            self.failed.emit(self.error)
        self.update()

    def get_display_geometry(self):
        # Full DicomImageWidget.get_display_geometry, addressed to this cell.
        if self.pixmap is None:
            return None
        image_width, image_height = self.pixmap.width(), self.pixmap.height()
        if image_width <= 0 or image_height <= 0:
            return None
        vertical_spacing, horizontal_spacing = self.spacing
        vertical_spacing = max(float(vertical_spacing), 1e-6)
        horizontal_spacing = max(float(horizontal_spacing), 1e-6)
        physical_width, physical_height = image_width*horizontal_spacing, image_height*vertical_spacing
        fit_scale = min(self.width()/physical_width, self.height()/physical_height)
        scale = fit_scale*self.state.zoom
        target_width, target_height = max(1, round(physical_width*scale)), max(1, round(physical_height*scale))
        left = (self.width()-target_width)//2 + self.state.pan[0]
        top = (self.height()-target_height)//2 + self.state.pan[1]
        return target_width/image_width, target_height/image_height, target_width, target_height, left, top

    def widget_to_image(self, position):
        geometry = self.get_display_geometry()
        if geometry is None:
            return None
        sx, sy, width, height, left, top = geometry
        x, y = position.x()-left, position.y()-top
        if x < 0 or y < 0 or x >= width or y >= height:
            return None
        return QPointF(x/sx, y/sy)

    def image_to_widget(self, point):
        geometry = self.get_display_geometry()
        if geometry is None:
            return None
        sx, sy, _, _, left, top = geometry
        return QPointF(left+point.x()*sx, top+point.y()*sy)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self.pixmap is None:
            painter.setPen(Qt.GlobalColor.lightGray)
            painter.drawText(self.rect().adjusted(12,12,-12,-12), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             self.error or 'No image assigned\n\nSelect this viewport, then click a series\nor drag a series here.')
            return
        sx, sy, width, height, left, top = self.get_display_geometry()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(QRectF(left, top, width, height), self.pixmap, QRectF(self.pixmap.rect()))
        # Full cyan crosshair and amber locator painter colors/line widths.
        try:
            raw = self.controller.crosshair_pixel(self.cell_id)
            if raw is not None:
                point = self.image_to_widget(QPointF(*raw))
                x, y = point.x(), point.y()
                painter.setPen(QPen(QColor(40,210,255,225), 1.0))
                for a,b in ((QPointF(0,y),QPointF(max(0,x-7),y)),(QPointF(min(self.width(),x+7),y),QPointF(self.width(),y)),
                            (QPointF(x,0),QPointF(x,max(0,y-7))),(QPointF(x,min(self.height(),y+7)),QPointF(x,self.height()))):
                    painter.drawLine(a,b)
                painter.drawEllipse(point,3,3)
            line = self.controller.locator_line(self.cell_id)
            if line is not None:
                first, second = self.image_to_widget(QPointF(*line[:2])), self.image_to_widget(QPointF(*line[2:]))
                painter.setPen(QPen(QColor(0,0,0,210),3.2)); painter.drawLine(first,second)
                painter.setPen(QPen(QColor(255,190,55,245),1.35)); painter.drawLine(first,second)
        except (ValueError, RuntimeError, IndexError):
            pass
        self._paint_information(painter)

    def _paint_information(self, painter):
        # Full render_inactive_collage_snapshot_v333_original corner placement,
        # now used consistently for active and inactive Nav2 cells.
        repo = self.controller.repository
        info = repo.info[repo.uid(self.state.series_index)]
        patient_name = info.get('patient_name', '—').replace('^', ' ')
        patient_id = info.get('patient_id', '—')
        description = info.get('description', '')
        count = self.controller.count(self.cell_id)
        lines = [f'{self.state.slice_index+1} / {max(1, count)}']
        ds = self.frame.dataset
        try:
            thickness = abs(float(getattr(ds, 'SliceThickness')))
            if np.isfinite(thickness) and thickness > 0:
                lines.append(f'Thickness {thickness:.2f} mm')
        except (ValueError, TypeError, AttributeError):
            pass
        try:
            planes = self.controller.imaging.planes(self.state.series_index, self.state.orientation)
            if len(planes) > 1:
                step = abs(float(np.dot(np.array(planes[1].patient_point)-planes[0].patient_point, planes[0].normal)))
                lines.append(f'Spacing {step:.2f} mm')
        except (ValueError, RuntimeError, IndexError):
            pass
        display = f'{self.state.pet_min:.3g} – {self.state.pet_max:.3g}' if self.controller.is_pet(self.cell_id) else f'WL {self.state.window_center:.0f} / WW {self.state.window_width:.0f}'
        painter.setPen(QColor(235,240,246))
        font = painter.font(); font.setPointSize(8); painter.setFont(font)
        margin, width, height = 8, self.width(), self.height()
        painter.drawText(QRect(margin,margin,max(1,width//2-margin),42), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, f'{patient_name}\nID {patient_id}')
        painter.drawText(QRect(width//2,margin,max(1,width//2-margin),64), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, '\n'.join(lines))
        painter.drawText(QRect(margin,height-30,max(1,width//2),22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, f'{description}  •  {self.state.orientation.capitalize()}')
        painter.drawText(QRect(width//2,height-30,max(1,width//2-margin),22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, display)

    def mousePressEvent(self, event):
        self.setFocus()
        self.controller.select_cell(self.cell_id)
        if not self.state.assigned:
            return
        self.start_pos = self.last_pos = event.position()
        if event.button() == Qt.MouseButton.LeftButton:
            if self.controller.crosshair_enabled:
                self.drag_mode = 'crosshair'
                self._crosshair(event.position())
            else:
                self.drag_mode = 'wl'
                if self.controller.is_pet(self.cell_id):
                    self.start_width = self.state.pet_max-self.state.pet_min
                    self.start_level = (self.state.pet_max+self.state.pet_min)/2
                else:
                    self.start_width, self.start_level = self.state.window_width, self.state.window_center
        elif event.button() in (Qt.MouseButton.RightButton,Qt.MouseButton.MiddleButton):
            self.drag_mode = 'pan'
        event.accept()

    def _crosshair(self, position):
        point = self.widget_to_image(position)
        if point is not None:
            try:
                self.controller.place_crosshair(self.cell_id,point.x(),point.y())
            except Exception as error:
                self.failed.emit(str(error))

    def mouseMoveEvent(self, event):
        position = event.position()
        if self.drag_mode and event.buttons():
            if self.drag_mode == 'wl':
                dx,dy = position.x()-self.start_pos.x(), position.y()-self.start_pos.y()
                sensitivity = max(abs(self.start_width)/250.0,0.01) if self.controller.is_pet(self.cell_id) else 2.0
                self.controller.window_level(self.cell_id,self.start_width+dx*sensitivity,self.start_level-dy*sensitivity)
            elif self.drag_mode == 'pan':
                delta = position-self.last_pos
                self.controller.pan(self.cell_id,int(delta.x()),int(delta.y()))
            else:
                self._crosshair(position)
            self.last_pos=position
        point = self.widget_to_image(position)
        if point is not None and self.frame is not None:
            x,y=int(point.x()),int(point.y())
            text=f'Pixel ({x}, {y})  Value {self.frame.image[y,x]:.3g}'
            try:
                p=self.controller.pixel_patient(self.cell_id,point.x(),point.y())
                if p is not None:text+='   LPS (mm): '+', '.join(f'{v:.2f}' for v in p)
            except Exception:pass
            self.hovered.emit(text)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.drag_mode == 'crosshair':self._crosshair(event.position())
        self.drag_mode=None
        event.accept()

    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if self.controller.active_cell_id()==self.cell_id:self.controller.zoom(self.cell_id,1 if delta>0 else -1)
            else:
                try:self.controller.scroll(self.cell_id,-1 if delta>0 else 1)
                except Exception as error:self.failed.emit(str(error))
        event.accept()

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            if self.controller.visible_count>1:self.maximized.emit(self.cell_id)
            else:self.controller.reset_view(self.cell_id)
        event.accept()

    def dragEnterEvent(self,event):
        if event.mimeData().hasFormat(SeriesListWidget.MIME_TYPE):event.acceptProposedAction()

    def dragMoveEvent(self,event):
        if event.mimeData().hasFormat(SeriesListWidget.MIME_TYPE):event.acceptProposedAction()

    def dropEvent(self,event):
        try:
            index=int(bytes(event.mimeData().data(SeriesListWidget.MIME_TYPE)).decode('ascii'))
            self.controller.assign(self.cell_id,index)
            event.acceptProposedAction()
        except Exception as error:self.failed.emit(str(error))
