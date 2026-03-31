import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class TaskRecord:
    name: str
    steps: List[Dict[str, Any]]


def load_tasks(json_path: Path) -> Tuple[List[TaskRecord], Dict[str, Any]]:
    """
    Loads tasks from a JSON file.
    Expected shape:
      [
        {"name": "...", "steps": [ { "type": "...", ... }, ... ]},
        ...
      ]
    """
    json_path = json_path.expanduser()
    if not json_path.exists():
        return [], {"created": False, "path": str(json_path)}

    raw = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("tasks JSON must be a list of {name, steps} objects")

    tasks: List[TaskRecord] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"tasks JSON item at index {i} must be an object")
        name = item.get("name")
        steps = item.get("steps")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"tasks JSON item at index {i} must have a non-empty 'name'")
        if not isinstance(steps, list):
            raise ValueError(f"tasks JSON item at index {i} must have 'steps' as a list")
        tasks.append(TaskRecord(name=name.strip(), steps=steps))

    return tasks, {"created": False, "path": str(json_path)}


def save_tasks(json_path: Path, tasks: List[TaskRecord]) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [{"name": t.name, "steps": t.steps} for t in tasks]
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def upsert_task(
    tasks: List[TaskRecord],
    updated: TaskRecord,
    *,
    edit_original_name: Optional[str] = None,
) -> List[TaskRecord]:
    """
    Atualiza ou acrescenta uma tarefa.

    edit_original_name: ao editar uma tarefa existente, informe o nome **antes** da edicao.
    Assim e possivel **renomear** sem duplicar a entrada (caso contrario o match seria pelo nome novo
    e a tarefa antiga permaneceria na lista).
    Se None (ex.: nova tarefa), substitui a entrada cujo nome e igual a updated.name ou acrescenta.
    """
    new_tasks: List[TaskRecord] = []
    replaced = False
    match_key = edit_original_name.strip() if isinstance(edit_original_name, str) and edit_original_name.strip() else None
    if match_key is None:
        match_key = updated.name

    for t in tasks:
        if t.name == match_key:
            new_tasks.append(updated)
            replaced = True
        else:
            new_tasks.append(t)
    if not replaced:
        new_tasks.append(updated)
    return new_tasks


def delete_task_by_name(tasks: List[TaskRecord], name: str) -> List[TaskRecord]:
    return [t for t in tasks if t.name != name]


def task_to_raw(task: TaskRecord) -> Dict[str, Any]:
    return {"name": task.name, "steps": task.steps}

