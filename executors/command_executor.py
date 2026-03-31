from __future__ import annotations

import os
import subprocess
import threading
from typing import Any, Callable, Optional

LoggerFn = Callable[[str], None]


class CommandExecutor:
    def execute(self, ctx: Any, logger: LoggerFn, cancel_event: threading.Event) -> None:
        st = ctx.step.get("type")

        if st == "open_program":
            path = ctx.step.get("path")
            if not isinstance(path, str) or not path.strip():
                raise ValueError("open_program: campo 'path' deve ser uma string nao vazia")
            args = ctx.step.get("args", [])
            if args is None:
                args = []
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                raise ValueError("open_program: campo 'args' deve ser uma lista de strings")

            working_dir = ctx.step.get("working_dir")
            if working_dir is not None and not isinstance(working_dir, str):
                raise ValueError("open_program: 'working_dir' deve ser string")

            wait = bool(ctx.step.get("wait", False))
            logger(f"  Abrindo programa: {path}")

            cmd = [path] + args
            proc = subprocess.Popen(cmd, cwd=working_dir)
            if wait:
                proc.wait()
                self._check_cancel(cancel_event, logger)
            return

        if st == "open_url":
            url = ctx.step.get("url")
            if not isinstance(url, str) or not url.strip():
                raise ValueError("open_url: campo 'url' deve ser string nao vazia")
            logger(f"  Abrindo URL: {url}")
            os.startfile(url)
            return

        if st == "run_script":
            # MVP: comando livre (comportamento previsivel para automacoes locais)
            command = ctx.step.get("command")
            if not isinstance(command, str) or not command.strip():
                raise ValueError("run_script: campo 'command' deve ser string nao vazia")

            working_dir = ctx.step.get("working_dir")
            if working_dir is not None and not isinstance(working_dir, str):
                raise ValueError("run_script: 'working_dir' deve ser string")

            logger(f"  Executando comando: {command}")
            self._run_command(command, working_dir=working_dir, logger=logger)
            self._check_cancel(cancel_event, logger)
            return

        if st == "run_python":
            # Executa um arquivo .py com py/python (sem shell por padrao; mais seguro).
            script = ctx.step.get("script") or ctx.step.get("path")
            if not isinstance(script, str) or not script.strip():
                raise ValueError("run_python: campo 'script' (ou 'path') deve ser string nao vazia")

            args = ctx.step.get("args", [])
            if args is None:
                args = []
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                raise ValueError("run_python: campo 'args' deve ser uma lista de strings")

            python_exe = ctx.step.get("python") or ctx.step.get("python_exe") or "py"
            if not isinstance(python_exe, str) or not python_exe.strip():
                raise ValueError("run_python: 'python' deve ser string (ex: 'py' ou 'python')")

            working_dir = ctx.step.get("working_dir")
            if working_dir is not None and not isinstance(working_dir, str):
                raise ValueError("run_python: 'working_dir' deve ser string")

            use_shell = bool(ctx.step.get("shell", False))
            logger(f"  Executando Python: {python_exe} {script} {args}")

            if use_shell:
                # Igual ao CMD (aspas corretas no Windows via list2cmdline)
                cmd_list = [python_exe.strip(), script.strip()] + list(args)
                command = subprocess.list2cmdline(cmd_list)
                self._run_command(command, working_dir=working_dir, logger=logger)
            else:
                cmd_list = [python_exe.strip(), script.strip()] + list(args)
                completed = subprocess.run(
                    cmd_list,
                    cwd=working_dir,
                    shell=False,
                    capture_output=True,
                    text=True,
                )
                if completed.stdout:
                    logger(f"  stdout: {completed.stdout.strip()}")
                if completed.stderr:
                    logger(f"  stderr: {completed.stderr.strip()}")
                if completed.returncode != 0:
                    raise RuntimeError(f"run_python falhou (returncode={completed.returncode}).")

            self._check_cancel(cancel_event, logger)
            return

        raise ValueError(f"CommandExecutor nao suporta tipo: {st}")

    def _run_command(self, command: str, working_dir: Optional[str], logger: LoggerFn) -> None:
        # shell=True para compatibilidade direta com comandos do Windows
        completed = subprocess.run(
            command,
            cwd=working_dir,
            shell=True,
            capture_output=True,
            text=True,
        )

        if completed.stdout:
            logger(f"  stdout: {completed.stdout.strip()}")
        if completed.stderr:
            logger(f"  stderr: {completed.stderr.strip()}")

        if completed.returncode != 0:
            raise RuntimeError(f"Comando falhou (returncode={completed.returncode}).")

    def _check_cancel(self, cancel_event: threading.Event, logger: LoggerFn) -> None:
        if cancel_event.is_set():
            raise RuntimeError("Execucao cancelada pelo usuario.")

