from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget


@dataclass(frozen=True)
class CaptureResult:
    path: Path
    rect: QRect


class ScreenCaptureOverlay(QWidget):
    captured = Signal(object)  # CaptureResult
    cancelled = Signal()

    def __init__(self, save_dir: Path) -> None:
        super().__init__(None)
        self.save_dir = save_dir
        self.save_dir.mkdir(parents=True, exist_ok=True)

        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._bg: Optional[QPixmap] = None
        self._stage = 0  # 0 = aguardando 1o clique, 1 = aguardando 2o clique

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowState(Qt.WindowState.WindowFullScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def prepare_background(self) -> None:
        """
        Em Windows, overlays transparentes podem ficar escuros/pretos.
        Para garantir visibilidade, desenhamos um screenshot congelado como fundo.
        """
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self._bg = None
            return
        self._bg = screen.grabWindow(0)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.close()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()

        if self._stage == 0:
            self._origin = pos
            self._current = pos
            self._stage = 1
            self.update()
            return

        if self._stage == 1 and self._origin is not None:
            self._current = pos
            self._finalize_capture()
            return

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._origin is None or self._stage != 1:
            return
        self._current = event.position().toPoint()
        self.update()

    def _finalize_capture(self) -> None:
        if self._origin is None or self._current is None:
            self.cancelled.emit()
            self.close()
            return

        rect = QRect(self._origin, self._current).normalized()
        if rect.width() < 5 or rect.height() < 5:
            self.cancelled.emit()
            self.close()
            return

        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.cancelled.emit()
            self.close()
            return

        # Hide overlay before capture to avoid capturing itself
        self.hide()
        QGuiApplication.processEvents()

        pix = screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = self.save_dir / f"capture_{ts}.png"
        pix.save(str(out), "PNG")

        self.captured.emit(CaptureResult(path=out, rect=rect))
        self.close()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._bg is not None:
            painter.drawPixmap(self.rect(), self._bg)
        else:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 0))

        if self._origin is None or self._current is None or self._stage != 1:
            return

        rect = QRect(self._origin, self._current).normalized()
        # Destacar selecao (leve brilho) sem impedir visibilidade
        painter.fillRect(rect, QColor(0, 153, 255, 35))

        # Border
        pen = QPen(QColor(0, 153, 255, 220))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(rect)

