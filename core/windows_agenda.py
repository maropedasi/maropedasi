"""
Integracao com o Agendador de Tarefas do Windows (schtasks).
Gera um .cmd na pasta .scheduler/ para evitar problemas de aspas na linha de comando.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from typing import Tuple

TASK_FOLDER = "AutomationHub"


def _sanitize_scheduler_name(name: str) -> str:
    # Nome da tarefa no Windows (sem caracteres proibidos)
    s = re.sub(r'[<>:"/\\|?*]', "_", name.strip())
    s = re.sub(r"\s+", " ", s).strip()
    return s[:200] or "Tarefa"


def _resolve_python_for_schedule(app_root: Path) -> Path:
    """
    Preferir sempre o .venv do projeto (o Agendador nao usa o mesmo PATH do seu terminal).
    """
    venv_py = (app_root / ".venv" / "Scripts" / "python.exe").resolve()
    if venv_py.exists():
        return venv_py
    alt = (app_root / "venv" / "Scripts" / "python.exe").resolve()
    if alt.exists():
        return alt
    return Path(sys.executable).resolve()


def _resolve_pythonw_for_schedule(app_root: Path) -> Path:
    """
    pythonw.exe nao abre janela de console (importante para PyAutoGUI no agendamento).
    """
    venv = (app_root / ".venv" / "Scripts" / "pythonw.exe").resolve()
    if venv.exists():
        return venv
    alt = (app_root / "venv" / "Scripts" / "pythonw.exe").resolve()
    if alt.exists():
        return alt
    return _resolve_python_for_schedule(app_root)


def _vbs_escape_path(p: Path) -> str:
    return str(p.resolve()).replace('"', '""')


def _write_vbs_run_pythonw_direct(
    work_dir: Path,
    py: Path,
    main_py: Path,
    name_file: Path,
    vbs_path: Path,
) -> None:
    """
    Inicia apenas pythonw + main.py --run-task-file (SEM cmd.exe).
    cmd /c ainda abria janela preta em alguns PCs e roubava o foco do PyAutoGUI.
    """
    wd = _vbs_escape_path(work_dir)
    p_py = _vbs_escape_path(py)
    p_main = _vbs_escape_path(main_py)
    p_nf = _vbs_escape_path(name_file)
    content = "\r\n".join(
        [
            'Set sh = CreateObject("Wscript.Shell")',
            f'sh.CurrentDirectory = "{wd}"',
            "Dim p, m, nf",
            f'p = "{p_py}"',
            f'm = "{p_main}"',
            f'nf = "{p_nf}"',
            'sh.Run Chr(34) & p & Chr(34) & " " & Chr(34) & m & Chr(34) & " --run-task-file " & Chr(34) & nf & Chr(34), 0, True',
        ]
    )
    _write_vbs_file_windows(vbs_path, content)


def _write_vbs_file_windows(vbs_path: Path, content: str) -> None:
    """
    WSH: UTF-8 com BOM quebra (800A0408). CP1252 falha com alguns caminhos.
    UTF-16 (com BOM) e o formato Unicode suportado pelo VBScript no Windows.
    """
    vbs_path.write_text(content, encoding="utf-16")


def _wscript_exe() -> Path:
    return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wscript.exe"


def write_launcher_cmd(app_root: Path, task_name: str) -> Tuple[Path, Path]:
    """
    Cria:
      - task_*.name.txt (UTF-8) com o nome da tarefa
      - run_*.vbs: chama **pythonw.exe** direto (sem CMD) — janela 0 = oculta
      - run_*_debug.cmd: opcional, so para testar manualmente com console

    Retorna (debug_cmd, vbs) — a tarefa agendada deve usar o **.vbs**.
    """
    sched = app_root / ".scheduler"
    sched.mkdir(exist_ok=True)
    tag = hashlib.sha256(task_name.encode("utf-8")).hexdigest()[:16]
    name_file = sched / f"task_{tag}.name.txt"
    cmd_path = sched / f"run_{tag}_debug.cmd"
    vbs_path = sched / f"run_{tag}.vbs"

    name_file.write_text(task_name.strip() + "\n", encoding="utf-8")

    py = _resolve_pythonw_for_schedule(app_root)
    main_py = (app_root / "main.py").resolve()
    root = app_root.resolve()
    log = (app_root / "agendado_execucao.log").resolve()
    nf = str(name_file.resolve())

    _write_vbs_run_pythonw_direct(root, py, main_py, name_file, vbs_path)

    # Debug manual: duplo clique mostra console (nao para agendamento)
    content_debug = "\r\n".join(
        [
            "@echo off",
            f'cd /d "{root}"',
            f'echo. >> "{log}"',
            "echo === DEBUG manual %date% %time% === >> \"" + str(log) + "\"",
            f'echo Python usado: {py} >> "{log}"',
            f'"{py}" "{main_py}" --run-task-file "{nf}" >> "{log}" 2>&1',
            f'echo Codigo saida: %ERRORLEVEL% >> "{log}"',
            "pause",
        ]
    )
    cmd_path.write_text(content_debug, encoding="utf-8")
    return cmd_path, vbs_path


def scheduled_task_id(safe_name: str) -> str:
    # schtasks /TN e o Agendador usam caminho tipo \Pasta\Nome
    return f"\\{TASK_FOLDER}\\{safe_name}"


def _ps_single_quote(s: str) -> str:
    """Escape para string entre aspas simples no PowerShell."""
    return s.replace("'", "''")


def _ps_new_scheduled_task_action_wscript(vbs_path: str) -> str:
    """
    Fragmento PowerShell para New-ScheduledTaskAction.
    -Argument deve ser *uma* System.String. Montamos a linha inteira em Python:
    '//nologo "C:\\...\\script.vbs"' e passamos numa unica string entre aspas simples.
    """
    arg_line = f'//nologo "{vbs_path}"'
    return (
        f"$Action = New-ScheduledTaskAction -Execute '{_ps_single_quote(str(_wscript_exe()))}' "
        f"-Argument '{_ps_single_quote(arg_line)}'"
    )


def register_daily(
    app_root: Path,
    automation_task_name: str,
    hour: int,
    minute: int,
) -> Tuple[str, str]:
    """
    Registra execucao diaria no horario local (PowerShell, mesmo fluxo que 'uma vez').
    schtasks /TR com wscript era fragil em alguns Windows.
    """
    _cmd_path, vbs_path = write_launcher_cmd(app_root, automation_task_name)
    safe = _sanitize_scheduler_name(automation_task_name)
    tn = scheduled_task_id(safe)
    st = f"{hour:02d}:{minute:02d}"
    vbs = str(vbs_path.resolve())

    # Data ficticia: o gatilho -Daily so usa a parte do horario
    ps = (
        "$ErrorActionPreference = 'Stop'; "
        f"Unregister-ScheduledTask -TaskName '{_ps_single_quote(safe)}' -TaskPath '\\{TASK_FOLDER}' "
        f"-Confirm:$false -ErrorAction SilentlyContinue; "
        f"{_ps_new_scheduled_task_action_wscript(vbs)}; "
        f"$at = Get-Date -Year 2000 -Month 1 -Day 1 -Hour {hour} -Minute {minute} -Second 0; "
        f"$Trigger = New-ScheduledTaskTrigger -Daily -At $at; "
        f"Register-ScheduledTask -TaskName '{_ps_single_quote(safe)}' -TaskPath '\\{TASK_FOLDER}' "
        f"-Action $Action -Trigger $Trigger -Force"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or f"codigo {proc.returncode}"
        raise RuntimeError(f"Agendamento diario (PowerShell) falhou: {err}")
    return tn, proc.stdout.strip() or f"Tarefa criada: {tn} as {st} (diaria)."


def register_once(
    app_root: Path,
    automation_task_name: str,
    hour: int,
    minute: int,
    day_month: int,
    month: int,
    year: int,
) -> Tuple[str, str]:
    """
    Uma execucao em data/hora especifica.
    Usa PowerShell (Register-ScheduledTask) em vez de schtasks /SD, porque o formato de data
    do schtasks depende do idioma do Windows (PT-BR = dd/mm/aaaa; EN-US = mm/dd/aaaa) e gerava
    'data inicial invalida'.
    """
    _cmd_path, vbs_path = write_launcher_cmd(app_root, automation_task_name)
    safe = _sanitize_scheduler_name(automation_task_name)
    tn = scheduled_task_id(safe)
    vbs = str(vbs_path.resolve())

    when = datetime(year, month, day_month, hour, minute, 0)
    if when <= datetime.now():
        raise RuntimeError(
            "Data/hora no passado: escolha um momento futuro para agendamento 'Uma vez'."
        )

    ps = (
        "$ErrorActionPreference = 'Stop'; "
        f"Unregister-ScheduledTask -TaskName '{_ps_single_quote(safe)}' -TaskPath '\\{TASK_FOLDER}' "
        f"-Confirm:$false -ErrorAction SilentlyContinue; "
        f"{_ps_new_scheduled_task_action_wscript(vbs)}; "
        f"$Trigger = New-ScheduledTaskTrigger -Once -At "
        f"(Get-Date -Year {year} -Month {month} -Day {day_month} "
        f"-Hour {hour} -Minute {minute} -Second 0); "
        f"Register-ScheduledTask -TaskName '{_ps_single_quote(safe)}' -TaskPath '\\{TASK_FOLDER}' "
        f"-Action $Action -Trigger $Trigger -Force"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or f"codigo {proc.returncode}"
        raise RuntimeError(f"Agendamento (PowerShell) falhou: {err}")
    st = f"{hour:02d}:{minute:02d}"
    sd = f"{day_month:02d}/{month:02d}/{year}"
    return tn, proc.stdout.strip() or f"Tarefa criada: {tn} em {sd} {st} (uma vez)."


def delete_scheduled_task(task_id: str) -> None:
    proc = subprocess.run(
        ["schtasks", "/Delete", "/TN", task_id, "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip() or f"codigo {proc.returncode}"
        raise RuntimeError(f"Nao foi possivel remover: {err}")
