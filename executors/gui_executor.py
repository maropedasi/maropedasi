from __future__ import annotations

import threading
import time
import re
from pathlib import Path
from typing import Any, Callable, Optional
import ctypes
from ctypes import wintypes

LoggerFn = Callable[[str], None]


try:
    import pyautogui  # type: ignore
except Exception:  # pragma: no cover
    pyautogui = None

try:
    import pyperclip  # type: ignore
except Exception:  # pragma: no cover
    pyperclip = None

try:
    from PySide6.QtWidgets import QApplication  # type: ignore
except Exception:  # pragma: no cover
    QApplication = None


def _set_clipboard_windows(text: str) -> None:
    # WinAPI clipboard set (CF_UNICODETEXT)
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    if not user32.OpenClipboard(None):
        raise RuntimeError("Nao foi possivel abrir o clipboard do Windows.")
    try:
        if not user32.EmptyClipboard():
            raise RuntimeError("Nao foi possivel limpar o clipboard do Windows.")

        data = (text + "\x00").encode("utf-16-le")
        hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hglobal:
            raise RuntimeError("Falha ao alocar memoria para o clipboard.")
        locked = kernel32.GlobalLock(hglobal)
        if not locked:
            raise RuntimeError("Falha ao travar memoria do clipboard.")
        try:
            ctypes.memmove(locked, data, len(data))
        finally:
            kernel32.GlobalUnlock(hglobal)

        if not user32.SetClipboardData(CF_UNICODETEXT, hglobal):
            raise RuntimeError("Falha ao setar dados no clipboard.")
        # Ownership transferred to system on success; do not free hglobal.
    finally:
        user32.CloseClipboard()


def _get_clipboard_windows() -> str:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    CF_UNICODETEXT = 13
    if not user32.OpenClipboard(None):
        raise RuntimeError("Nao foi possivel abrir o clipboard do Windows (read).")
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        locked = kernel32.GlobalLock(handle)
        if not locked:
            return ""
        try:
            return ctypes.wstring_at(locked)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


