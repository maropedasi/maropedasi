from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QDialog, QLabel, QPlainTextEdit, QVBoxLayout, QWidget


def _default_fallback_text() -> str:
    return (
        "Nao foi possivel carregar docs/roteiro_ia_tarefas.md.\n\n"
        "Confirme que o ficheiro existe na pasta docs/ do projeto."
    )


class AiTaskGuideDialog(QDialog):
    """Mostra o roteiro em Markdown para o utilizador copiar orientacoes para uma IA."""

    def __init__(self, app_root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Roteiro para IA — tarefas completas")
        self.resize(920, 720)

        path = app_root / "docs" / "roteiro_ia_tarefas.md"
        if path.is_file():
            try:
                body = path.read_text(encoding="utf-8")
            except OSError:
                body = _default_fallback_text()
        else:
            body = _default_fallback_text()

        hint = QLabel(
            f"Fonte: {path}\n\n"
            "Copie o modelo de pedido (secao 2) ou a tabela de tipos para o chat da IA; "
            "depois valide o JSON e use Editar na tarefa no Automation Hub."
        )
        hint.setWordWrap(True)

        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(body)

        layout = QVBoxLayout()
        layout.addWidget(hint)
        layout.addWidget(txt)
        self.setLayout(layout)
