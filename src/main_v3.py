# -*- coding: utf-8 -*-
"""
Reproductor de video para configuración de líneas y movimientos.
"""

import sys
import os
import json

from PyQt5.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox
from PyQt5.QtGui import QImage, QPixmap, QPainter, QPen
from PyQt5.QtCore import Qt, QPointF, QModelIndex
import cv2
import numpy as np

from ui.ui3 import Ui_MainWindow
from tools.video_player import VideoPlayer, CountingLine
from tools.models import countingLinesTableModel, movementsTableModel, ComboBoxDelegate


class VideoConfigApp(QMainWindow):

    def __init__(self, cfg: dict = {}):
        super(VideoConfigApp, self).__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        self.video_path = cfg.get('video', {}).get('path', None)
        self.selected_point = None
        self.counting_lines = []
        self.movements = []

        # Cargar líneas de conteo desde configuración
        for line in cfg.get('counting_lines', []):
            self.counting_lines.append(CountingLine(
                line['id'],
                line['access'],
                line['name'],
                QPointF(float(line['start'][0]), float(line['start'][1])),
                QPointF(float(line['end'][0]), float(line['end'][1]))
            ))

        # Cargar movimientos desde configuración
        self.movements = cfg.get('movements', [])
        for m in self.movements:
            if 'mode' not in m:
                m['mode'] = 'Vehicular'

        self.line_pen = QPen(Qt.green, 4)
        self.text_pen = QPen(Qt.black, 2)

        # Conectar acciones del menú
        self.ui.actionLoadVideo.triggered.connect(self.load_video)
        self.ui.actionSaveSettings.triggered.connect(self.save_settings)
        self.ui.actionLoadSettings.triggered.connect(self.load_settings)

        # Conectar botones
        self.ui.addCountingLineButton.clicked.connect(self.add_counting_line)
        self.ui.removeCountingLineButton.clicked.connect(self.remove_counting_line)
        self.ui.addMovementButton.clicked.connect(self.add_movement)
        self.ui.removeMovementButton.clicked.connect(self.remove_movement)
        self.ui.playButton.clicked.connect(self.toggle_play)
        self.ui.previousFrameButton.clicked.connect(self.previous_frame)
        self.ui.nextFrameButton.clicked.connect(self.next_frame)

        # Ocultar botón de reporte
        self.ui.reportButton.setVisible(False)

        # Eventos de mouse
        self.ui.videoLabel.mousePressEvent = self.videoPressEvent
        self.ui.videoLabel.mouseMoveEvent = self.videoMoveEvent
        self.ui.videoLabel.mouseReleaseEvent = self.videoReleaseEvent

        # Modelos de tablas
        self.countingLinesModel = countingLinesTableModel()
        self.ui.countingLinesTableView.setModel(self.countingLinesModel)

        self.movementsModel = movementsTableModel()
        self.ui.movementsTableView.setModel(self.movementsModel)

        self.accessDelegate = ComboBoxDelegate(['N', 'S', 'E', 'O', 'NE', 'NO', 'SE', 'SO'])
        self.ui.countingLinesTableView.setItemDelegateForColumn(1, self.accessDelegate)

        # Estado de botones
        self.ui.removeCountingLineButton.setEnabled(len(self.counting_lines) > 0)
        self.ui.addMovementButton.setEnabled(len(self.counting_lines) > 0)
        self.ui.removeMovementButton.setEnabled(len(self.movements) > 0)

        self.countingLinesModel.lines = self.counting_lines
        self.countingLinesModel.layoutChanged.emit()

        # Delegados para movimientos
        self._update_movement_delegates()

        self.modeDelegate = ComboBoxDelegate(['Vehicular', 'Peatonal'])
        self.ui.movementsTableView.setItemDelegateForColumn(3, self.modeDelegate)

        self.movementsModel.movements = self.movements
        self.movementsModel.layoutChanged.emit()

        # Reproductor de video
        self.video_player = None
        if self.video_path and os.path.exists(self.video_path):
            self._init_video_player()

    def _update_movement_delegates(self):
        delegate_list = [cl.id for cl in self.counting_lines]
        # Guardar referencia para evitar que Qt destruya los delegados
        self.countingLineDelegateCol1 = ComboBoxDelegate(delegate_list)
        self.countingLineDelegateCol2 = ComboBoxDelegate(delegate_list)
        self.ui.movementsTableView.setItemDelegateForColumn(1, self.countingLineDelegateCol1)
        self.ui.movementsTableView.setItemDelegateForColumn(2, self.countingLineDelegateCol2)

    def _init_video_player(self):
        try:
            self.video_player = VideoPlayer(self.video_path, self.display_frame)
            self.video_player.draw_frame(0)
            self.ui.progressBar.setRange(0, max(1, self.video_player.total_frames))
            self.ui.progressBar.setValue(0)
            self.ui.progressBar.setFormat("%p% (%v/%m frames)")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo cargar el video: {e}")
            self.video_player = None

    def _get_project_root(self) -> str:
        return os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))

    def _to_relative_path(self, path: str) -> str:
        if not path:
            return path
        try:
            return os.path.relpath(path, self._get_project_root())
        except ValueError:
            return path

    def _to_absolute_path(self, path: str) -> str:
        if not path or os.path.isabs(path):
            return path
        return os.path.normpath(os.path.join(self._get_project_root(), path))

    def load_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar video", "",
            "Archivos de video (*.mp4 *.avi *.mov *.dav)"
        )
        if path:
            self.video_path = path
            self._init_video_player()

    def save_settings(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Guardar configuración', '', 'JSON (*.json)')
        if not path:
            return
        if not path.endswith('.json'):
            path += '.json'

        cfg = {}
        if self.video_player:
            cap = self.video_player.cap
            cfg['video'] = {
                'path': self._to_relative_path(self.video_path) if self.video_path else None,
                'fps': cap.get(cv2.CAP_PROP_FPS) if cap else None,
                'width': cap.get(cv2.CAP_PROP_FRAME_WIDTH) if cap else None,
                'height': cap.get(cv2.CAP_PROP_FRAME_HEIGHT) if cap else None,
            }

        cfg['counting_lines'] = [{
            'id': cl.id,
            'start': [cl.start.x(), cl.start.y()],
            'end': [cl.end.x(), cl.end.y()],
            'access': cl.access,
            'name': cl.name,
        } for cl in self.counting_lines]

        cfg['movements'] = list(self.movements)

        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, 'Guardado', 'Configuración guardada correctamente.')
        except Exception as e:
            QMessageBox.critical(self, 'Error', f'No se pudo guardar: {e}')

    def load_settings(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Cargar Configuración', '', 'JSON (*.json)')
        if path:
            with open(path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)

            video_path = cfg.get('video', {}).get('path', None)
            if video_path:
                cfg['video']['path'] = self._to_absolute_path(video_path)

            new_app = VideoConfigApp(cfg)
            self.close()
            new_app.show()

    def add_counting_line(self):
        print("[DEBUG] add_counting_line presionado")
        line_id = "L" + str(len(self.counting_lines) + 1)
        name = f"Línea de conteo {len(self.counting_lines) + 1}"
        new_line = CountingLine(line_id, 'N', name, QPointF(50, 50), QPointF(200, 200))

        self.countingLinesModel.beginInsertRows(QModelIndex(), len(self.counting_lines), len(self.counting_lines))
        self.counting_lines.append(new_line)
        self.countingLinesModel.endInsertRows()

        self._update_movement_delegates()
        self.ui.removeCountingLineButton.setEnabled(True)
        self.ui.addMovementButton.setEnabled(True)
        self.redraw_current_frame()

    def remove_counting_line(self):
        print("[DEBUG] remove_counting_line presionado")
        indexes = self.ui.countingLinesTableView.selectionModel().selectedIndexes()
        if not indexes:
            return

        line_id = self.ui.countingLinesTableView.model().data(indexes[0], Qt.DisplayRole)

        self.countingLinesModel.beginResetModel()
        self.counting_lines[:] = [l for l in self.counting_lines if l.id != line_id]
        self.countingLinesModel.endResetModel()

        self.movementsModel.beginResetModel()
        self.movements[:] = [m for m in self.movements if m['o'] != line_id and m['d'] != line_id]
        self.movementsModel.endResetModel()

        self._update_movement_delegates()

        self.ui.removeCountingLineButton.setEnabled(len(self.counting_lines) > 0)
        self.ui.addMovementButton.setEnabled(len(self.counting_lines) > 0)
        self.ui.removeMovementButton.setEnabled(len(self.movements) > 0)
        self.redraw_current_frame()

    def add_movement(self):
        print("[DEBUG] add_movement presionado")
        if not self.counting_lines:
            print("[DEBUG] No hay counting_lines, retornando")
            return

        print("[DEBUG] Creando movement_id")
        movement_id = "M" + str(len(self.movements) + 1)
        print("[DEBUG] Agregando movimiento a la lista")
        self.movements.append({
            "id": movement_id,
            "o": self.counting_lines[0].id,
            "d": self.counting_lines[0].id,
            "mode": "Vehicular"
        })
        print("[DEBUG] Actualizando modelo")
        self.movementsModel.movements = self.movements
        print("[DEBUG] Emitiendo layoutChanged")
        self.movementsModel.layoutChanged.emit()
        print("[DEBUG] Habilitando botón remove")
        self.ui.removeMovementButton.setEnabled(True)
        print("[DEBUG] add_movement completado")

    def remove_movement(self):
        print("[DEBUG] remove_movement presionado")
        indexes = self.ui.movementsTableView.selectionModel().selectedIndexes()
        if not indexes:
            return

        rows = sorted(set(idx.row() for idx in indexes), reverse=True)
        for row in rows:
            self.movementsModel.beginRemoveRows(QModelIndex(), row, row)
            self.movements.pop(row)
            self.movementsModel.endRemoveRows()

        self.ui.removeMovementButton.setEnabled(len(self.movements) > 0)

    def toggle_play(self):
        print("[DEBUG] toggle_play presionado")
        if not self.video_player:
            return
        if self.video_player.video_playing:
            self.video_player.pause()
            self.ui.playButton.setText("⏵")
        else:
            self.video_player.play()
            self.ui.playButton.setText("⏸")

    def previous_frame(self):
        print("[DEBUG] previous_frame presionado")
        if not self.video_player:
            return
        self.video_player.frame_number -= int(self.ui.frameRateInput.text())
        self.redraw_current_frame()

    def next_frame(self):
        print("[DEBUG] next_frame presionado")
        if not self.video_player:
            return
        self.video_player.frame_number += int(self.ui.frameRateInput.text())
        self.redraw_current_frame()

    def videoPressEvent(self, event):
        if not self.video_player:
            return
        try:
            pixmap = self.ui.videoLabel.pixmap()
            if not pixmap:
                return
            displayed_size = pixmap.size()
            x_scale = displayed_size.width() / self.video_player.original_size[0]
            y_scale = displayed_size.height() / self.video_player.original_size[1]

            if event.button() == Qt.LeftButton:
                for cl in self.counting_lines:
                    scaled_start = QPointF(cl.start.x() * x_scale, cl.start.y() * y_scale)
                    scaled_end = QPointF(cl.end.x() * x_scale, cl.end.y() * y_scale)

                    if (scaled_start - QPointF(event.x(), event.y())).manhattanLength() < 10:
                        self.selected_point = cl.start
                        cl.selected = True
                        break
                    elif (scaled_end - QPointF(event.x(), event.y())).manhattanLength() < 10:
                        self.selected_point = cl.end
                        cl.selected = True
                        break
        except AttributeError:
            pass

    def videoMoveEvent(self, event):
        if self.selected_point and self.video_player:
            pixmap = self.ui.videoLabel.pixmap()
            if not pixmap:
                return
            displayed_size = pixmap.size()
            x_scale = displayed_size.width() / self.video_player.original_size[0]
            y_scale = displayed_size.height() / self.video_player.original_size[1]
            self.selected_point.setX(event.x() / x_scale)
            self.selected_point.setY(event.y() / y_scale)
            self.redraw_current_frame()

    def videoReleaseEvent(self, event):
        self.selected_point = None
        for cl in self.counting_lines:
            cl.selected = False

    def display_frame(self, frame):
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            return

        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame_rgb.shape
        q_image = QImage(frame_rgb.data, w, h, ch * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(q_image)

        scaled_pixmap = pixmap.scaled(
            self.ui.videoLabel.width(),
            self.ui.videoLabel.height(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        displayed_size = scaled_pixmap.size()
        self.ui.videoLabel.setFixedSize(displayed_size)

        orig_w = max(1, self.video_player.original_size[0])
        orig_h = max(1, self.video_player.original_size[1])
        x_scale = displayed_size.width() / orig_w
        y_scale = displayed_size.height() / orig_h

        if self.counting_lines:
            painter = QPainter(scaled_pixmap)
            painter.setRenderHint(QPainter.Antialiasing, True)

            for cl in self.counting_lines:
                start = QPointF(cl.start.x() * x_scale, cl.start.y() * y_scale)
                end = QPointF(cl.end.x() * x_scale, cl.end.y() * y_scale)

                painter.setPen(self.line_pen)
                painter.drawLine(start, end)
                painter.fillRect(int(start.x()) - 4, int(start.y()) - 4, 9, 9, Qt.black)
                painter.fillRect(int(end.x()) - 4, int(end.y()) - 4, 9, 9, Qt.black)
                painter.setPen(self.text_pen)
                painter.drawText(QPointF(start.x() - 15, start.y() - 15), cl.id)
                painter.drawText(QPointF(end.x() + 15, end.y() + 15), cl.id)

            painter.end()

        current_frame = min(self.video_player.frame_number, self.video_player.total_frames)
        if self.ui.progressBar.maximum() != self.video_player.total_frames:
            self.ui.progressBar.setRange(0, max(1, self.video_player.total_frames))
        self.ui.progressBar.setValue(current_frame)
        self.ui.videoLabel.setPixmap(scaled_pixmap)

    def redraw_current_frame(self):
        if not self.video_player or not self.video_player.is_valid():
            return
        frame = self.video_player.draw_frame(self.video_player.frame_number)
        if frame is not None:
            self.display_frame(frame)

    def closeEvent(self, event):
        if self.video_player:
            self.video_player.release()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    main_window = VideoConfigApp()
    main_window.show()
    sys.exit(app.exec_())
