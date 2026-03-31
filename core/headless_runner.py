"""
Execucao de tarefa sem interface (para Agendador do Windows ou terminal).
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path


def _detach_console_if_any() -> None:
    """Se o processo ainda tiver console (ex.: python.exe), libera para nao roubar foco do PyAutoGUI."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.GetConsoleWindow():
            ctypes.windll.kernel32.FreeConsole()
    except Exception:
        pass


def _append_agendado_log(app_root: Path, message: str) -> None:
    try:
        log = app_root / "agendado_execucao.log"
        with log.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat()} {message}\n")
    except Exception:
        pass

from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication

from core.task_store import load_tasks
from core.worker import AutomationWorker


def read_task_name_from_file(path: Path) -> str:
    """Nome exato da tarefa (UTF-8), primeira linha — usado pelo Agendador do Windows."""
    raw = path.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("arquivo de nome vazio ou sem texto")
    return lines[0]


def run_task_headless_from_file(app_root: Path, name_file: Path) -> int:
    """Como run_task_headless, mas le o nome do arquivo (evita acentos quebrados no .cmd)."""
    try:
        name = read_task_name_from_file(name_file.resolve())
    except Exception as e:
        print(f"[erro] Nao foi possivel ler {name_file}: {e}", file=sys.stderr)
        return 2
    return run_task_headless(app_root, name)


def run_task_headless(app_root: Path, task_name: str) -> int:
    """
    Carrega a tarefa pelo nome, executa e retorna codigo de saida (0=ok, 1=erro, 2=nao encontrada).
    """
    _detach_console_if_any()
    task_name = task_name.strip()
    if not task_name:
        _append_agendado_log(app_root, "[erro] nome vazio")
        return 2

    _append_agendado_log(app_root, f"inicio headless tarefa={task_name!r}")

    tasks_json = app_root / "tasks" / "tarefas.json"
    tasks, _ = load_tasks(tasks_json)
    task = next((t for t in tasks if t.name == task_name), None)
    if task is None:
        _append_agendado_log(app_root, f"[erro] tarefa nao encontrada: {task_name!r}")
        return 2

    app = QApplication(sys.argv)
    assets_dir = str(app_root / "assets")
    worker = AutomationWorker(assets_dir=assets_dir, task=task)
    loop = QEventLoop()
    code_holder = [0]

    def on_log(msg: str) -> None:
        print(msg, flush=True)

    def on_finished(_name: str, _should_close: bool) -> None:
        code_holder[0] = 0
        loop.quit()

    def on_error(err: str, _should_close: bool) -> None:
        _append_agendado_log(app_root, f"erro execucao: {err}")
        code_holder[0] = 1
        loop.quit()

    worker.log_signal.connect(on_log)
    worker.finished_signal.connect(on_finished)
    worker.error_signal.connect(on_error)
    worker.start()
    loop.exec()
    worker.wait(3_600_000)  # timeout 1h (ms)
    rc = code_holder[0]
    _append_agendado_log(app_root, f"fim headless codigo={rc}")
    return rc
