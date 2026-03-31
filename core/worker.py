import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from core.manager import AutomationManager
from core.task_store import TaskRecord


class AutomationWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(str, bool)
    error_signal = Signal(str, bool)

    def __init__(self, assets_dir: str, task: TaskRecord) -> None:
        super().__init__()
        self.assets_dir = assets_dir
        self.task = task
        self.cancel_event = threading.Event()
        self._running = False

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        self._running = True
        should_close = any(isinstance(s, dict) and s.get("type") == "close_app" for s in self.task.steps)
        try:
            # Cria um manager por execucao para evitar reuso do Playwright entre threads.
            manager = AutomationManager(assets_dir=self.assets_dir)
            manager.execute_task(
                task=self.task,
                logger=lambda msg: self.log_signal.emit(msg),
                cancel_event=self.cancel_event,
            )
            self.finished_signal.emit(self.task.name, should_close)
        except Exception as e:
            err_msg = str(e)
            shot_path = self._capture_error_screenshot()
            if shot_path is not None:
                err_msg = f"{err_msg}\nScreenshot: {shot_path}"
            self.error_signal.emit(err_msg, should_close)
        finally:
            self._running = False

    def _capture_error_screenshot(self) -> Optional[str]:
        try:
            import pyautogui  # type: ignore
        except Exception:
            return None

        try:
            debug_dir = Path(self.assets_dir) / "debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            safe_name = self.task.name.replace(" ", "_")
            out = debug_dir / f"error_{safe_name}.png"
            pyautogui.screenshot(str(out))
            return str(out)
        except Exception:
            return None

