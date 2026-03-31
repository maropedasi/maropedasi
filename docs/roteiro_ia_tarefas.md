# Roteiro para IA — criar tarefas no Automation Hub

Use este documento quando pedir a uma IA (ChatGPT, Copilot, etc.) para **montar ou completar** uma automação compatível com este app.

---

## 1. Formato dos dados

- As tarefas ficam em **`tasks/tarefas.json`** (lista JSON).
- Cada item tem:
  - **`name`**: string, nome único da tarefa (o que aparece na lista do app).
  - **`steps`**: lista de objetos; cada objeto é **um passo** com `"type"` obrigatório e campos específicos do tipo.

Exemplo mínimo:

```json
[
  {
    "name": "Exemplo abrir site e esperar",
    "steps": [
      { "type": "open_url", "url": "https://example.com" },
      { "type": "wait", "seconds": 2 }
    ]
  }
]
```

---

## 2. O que pedir à IA (modelo de pedido)

Copie e adapte:

1. **Objetivo** em linguagem natural (ex.: “abrir Excel, colar dados do clipboard e salvar”).
2. **Ambiente**: Windows, resolução se for relevante para cliques por imagem/coordenada.
3. **Apps envolvidos** (Chrome, Excel, site X).
4. **Se for automação web com Chrome já aberto**: dizer que deve usar **`connect_cdp`** com porta **9222** (e que o Chrome foi aberto com `--remote-debugging-port=9222`).
5. **Pedir explicitamente**: “Responda só com JSON válido no formato do Automation Hub: array com um objeto `{ \"name\", \"steps\" }`, usando apenas tipos de passo listados no roteiro do projeto.”

---

## 3. Categorias de passos (visão geral)

| Categoria | Tipos principais | Uso |
|-----------|------------------|-----|
| **GUI (tela / PyAutoGUI)** | `wait`, `click_coordinate`, `move_coordinate`, `click_image`, `click_image_optional`, `write`, `press`, `hotkey`, `paste` | Qualquer janela do Windows; clique por **coordenada** ou **imagem PNG** em `assets/images_referencia/`. |
| **Comando / sistema** | `open_program`, `open_url`, `run_script`, `run_python` | Abrir programas, URLs, CMD ou script `.py`. |
| **Web (Playwright via CDP)** | `connect_cdp`, `navigate`, `click`, `click_optional`, `fill`, `wait_for_selector`, `upload_file`, `press`+`target`+`web`, `close_browser` | Navegador já controlável por Chrome DevTools Protocol. |
| **E-mail (Brevo)** | `send_email_brevo_csv` | Envio em massa a partir de CSV + API Brevo. |
| **Sistema** | `close_app` | Encerra o hub após a tarefa (se configurado no fluxo). |

---

## 4. Campos obrigatórios por tipo (resumo)

Inclua sempre `"type"`. Campos sem default razoável devem ser preenchidos.

- **wait** → `seconds` (número).
- **click_coordinate** → `x`, `y` (inteiros); opcionais: `button`, `clicks`, `interval`.
- **move_coordinate** → `x`, `y`; opcional: `duration`.
- **click_image** / **click_image_optional** → `image` (caminho do PNG); opcionais: `timeout`, `confidence`, `grayscale`, `clicks`, `retries`, etc.
- **write** → `text` (string; pode ser multilinha).
- **paste** → `text` (conteúdo a colar); opcionais: `delay`, `select_all`.
- **press** (desktop) → `key` (ex.: `"enter"`, `"tab"`).
- **hotkey** → `keys` como **array** no JSON: `["ctrl","c"]` (no editor visual vira lista separada por vírgula).
- **open_program** → `path`; opcionais: `args` (array), `working_dir`, `wait`.
- **open_url** → `url`.
- **run_script** → `command` (texto do CMD); opcional: `working_dir`.
- **run_python** → `script` (caminho `.py`); opcionais: `args`, `working_dir`, `python`, `shell`.
- **connect_cdp** → opcionais: `endpoint` (padrão `http://127.0.0.1:9222`), `url_contains`, `ensure_url`.
- **navigate** → `url`.
- **click** / **click_optional** (web) → `selector` (CSS); `click_optional` aceita `timeout_ms`.
- **fill** → `selector`; um de: `text`, `email`, `password` (ou equivalentes `*_file`).
- **wait_for_selector** → `selector`; opcional: `timeout_ms`.
- **upload_file** → `selector`, `paths` (array de caminhos).
- **Tecla no navegador** → objeto com `"type":"press"`, `"target":"web"`, `"key":"Enter"` (nome exato do tipo no JSON é `press`, não `press_web`).
- **close_browser** → só `{ "type": "close_browser" }`.
- **close_app** → só `{ "type": "close_app" }`.
- **send_email_brevo_csv** → `sender_email`, `csv_path`; API via `api_key` ou `api_key_file`; colunas e ficheiros opcionais conforme necessidade.

---

## 5. Ficheiros externos (`*_file`)

O motor pode carregar texto de ficheiro antes de executar (útil para senhas e textos longos). Exemplos de pares:

- `text_file` → preenche `text`
- `email_file` → `email`
- `password_file` → `password`
- `command_file` → `command`
- `image_file` → `image`
- `script_file` → `script`
- `selector_file` → `selector`

Se a IA sugerir `*_file`, os caminhos devem ser **absolutos ou relativos ao projeto** de forma consistente no Windows.

---

## 6. Boas práticas para a IA gerar passos úteis

1. **Ordem lógica**: abrir programa/URL → `wait` → clicar/preencher → confirmar.
2. **Esperas**: após abrir janelas ou páginas, usar **`wait`** (1–3 s) ou **`wait_for_selector`** na web.
3. **Cliques na mesma máquina**: preferir **`click_image`** com recorte pequeno e único; para posições fixas, **`click_coordinate`** (o utilizador pode usar **Capturar coordenada** no app).
4. **Web**: sempre **`connect_cdp`** antes de `navigate`/`click`/`fill` se o fluxo for no Chrome com debug.
5. **Texto longo**: preferir **`paste`** em vez de `write` letra a letra.
6. **Nomes de tarefa**: claros e sem caracteres estranhos para o Agendador do Windows (`<>:"/\|?*` são sanitizados).

---

## 7. Depois que a IA responder

1. Validar JSON (vírgulas, aspas, tipos: números sem aspas).
2. Colar em **Editar** → passos (ou JSON bruto se o tipo não tiver formulário).
3. **Executar** uma vez; ajustar `wait`, `timeout` ou seletores.
4. Para rodar sem janela no horário: **Agendar no Windows** (gera `.vbs` + `pythonw`).

---

## 8. Exemplo enxuto (web)

```json
{
  "name": "Exemplo CDP + clicar botao",
  "steps": [
    {
      "type": "connect_cdp",
      "endpoint": "http://127.0.0.1:9222",
      "ensure_url": "https://example.com/"
    },
    { "type": "wait_for_selector", "selector": "button.submit", "timeout_ms": 15000 },
    { "type": "click", "selector": "button.submit" },
    { "type": "close_browser" }
  ]
}
```

---

*Gerado para o projeto Automation Hub — alinhar sempre com `ui/step_schema.py` e o “Guia de passos” do app.*
