from __future__ import annotations

import threading
import ctypes
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QPlainTextEdit,
    QLabel,
    QHBoxLayout,
    QVBoxLayout,
    QSplitter,
    QMessageBox,
)

from core.task_store import TaskRecord, load_tasks
from core.task_store import save_tasks, delete_task_by_name
from core.worker import AutomationWorker
from ui.screen_capture import ScreenCaptureOverlay
from ui.steps_help_dialog import StepsHelpDialog
from ui.ai_task_guide_dialog import AiTaskGuideDialog
from ui.schedule_task_dialog import ScheduleTaskDialog
from ui.task_editor_dialog import TaskEditorDialog


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Automation Hub (MVP)")
        self.resize(1100, 700)

        self.app_root = Path(__file__).resolve().parents[1]
        self.tasks_json = self.app_root / "tasks" / "tarefas.json"
        self.assets_dir = self.app_root / "assets"

        self.tasks: List[TaskRecord] = []
        self.task_by_name: Dict[str, TaskRecord] = {}

        self.worker: Optional[AutomationWorker] = None
        self._capture_overlay: Optional[ScreenCaptureOverlay] = None

        self._build_ui()
        self.refresh_tasks()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout()
        left.setLayout(left_layout)

        self.task_list = QListWidget()
        left_layout.addWidget(self.task_list)

        btn_row = QWidget()
        btn_layout = QVBoxLayout()
        btn_row.setLayout(btn_layout)

        btn_row_top = QWidget()
        btn_row_top_layout = QHBoxLayout()
        btn_row_top.setLayout(btn_row_top_layout)

        btn_row_bottom = QWidget()
        btn_row_bottom_layout = QHBoxLayout()
        btn_row_bottom.setLayout(btn_row_bottom_layout)

        self.btn_execute = QPushButton("Executar")
        self.btn_new = QPushButton("Novo")
        self.btn_edit = QPushButton("Editar")
        self.btn_delete = QPushButton("Excluir")
        self.btn_capture = QPushButton("Capturar imagem")
        self.btn_capture_coord = QPushButton("Capturar coordenada")
        self.btn_steps_help = QPushButton("Guia de passos")
        self.btn_ai_guide = QPushButton("Roteiro para IA")
        self.btn_reload = QPushButton("Recarregar")
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_schedule = QPushButton("Agendar no Windows")

        self.btn_ai_guide.setToolTip(
            "Abre o roteiro (docs/roteiro_ia_tarefas.md) para pedir a uma IA que gere JSON de tarefa completo."
        )

        self.btn_cancel.setEnabled(False)

        btn_row_top_layout.addWidget(self.btn_execute)
        btn_row_top_layout.addWidget(self.btn_new)
        btn_row_top_layout.addWidget(self.btn_edit)
        btn_row_top_layout.addWidget(self.btn_schedule)
        btn_row_top_layout.addWidget(self.btn_delete)
        btn_row_top_layout.addWidget(self.btn_cancel)

        btn_row_bottom_layout.addWidget(self.btn_capture)
        btn_row_bottom_layout.addWidget(self.btn_capture_coord)
        btn_row_bottom_layout.addWidget(self.btn_steps_help)
        btn_row_bottom_layout.addWidget(self.btn_ai_guide)
        btn_row_bottom_layout.addWidget(self.btn_reload)

        btn_layout.addWidget(btn_row_top)
        btn_layout.addWidget(btn_row_bottom)

        left_layout.addWidget(btn_row)

        self.status_label = QLabel("Pronto.")
        left_layout.addWidget(self.status_label)

        logs = QWidget()
        logs_layout = QVBoxLayout()
        logs.setLayout(logs_layout)

        logs_title = QLabel("Logs")
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        logs.setMinimumWidth(420)
        logs_layout.addWidget(logs_title)
        logs_layout.addWidget(self.logs)

        splitter.addWidget(left)
        splitter.addWidget(logs)
        splitter.setChildrenCollapsible(False)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([520, 580])

        outer = QHBoxLayout()
        outer.addWidget(splitter)
        central.setLayout(outer)

        self.btn_execute.clicked.connect(self.on_execute)
        self.btn_new.clicked.connect(self.on_new_task)
        self.btn_edit.clicked.connect(self.on_edit)
        self.btn_schedule.clicked.connect(self.on_schedule_windows)
        self.btn_delete.clicked.connect(self.on_delete_task)
        self.btn_capture.clicked.connect(self.on_capture_image)
        self.btn_capture_coord.clicked.connect(self.on_capture_coordinate)
        self.btn_steps_help.clicked.connect(self.on_steps_help)
        self.btn_ai_guide.clicked.connect(self.on_ai_task_guide)
        self.btn_reload.clicked.connect(self.refresh_tasks)
        self.btn_cancel.clicked.connect(self.on_cancel)

    def refresh_tasks(self) -> None:
        try:
            tasks, _meta = load_tasks(self.tasks_json)
        except Exception as e:
            QMessageBox.critical(self, "Erro ao carregar tarefas", str(e))
            return

        self.tasks = tasks
        self.task_by_name = {t.name: t for t in tasks}
        self.task_list.clear()
        for t in tasks:
            self.task_list.addItem(QListWidgetItem(t.name))
        self.logs.clear()
        self.status_label.setText(f"{len(tasks)} tarefas carregadas. Pronto.")

    def _selected_task(self) -> Optional[TaskRecord]:
        item = self.task_list.currentItem()
        if item is None:
            return None
        name = item.text()
        return self.task_by_name.get(name)

    def append_log(self, msg: str) -> None:
        self.logs.appendPlainText(msg)

    def set_running(self, running: bool) -> None:
        self.btn_execute.setEnabled(not running)
        self.btn_new.setEnabled(not running)
        self.btn_edit.setEnabled(not running)
        self.btn_delete.setEnabled(not running)
        self.btn_capture.setEnabled(not running)
        self.btn_capture_coord.setEnabled(not running)
        self.btn_steps_help.setEnabled(not running)
        self.btn_ai_guide.setEnabled(not running)
        self.btn_reload.setEnabled(not running)
        self.btn_schedule.setEnabled(not running)
        self.btn_cancel.setEnabled(running)

    def on_execute(self) -> None:
        task = self._selected_task()
        if task is None:
            QMessageBox.information(self, "Selecione uma tarefa", "Escolha uma tarefa na lista para executar.")
            return

        if self.worker is not None:
            # Shouldn't happen, but avoid starting multiple runs.
            return

        self.set_running(True)
        self.logs.clear()
        self.status_label.setText(f"Executando: {task.name}")

        self.worker = AutomationWorker(assets_dir=str(self.assets_dir), task=task)
        self.worker.log_signal.connect(self.append_log)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.error_signal.connect(self.on_error)
        self.worker.start()

    def on_edit(self) -> None:
        task = self._selected_task()
        if task is None:
            QMessageBox.information(self, "Selecione uma tarefa", "Escolha uma tarefa para editar.")
            return
        selected_name = task.name
        dialog = TaskEditorDialog(json_path=self.tasks_json, task=task, parent=self)
        dialog.exec()
        self.refresh_tasks()
        self._select_task_by_name(selected_name)

    def on_new_task(self) -> None:
        dialog = TaskEditorDialog(json_path=self.tasks_json, task=None, parent=self)
        if dialog.exec():
            self.refresh_tasks()

    def on_schedule_windows(self) -> None:
        task = self._selected_task()
        if task is None:
            QMessageBox.information(
                self,
                "Selecione uma tarefa",
                "Escolha uma tarefa na lista para criar o agendamento no Windows.",
            )
            return
        dialog = ScheduleTaskDialog(app_root=self.app_root, task_name=task.name, parent=self)
        dialog.exec()

    def on_delete_task(self) -> None:
        task = self._selected_task()
        if task is None:
            QMessageBox.information(self, "Selecione uma tarefa", "Escolha uma tarefa para excluir.")
            return

        confirm = QMessageBox.question(
            self,
            "Confirmar exclusao",
            f"Excluir a tarefa '{task.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        tasks = delete_task_by_name(self.tasks, task.name)
        save_tasks(self.tasks_json, tasks)
        self.refresh_tasks()

    def _select_task_by_name(self, name: str) -> None:
        for i in range(self.task_list.count()):
            item = self.task_list.item(i)
            if item and item.text() == name:
                self.task_list.setCurrentRow(i)
                return

    def on_cancel(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.status_label.setText("Cancelando...")

    def on_capture_image(self) -> None:
        save_dir = self.assets_dir / "images_referencia"
        # Mantem referencia para evitar GC e garantir que o overlay apareca.
        self._capture_overlay = ScreenCaptureOverlay(save_dir=save_dir)
        overlay = self._capture_overlay

        def on_captured(result) -> None:  # CaptureResult
            path = str(result.path)
            self.append_log(f"[capture] Salvo: {path}")
            try:
                from PySide6.QtWidgets import QApplication

                QApplication.clipboard().setText(path)
            except Exception:
                pass
            QMessageBox.information(
                self,
                "Captura salva",
                "Imagem capturada e salva.\n\n"
                f"Caminho copiado para o clipboard:\n{path}\n\n"
                "Use esse caminho em um passo click_image (image).",
            )
            self._capture_overlay = None

        def on_cancelled() -> None:
            self.append_log("[capture] Cancelado (ESC ou selecao pequena).")
            self._capture_overlay = None

        overlay.captured.connect(on_captured)
        overlay.cancelled.connect(on_cancelled)
        self.status_label.setText("Captura em 3 segundos... (troque para a tela desejada)")
        QTimer.singleShot(
            3000,
            lambda: (
                overlay.prepare_background(),
                overlay.showFullScreen(),
                overlay.raise_(),
                overlay.activateWindow(),
                self.status_label.setText("Captura: clique no 1º canto, depois no 2º canto (ESC cancela)."),
            ),
        )

    def on_capture_coordinate(self) -> None:
        self.status_label.setText("Coordenada em 3 segundos... posicione o mouse no alvo.")

        def capture_now() -> None:
            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = POINT()
            ok = ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            if not ok:
                QMessageBox.critical(self, "Erro", "Nao foi possivel ler a posicao do mouse.")
                return

            snippet = (
                "{\n"
                '  "type": "click_coordinate",\n'
                f'  "x": {pt.x},\n'
                f'  "y": {pt.y},\n'
                '  "button": "left",\n'
                '  "clicks": 1\n'
                "}"
            )
            try:
                from PySide6.QtWidgets import QApplication

                QApplication.clipboard().setText(snippet)
            except Exception:
                pass

            self.append_log(f"[coord] Capturada: x={pt.x}, y={pt.y}")
            self.status_label.setText(f"Coordenada capturada: ({pt.x}, {pt.y})")
            QMessageBox.information(
                self,
                "Coordenada capturada",
                "Snippet JSON copiado para o clipboard:\n\n"
                f"{snippet}\n\n"
                "Cole no editor de tarefa.",
            )

        QTimer.singleShot(3000, capture_now)

    def on_steps_help(self) -> None:
        dialog = StepsHelpDialog(parent=self)
        dialog.exec()

    def on_ai_task_guide(self) -> None:
        dialog = AiTaskGuideDialog(app_root=self.app_root, parent=self)
        dialog.exec()

    def on_finished(self, task_name: str, should_close: bool = False) -> None:
        self.append_log(f"[{task_name}] Finalizado.")
        self.status_label.setText("Pronto.")
        self.set_running(False)
        self.worker = None
        if not should_close:
            QMessageBox.information(
                self,
                "Execucao concluida",
                f"A tarefa '{task_name}' terminou com sucesso.",
            )
        if should_close:
            from PySide6.QtWidgets import QApplication

            QApplication.quit()

    def on_error(self, err: str, should_close: bool = False) -> None:
        self.append_log(f"Erro: {err}")
        self.status_label.setText("Falha. Verifique os logs.")
        self.set_running(False)
        self.worker = None
        if not should_close:
            QMessageBox.warning(
                self,
                "Execucao com erro",
                "A tarefa terminou com falha.\n\nVeja os detalhes no painel de logs.",
            )
        if should_close:
            from PySide6.QtWidgets import QApplication

            QApplication.quit()

