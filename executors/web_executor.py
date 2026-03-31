from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable, Optional

LoggerFn = Callable[[str], None]


try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None


class WebExecutor:
    def __init__(self) -> None:
        self._task_name: Optional[str] = None
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None

    def begin_task(self, task_name: str, logger: LoggerFn) -> None:
        if sync_playwright is None:
            raise RuntimeError("playwright nao esta instalado. Instale as dependencias do projeto e execute 'playwright install'.")

        if self._task_name == task_name:
            return

        logger("  [web] Iniciando Playwright (Chrome perfil persistente)...")
        self._pw = sync_playwright().start()
        profile_dir = Path.cwd() / ".profiles" / "playwright"
        profile_dir.mkdir(parents=True, exist_ok=True)

        # Usar Chrome instalado + perfil persistente tende a evitar o bloqueio "navegador nao seguro" do Google.
        try:
            self._context = self._pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=False,
                channel="chrome",
            )
            self._page = self._context.new_page()
        except Exception as e:
            logger(f"  [web] Falhou abrir Chrome persistente ({e}). Usando Chromium padrão...")
            self._browser = self._pw.chromium.launch(headless=False)
            self._page = self._browser.new_page()
        self._task_name = task_name

    def end_task(self) -> None:
        if self._context is not None:
            self._context.close()
        if self._browser is not None:
            self._browser.close()
        if self._pw is not None:
            self._pw.stop()
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._task_name = None

    def execute(self, ctx: Any, logger: LoggerFn, cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise RuntimeError("Execucao cancelada pelo usuario.")

        st = ctx.step.get("type")
        if st == "connect_cdp":
            if sync_playwright is None:
                raise RuntimeError(
                    "playwright nao esta instalado. Instale as dependencias do projeto e execute 'playwright install'."
                )
            endpoint = ctx.step.get("endpoint", "http://127.0.0.1:9222")
            if not isinstance(endpoint, str) or not endpoint.strip():
                raise ValueError("connect_cdp: campo 'endpoint' deve ser string nao vazia (ex: http://127.0.0.1:9222)")

            url_contains = ctx.step.get("url_contains")
            if url_contains is not None and not isinstance(url_contains, str):
                raise ValueError("connect_cdp: 'url_contains' deve ser string")

            ensure_url = ctx.step.get("ensure_url")
            if ensure_url is not None and not isinstance(ensure_url, str):
                raise ValueError("connect_cdp: 'ensure_url' deve ser string")

            if self._pw is None:
                logger("  [web] Iniciando Playwright para conectar via CDP...")
                self._pw = sync_playwright().start()

            logger(f"  [web] Conectando ao Chrome via CDP: {endpoint}")
            self._browser = self._pw.chromium.connect_over_cdp(endpoint)
            # Em CDP, o browser já pode ter contexts/paginas existentes.
            contexts = list(self._browser.contexts)
            if not contexts:
                contexts = [self._browser.new_context()]

            page = None
            if url_contains:
                for ctx2 in contexts:
                    for p in list(ctx2.pages):
                        try:
                            if url_contains in (p.url or ""):
                                page = p
                                break
                        except Exception:
                            continue
                    if page is not None:
                        break

            if page is None:
                # Tente pegar uma aba que nao seja about:blank
                for ctx2 in contexts:
                    for p in reversed(list(ctx2.pages)):
                        try:
                            if (p.url or "").strip() and "about:blank" not in (p.url or ""):
                                page = p
                                break
                        except Exception:
                            continue
                    if page is not None:
                        break

            if page is None:
                # Fallback: crie uma nova aba e navegue
                page = contexts[0].new_page()

            self._page = page
            logger(f"  [web] Pagina ativa: {self._page.url}")

            if ensure_url:
                need_nav = not (self._page.url or "").strip()
                if url_contains:
                    need_nav = need_nav or (url_contains not in (self._page.url or ""))
                if need_nav:
                    logger(f"  [web] Navegando para: {ensure_url}")
                    self._page.goto(ensure_url)
            return

        if self._page is None:
            raise RuntimeError("WebExecutor: sessao nao iniciada (use connect_cdp ou begin_task).")

        if st == "navigate":
            url = ctx.step.get("url")
            if not isinstance(url, str) or not url.strip():
                raise ValueError("navigate: campo 'url' deve ser string nao vazia")
            logger(f"  [web] Navegando: {url}")
            self._page.goto(url)
            return

        if st == "click":
            selector = ctx.step.get("selector")
            if not isinstance(selector, str) or not selector.strip():
                raise ValueError("click: campo 'selector' deve ser string nao vazia")
            logger(f"  [web] Click: {selector}")
            self._page.click(selector)
            return

        if st == "click_optional":
            selector = ctx.step.get("selector")
            if not isinstance(selector, str) or not selector.strip():
                raise ValueError("click_optional: campo 'selector' deve ser string nao vazia")
            timeout_ms = ctx.step.get("timeout_ms", 2000)
            if not isinstance(timeout_ms, (int, float)) or timeout_ms <= 0:
                raise ValueError("click_optional: campo 'timeout_ms' deve ser numero > 0")

            logger(f"  [web] Click opcional: {selector} (timeout={int(timeout_ms)}ms)")
            loc = self._page.locator(selector).first
            try:
                loc.wait_for(state="visible", timeout=int(timeout_ms))
            except Exception:
                logger("  [web] (skip) Elemento nao encontrado/visivel.")
                return
            try:
                loc.click()
            except Exception as e:
                logger(f"  [web] (skip) Falha ao clicar: {e}")
            return

        if st == "fill":
            selector = ctx.step.get("selector")
            text = ctx.step.get("text")
            if not isinstance(selector, str) or not selector.strip():
                raise ValueError("fill: campo 'selector' deve ser string nao vazia")
            if not isinstance(text, str):
                # Permite usar campos carregados por *_file.
                # Ex.: email_file -> 'email' para preencher campos do tipo Para.
                for alt in ("email", "password"):
                    alt_val = ctx.step.get(alt)
                    if isinstance(alt_val, str):
                        text = alt_val
                        break
            if not isinstance(text, str):
                raise ValueError("fill: forneca 'text' (ou use 'email_file'/'password_file' que sao resolvidos para 'email'/'password').")
            logger(f"  [web] Fill: {selector}")
            self._page.fill(selector, text)
            return

        if st == "wait_for_selector":
            selector = ctx.step.get("selector")
            if not isinstance(selector, str) or not selector.strip():
                raise ValueError("wait_for_selector: campo 'selector' deve ser string nao vazia")
            timeout_ms = ctx.step.get("timeout_ms", 30000)
            if not isinstance(timeout_ms, (int, float)) or timeout_ms <= 0:
                raise ValueError("wait_for_selector: campo 'timeout_ms' deve ser numero > 0")

            logger(f"  [web] Aguardando seletor: {selector} (timeout={int(timeout_ms)}ms)")
            self._page.wait_for_selector(selector, timeout=int(timeout_ms))
            return

        if st == "upload_file":
            selector = ctx.step.get("selector")
            if not isinstance(selector, str) or not selector.strip():
                raise ValueError("upload_file: campo 'selector' deve ser string nao vazia")

            paths = ctx.step.get("paths")  # prefer list
            if paths is None:
                path = ctx.step.get("path")  # fallback single
                paths = [path] if path is not None else []

            if isinstance(paths, str):
                paths = [paths]
            if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
                raise ValueError("upload_file: forneca 'paths' como lista (ou 'path' como string) de caminhos validos")

            logger(f"  [web] Enviando arquivos: {len(paths)} item(s)")
            input_el = self._page.locator(selector)
            input_el.set_input_files(paths)
            return

        if st == "press":
            key = ctx.step.get("key")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("press: campo 'key' deve ser string nao vazia")
            logger(f"  [web] Press: {key}")
            self._page.keyboard.press(key)
            return

        raise ValueError(f"WebExecutor nao suporta tipo: {st}")

