from __future__ import annotations

from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout, QWidget


HELP_TEXT = """GUI (PyAutoGUI)
- wait: {"type":"wait","seconds":1.5}
- click_coordinate: {"type":"click_coordinate","x":100,"y":200,"button":"left","clicks":1}
- move_coordinate: {"type":"move_coordinate","x":40,"y":40,"duration":0.4}
- click_image:
  {"type":"click_image","image":"C:/.../botao.png","timeout":60,"grayscale":true,
   "confidence":0.8,"move_duration":0.8,"clicks":1,"retries":2,"retry_wait":1.0}
- click_image_optional: igual ao click_image, mas se nao achar ele segue.
- write: {"type":"write","text":"abc","interval":0.01}
- paste: {"type":"paste","text_file":"C:/.../texto.txt","delay":0.2,"select_all":true}
- press: {"type":"press","key":"enter"}
- hotkey: {"type":"hotkey","keys":["ctrl","v"]}
- process_txt_rows_gui: percorre TXT (colunas separadas por ';') e executa o ciclo fixo:
  F7 -> cola col[1] -> tab -> editar -> mover img1 -> cola col[3] -> mover img2 -> cola col[4]
  -> gravar -> ok -> ok -> fechar
  {"type":"process_txt_rows_gui",
   "txt_path":"C:/proj_automacao/dados.txt",
   "delimiter":";",
   "per_step_timeout":30,
   "step_delay":1,
   "total_timeout":1800,
   "image_edit":"C:/.../editar.png",
   "image_move_1":"C:/.../campo1.png",
   "image_move_2":"C:/.../campo2.png",
   "image_save":"C:/.../gravar.png",
   "image_ok_1":"C:/.../ok1.png",
   "image_ok_2":"C:/.../ok2.png",
   "image_close":"C:/.../fechar.png"}

PYAUTOGUI - TECLAS SIMPLES (press)
Uma tecla por vez. Nomes comuns: enter, tab, esc, space, backspace, delete,
up, down, left, right, home, end, pageup, pagedown, f1 ... f12.
Exemplos:
- Enter: {"type":"press","key":"enter"}
- Tab: {"type":"press","key":"tab"}
- Esc (fechar popup): {"type":"press","key":"esc"}
- Espaco: {"type":"press","key":"space"}

PYAUTOGUI - ATALHOS (hotkey)
Varias teclas ao mesmo tempo. Ordem: modificador(es) + tecla principal.
Exemplos:
- Ctrl+A (selecionar tudo): {"type":"hotkey","keys":["ctrl","a"]}
- Ctrl+C (copiar): {"type":"hotkey","keys":["ctrl","c"]}
- Ctrl+X (recortar): {"type":"hotkey","keys":["ctrl","x"]}
- Ctrl+V (colar): {"type":"hotkey","keys":["ctrl","v"]}
- Ctrl+Z (desfazer): {"type":"hotkey","keys":["ctrl","z"]}
- Ctrl+Y (refazer): {"type":"hotkey","keys":["ctrl","y"]}
- Ctrl+S (salvar): {"type":"hotkey","keys":["ctrl","s"]}
- Ctrl+Enter (enviar em alguns apps): {"type":"hotkey","keys":["ctrl","enter"]}
- Alt+Tab (trocar janela): {"type":"hotkey","keys":["alt","tab"]}
- Alt+F4 (fechar janela): {"type":"hotkey","keys":["alt","f4"]}
- Win+D (mostrar desktop): {"type":"hotkey","keys":["win","d"]}
- Win+L (bloquear PC): {"type":"hotkey","keys":["win","l"]}
- Shift+Tab (voltar campo): {"type":"hotkey","keys":["shift","tab"]}

DICA: prefira o passo "paste" com text_file para colar texto longo; use hotkey ctrl+v
se precisar colar o que ja esta no clipboard do Windows.

WEB (Playwright)
- connect_cdp: {"type":"connect_cdp","endpoint":"http://127.0.0.1:9222","url_contains":"mail.google.com","ensure_url":"https://mail.google.com/"}
- navigate: {"type":"navigate","url":"https://mail.google.com/"}
- wait_for_selector: {"type":"wait_for_selector","selector":"div[aria-label='Escrever']","timeout_ms":60000}
- click: {"type":"click","selector":"div[aria-label='Escrever']"}
- click_optional: {"type":"click_optional","selector":"a:has-text('Fazer login')","timeout_ms":4000}
- fill: {"type":"fill","selector":"input[name='subjectbox']","text_file":"C:/proj_automacao/assunto.txt"}
- upload_file: {"type":"upload_file","selector":"input[type=file]","paths":["C:/a.pdf","C:/b.xlsx"]}
- press (web): {"type":"press","target":"web","key":"Enter"}
- close_browser: {"type":"close_browser"}

BREVO (envio transacional via API)
- send_email_brevo_csv: envia emails para cada linha do CSV (até 1000 no MVP)
  Exemplo:
  {"type":"send_email_brevo_csv",
   "api_key_file":"C:/proj_automacao/brevo_api_key.txt",
   "sender_email":"seu@dominio.com",
   "sender_name":"Seu Nome",
   "csv_path":"C:/proj_automacao/contatos.csv",
   "email_column":"email","name_column":"name",
   "subject_file":"C:/proj_automacao/assunto.txt",
   "body_file":"C:/proj_automacao/corpo_email.txt",
   "attachments_paths":["C:/anexo1.pdf","C:/anexo2.xlsx","C:/anexo3.png"],
   "delay_seconds":0.2}

COMANDOS / SISTEMA
- open_program:
  {"type":"open_program","path":"C:/Program Files/Google/Chrome/Application/chrome.exe",
   "args":["--remote-debugging-port=9222"],"wait":false}
- open_url: {"type":"open_url","url":"https://google.com"}
- run_script: {"type":"run_script","command":"dir","working_dir":"C:/proj_automacao"}
- run_python: executa um arquivo .py (padrao: py launcher, sem shell)
  {"type":"run_python","script":"C:/proj_automacao/mini.py","args":["a1","a2"],
   "working_dir":"C:/proj_automacao","python":"py"}
  Opcional: "python":"python" ou caminho completo do exe; "shell":true usa o mesmo fluxo do CMD.
  Caminho do script pode vir de script_file (veja abaixo).

CAMPOS *_file (carregam texto de arquivo antes de executar)
- text_file -> text
- email_file -> email
- password_file -> password
- command_file -> command
- key_file -> key
- url_file -> url
- path_file -> path
- script_file -> script
- selector_file -> selector
- image_file -> image
- file_trim (padrao true), file_encoding (padrao utf-8)

DICA
- Comece com uma tarefa pequena (3-5 passos), rode e ajuste.
- Para Gmail por imagem, prefira recortes pequenos e unicos.
"""


class StepsHelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Guia de Passos e Recursos")
        self.resize(900, 700)

        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(HELP_TEXT)

        layout = QVBoxLayout()
        layout.addWidget(txt)
        self.setLayout(layout)

