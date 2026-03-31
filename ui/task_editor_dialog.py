from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.task_store import TaskRecord, load_tasks, save_tasks, upsert_task
from ui.step_form_widget import StepFormWidget
from ui.step_schema import step_supported_by_form


def _step_label(step: Dict[str, Any], index: int) -> str:
    t = step.get("type", "?")
    if not isinstance(t, str):
        t = "?"
    if t == "press" and step.get("target") == "web":
        t = "press (web)"
    extra = ""
    if t in ("open_url", "navigate"):
        extra = (step.get("url") or "")[:40]
    elif t == "click_image":
        extra = Path(str(step.get("image", ""))).name[:30]
    elif t == "paste":
        extra = (step.get("text") or "")[:24].replace("\n", " ")
    if extra:
        return f"{index + 1}. {t} — {extra}"
    return f"{index + 1}. {t}"


class TaskEditorDialog(QDialog):
    def __init__(
        self,
        json_path: Path,
        task: Optional[TaskRecord] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.json_path = json_path
        self.task = task

        self.setWindowTitle("Editor de Tarefa")
        self.resize(1000, 720)

        if task is None:
            self._name = "Nova Tarefa"
            self._steps: List[Dict[str, Any]] = [
                {"type": "wait", "seconds": 1},
            ]
        else:
            self._name = task.name
            self._steps = copy.deepcopy(task.steps)

        # Nome da tarefa no JSON antes desta edicao (permite renomear no upsert_task).
        self._edit_original_name: Optional[str] = task.name if task else None

        self._current_step_index: int = -1
        self._loading_step = False

        self._name_edit = QLineEdit(self._name)

        self._list = QListWidget()
        self._list.setMinimumWidth(260)
        self._list.currentRowChanged.connect(self._on_row_changed)

        self._step_form = StepFormWidget()
        self._step_form.set_on_type_changed(self._on_step_form_type_changed)

        self._raw_step = QPlainTextEdit()
        self._raw_step.setPlaceholderText('{"type": "meu_passo", ...}')
        self._raw_step.textChanged.connect(self._on_raw_changed)

        self._empty_steps = QLabel("Nenhum passo. Clique em \"Novo passo\" para comecar.")
        self._empty_steps.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._step_stack = QStackedWidget()
        self._step_stack.addWidget(self._step_form)
        self._step_stack.addWidget(self._raw_step)
        self._step_stack.addWidget(self._empty_steps)

        btn_add = QPushButton("Novo passo")
        btn_add.clicked.connect(self._add_step)
        btn_rm = QPushButton("Remover")
        btn_rm.clicked.connect(self._remove_step)
        btn_up = QPushButton("Subir")
        btn_up.clicked.connect(lambda: self._move_step(-1))
        btn_dn = QPushButton("Descer")
        btn_dn.clicked.connect(lambda: self._move_step(1))
        btn_dup = QPushButton("Duplicar")
        btn_dup.clicked.connect(self._duplicate_step)

        row_btns = QHBoxLayout()
        for b in (btn_add, btn_rm, btn_up, btn_dn, btn_dup):
            row_btns.addWidget(b)

        right = QVBoxLayout()
        right.addWidget(QLabel("Configuracao do passo (campos mudam conforme o tipo):"))
        right.addWidget(self._step_stack, 1)

        left_col = QVBoxLayout()
        left_col.addWidget(QLabel("Passos (ordem de execucao):"))
        left_col.addWidget(self._list, 1)
        left_col.addLayout(row_btns)

        split = QSplitter(Qt.Orientation.Horizontal)
        w_left = QWidget()
        w_left.setLayout(left_col)
        w_right = QWidget()
        w_right.setLayout(right)
        split.addWidget(w_left)
        split.addWidget(w_right)
        split.setStretchFactor(1, 1)

        self._json_editor = QPlainTextEdit()
        self._json_editor.setTabChangesFocus(True)
        self._json_editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_visual_tab(split), "Editor visual")
        self._tabs.addTab(self._json_editor, "JSON (avancado)")
        self._tabs.currentChanged.connect(self._on_tab_changed)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.on_save)
        buttons.rejected.connect(self.reject)

        main = QVBoxLayout()
        main.addWidget(QLabel("Nome da tarefa:"))
        main.addWidget(self._name_edit)
        main.addWidget(self._tabs, 1)
        main.addWidget(buttons)
        self.setLayout(main)

        self._refresh_list_widgets()
        if self._steps:
            self._list.setCurrentRow(0)

        self._push_visual_to_json()

    def _build_visual_tab(self, split: QSplitter) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout()
        hint = QLabel(
            "Selecione um passo na lista. Escolha o tipo para ver os campos correspondentes. "
            "Use 'Procurar...' para arquivos e pastas. Tipos nao listados no formulario podem ser editados como JSON bruto."
        )
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addWidget(split, 1)
        w.setLayout(lay)
        return w

    def _refresh_list_widgets(self) -> None:
        self._list.clear()
        for i, st in enumerate(self._steps):
            item = QListWidgetItem(_step_label(st, i))
            self._list.addItem(item)

    def _update_list_item_text(self, index: int) -> None:
        if 0 <= index < self._list.count():
            self._list.item(index).setText(_step_label(self._steps[index], index))

    def _sync_step_from_ui(self, index: int) -> None:
        if index < 0 or index >= len(self._steps):
            return
        if self._step_stack.currentIndex() == 0:
            try:
                self._steps[index] = self._step_form.get_step()
            except Exception as e:
                QMessageBox.warning(self, "Passo invalido", str(e))
                return
        else:
            raw = self._raw_step.toPlainText().strip()
            if not raw:
                return
            try:
                parsed = json.loads(raw)
                if not isinstance(parsed, dict):
                    raise ValueError("O passo deve ser um objeto JSON { ... }.")
                self._steps[index] = parsed
            except Exception as e:
                QMessageBox.warning(self, "JSON do passo invalido", str(e))

    def _load_step_into_editor(self, row: int) -> None:
        """Carrega _steps[row] no formulario (sem sincronizar passo anterior)."""
        if not self._steps:
            self._step_stack.setCurrentIndex(2)
            return
        if row < 0 or row >= len(self._steps):
            return
        step = self._steps[row]
        self._loading_step = True
        try:
            if step_supported_by_form(step):
                self._step_stack.setCurrentIndex(0)
                self._step_form.load_step(step)
            else:
                self._step_stack.setCurrentIndex(1)
                self._raw_step.setPlainText(json.dumps(step, ensure_ascii=False, indent=2))
        finally:
            self._loading_step = False

    def _on_row_changed(self, row: int) -> None:
        if self._loading_step:
            return
        prev = self._current_step_index
        if prev >= 0 and prev != row:
            self._sync_step_from_ui(prev)
            self._update_list_item_text(prev)

        self._current_step_index = row
        if not self._steps:
            self._step_stack.setCurrentIndex(2)
            return
        if row < 0 or row >= len(self._steps):
            return

        self._load_step_into_editor(row)

    def _on_step_form_type_changed(self) -> None:
        if self._loading_step:
            return
        idx = self._list.currentRow()
        if idx < 0:
            return
        try:
            self._steps[idx] = self._step_form.get_step()
        except Exception:
            return
        self._update_list_item_text(idx)

    def _on_raw_changed(self) -> None:
        if self._loading_step:
            return
        idx = self._list.currentRow()
        if idx < 0:
            return
        raw = self._raw_step.toPlainText().strip()
        if not raw:
            return
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                self._steps[idx] = parsed
                self._update_list_item_text(idx)
        except Exception:
            pass

    def _add_step(self) -> None:
        self._sync_step_from_ui(self._list.currentRow())
        self._steps.append({"type": "wait", "seconds": 1})
        new_row = len(self._steps) - 1
        self._list.blockSignals(True)
        self._refresh_list_widgets()
        self._list.setCurrentRow(new_row)
        self._list.blockSignals(False)
        self._current_step_index = new_row
        self._load_step_into_editor(new_row)

    def _remove_step(self) -> None:
        row = self._list.currentRow()
        if row < 0:
            return
        self._sync_step_from_ui(row)
        self._steps.pop(row)
        self._list.blockSignals(True)
        self._refresh_list_widgets()
        if self._steps:
            new_row = min(row, len(self._steps) - 1)
            self._list.setCurrentRow(new_row)
        else:
            self._list.setCurrentRow(-1)
        self._list.blockSignals(False)
        if self._steps:
            self._current_step_index = self._list.currentRow()
            self._load_step_into_editor(self._current_step_index)
        else:
            self._current_step_index = -1
            self._step_stack.setCurrentIndex(2)

    def _move_step(self, delta: int) -> None:
        row = self._list.currentRow()
        if row < 0:
            return
        self._sync_step_from_ui(row)
        j = row + delta
        if j < 0 or j >= len(self._steps):
            return
        self._steps[row], self._steps[j] = self._steps[j], self._steps[row]
        # Recriar a lista dispara currentRowChanged; sem bloquear, o sync do form
        # sobrescreve _steps com dados antigos e anula a troca de posicao.
        self._list.blockSignals(True)
        self._refresh_list_widgets()
        self._list.setCurrentRow(j)
        self._list.blockSignals(False)
        self._current_step_index = j
        self._load_step_into_editor(j)

    def _duplicate_step(self) -> None:
        row = self._list.currentRow()
        if row < 0:
            return
        self._sync_step_from_ui(row)
        dup = copy.deepcopy(self._steps[row])
        self._steps.insert(row + 1, dup)
        new_row = row + 1
        self._list.blockSignals(True)
        self._refresh_list_widgets()
        self._list.setCurrentRow(new_row)
        self._list.blockSignals(False)
        self._current_step_index = new_row
        self._load_step_into_editor(new_row)

    def _push_visual_to_json(self) -> None:
        row = self._list.currentRow()
        if row >= 0:
            self._sync_step_from_ui(row)
        name = self._name_edit.text().strip() or "Nova Tarefa"
        payload = {"name": name, "steps": self._steps}
        self._json_editor.setPlainText(json.dumps(payload, ensure_ascii=False, indent=2))

    def _pull_json_to_visual(self) -> bool:
        try:
            raw = json.loads(self._json_editor.toPlainText())
        except Exception as e:
            QMessageBox.critical(self, "JSON invalido", f"Nao foi possivel ler o JSON: {e}")
            return False
        if not isinstance(raw, dict):
            QMessageBox.critical(self, "JSON invalido", "Esperado um objeto com 'name' e 'steps'.")
            return False
        name = raw.get("name")
        steps = raw.get("steps")
        if not isinstance(name, str) or not name.strip():
            QMessageBox.critical(self, "Campos invalidos", "Campo 'name' deve ser string nao vazia.")
            return False
        if not isinstance(steps, list):
            QMessageBox.critical(self, "Campos invalidos", "Campo 'steps' deve ser uma lista.")
            return False
        for i, s in enumerate(steps):
            if not isinstance(s, dict):
                QMessageBox.critical(self, "Passos invalidos", f"Passo #{i} deve ser um objeto.")
                return False

        # Evita que o sync do passo antigo (formulario) sobrescreva o JSON recém-carregado.
        self._current_step_index = -1

        self._name_edit.setText(name.strip())
        self._name = name.strip()
        self._steps = copy.deepcopy(steps)
        self._list.blockSignals(True)
        self._refresh_list_widgets()
        if self._steps:
            self._list.setCurrentRow(0)
        else:
            self._list.setCurrentRow(-1)
        self._list.blockSignals(False)
        if self._steps:
            self._on_row_changed(self._list.currentRow())
        else:
            self._current_step_index = -1
            self._step_stack.setCurrentIndex(2)
        return True

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self._push_visual_to_json()
        elif index == 0:
            self._pull_json_to_visual()

    def on_save(self) -> None:
        if self._tabs.currentIndex() == 0:
            self._sync_step_from_ui(self._list.currentRow())
            name = self._name_edit.text().strip()
            if not name:
                QMessageBox.critical(self, "Nome vazio", "Informe o nome da tarefa.")
                return
            steps = self._steps
        else:
            try:
                raw = json.loads(self._json_editor.toPlainText())
            except Exception as e:
                QMessageBox.critical(self, "JSON invalido", f"Falha ao parsear JSON: {e}")
                return
            if not isinstance(raw, dict):
                QMessageBox.critical(self, "JSON invalido", "Esperado um objeto com campos 'name' e 'steps'.")
                return
            name = raw.get("name")
            steps = raw.get("steps")
            if not isinstance(name, str) or not name.strip():
                QMessageBox.critical(self, "Campos invalidos", "Campo 'name' deve ser string nao vazia.")
                return
            if not isinstance(steps, list):
                QMessageBox.critical(self, "Campos invalidos", "Campo 'steps' deve ser uma lista.")
                return
            for i, s in enumerate(steps):
                if not isinstance(s, dict):
                    QMessageBox.critical(self, "Passos invalidos", f"Passo #{i} deve ser um objeto JSON.")
                    return

        updated = TaskRecord(name=name.strip(), steps=steps)
        tasks, _meta = load_tasks(self.json_path)
        new_tasks = upsert_task(tasks, updated, edit_original_name=self._edit_original_name)
        save_tasks(self.json_path, new_tasks)

        self.accept()
