"""
Definicoes de campos por tipo de passo para o editor visual.
Cada tipo lista os campos mostrados apos selecionar o Type.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    kind: str  # path | dir | text | multiline | float | int | bool | lines | keys
    optional: bool = True
    default: Any = None
    hint: str = ""


# Ordem: categorias para o combo (optgroup seria ideal; usamos prefixo no texto)
STEP_TYPE_LABELS: List[Tuple[str, str]] = [
    # GUI
    ("wait", "GUI — wait (pausa)"),
    ("click_coordinate", "GUI — click_coordinate"),
    ("move_coordinate", "GUI — move_coordinate"),
    ("click_image", "GUI — click_image"),
    ("click_image_optional", "GUI — click_image_optional"),
    ("write", "GUI — write (digitar)"),
    ("press", "GUI — press (tecla)"),
    ("hotkey", "GUI — hotkey (atalho)"),
    ("paste", "GUI — paste (colar via clipboard)"),
    ("process_txt_rows_gui", "GUI — process_txt_rows_gui (TXT linha a linha)"),
    # Comandos
    ("open_program", "Comando — open_program"),
    ("open_url", "Comando — open_url"),
    ("run_script", "Comando — run_script (CMD)"),
    ("run_python", "Comando — run_python"),
    # Web
    ("connect_cdp", "Web — connect_cdp (Chrome ja aberto)"),
    ("navigate", "Web — navigate"),
    ("click", "Web — click"),
    ("click_optional", "Web — click_optional"),
    ("fill", "Web — fill"),
    ("wait_for_selector", "Web — wait_for_selector"),
    ("upload_file", "Web — upload_file"),
    ("press_web", "Web — press (tecla no navegador)"),
    ("close_browser", "Web — close_browser"),
    # Outros
    ("close_app", "Sistema — close_app (fecha o hub)"),
    ("send_email_brevo_csv", "Brevo — send_email_brevo_csv"),
]

# press_web e um alias de UI: serializa como type press + target web
ALIAS_TYPES = {"press_web"}


def step_type_for_storage(ui_type: str) -> str:
    if ui_type == "press_web":
        return "press"
    return ui_type


def ui_type_from_step(step: Dict[str, Any]) -> str:
    t = step.get("type")
    if not isinstance(t, str):
        return "wait"
    if t == "press" and step.get("target") == "web":
        return "press_web"
    return t


def fields_for_ui_type(ui_type: str) -> List[FieldDef]:
    return STEP_FIELDS.get(ui_type, [])


STEP_FIELDS: Dict[str, List[FieldDef]] = {
    "wait": [
        FieldDef("seconds", "Segundos", "float", optional=False, default=1.0),
    ],
    "click_coordinate": [
        FieldDef("x", "X", "int", optional=False, default=0),
        FieldDef("y", "Y", "int", optional=False, default=0),
        FieldDef("button", "Botao (left/right/middle)", "text", optional=True, default="left"),
        FieldDef("clicks", "Cliques", "int", optional=True, default=1),
        FieldDef("interval", "Intervalo entre cliques (s)", "float", optional=True, default=0),
        FieldDef("retries", "Retentativas", "int", optional=True, default=0),
        FieldDef("retry_wait", "Espera entre retentativas (s)", "float", optional=True, default=0.6),
    ],
    "move_coordinate": [
        FieldDef("x", "X", "int", optional=False, default=0),
        FieldDef("y", "Y", "int", optional=False, default=0),
        FieldDef("duration", "Duracao movimento (s)", "float", optional=True, default=0.3),
    ],
    "click_image": [
        FieldDef("image", "Imagem (PNG referencia)", "path", optional=False),
        FieldDef("timeout", "Timeout (s)", "float", optional=True, default=10),
        FieldDef("poll_interval", "Intervalo de busca (s)", "float", optional=True, default=0.5),
        FieldDef("grayscale", "Escala de cinza", "bool", optional=True, default=False),
        FieldDef("confidence", "Confianca 0-1 (vazio = padrao)", "text", optional=True),
        FieldDef("clicks", "Cliques", "int", optional=True, default=1),
        FieldDef("interval", "Intervalo entre cliques", "float", optional=True, default=0),
        FieldDef("button", "Botao", "text", optional=True, default="left"),
        FieldDef("move_duration", "Duracao mover ate imagem (s)", "float", optional=True, default=0),
        FieldDef("retries", "Retentativas", "int", optional=True, default=0),
        FieldDef("retry_wait", "Espera entre retentativas (s)", "float", optional=True, default=1.0),
        FieldDef("debug_on_fail", "Screenshot se falhar", "bool", optional=True, default=True),
    ],
    "click_image_optional": [
        FieldDef("image", "Imagem (PNG referencia)", "path", optional=False),
        FieldDef("timeout", "Timeout (s)", "float", optional=True, default=3),
        FieldDef("poll_interval", "Intervalo de busca (s)", "float", optional=True, default=0.3),
        FieldDef("grayscale", "Escala de cinza", "bool", optional=True, default=False),
        FieldDef("confidence", "Confianca 0-1 (vazio = padrao)", "text", optional=True),
        FieldDef("clicks", "Cliques", "int", optional=True, default=1),
        FieldDef("interval", "Intervalo entre cliques", "float", optional=True, default=0),
        FieldDef("button", "Botao", "text", optional=True, default="left"),
        FieldDef("move_duration", "Duracao mover (s)", "float", optional=True, default=0),
        FieldDef("retries", "Retentativas", "int", optional=True, default=0),
        FieldDef("retry_wait", "Espera entre retentativas (s)", "float", optional=True, default=0.6),
    ],
    "write": [
        FieldDef("text", "Texto", "multiline", optional=False),
        FieldDef("interval", "Intervalo entre teclas (s)", "float", optional=True, default=0),
    ],
    "press": [
        FieldDef("key", "Tecla (ex: enter, tab)", "text", optional=False),
    ],
    "hotkey": [
        FieldDef(
            "keys",
            "Teclas (separadas por virgula: ctrl, v)",
            "keys",
            optional=False,
            hint="Ex: ctrl, shift, s",
        ),
    ],
    "paste": [
        FieldDef("text", "Texto a colar", "multiline", optional=False),
        FieldDef("delay", "Atraso antes de Ctrl+V (s)", "float", optional=True, default=0.1),
        FieldDef("select_all", "Ctrl+A antes de colar", "bool", optional=True, default=False),
    ],
    "process_txt_rows_gui": [
        FieldDef("txt_path", "Arquivo TXT", "path", optional=False),
        FieldDef("delimiter", "Delimitador", "text", optional=True, default=";"),
        FieldDef("file_encoding", "Encoding do arquivo", "text", optional=True, default="utf-8"),
        FieldDef("skip_lines", "Pular N linhas do inicio", "int", optional=True, default=0),
        FieldDef("skip_empty_lines", "Pular linhas vazias", "bool", optional=True, default=True),
        FieldDef("per_step_timeout", "Timeout por acao (s)", "float", optional=True, default=30.0),
        FieldDef("step_delay", "Delay entre acoes (s)", "float", optional=True, default=1.0),
        FieldDef("delay_after_move_1", "Delay extra apos LOCALIZACAO (s)", "float", optional=True),
        FieldDef("total_timeout", "Timeout total do processamento (s)", "float", optional=True),
        FieldDef("image_edit", "Imagem editar", "path", optional=False),
        FieldDef("image_move_1", "Imagem mover #1 (opcional com coordenada)", "path", optional=True),
        FieldDef("image_move_2", "Imagem mover #2 (opcional com coordenada)", "path", optional=True),
        FieldDef("fallback_move_1_x", "Fallback mover #1 X", "int", optional=True),
        FieldDef("fallback_move_1_y", "Fallback mover #1 Y", "int", optional=True),
        FieldDef("fallback_move_2_x", "Fallback mover #2 X", "int", optional=True),
        FieldDef("fallback_move_2_y", "Fallback mover #2 Y", "int", optional=True),
        FieldDef("image_save", "Imagem gravar", "path", optional=False),
        FieldDef("image_ok_1", "Imagem ok #1", "path", optional=False),
        FieldDef("image_ok_2", "Imagem ok #2", "path", optional=False),
        FieldDef("image_close", "Imagem fechar", "path", optional=False),
        FieldDef("poll_interval", "Intervalo busca imagem (s)", "float", optional=True, default=0.5),
        FieldDef("grayscale", "Escala de cinza", "bool", optional=True, default=False),
        FieldDef("confidence", "Confianca 0-1 (vazio = padrao)", "text", optional=True),
        FieldDef("debug_on_fail", "Screenshot se falhar", "bool", optional=True, default=True),
    ],
    "open_program": [
        FieldDef("path", "Executavel / programa", "path", optional=False),
        FieldDef("args", "Argumentos (um por linha)", "lines", optional=True),
        FieldDef("working_dir", "Pasta de trabalho", "dir", optional=True),
        FieldDef("wait", "Esperar o programa terminar", "bool", optional=True, default=False),
    ],
    "open_url": [
        FieldDef("url", "URL", "text", optional=False),
    ],
    "run_script": [
        FieldDef("command", "Comando (CMD)", "multiline", optional=False),
        FieldDef("working_dir", "Pasta de trabalho", "dir", optional=True),
    ],
    "run_python": [
        FieldDef("script", "Arquivo .py", "path", optional=False),
        FieldDef("args", "Argumentos (um por linha)", "lines", optional=True),
        FieldDef("working_dir", "Pasta de trabalho", "dir", optional=True),
        FieldDef("python", "Executavel (py, python...)", "text", optional=True, default="py"),
        FieldDef("shell", "Rodar via shell (CMD)", "bool", optional=True, default=False),
    ],
    "connect_cdp": [
        FieldDef("endpoint", "Endpoint CDP", "text", optional=True, default="http://127.0.0.1:9222"),
        FieldDef("url_contains", "Filtrar aba por URL contem", "text", optional=True),
        FieldDef("ensure_url", "Navegar para URL se preciso", "text", optional=True),
    ],
    "navigate": [
        FieldDef("url", "URL", "text", optional=False),
    ],
    "click": [
        FieldDef("selector", "Seletor CSS", "text", optional=False),
    ],
    "click_optional": [
        FieldDef("selector", "Seletor CSS", "text", optional=False),
        FieldDef("timeout_ms", "Timeout (ms)", "int", optional=True, default=2000),
    ],
    "fill": [
        FieldDef("selector", "Seletor CSS", "text", optional=False),
        FieldDef("text", "Texto", "multiline", optional=True),
        FieldDef("email", "E-mail (alternativa a text)", "text", optional=True),
        FieldDef("password", "Senha (alternativa)", "text", optional=True),
    ],
    "wait_for_selector": [
        FieldDef("selector", "Seletor CSS", "text", optional=False),
        FieldDef("timeout_ms", "Timeout (ms)", "int", optional=True, default=30000),
    ],
    "upload_file": [
        FieldDef("selector", "Seletor do input file", "text", optional=False),
        FieldDef("paths", "Arquivos (um caminho por linha)", "lines", optional=False),
    ],
    "press_web": [
        FieldDef("key", "Tecla (ex: Enter)", "text", optional=False),
    ],
    "close_browser": [],
    "close_app": [],
    "send_email_brevo_csv": [
        FieldDef("api_key", "API key Brevo (texto)", "multiline", optional=True),
        FieldDef("api_key_file", "Ou arquivo da API key", "path", optional=True),
        FieldDef("sender_email", "E-mail remetente (verificado)", "text", optional=False),
        FieldDef("sender_name", "Nome remetente", "text", optional=True),
        FieldDef("csv_path", "Arquivo CSV", "path", optional=False),
        FieldDef("email_column", "Coluna e-mail", "text", optional=True, default="email"),
        FieldDef("name_column", "Coluna nome", "text", optional=True, default="name"),
        FieldDef("subject_column", "Coluna assunto (opcional)", "text", optional=True, default="subject"),
        FieldDef("body_column", "Coluna corpo (opcional)", "text", optional=True, default="body"),
        FieldDef("subject_file", "Arquivo assunto global", "path", optional=True),
        FieldDef("body_file", "Arquivo corpo global", "path", optional=True),
        FieldDef("attachments_paths", "Anexos (um caminho por linha, max 3)", "lines", optional=True),
        FieldDef("delay_seconds", "Atraso entre envios (s)", "float", optional=True, default=0.2),
        FieldDef("limit", "Limite de linhas (opcional)", "int", optional=True),
        FieldDef("csv_delimiter", "Delimitador CSV (; ou ,)", "text", optional=True),
    ],
}


def all_step_types_ordered() -> List[str]:
    return [t for t, _ in STEP_TYPE_LABELS]


def step_supported_by_form(step: Dict[str, Any]) -> bool:
    """Passos com tipo desconhecido ou sem schema usam editor JSON bruto."""
    if not isinstance(step, dict):
        return False
    ui = ui_type_from_step(step)
    return ui in STEP_FIELDS