class GuiExecutor:
    def __init__(self) -> None:
        if pyautogui is not None:
            # Evita erros perigosos: mover mouse ao canto superior esquerdo dispara excecao.
            pyautogui.FAILSAFE = True

    def execute(self, ctx: Any, logger: LoggerFn, cancel_event: threading.Event) -> None:
        if pyautogui is None:
            raise RuntimeError("pyautogui nao esta instalado. Instale as dependencias do projeto.")

        st = ctx.step.get("type")
        trace_context = self._trace_context_from_step(ctx.step)

        if st == "wait":
            seconds = ctx.step.get("seconds")
            if not isinstance(seconds, (int, float)) or seconds < 0:
                raise ValueError("wait: campo 'seconds' deve ser numero >= 0")
            logger(f"  Aguardando {seconds} segundos...")
            self._sleep_with_cancel(seconds, cancel_event)
            return

        if st == "click_coordinate":
            x = ctx.step.get("x")
            y = ctx.step.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                raise ValueError("click_coordinate: campos 'x' e 'y' devem ser numeros")
            button = ctx.step.get("button", "left")
            clicks = int(ctx.step.get("clicks", 1))
            interval = ctx.step.get("interval", 0)
            retries = int(ctx.step.get("retries", 0))
            retry_wait = float(ctx.step.get("retry_wait", 0.6))
            for attempt in range(1, retries + 2):
                try:
                    logger(f"  Clicando coordenadas ({x}, {y}) tentativa {attempt}/{retries + 1}")
                    pyautogui.click(x=x, y=y, clicks=clicks, interval=interval, button=button)
                    return
                except Exception as e:
                    if attempt > retries:
                        raise RuntimeError(
                            f"click_coordinate: falhou em ({x}, {y}) apos {retries + 1} tentativa(s). Ultimo erro: {e}"
                        ) from e
                    time.sleep(max(0.0, retry_wait))
            return

        if st == "move_coordinate":
            x = ctx.step.get("x")
            y = ctx.step.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                raise ValueError("move_coordinate: campos 'x' e 'y' devem ser numeros")
            duration = float(ctx.step.get("duration", 0.3))
            logger(f"  Movendo mouse para ({x}, {y})")
            pyautogui.moveTo(x=x, y=y, duration=duration)
            return

        if st == "click_image":
            image = ctx.step.get("image")
            if not isinstance(image, str) or not image.strip():
                raise ValueError("click_image: campo 'image' deve ser o caminho da imagem")

            timeout = float(ctx.step.get("timeout", 10))
            confidence = ctx.step.get("confidence")
            grayscale = bool(ctx.step.get("grayscale", False))
            poll_interval = float(ctx.step.get("poll_interval", 0.5))
            debug_on_fail = bool(ctx.step.get("debug_on_fail", True))
            clicks = int(ctx.step.get("clicks", 1))
            interval = float(ctx.step.get("interval", 0))
            button = ctx.step.get("button", "left")
            move_duration = float(ctx.step.get("move_duration", 0))
            retries = int(ctx.step.get("retries", 0))
            retry_wait = float(ctx.step.get("retry_wait", 1.0))

            attempt = 0
            while True:
                attempt += 1
                logger(f"  Procurando imagem: {image} (timeout={timeout}s, tentativa={attempt}/{retries + 1})")
                start = time.time()
                last_err: Optional[Exception] = None

                while True:
                    self._check_cancel(cancel_event)
                    elapsed = time.time() - start
                    if elapsed > timeout:
                        if attempt <= retries:
                            logger(f"  Nao encontrou. Retry em {retry_wait}s...")
                            time.sleep(max(0.0, retry_wait))
                            break

                        debug_path = None
                        if debug_on_fail:
                            debug_dir = Path.cwd() / "assets" / "debug"
                            debug_dir.mkdir(parents=True, exist_ok=True)
                            suffix = f"_{trace_context}" if trace_context else ""
                            debug_path = debug_dir / f"click_image_fail{suffix}.png"
                            try:
                                pyautogui.screenshot(str(debug_path))
                            except Exception:
                                debug_path = None

                        extra = f" Debug screenshot: {debug_path}" if debug_path else ""
                        raise RuntimeError(
                            f"click_image: nao encontrou a imagem em {timeout}s. Ultimo erro: {last_err}.{extra}"
                        )

                    try:
                        center = self._locate_center(image, confidence=confidence, grayscale=grayscale)
                        if center is not None:
                            x, y = center
                            logger(f"  Imagem encontrada em ({x}, {y}). Clicando...")
                            if move_duration > 0:
                                pyautogui.moveTo(x, y, duration=move_duration)
                            pyautogui.click(x=x, y=y, clicks=clicks, interval=interval, button=button)
                            return
                    except Exception as e:  # Sometimes template matching can throw
                        last_err = e

                    time.sleep(max(0.05, poll_interval))

        if st == "click_image_optional":
            image = ctx.step.get("image")
            if not isinstance(image, str) or not image.strip():
                raise ValueError("click_image_optional: campo 'image' deve ser o caminho da imagem")

            timeout = float(ctx.step.get("timeout", 3))
            confidence = ctx.step.get("confidence")
            grayscale = bool(ctx.step.get("grayscale", False))
            poll_interval = float(ctx.step.get("poll_interval", 0.3))
            clicks = int(ctx.step.get("clicks", 1))
            interval = float(ctx.step.get("interval", 0))
            button = ctx.step.get("button", "left")
            move_duration = float(ctx.step.get("move_duration", 0))
            retries = int(ctx.step.get("retries", 0))
            retry_wait = float(ctx.step.get("retry_wait", 0.6))

            for attempt in range(1, retries + 2):
                logger(f"  (opcional) Procurando imagem: {image} (timeout={timeout}s, tentativa={attempt}/{retries + 1})")
                start = time.time()
                while True:
                    self._check_cancel(cancel_event)
                    if time.time() - start > timeout:
                        break
                    try:
                        center = self._locate_center(image, confidence=confidence, grayscale=grayscale)
                        if center is not None:
                            x, y = center
                            if move_duration > 0:
                                pyautogui.moveTo(x, y, duration=move_duration)
                            pyautogui.click(x=x, y=y, clicks=clicks, interval=interval, button=button)
                            return
                    except Exception:
                        pass
                    time.sleep(max(0.05, poll_interval))

                if attempt <= retries:
                    time.sleep(max(0.0, retry_wait))
                    continue
                logger("  (skip) Imagem opcional nao encontrada.")
                return

        if st == "write":
            text = ctx.step.get("text")
            if not isinstance(text, str):
                raise ValueError("write: campo 'text' deve ser string")
            interval = float(ctx.step.get("interval", 0))
            logger("  Digitando texto...")
            pyautogui.typewrite(text, interval=interval)
            return

        if st == "press":
            key = ctx.step.get("key")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("press: campo 'key' deve ser string nao vazia (ex: 'enter', 'tab', etc.)")
            logger(f"  Pressionando tecla: {key}")
            pyautogui.press(key)
            return

        if st == "hotkey":
            keys = ctx.step.get("keys")
            if isinstance(keys, str):
                keys = [keys]
            if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k.strip() for k in keys):
                raise ValueError("hotkey: campo 'keys' deve ser uma lista de strings (ex: ['ctrl','v'])")
            logger(f"  Hotkey: {' + '.join(keys)}")
            pyautogui.hotkey(*keys)
            return

        if st == "paste":
            text = ctx.step.get("text")
            if not isinstance(text, str):
                raise ValueError("paste: campo 'text' deve ser string (use text_file para carregar de arquivo).")
            delay = float(ctx.step.get("delay", 0.1))
            select_all = bool(ctx.step.get("select_all", False))
            preview = text.replace("\r", "").replace("\n", "\\n")[:80]
            logger(f"  Colando texto (len={len(text)}) preview='{preview}'")

            copied = False
            # Prefer Windows clipboard (works from worker thread)
            try:
                _set_clipboard_windows(text)
                # Validate
                back = _get_clipboard_windows()
                copied = back == text
                if not copied:
                    logger(f"  Clipboard WinAPI mismatch (len={len(back)}). Tentando fallback...")
            except Exception as e:
                logger(f"  Clipboard WinAPI falhou: {e}")
                copied = False

            # Fallbacks
            if not copied and QApplication is not None:
                try:
                    QApplication.clipboard().setText(text)
                    # Best-effort validate
                    try:
                        copied = QApplication.clipboard().text() == text
                    except Exception:
                        copied = True
                except Exception:
                    copied = False
            if not copied:
                if pyperclip is None:
                    raise RuntimeError("paste: nao consegui acessar o clipboard (WinAPI/Qt). Instale 'pyperclip'.")
                pyperclip.copy(text)
            time.sleep(max(0.0, delay))
            if select_all:
                pyautogui.hotkey("ctrl", "a")
                time.sleep(0.05)
            pyautogui.hotkey("ctrl", "v")
            return

        if st == "process_txt_rows_gui":
            txt_path = ctx.step.get("txt_path")
            if not isinstance(txt_path, str) or not txt_path.strip():
                raise ValueError("process_txt_rows_gui: campo 'txt_path' deve ser string nao vazia.")

            delimiter = ctx.step.get("delimiter", ";")
            if not isinstance(delimiter, str) or not delimiter:
                raise ValueError("process_txt_rows_gui: campo 'delimiter' deve ser string nao vazia.")

            file_encoding = ctx.step.get("file_encoding", "utf-8")
            if not isinstance(file_encoding, str) or not file_encoding.strip():
                raise ValueError("process_txt_rows_gui: campo 'file_encoding' deve ser string nao vazia.")

            per_step_timeout = float(ctx.step.get("per_step_timeout", 30.0))
            step_delay = float(ctx.step.get("step_delay", 1.0))
            delay_after_move_1 = float(ctx.step.get("delay_after_move_1", step_delay))
            total_timeout = ctx.step.get("total_timeout")
            total_timeout = float(total_timeout) if isinstance(total_timeout, (int, float)) else None

            image_edit = ctx.step.get("image_edit")
            image_move_1 = ctx.step.get("image_move_1")
            image_move_2 = ctx.step.get("image_move_2")
            image_save = ctx.step.get("image_save")
            image_ok_1 = ctx.step.get("image_ok_1")
            image_ok_2 = ctx.step.get("image_ok_2")
            image_close = ctx.step.get("image_close")
            fallback_move_1_x = ctx.step.get("fallback_move_1_x")
            fallback_move_1_y = ctx.step.get("fallback_move_1_y")
            fallback_move_2_x = ctx.step.get("fallback_move_2_x")
            fallback_move_2_y = ctx.step.get("fallback_move_2_y")

            required_images = {
                "image_edit": image_edit,
                "image_save": image_save,
                "image_ok_1": image_ok_1,
                "image_ok_2": image_ok_2,
                "image_close": image_close,
            }
            for key, value in required_images.items():
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"process_txt_rows_gui: campo '{key}' deve ser string nao vazia.")

            has_move_1_coords = isinstance(fallback_move_1_x, (int, float)) and isinstance(fallback_move_1_y, (int, float))
            has_move_2_coords = isinstance(fallback_move_2_x, (int, float)) and isinstance(fallback_move_2_y, (int, float))
            has_move_1_image = isinstance(image_move_1, str) and bool(image_move_1.strip())
            has_move_2_image = isinstance(image_move_2, str) and bool(image_move_2.strip())
            if not has_move_1_coords and not has_move_1_image:
                raise ValueError("process_txt_rows_gui: informe imagem de LOCALIZACAO ou fallback_move_1_x/y.")
            if not has_move_2_coords and not has_move_2_image:
                raise ValueError("process_txt_rows_gui: informe imagem de GAVETA ou fallback_move_2_x/y.")

            confidence = ctx.step.get("confidence")
            grayscale = bool(ctx.step.get("grayscale", False))
            poll_interval = float(ctx.step.get("poll_interval", 0.5))
            debug_on_fail = bool(ctx.step.get("debug_on_fail", True))
            skip_empty_lines = bool(ctx.step.get("skip_empty_lines", True))
            skip_lines = int(ctx.step.get("skip_lines", 0))

            raw_lines = Path(txt_path).expanduser().read_text(encoding=file_encoding).splitlines()
            lines = raw_lines[skip_lines:] if skip_lines > 0 else raw_lines
            logger(
                f"  process_txt_rows_gui: arquivo={txt_path} linhas={len(lines)} "
                f"(skip_lines={skip_lines}, delimiter='{delimiter}')"
            )
            if total_timeout is not None:
                logger(f"  process_txt_rows_gui: total_timeout={total_timeout}s")

            started_at = time.time()
            last_processed_line = 0

            for local_idx, raw_line in enumerate(lines, start=1):
                self._check_cancel(cancel_event)
                original_line_no = local_idx + max(0, skip_lines)
                line_text = raw_line.strip()
                if not line_text and skip_empty_lines:
                    logger(f"  [linha {original_line_no}] vazia, pulando.")
                    continue

                if total_timeout is not None and (time.time() - started_at) > total_timeout:
                    logger(f"  [timeout] ultima linha processada: {last_processed_line}")
                    raise RuntimeError(
                        f"process_txt_rows_gui: total_timeout ({total_timeout}s) atingido antes de concluir. "
                        f"Ultima linha processada: {last_processed_line}"
                    )

                parts = [p.strip() for p in raw_line.split(delimiter)]
                if len(parts) < 4:
                    raise RuntimeError(
                        f"process_txt_rows_gui: linha {original_line_no} invalida; "
                        f"esperado >= 4 colunas separadas por '{delimiter}'."
                    )

                value_1 = parts[0]
                value_3 = parts[2]
                value_4 = parts[3]
                logger(f"  [linha {original_line_no}] iniciando ciclo.")

                # Sequencia fixa do ciclo por linha (conforme requisitado).
                self._press_with_timeout("f7", per_step_timeout, poll_interval, cancel_event)
                self._sleep_with_cancel(step_delay, cancel_event)

                self._paste_with_timeout(value_1, per_step_timeout, poll_interval, cancel_event)
                self._sleep_with_cancel(step_delay, cancel_event)

                self._press_with_timeout("tab", per_step_timeout, poll_interval, cancel_event)
                self._sleep_with_cancel(step_delay, cancel_event)

                self._click_image_with_timeout(
                    image_edit, per_step_timeout, poll_interval, confidence, grayscale, debug_on_fail, cancel_event
                )
                self._sleep_with_cancel(step_delay, cancel_event)

                if isinstance(fallback_move_1_x, (int, float)) and isinstance(fallback_move_1_y, (int, float)):
                    self._click_coordinate_with_timeout(
                        x=float(fallback_move_1_x),
                        y=float(fallback_move_1_y),
                        timeout=per_step_timeout,
                        poll_interval=poll_interval,
                        cancel_event=cancel_event,
                        logger=logger,
                        label="LOCALIZACAO",
                    )
                else:
                    self._move_to_image_or_fallback(
                        image=image_move_1,
                        timeout=per_step_timeout,
                        poll_interval=poll_interval,
                        confidence=confidence,
                        grayscale=grayscale,
                        debug_on_fail=debug_on_fail,
                        cancel_event=cancel_event,
                        fallback_x=fallback_move_1_x,
                        fallback_y=fallback_move_1_y,
                        logger=logger,
                    )
                self._sleep_with_cancel(step_delay, cancel_event)

                self._paste_with_timeout(value_3, per_step_timeout, poll_interval, cancel_event)
                self._sleep_with_cancel(step_delay, cancel_event)

                if isinstance(fallback_move_2_x, (int, float)) and isinstance(fallback_move_2_y, (int, float)):
                    self._click_coordinate_with_timeout(
                        x=float(fallback_move_2_x),
                        y=float(fallback_move_2_y),
                        timeout=per_step_timeout,
                        poll_interval=poll_interval,
                        cancel_event=cancel_event,
                        logger=logger,
                        label="GAVETA",
                    )
                else:
                    self._move_to_image_or_fallback(
                        image=image_move_2,
                        timeout=per_step_timeout,
                        poll_interval=poll_interval,
                        confidence=confidence,
                        grayscale=grayscale,
                        debug_on_fail=debug_on_fail,
                        cancel_event=cancel_event,
                        fallback_x=fallback_move_2_x,
                        fallback_y=fallback_move_2_y,
                        logger=logger,
                    )
                self._sleep_with_cancel(step_delay, cancel_event)

                self._paste_with_timeout(value_4, per_step_timeout, poll_interval, cancel_event)
                self._sleep_with_cancel(step_delay, cancel_event)

                self._click_image_with_timeout(
                    image_save, per_step_timeout, poll_interval, confidence, grayscale, debug_on_fail, cancel_event
                )
                self._sleep_with_cancel(step_delay, cancel_event)

                self._click_image_with_timeout(
                    image_ok_1, per_step_timeout, poll_interval, confidence, grayscale, debug_on_fail, cancel_event
                )
                self._sleep_with_cancel(step_delay, cancel_event)

                self._click_image_with_timeout(
                    image_ok_2, per_step_timeout, poll_interval, confidence, grayscale, debug_on_fail, cancel_event
                )
                self._sleep_with_cancel(step_delay, cancel_event)

                self._click_image_with_timeout(
                    image_close, per_step_timeout, poll_interval, confidence, grayscale, debug_on_fail, cancel_event
                )
                self._sleep_with_cancel(step_delay, cancel_event)

                last_processed_line = original_line_no
                logger(f"  [linha {original_line_no}] concluida.")

            logger(f"  process_txt_rows_gui concluido. Ultima linha processada: {last_processed_line}")
            return

        raise ValueError(f"GuiExecutor nao suporta tipo: {st}")

    def _locate_center(self, image: str, confidence: Any, grayscale: bool) -> Optional[Any]:
        # pyautogui.locateCenterOnScreen tem suporte a confidence em versões com OpenCV.
        kwargs = {"grayscale": grayscale}
        if confidence is not None:
            kwargs["confidence"] = confidence

        try:
            return pyautogui.locateCenterOnScreen(image, **kwargs)
        except TypeError:
            # fallback sem confidence/grayscale se a funcao nao aceitar esses parametros
            try:
                return pyautogui.locateCenterOnScreen(image)
            except Exception:
                return None
        except Exception as e:
            # Caso comum: "confidence keyword argument is only available if OpenCV is installed."
            msg = str(e).lower()
            if "confidence" in msg and "opencv" in msg:
                try:
                    return pyautogui.locateCenterOnScreen(image, grayscale=grayscale)
                except Exception:
                    try:
                        return pyautogui.locateCenterOnScreen(image)
                    except Exception:
                        return None
            raise

    def _check_cancel(self, cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise RuntimeError("Execucao cancelada pelo usuario.")

    def _trace_context_from_step(self, step: Any) -> str:
        if not isinstance(step, dict):
            return ""
        raw = step.get("__trace_context")
        if not isinstance(raw, str) or not raw.strip():
            return ""
        cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", raw.strip())
        return cleaned[:80]

    def _locate_image_with_timeout(
        self,
        image: str,
        timeout: float,
        poll_interval: float,
        confidence: Any,
        grayscale: bool,
        debug_on_fail: bool,
        cancel_event: threading.Event,
    ) -> tuple[int, int]:
        start = time.time()
        last_err: Optional[Exception] = None
        while True:
            self._check_cancel(cancel_event)
            if (time.time() - start) > timeout:
                debug_path = None
                if debug_on_fail:
                    debug_dir = Path.cwd() / "assets" / "debug"
                    debug_dir.mkdir(parents=True, exist_ok=True)
                    debug_path = debug_dir / "process_txt_rows_gui_fail.png"
                    try:
                        pyautogui.screenshot(str(debug_path))
                    except Exception:
                        debug_path = None
                extra = f" Debug screenshot: {debug_path}" if debug_path else ""
                raise RuntimeError(
                    f"process_txt_rows_gui: imagem nao encontrada em {timeout}s ({image}). "
                    f"Ultimo erro: {last_err}.{extra}"
                )

            try:
                center = self._locate_center(image, confidence=confidence, grayscale=grayscale)
                if center is not None:
                    return int(center[0]), int(center[1])
            except Exception as e:
                last_err = e

            time.sleep(max(0.05, poll_interval))

    def _click_image_with_timeout(
        self,
        image: str,
        timeout: float,
        poll_interval: float,
        confidence: Any,
        grayscale: bool,
        debug_on_fail: bool,
        cancel_event: threading.Event,
    ) -> None:
        x, y = self._locate_image_with_timeout(
            image=image,
            timeout=timeout,
            poll_interval=poll_interval,
            confidence=confidence,
            grayscale=grayscale,
            debug_on_fail=debug_on_fail,
            cancel_event=cancel_event,
        )
        pyautogui.click(x=x, y=y)

    def _move_to_image_with_timeout(
        self,
        image: str,
        timeout: float,
        poll_interval: float,
        confidence: Any,
        grayscale: bool,
        debug_on_fail: bool,
        cancel_event: threading.Event,
    ) -> None:
        x, y = self._locate_image_with_timeout(
            image=image,
            timeout=timeout,
            poll_interval=poll_interval,
            confidence=confidence,
            grayscale=grayscale,
            debug_on_fail=debug_on_fail,
            cancel_event=cancel_event,
        )
        pyautogui.moveTo(x=x, y=y, duration=0.2)

    def _move_to_image_or_fallback(
        self,
        image: str,
        timeout: float,
        poll_interval: float,
        confidence: Any,
        grayscale: bool,
        debug_on_fail: bool,
        cancel_event: threading.Event,
        fallback_x: Any,
        fallback_y: Any,
        logger: LoggerFn,
    ) -> None:
        try:
            self._move_to_image_with_timeout(
                image=image,
                timeout=timeout,
                poll_interval=poll_interval,
                confidence=confidence,
                grayscale=grayscale,
                debug_on_fail=debug_on_fail,
                cancel_event=cancel_event,
            )
            return
        except Exception:
            if isinstance(fallback_x, (int, float)) and isinstance(fallback_y, (int, float)):
                logger(
                    f"  [fallback] imagem nao encontrada ({image}); "
                    f"clicando em coordenadas ({fallback_x}, {fallback_y})"
                )
                pyautogui.click(x=float(fallback_x), y=float(fallback_y))
                return
            raise

    def _click_coordinate_with_timeout(
        self,
        x: float,
        y: float,
        timeout: float,
        poll_interval: float,
        cancel_event: threading.Event,
        logger: LoggerFn,
        label: str,
    ) -> None:
        start = time.time()
        while True:
            self._check_cancel(cancel_event)
            try:
                logger(f"  [{label}] clicando coordenada ({x}, {y})")
                pyautogui.click(x=x, y=y)
                return
            except Exception:
                if (time.time() - start) > timeout:
                    raise RuntimeError(
                        f"process_txt_rows_gui: timeout ao clicar coordenada {label} ({x},{y}) em {timeout}s."
                    )
                time.sleep(max(0.05, poll_interval))

    def _press_with_timeout(
        self,
        key: str,
        timeout: float,
        poll_interval: float,
        cancel_event: threading.Event,
    ) -> None:
        start = time.time()
        while True:
            self._check_cancel(cancel_event)
            try:
                pyautogui.press(key)
                return
            except Exception:
                if (time.time() - start) > timeout:
                    raise RuntimeError(f"process_txt_rows_gui: timeout ao pressionar tecla '{key}' ({timeout}s).")
                time.sleep(max(0.05, poll_interval))

    def _paste_with_timeout(
        self,
        text: str,
        timeout: float,
        poll_interval: float,
        cancel_event: threading.Event,
    ) -> None:
        start = time.time()
        while True:
            self._check_cancel(cancel_event)
            try:
                copied = False
                try:
                    _set_clipboard_windows(text)
                    back = _get_clipboard_windows()
                    copied = back == text
                except Exception:
                    copied = False

                if not copied and QApplication is not None:
                    try:
                        QApplication.clipboard().setText(text)
                        try:
                            copied = QApplication.clipboard().text() == text
                        except Exception:
                            copied = True
                    except Exception:
                        copied = False

                if not copied:
                    if pyperclip is None:
                        raise RuntimeError(
                            "process_txt_rows_gui: nao consegui acessar o clipboard (WinAPI/Qt). "
                            "Instale 'pyperclip'."
                        )
                    pyperclip.copy(text)

                pyautogui.hotkey("ctrl", "v")
                return
            except Exception as e:
                if (time.time() - start) > timeout:
                    raise RuntimeError(
                        f"process_txt_rows_gui: timeout ao colar texto ({timeout}s). Ultimo erro: {e}"
                    )
                time.sleep(max(0.05, poll_interval))

    def _sleep_with_cancel(self, seconds: float, cancel_event: threading.Event) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self._check_cancel(cancel_event)
            time.sleep(min(0.2, max(0.01, end - time.time())))

