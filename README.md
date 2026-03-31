# Automation Hub (MVP)

App desktop (Windows) para ajudar a executar automacoes locais usando um "hub" de executores:

- GUI: `pyautogui` (mouse/teclado)
- Web: `Playwright`
- Comandos: `subprocess`/`startfile`
- Tarefas: fluxos em JSON (`tasks/tarefas.json`)
- **Roteiro para IA**: `docs/roteiro_ia_tarefas.md` — modelo de pedido e tipos de passo para pedir a uma IA que gere JSON completo; no app use o botão **Roteiro para IA** (ao lado de *Guia de passos*).

## Requisitos

- Windows
- Python (neste ambiente usei `py` launcher)

## Setup

```powershell
cd c:\proj_automacao
py -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python main.py
```

A pasta do ambiente e **`.venv`** (com ponto). Use **`.\\.venv\\Scripts\\Activate.ps1`** — nao `.\venv\...` (sem o ponto o caminho nao existe).

Se o PowerShell bloquear scripts: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

**Se aparecer `ModuleNotFoundError: No module named 'PySide6'`:** o `.venv` existe mas as dependências não foram instaladas. Rode **`instalar_dependencias.bat`** na pasta do projeto (ou `pip install -r requirements.txt` com o venv ativado).

Ou dê duplo clique em **`abrir_automation_hub.bat`** (usa `.venv` ou `venv` se existir). **Depois de fechar o app**, pressione Enter na janela preta para fechá-la. Se a janela **abrir e fechar na hora**, o problema costumava ser o launcher `py` sem `call` no Windows (já corrigido no `.bat`). Erros também vão para **`abrir_hub_ultimo.log`** e falhas graves para **`crash_automation_hub.txt`** na pasta do projeto.

### Primeira vez após clonar (GitHub)

O arquivo **`tasks/tarefas.json`** não é versionado (pode conter caminhos locais, e-mails e segredos). Copie o modelo e edite no app:

```powershell
cd c:\proj_automacao
copy tasks\tarefas.example.json tasks\tarefas.json
```

### Publicar no GitHub

