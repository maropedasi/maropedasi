from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.windows_agenda import register_daily, register_once


class ScheduleTaskDialog(QDialog):
    """Cria uma entrada no Agendador de Tarefas do Windows para rodar a tarefa selecionada."""

    def __init__(self, app_root: Path, task_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_root = app_root
        self._task_name = task_name

        self.setWindowTitle("Agendar no Windows")
        self.resize(420, 260)

        self._mode = QComboBox()
        self._mode.addItem("Todos os dias (mesmo horario)", "daily")
        self._mode.addItem("Uma vez (data e hora)", "once")

        self._time = QTimeEdit()
        self._time.setDisplayFormat("HH:mm")
        self._time.setTime(QTime(9, 0))

        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDate(QDate.currentDate())
        self._date.setEnabled(False)

        self._mode.currentIndexChanged.connect(self._on_mode_changed)

        form = QFormLayout()
        form.addRow("Tarefa:", QLabel(task_name))
        form.addRow("Modo:", self._mode)
        form.addRow("Horario:", self._time)
        form.addRow("Data (apenas 'Uma vez'):", self._date)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout()
        lay.addLayout(form)
        hint = QLabel(
            "Sera criada uma tarefa em Agendador de Tarefas (pasta AutomationHub). "
            "A execucao usa um script .vbs + pythonw (sem janela de terminal) para nao atrapalhar "
            "automacao com cliques na tela. Depois de atualizar o app, recrie o agendamento. "
            "Logs em agendado_execucao.log."
        )
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addWidget(buttons)
        self.setLayout(lay)

    def _on_mode_changed(self) -> None:
        once = self._mode.currentData() == "once"
        self._date.setEnabled(once)

    def _on_accept(self) -> None:
        t = self._time.time()
        h, m = t.hour(), t.minute()
        try:
            if self._mode.currentData() == "daily":
                tid, msg = register_daily(self._app_root, self._task_name, h, m)
            else:
                d = self._date.date()
                tid, msg = register_once(
                    self._app_root,
                    self._task_name,
                    h,
                    m,
                    d.day(),
                    d.month(),
                    d.year(),
                )
        except Exception as e:
            QMessageBox.critical(self, "Agendador", str(e))
            return

        QMessageBox.information(
            self,
            "Agendamento criado",
            f"{msg}\n\n"
            f"Nome no Agendador: {tid}\n\n"
            "Abra 'Agendador de Tarefas' do Windows para ver ou ajustar.",
        )
        self.accept()
