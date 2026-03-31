import argparse
import os
import sys
from pathlib import Path


def _configure_qt_windows_dpi() -> None:
    """
    Em alguns Windows, o padrao PER_MONITOR_AWARE_V2 falha com
    SetProcessDpiAwarenessContext() / Acesso negado. Forcar outro modo antes de carregar o Qt.
    Valores: 0=unaware, 1=system, 2=per-monitor, 3=per-monitor v2 (padrao do Qt 6).
    """
    if sys.platform != "win32":
        return
    if os.environ.get("QT_QPA_PLATFORM"):
        return
    # 1 costuma evitar o erro e ainda escala razoavelmente; se ainda avisar, use 0.
    os.environ["QT_QPA_PLATFORM"] = "windows:dpiawareness=1"


_configure_qt_windows_dpi()

from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


def main() -> None:
    parser = argparse.ArgumentParser(description="Automation Hub")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--run-task",
        metavar="NOME",
        help="Executa uma tarefa pelo nome e encerra (sem janela).",
    )
    group.add_argument(
        "--run-task-file",
        metavar="ARQUIVO",
        type=Path,
        help="Arquivo UTF-8 com o nome da tarefa na 1ª linha (recomendado no Agendador; evita acentos quebrados no .cmd).",
    )
    args = parser.parse_args()

    app_root = Path(__file__).resolve().parent

    if args.run_task_file:
        from core.headless_runner import run_task_headless_from_file

        code = run_task_headless_from_file(app_root, args.run_task_file)
        raise SystemExit(code)

    if args.run_task:
        from core.headless_runner import run_task_headless

        code = run_task_headless(app_root, args.run_task)
        raise SystemExit(code)

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Se o .bat fechar rapido, o usuario pode abrir crash_automation_hub.txt
        try:
            import traceback

            p = Path(__file__).resolve().parent / "crash_automation_hub.txt"
            p.write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass
        raise
