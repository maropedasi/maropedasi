from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QDoubleSpinBox,
)

from ui.step_schema import (
    STEP_TYPE_LABELS,
    FieldDef,
    fields_for_ui_type,
    step_type_for_storage,
    ui_type_from_step,
)


class StepFormWidget(QWidget):
    """
    Formulario dinamico: ao mudar o tipo, os campos sao recriados.
    """

    type_changed = None  # opcional: callback

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._widgets: Dict[str, Any] = {}
        self._field_defs: List[FieldDef] = []
        self._type_combo = QComboBox()
        for value, label in STEP_TYPE_LABELS:
            self._type_combo.addItem(label, value)

        self._type_combo.currentIndexChanged.connect(self._on_type_combo_changed)

        self._form_host = QWidget()
        self._form_layout = QFormLayout(self._form_host)
        self._form_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._form_host)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        top = QVBoxLayout()
        top.addWidget(QLabel("Tipo do passo:"))
        top.addWidget(self._type_combo)
        top.addWidget(scroll)
        self.setLayout(top)

        self._suppress_type_signal = False
        self._on_type_changed_cb: Optional[Callable[[], None]] = None

    def set_on_type_changed(self, cb: Optional[Callable[[], None]]) -> None:
        self._on_type_changed_cb = cb

    def _on_type_combo_changed(self, _index: int) -> None:
        if self._suppress_type_signal:
            return
        self._rebuild_fields()
        if self._on_type_changed_cb:
            self._on_type_changed_cb()

    def current_ui_type(self) -> str:
        return self._type_combo.currentData()

    def set_ui_type(self, ui_type: str) -> None:
        for i in range(self._type_combo.count()):
            if self._type_combo.itemData(i) == ui_type:
                self._type_combo.setCurrentIndex(i)
                return
        # fallback
        self._type_combo.setCurrentIndex(0)

    def load_step(self, step: Dict[str, Any]) -> None:
        if not isinstance(step, dict):
            step = {"type": "wait", "seconds": 1}
        ui_t = ui_type_from_step(step)
        self._suppress_type_signal = True
        self.set_ui_type(ui_t)
        self._suppress_type_signal = False
        self._rebuild_fields()
        self._fill_from_step(step, ui_t)

    def _clear_form(self) -> None:
        while self._form_layout.count():
            item = self._form_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                w = item.layout()
                if w is not None:
                    while w.count():
                        it = w.takeAt(0)
                        if it.widget():
                            it.widget().deleteLater()
        self._widgets.clear()
        self._field_defs = []

    def _rebuild_fields(self) -> None:
        self._clear_form()
        ui_type = self.current_ui_type()
        self._field_defs = list(fields_for_ui_type(ui_type))
        for fd in self._field_defs:
            w = self._make_field_widget(fd)
            self._widgets[fd.key] = w
            label = fd.label
            if fd.hint:
                label = f"{label}\n({fd.hint})"
            self._form_layout.addRow(QLabel(label), w)

    def _make_field_widget(self, fd: FieldDef) -> QWidget:
        if fd.kind == "bool":
            cb = QCheckBox()
            cb.setChecked(bool(fd.default) if fd.default is not None else False)
            return cb
        if fd.kind == "int":
            sp = QSpinBox()
            sp.setRange(-999999, 999999)
            sp.setValue(int(fd.default) if fd.default is not None else 0)
            return sp
        if fd.kind == "float":
            dsp = QDoubleSpinBox()
            dsp.setDecimals(4)
            dsp.setRange(-1e9, 1e9)
            v = float(fd.default) if fd.default is not None else 0.0
            dsp.setValue(v)
            return dsp
        if fd.kind == "multiline":
            te = QPlainTextEdit()
            te.setMinimumHeight(80)
            te.setTabChangesFocus(True)
            return te
        if fd.kind == "lines" or fd.kind == "keys":
            te = QPlainTextEdit()
            te.setMinimumHeight(60)
            te.setTabChangesFocus(True)
            te.setPlaceholderText("Um item por linha" if fd.kind == "lines" else "Ex: ctrl, v")
            return te
        if fd.kind == "path" or fd.kind == "dir":
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            le = QLineEdit()
            btn = QPushButton("Procurar...")
            if fd.kind == "path":
                btn.clicked.connect(lambda: self._browse_file(le))
            else:
                btn.clicked.connect(lambda: self._browse_dir(le))
            h.addWidget(le, 1)
            h.addWidget(btn)
            row._line_edit = le  # type: ignore[attr-defined]
            return row
        # text default
        le = QLineEdit()
        if fd.default is not None and isinstance(fd.default, str):
            le.setText(fd.default)
        return le

    def _browse_file(self, le: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Selecionar arquivo", le.text() or "", "Todos (*.*)")
        if path:
            le.setText(path.replace("\\", "/"))

    def _browse_dir(self, le: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "Selecionar pasta", le.text() or "")
        if path:
            le.setText(path.replace("\\", "/"))

    def _get_line_edit(self, w: QWidget) -> QLineEdit:
        if isinstance(w, QLineEdit):
            return w
        le = getattr(w, "_line_edit", None)
        if le is not None:
            return le
        raise RuntimeError("widget sem QLineEdit")

    def _fill_from_step(self, step: Dict[str, Any], ui_type: str) -> None:
        for fd in self._field_defs:
            w = self._widgets.get(fd.key)
            if w is None:
                continue
            val = step.get(fd.key)
            if val is None and fd.key in ("script",) and isinstance(step.get("path"), str):
                val = step.get("path")
            if fd.kind == "bool":
                w.setChecked(bool(val) if val is not None else bool(fd.default))
            elif fd.kind == "int":
                try:
                    w.setValue(int(val) if val is not None else int(fd.default or 0))
                except Exception:
                    w.setValue(int(fd.default or 0))
            elif fd.kind == "float":
                try:
                    w.setValue(float(val) if val is not None else float(fd.default or 0))
                except Exception:
                    w.setValue(float(fd.default or 0))
            elif fd.kind in ("multiline", "lines", "keys"):
                if fd.kind == "keys" and isinstance(val, list):
                    w.setPlainText(", ".join(str(x) for x in val))
                elif fd.kind == "lines" and isinstance(val, list):
                    w.setPlainText("\n".join(str(x) for x in val))
                elif isinstance(val, str):
                    w.setPlainText(val)
                else:
                    w.setPlainText("")
            elif fd.kind in ("path", "dir"):
                le = self._get_line_edit(w)
                le.setText(str(val).replace("\\", "/") if val is not None else "")
            else:
                le = w if isinstance(w, QLineEdit) else self._get_line_edit(w)
                le.setText(str(val) if val is not None else (fd.default or ""))

    def get_step(self) -> Dict[str, Any]:
        ui_type = self.current_ui_type()
        storage_type = step_type_for_storage(ui_type)
        out: Dict[str, Any] = {"type": storage_type}

        for fd in self._field_defs:
            w = self._widgets.get(fd.key)
            if w is None:
                continue
            val = self._read_widget(fd, w)
            if val is None:
                continue
            if fd.optional:
                if fd.kind in ("text", "multiline", "path", "dir") and isinstance(val, str) and not val.strip():
                    continue
                if fd.kind == "lines" and isinstance(val, list) and len(val) == 0:
                    continue
                if fd.kind == "float" and fd.default is not None:
                    try:
                        if abs(float(val) - float(fd.default)) < 1e-9:
                            continue
                    except Exception:
                        pass
                if fd.kind == "int" and fd.default is not None:
                    try:
                        if int(val) == int(fd.default):
                            continue
                    except Exception:
                        pass
                if fd.kind == "bool" and fd.default is not None:
                    if bool(val) == bool(fd.default):
                        continue
            out[fd.key] = val

        if ui_type == "press_web":
            out["type"] = "press"
            out["target"] = "web"

        # confidence vindo de campo texto -> float
        if "confidence" in out and isinstance(out["confidence"], str):
            s = out["confidence"].strip()
            if not s:
                del out["confidence"]
            else:
                try:
                    out["confidence"] = float(s)
                except ValueError:
                    del out["confidence"]

        # Garante obrigatorios minimos
        if storage_type == "wait" and "seconds" not in out:
            out["seconds"] = 1.0

        return out

    def _read_widget(self, fd: FieldDef, w: QWidget) -> Any:
        if fd.kind == "bool":
            return w.isChecked()
        if fd.kind == "int":
            return w.value()
        if fd.kind == "float":
            return float(w.value())
        if fd.kind == "multiline":
            return w.toPlainText()
        if fd.kind == "lines":
            raw = w.toPlainText().replace("\r\n", "\n")
            lines = [ln.strip() for ln in raw.split("\n") if ln.strip()]
            return lines
        if fd.kind == "keys":
            raw = w.toPlainText().strip()
            if not raw:
                return [] if not fd.optional else None
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            return parts
        if fd.kind in ("path", "dir"):
            le = self._get_line_edit(w)
            s = le.text().strip()
            return s if s else None
        if isinstance(w, QLineEdit):
            s = w.text().strip()
            return s if s else None
        return None
