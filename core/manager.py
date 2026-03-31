from __future__ import annotations

from pathlib import Path
import re
import time
import threading
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from core.task_store import TaskRecord
from executors.command_executor import CommandExecutor
from executors.gui_executor import GuiExecutor
from executors.brevo_executor import BrevoEmailExecutor
from executors.web_executor import WebExecutor


LoggerFn = Callable[[str], None]


@dataclass(frozen=True)
class StepContext:
    task_name: str
    step_index: int
    step: Dict[str, Any]


class AutomationManager:
    def __init__(self, assets_dir: Optional[str] = None) -> None:
        self.assets_dir = assets_dir
        self.gui = GuiExecutor()
        self.web = WebExecutor()
        self.cmd = CommandExecutor()
        self.email = BrevoEmailExecutor()

    def cancel_check(self, cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise RuntimeError("Execucao cancelada pelo usuario.")

    def execute_task(
        self,
        task: TaskRecord,
        logger: LoggerFn,
        cancel_event: threading.Event,
    ) -> None:
        logger(f"[{task.name}] Iniciando ({len(task.steps)} passos)...")

        gui_types = {
            "wait",
            "click_coordinate",
            "move_coordinate",
            "click_image",
            "click_image_optional",
            "write",
            "hotkey",
            "paste",
            "process_txt_rows_gui",
        }
        cmd_types = {"open_program", "open_url", "run_script", "run_python"}
        web_types = {"connect_cdp", "navigate", "click", "click_optional", "fill", "wait_for_selector", "upload_file", "press"}
        email_types = {"send_email_brevo_csv"}
        has_connect_cdp = any(isinstance(s, dict) and s.get("type") == "connect_cdp" for s in task.steps)
        # Se a tarefa usa CDP, o browser/page virá de connect_cdp. Não iniciamos begin_task (evita abrir um Chrome extra).
        has_web_steps_for_begin = any(
            isinstance(s, dict)
            and s.get("type") in web_types
            and s.get("type") != "connect_cdp"
            and (s.get("type") != "press" or s.get("target") == "web")
            for s in task.steps
        )

        if has_web_steps_for_begin and not has_connect_cdp:
            self.web.begin_task(task.name, logger=logger)
        web_started = has_web_steps_for_begin and not has_connect_cdp

        try:
            for i, step in enumerate(task.steps):
                self.cancel_check(cancel_event)

                if not isinstance(step, dict):
                    raise ValueError(f"Passo #{i} deve ser um objeto (dict), recebido: {type(step)}")

                step_type = step.get("type")
                if not isinstance(step_type, str) or not step_type.strip():
                    raise ValueError(f"Passo #{i} sem campo 'type' (string).")

                resolved_step = self._resolve_step_files(step, logger=logger)
                resolved_step["__trace_context"] = f"passo_{i + 1}"
                ctx = StepContext(task_name=task.name, step_index=i, step=resolved_step)
                logger(f"[{task.name}] Passo {i + 1}/{len(task.steps)}: {step_type}")

                if step_type == "for_each_txt_row":
                    self._execute_for_each_txt_row(
                        task_name=task.name,
                        step=resolved_step,
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                    )
                    continue

                if step_type == "close_browser":
                    if web_started:
                        logger(f"[{task.name}] Fechando navegador (Playwright)...")
                        self.web.end_task()
                        web_started = False
                    else:
                        logger(f"[{task.name}] close_browser: navegador ja estava fechado/nao iniciado.")
                    continue

                if step_type == "close_app":
                    logger(f"[{task.name}] Solicitando fechamento do app (close_app).")
                    continue

                try:
                    self._execute_step(
                        ctx,
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                    )
                except Exception as e:
                    handled = self._handle_step_error(
                        task_name=task.name,
                        step=resolved_step,
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                        context=f"passo {i + 1}/{len(task.steps)}",
                        original_error=e,
                    )
                    if handled:
                        continue
                    raise

            logger(f"[{task.name}] Concluido.")
        finally:
            if web_started:
                self.web.end_task()

    def _resolve_step_files(self, step: Dict[str, Any], logger: LoggerFn) -> Dict[str, Any]:
        """
        Permite que campos de texto sejam carregados de arquivos por passo.

        Exemplos:
          - {"type":"fill", "selector":"...", "text_file":"C:/msg.txt"}
            => resolve para {"text":"conteudo..."}
          - {"type":"run_script", "command_file":"C:/cmd.ps1"}
            => resolve para {"command":"..."}
        """
        # Mantemos outros campos como estão.
        resolved: Dict[str, Any] = dict(step)

        file_trim = bool(resolved.get("file_trim", True))
        file_encoding = resolved.get("file_encoding", "utf-8")
        if not isinstance(file_encoding, str) or not file_encoding.strip():
            raise ValueError("file_encoding deve ser string nao vazia")

        mapping = {
            "text_file": "text",
            "email_file": "email",
            "password_file": "password",
            "command_file": "command",
            "key_file": "key",
            "url_file": "url",
            "path_file": "path",
            "script_file": "script",
            "selector_file": "selector",
            "image_file": "image",
        }

        for src_key, dst_key in mapping.items():
            if src_key not in resolved:
                continue

            raw_path = resolved.get(src_key)
            if not isinstance(raw_path, str) or not raw_path.strip():
                raise ValueError(f"{src_key}: campo deve ser string nao vazia")

            p = Path(raw_path).expanduser()
            if not p.exists():
                raise FileNotFoundError(f"{src_key}: arquivo nao encontrado: {p}")

            logger(f"  [file] Lendo {src_key} -> {dst_key}: {p}")
            content = p.read_text(encoding=file_encoding)
            if file_trim:
                content = content.strip()
            resolved[dst_key] = content

        return resolved

    def _execute_step(
        self,
        ctx: StepContext,
        logger: LoggerFn,
        cancel_event: threading.Event,
        gui_types: set[str],
        cmd_types: set[str],
        web_types: set[str],
        email_types: set[str],
    ) -> None:
        st = ctx.step.get("type")

        if st in gui_types:
            return self.gui.execute(ctx, logger=logger, cancel_event=cancel_event)
        if st == "press":
            target = ctx.step.get("target", "gui")
            if target == "web":
                return self.web.execute(ctx, logger=logger, cancel_event=cancel_event)
            return self.gui.execute(ctx, logger=logger, cancel_event=cancel_event)
        if st in cmd_types:
            return self.cmd.execute(ctx, logger=logger, cancel_event=cancel_event)
        if st in web_types:
            return self.web.execute(ctx, logger=logger, cancel_event=cancel_event)
        if st in email_types:
            return self.email.execute(ctx, logger=logger, cancel_event=cancel_event)

        raise ValueError(f"Tipo de passo desconhecido: {st}")

    def _execute_for_each_txt_row(
        self,
        task_name: str,
        step: Dict[str, Any],
        logger: LoggerFn,
        cancel_event: threading.Event,
        gui_types: set[str],
        cmd_types: set[str],
        web_types: set[str],
        email_types: set[str],
    ) -> None:
        txt_path = step.get("txt_path")
        if not isinstance(txt_path, str) or not txt_path.strip():
            raise ValueError("for_each_txt_row: campo 'txt_path' deve ser string nao vazia.")

        delimiter = step.get("delimiter", ";")
        if not isinstance(delimiter, str) or not delimiter:
            raise ValueError("for_each_txt_row: campo 'delimiter' deve ser string nao vazia.")

        file_encoding = step.get("file_encoding", "utf-8")
        if not isinstance(file_encoding, str) or not file_encoding.strip():
            raise ValueError("for_each_txt_row: campo 'file_encoding' deve ser string nao vazia.")

        skip_lines = int(step.get("skip_lines", 0))
        skip_empty_lines = bool(step.get("skip_empty_lines", True))
        total_timeout = step.get("total_timeout")
        total_timeout = float(total_timeout) if isinstance(total_timeout, (int, float)) else None

        inner_steps = step.get("steps")
        if not isinstance(inner_steps, list) or not inner_steps:
            raise ValueError("for_each_txt_row: campo 'steps' deve ser lista nao vazia.")

        raw_lines = Path(txt_path).expanduser().read_text(encoding=file_encoding).splitlines()
        lines = raw_lines[skip_lines:] if skip_lines > 0 else raw_lines
        logger(
            f"  for_each_txt_row: arquivo={txt_path} linhas={len(lines)} "
            f"(skip_lines={skip_lines}, delimiter='{delimiter}')"
        )
        if total_timeout is not None:
            logger(f"  for_each_txt_row: total_timeout={total_timeout}s")

        started_ts = time.time()
        last_processed_line = 0

        for local_idx, raw_line in enumerate(lines, start=1):
            self.cancel_check(cancel_event)
            original_line_no = local_idx + max(0, skip_lines)
            line_text = raw_line.strip()
            if not line_text and skip_empty_lines:
                logger(f"  [linha {original_line_no}] vazia, pulando.")
                continue

            if total_timeout is not None and (time.time() - started_ts) > total_timeout:
                logger(f"  [timeout] ultima linha processada: {last_processed_line}")
                raise RuntimeError(
                    f"for_each_txt_row: total_timeout ({total_timeout}s) atingido antes de concluir. "
                    f"Ultima linha processada: {last_processed_line}"
                )

            cols = [p.strip() for p in raw_line.split(delimiter)]
            logger(f"  [linha {original_line_no}] iniciando ciclo ({len(inner_steps)} subpassos).")

            for sub_idx, template_step in enumerate(inner_steps, start=1):
                self.cancel_check(cancel_event)
                if not isinstance(template_step, dict):
                    raise ValueError(
                        f"for_each_txt_row: subpasso #{sub_idx} da linha {original_line_no} deve ser objeto (dict)."
                    )
                rendered = self._render_template_step(template_step, cols=cols, line_number=original_line_no)
                rendered = self._resolve_step_files(rendered, logger=logger)
                rendered["__trace_context"] = f"linha_{original_line_no}_subpasso_{sub_idx}"
                st = rendered.get("type")
                logger(f"[{task_name}] linha {original_line_no} subpasso {sub_idx}/{len(inner_steps)}: {st}")
                try:
                    self._execute_step(
                        StepContext(task_name=task_name, step_index=sub_idx - 1, step=rendered),
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                    )
                except Exception as e:
                    handled = self._handle_step_error(
                        task_name=task_name,
                        step=rendered,
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                        context=f"linha {original_line_no}, subpasso {sub_idx}",
                        original_error=e,
                    )
                    if handled:
                        continue
                    raise RuntimeError(
                        f"for_each_txt_row: falha na linha {original_line_no}, subpasso {sub_idx}: {e}"
                    ) from e

            last_processed_line = original_line_no
            logger(f"  [linha {original_line_no}] concluida.")

        logger(f"  for_each_txt_row concluido. Ultima linha processada: {last_processed_line}")

    def _render_template_step(self, value: Any, cols: list[str], line_number: int) -> Any:
        if isinstance(value, dict):
            return {k: self._render_template_step(v, cols=cols, line_number=line_number) for k, v in value.items()}
        if isinstance(value, list):
            return [self._render_template_step(v, cols=cols, line_number=line_number) for v in value]
        if not isinstance(value, str):
            return value

        pattern = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")

        def repl(match: re.Match[str]) -> str:
            token = match.group(1).lower()
            if token == "line":
                return str(line_number)
            if token.startswith("col"):
                try:
                    idx = int(token[3:]) - 1
                except Exception:
                    return match.group(0)
                if 0 <= idx < len(cols):
                    return cols[idx]
                return ""
            return match.group(0)

        return pattern.sub(repl, value)

    def _handle_step_error(
        self,
        task_name: str,
        step: Dict[str, Any],
        logger: LoggerFn,
        cancel_event: threading.Event,
        gui_types: set[str],
        cmd_types: set[str],
        web_types: set[str],
        email_types: set[str],
        context: str,
        original_error: Exception,
    ) -> bool:
        continue_on_error = bool(step.get("continue_on_error", False))
        fallback_steps = step.get("on_error_steps")
        on_error_log = step.get("on_error_log")
        has_fallback_steps = isinstance(fallback_steps, list) and len(fallback_steps) > 0

        if not continue_on_error and not has_fallback_steps:
            return False

        extra = f" {on_error_log}" if isinstance(on_error_log, str) and on_error_log.strip() else ""
        logger(f"[{task_name}] {context} falhou, aplicando fallback.{extra} Erro: {original_error}")

        if has_fallback_steps:
            for fb_idx, fb_step in enumerate(fallback_steps, start=1):
                if not isinstance(fb_step, dict):
                    raise ValueError("on_error_steps: cada item deve ser um objeto (dict).")
                self.cancel_check(cancel_event)
                resolved_fb = self._resolve_step_files(fb_step, logger=logger)
                fb_type = resolved_fb.get("type")
                logger(f"[{task_name}] {context} fallback {fb_idx}/{len(fallback_steps)}: {fb_type}")
                try:
                    self._execute_step(
                        StepContext(task_name=task_name, step_index=fb_idx - 1, step=resolved_fb),
                        logger=logger,
                        cancel_event=cancel_event,
                        gui_types=gui_types,
                        cmd_types=cmd_types,
                        web_types=web_types,
                        email_types=email_types,
                    )
                except Exception as fb_err:
                    fb_continue = bool(resolved_fb.get("continue_on_error", False)) or continue_on_error
                    if fb_continue:
                        logger(
                            f"[{task_name}] {context} fallback {fb_idx} falhou, "
                            f"mas foi ignorado (continue_on_error). Erro: {fb_err}"
                        )
                        continue
                    raise

        if continue_on_error:
            logger(f"[{task_name}] {context}: continuando execucao apos erro.")
            return True

        # Se configurou fallback mas não marcou continue_on_error, mantém comportamento de falha.
        return False