1. Instale o [Git for Windows](https://git-scm.com/download/win) (ou use o [GitHub Desktop](https://desktop.github.com/)). No Windows 11/10 também dá para usar: `winget install --id Git.Git -e --source winget`.
2. **Feche e abra de novo o PowerShell** (ou o Cursor) para o comando `git` entrar no PATH. Se ainda não reconhecer, use o caminho completo: `& "C:\Program Files\Git\cmd\git.exe"`.
3. **Configure seu nome e e-mail** (obrigatório antes do primeiro `commit`):

```powershell
git config --global user.name "Seu Nome"
git config --global user.email "seu@email.com"
```

4. No PowerShell, na pasta do projeto:

```powershell
cd c:\proj_automacao
git init
git branch -M main
git add .
git status
git commit -m "Initial commit: Automation Hub MVP"
```

5. No GitHub: **New repository** (sem README/licença se já existirem localmente), copie a URL HTTPS ou SSH.
6. Envie o código:

```powershell
git remote add origin https://github.com/SEU_USUARIO/SEU_REPO.git
git push -u origin main
```

**Antes do primeiro `push`**, confira `git status`: não devem aparecer `brevo_api_key.txt`, senhas, `tasks/tarefas.json` com dados reais, etc. O `.gitignore` do projeto já exclui os casos mais comuns.

### Agendar tarefa no Windows

No app, selecione uma tarefa e use **Agendar no Windows**: o hub cria uma entrada no **Agendador de Tarefas** (pasta `AutomationHub`) que executa o projeto em modo texto no horario escolhido (diario ou uma vez).

- Em `.scheduler/` sao gerados o `.vbs` (usado pelo Agendador) e um `*_debug.cmd` opcional para testar com console; a execucao agendada usa **pythonw** + `main.py --run-task-file`.
- O PC precisa estar ligado (ou configurar despertar na BIOS) no horario.
- Para testar manualmente no terminal: `python main.py --run-task "Nome exato da tarefa"` ou `python main.py --run-task-file caminho\nome.txt` (1ª linha = nome; use para nomes com acentos).
- Se o agendamento nao executar: abra **`agendado_execucao.log`**, **recrie** o agendamento no app e apague entradas antigas em `AutomationHub` se tiverem sido criadas com versao antiga do app. Execucao: **wscript** (argumento unico `//nologo "...\run_*.vbs"`) + **.vbs** (UTF-16) + **pythonw**. Confira no Agendador se a tarefa esta **habilitada**.
- Se o `.vbs` mostrar **erro 800A0408 / caractere invalido linha 1**: o arquivo foi salvo em encoding que o VBScript nao aceita; atualize o projeto e **recrie** o agendamento (os `.vbs` passam a ser gravados em ANSI/UTF-16 corretos).

Se o `pyautogui` reclamar de `pyscreeze`/`Pillow`, reinstale as dependencias:

```powershell
pip install -U pip
pip install -U pillow pyscreeze pyautogui
```

### Qt / DPI no Windows

Se aparecer `SetProcessDpiAwarenessContext() failed: Acesso negado`, o `main.py` ja forca um modo de DPI compativel (`QT_QPA_PLATFORM=windows:dpiawareness=1`). Se ainda aparecer aviso, defina antes de abrir o app:

`set QT_QPA_PLATFORM=windows:dpiawareness=0` (PowerShell: `$env:QT_QPA_PLATFORM="windows:dpiawareness=0"`).

## Observacao (Google / Gmail)

Para Gmail/Google, o login automatizado pode ser bloqueado com a mensagem de "navegador nao seguro".
O app tenta abrir o **Chrome instalado** com um **perfil persistente** em `./.profiles/playwright`.
Na primeira vez, faca login uma vez; nas proximas execucoes a sessao tende a ser reutilizada.

## Modo hibrido (PyAutoGUI + Playwright)

Para o Playwright controlar um Chrome **ja aberto**, voce precisa iniciar o Chrome com CDP habilitado:

```powershell
"C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="C:\proj_automacao\.profiles\chrome_cdp"
```

Depois disso, uma tarefa pode abrir o Gmail via PyAutoGUI e usar `connect_cdp` para o Playwright assumir o controle
da aba (seletor/inputs/anexos) com mais robustez.

## Tipos de passos (MVP)

Campos opcionais `*_file` (carrega texto de arquivo antes de executar):
- `text_file`: carrega conteúdo e injeta em `text` (ex.: para `fill` e `write`)
- `email_file`: injeta em `email` (útil para futuros passos de login)
- `password_file`: injeta em `password` (útil para futuros passos de login)
- `command_file`: injeta em `command`
- `key_file`: injeta em `key`
- `url_file`: injeta em `url`
- `path_file`: injeta em `path`
- `script_file`: injeta em `script` (útil para `run_python`)
- `selector_file`: injeta em `selector`
- `image_file`: injeta em `image`

Opcionalmente use:
- `file_trim` (`true`/`false`, padrão `true`)
- `file_encoding` (padrão `utf-8`)

GUI:
- `open_program`: `{ "type":"open_program", "path":"...", "args":[...], "wait":false }`
- `wait`: `{ "type":"wait", "seconds": 2 }`
- `click_coordinate`: `{ "type":"click_coordinate", "x": 100, "y": 200, "button":"left", "clicks":1 }`
- Retry do `click_coordinate`: `retries` (ex.: 2) e `retry_wait` (ex.: 0.6)
- `move_coordinate`: `{ "type":"move_coordinate", "x": 40, "y": 40, "duration":0.4 }`
- `click_image`: `{ "type":"click_image", "image":"C:/.../botao.png", "timeout":10, "confidence":0.8, "grayscale":false }` (confidence pode depender de OpenCV)
- Extras do `click_image`: `clicks` (ex.: 2), `interval` (ex.: 0.1), `button` (ex.: "left"), `move_duration` (ex.: 0.6)
- Retry do `click_image`: `retries` (ex.: 2) e `retry_wait` (ex.: 1.0)
- `click_image_optional`: igual `click_image`, mas se não encontrar dentro do `timeout`, ele apenas segue.
- `write`: `{ "type":"write", "text":"...", "interval":0.01 }`
- `press`: `{ "type":"press", "key":"enter" }` (para web use `target:"web"`)
- `hotkey`: `{ "type":"hotkey", "keys":["ctrl","v"] }`
- `paste`: `{ "type":"paste", "text_file":"C:/texto.txt" }` (cola via clipboard + Ctrl+V)
- `process_txt_rows_gui`: processa TXT linha a linha e executa ciclo GUI fixo:
  `F7 -> cola col[1] -> tab -> click[editar] -> move[img1] -> cola col[3] -> move[img2] -> cola col[4] -> click[gravar] -> click[ok] -> click[ok] -> click[fechar]`
  Exemplo:
  `{ "type":"process_txt_rows_gui", "txt_path":"C:/proj_automacao/dados.txt", "delimiter":";", "per_step_timeout":30, "step_delay":1, "total_timeout":1800, "image_edit":"C:/.../editar.png", "image_move_1":"C:/.../campo1.png", "image_move_2":"C:/.../campo2.png", "image_save":"C:/.../gravar.png", "image_ok_1":"C:/.../ok1.png", "image_ok_2":"C:/.../ok2.png", "image_close":"C:/.../fechar.png" }`
  - `per_step_timeout` (padrao `30s`) aplica em cada acao do ciclo.
  - `step_delay` (padrao `1s`) aplica entre acoes.
  - `total_timeout` (opcional) encerra o processamento total e registra no log a ultima linha processada.
  - Se a imagem de movimento falhar, opcionalmente defina fallback por coordenada: `fallback_move_1_x`/`fallback_move_1_y` e `fallback_move_2_x`/`fallback_move_2_y`.
- `for_each_txt_row`: loop por linha com subpassos normais (quebra em passos menores e log detalhado).
  - Placeholders em strings: `{{col1}}`, `{{col2}}`, `{{col3}}`, `{{col4}}`... e `{{line}}`.
  - Exemplo: `{ "type":"for_each_txt_row", "txt_path":"C:/dados.csv", "delimiter":",", "skip_lines":1, "total_timeout":1800, "steps":[{"type":"press","key":"f7"},{"type":"paste","text":"{{col1}}"}] }`
 - Fallback por erro (em qualquer passo):
  - `continue_on_error: true` -> ignora o erro e segue.
  - `on_error_steps: [ ... ]` -> executa passos alternativos quando falhar.
  - `on_error_log: "mensagem"` -> adiciona mensagem no log ao cair no fallback.
  - Exemplo:
    `{ "type":"click_image", "image":"C:/botao.png", "timeout":5, "continue_on_error":true, "on_error_steps":[{"type":"press","key":"esc"},{"type":"wait","seconds":1}] }`

Logs de screenshot em erro (`assets/debug`):
- Os arquivos de debug usam nomes fixos e são sobrescritos a cada execução (não acumulam por timestamp), por exemplo: `click_image_fail_passo_2.png`, `click_image_fail_linha_3_subpasso_21.png`, `process_txt_rows_gui_fail.png`, `error_<nome_da_tarefa>.png`.

Comandos:
- `open_url`: `{ "type":"open_url", "url":"https://..." }`
- `run_script`: `{ "type":"run_script", "command":"dir" }` (comportamento via `shell=True`)
- `run_python`: `{ "type":"run_python", "script":"C:/proj/mini.py", "args":["a1"], "working_dir":"C:/proj", "python":"py" }`
  - Executa `py script.py args...` (padrão `python`/`python_exe`: `py`; pode usar `"python":"python"` ou caminho do exe)
  - `"shell": true` monta a linha como no CMD (`subprocess.list2cmdline` + `shell=True`)
  - Caminho do script também aceita o campo `path` em vez de `script`

Web (Playwright):
- `navigate`: `{ "type":"navigate", "url":"https://..." }`
- `click`: `{ "type":"click", "selector":"css=a#btn" }`
- `fill`: `{ "type":"fill", "selector":"input[name=q]", "text":"..." }`
- Exemplo com arquivo: `{ "type":"fill", "selector":"input[name=q]", "text_file":"C:/segredos/texto.txt" }`
- `wait_for_selector`: `{ "type":"wait_for_selector", "selector":"css=input[name=q]", "timeout_ms":30000 }`
- `upload_file`: `{ "type":"upload_file", "selector":"input[type=file]", "paths":["C:/img1.png","C:/img2.jpg"] }`
- `close_browser`: `{ "type":"close_browser" }` (encerra o navegador Playwright no meio da tarefa)
- `press`: `{ "type":"press", "key":"Enter", "target":"web" }`

## Cancelamento

O botao `Cancelar` para a execucao entre passos (o executor checa o cancel antes de cada passo).

## Brevo (Sendinblue) - Envio robusto por CSV

Se você quiser mandar e-mail sem automação de navegador, dá para usar o executor `send_email_brevo_csv`.

Passo (exemplo):
```json
{
  "type": "send_email_brevo_csv",
  "api_key_file": "C:/proj_automacao/brevo_api_key.txt",
  "sender_email": "seu@dominio.com",
  "sender_name": "Seu Nome",
  "csv_path": "C:/proj_automacao/contatos.csv",
  "email_column": "email",
  "name_column": "name",
  "subject_file": "C:/proj_automacao/assunto.txt",
  "body_file": "C:/proj_automacao/corpo_email.txt",
  "attachments_paths": ["C:/anexo1.pdf","C:/anexo2.xlsx","C:/anexo3.png"],
  "delay_seconds": 0.2
}
```

CSV esperado (header na 1ª linha):
- obrigatório: `email` (ou ajuste `email_column`)
- opcional: `name`, `subject`, `body` (ou ajuste `name_column`, `subject_column`, `body_column`)

## Captura de imagens (PyAutoGUI)

Na tela principal existe o botao `Capturar imagem`, que permite selecionar uma area da tela e salvar um PNG em
`assets/images_referencia/`. O caminho do arquivo e copiado para o clipboard para colar direto no JSON (campo `image`)
de um passo `click_image`.

Opcionalmente, use `Capturar coordenada`: apos 3 segundos ele captura a posicao atual do mouse e copia um snippet JSON
de `click_coordinate` para colar no editor de tarefas.

#   m a r o p e d a s i  
 