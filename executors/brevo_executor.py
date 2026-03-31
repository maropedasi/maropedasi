from __future__ import annotations

import base64
import mimetypes
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from executors.gui_executor import LoggerFn  # type: ignore


@dataclass(frozen=True)
class BrevoAttachment:
    name: str
    content_b64: str
    content_type: Optional[str] = None

    def to_api(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"name": self.name, "content": self.content_b64}
        if self.content_type:
            payload["contentType"] = self.content_type
        return payload


class BrevoEmailExecutor:
    """
    Executor transacional via Brevo API (v3 smtp/email).

    Esperado no passo:
      type: "send_email_brevo_csv"
      api_key: (ou api_key_file)
      sender_email / sender_name
      csv_path: caminho do CSV

    CSV:
      por padrão espera coluna "email" e opcional "name", "subject", "body"
    """

    ENDPOINT = "https://api.brevo.com/v3/smtp/email"

    def execute(self, ctx: Any, logger: LoggerFn, cancel_event: threading.Event) -> None:
        api_key = ctx.step.get("api_key")
        api_key_file = ctx.step.get("api_key_file")
        if isinstance(api_key_file, str) and api_key_file.strip():
            candidate = str(Path(api_key_file).expanduser())
            try:
                if Path(candidate).exists():
                    api_key = self._read_text(candidate)
                else:
                    # se nao existir como arquivo, assume que o campo ja contem a key
                    api_key = api_key_file.strip()
            except Exception:
                api_key = api_key_file.strip()
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("send_email_brevo_csv: forneca 'api_key' (string) ou 'api_key_file' (conteudo ja resolvido).")

        sender_email = ctx.step.get("sender_email") or ctx.step.get("from_email")
        sender_name = ctx.step.get("sender_name") or ctx.step.get("from_name")
        if not isinstance(sender_email, str) or not sender_email.strip():
            raise ValueError("send_email_brevo_csv: campo 'sender_email' (de/username) e obrigatorio.")
        if sender_name is not None and not isinstance(sender_name, str):
            raise ValueError("send_email_brevo_csv: 'sender_name' deve ser string ou omitido.")

        csv_path = ctx.step.get("csv_path") or ctx.step.get("csv")
        if not isinstance(csv_path, str) or not csv_path.strip():
            raise ValueError("send_email_brevo_csv: campo 'csv_path' (caminho do csv) e obrigatorio.")
        csv_path = str(Path(csv_path).expanduser())
        p = Path(csv_path)
        if not p.exists():
            raise FileNotFoundError(f"send_email_brevo_csv: csv_path nao encontrado: {p}")

        email_col = ctx.step.get("email_column", "email")
        name_col = ctx.step.get("name_column", "name")
        subject_col = ctx.step.get("subject_column", "subject")
        body_col = ctx.step.get("body_column", "body")

        subject_global = ctx.step.get("subject") or ctx.step.get("subject_text")
        body_global = ctx.step.get("body") or ctx.step.get("body_text")
        subject_file = ctx.step.get("subject_file")
        body_file = ctx.step.get("body_file")
        if subject_global is None and isinstance(subject_file, str) and subject_file.strip():
            subject_global = self._read_text(subject_file)
        if body_global is None and isinstance(body_file, str) and body_file.strip():
            body_global = self._read_text(body_file)

        if not isinstance(subject_global, str) and subject_global is not None:
            raise ValueError("send_email_brevo_csv: 'subject' deve ser string (ou omitido).")
        if not isinstance(body_global, str) and body_global is not None:
            raise ValueError("send_email_brevo_csv: 'body' deve ser string (ou omitido).")

        # attachments (max 3) - list of paths
        attachments_paths = (
            ctx.step.get("attachments_paths")
            or ctx.step.get("attachments")
            or ctx.step.get("paths")
            or []
        )
        if isinstance(attachments_paths, str):
            attachments_paths = [attachments_paths]
        if not isinstance(attachments_paths, list):
            raise ValueError("send_email_brevo_csv: 'attachments' deve ser lista de caminhos ou string.")
        if len(attachments_paths) > 3:
            raise ValueError("send_email_brevo_csv: suporte maximo de 3 anexos no MVP.")

        attachments: List[BrevoAttachment] = []
        for ap in attachments_paths:
            if not isinstance(ap, str) or not ap.strip():
                continue
            file_path = Path(ap).expanduser()
            if not file_path.exists():
                raise FileNotFoundError(f"send_email_brevo_csv: anexo nao encontrado: {file_path}")
            attachments.append(self._make_attachment(file_path))

        delay_seconds = float(ctx.step.get("delay_seconds", 0.2))
        limit = ctx.step.get("limit")
        if limit is not None:
            limit = int(limit)

        csv_delimiter = ctx.step.get("csv_delimiter")
        logger(f"  [brevo] Lendo CSV: {p} (csv_delimiter={csv_delimiter or 'auto'})")
        rows = self._load_csv_rows(p, delimiter=csv_delimiter)
        if limit is not None:
            rows = rows[:limit]

        api_key = api_key.strip()
        headers = {"api-key": api_key, "Content-Type": "application/json"}

        session = requests.Session()
        count_sent = 0
        for idx, row in enumerate(rows):
            self._check_cancel(cancel_event)
            email = self._get_col(row, email_col)
            if not email:
                logger(f"  [brevo] (skip) Linha {idx}: email vazio.")
                continue

            name = self._get_col(row, name_col) or ""
            subject = self._get_col(row, subject_col) or subject_global
            body = self._get_col(row, body_col) or body_global

            if not isinstance(subject, str) or not subject.strip():
                subject = ""
            if not isinstance(body, str):
                body = ""

            subject = self._apply_template(subject, {"email": email, "name": name})
            body_rendered = self._apply_template(body, {"email": email, "name": name})

            payload: Dict[str, Any] = {
                "sender": {"email": sender_email},
                "to": [{"email": email}],
                "subject": subject,
                "textContent": body_rendered,
            }
            if isinstance(sender_name, str) and sender_name.strip():
                payload["sender"]["name"] = sender_name.strip()

            if attachments:
                payload["attachment"] = [a.to_api() for a in attachments]

            logger(f"  [brevo] Enviando ({idx + 1}/{len(rows)}): {email}")
            resp = session.post(self.ENDPOINT, headers=headers, json=payload, timeout=60)
            if resp.status_code >= 300:
                raise RuntimeError(f"Brevo falhou (HTTP {resp.status_code}): {resp.text}")

            count_sent += 1
            if delay_seconds > 0:
                time.sleep(delay_seconds)

        logger(f"  [brevo] Concluido. Emails enviados: {count_sent}")

    def _check_cancel(self, cancel_event: threading.Event) -> None:
        if cancel_event.is_set():
            raise RuntimeError("Execucao cancelada pelo usuario.")

    def _read_text(self, path: str) -> str:
        return Path(path).expanduser().read_text(encoding="utf-8").strip()

    def _load_csv_rows(self, csv_path: Path, delimiter: Any = None) -> List[Dict[str, Any]]:
        # Suporta CSV com delimitador ',' ou ';' (e outros via Sniffer).
        import csv

        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)

            chosen_delim: Optional[str] = None
            if isinstance(delimiter, str) and delimiter.strip():
                chosen_delim = delimiter.strip()
            else:
                # Autodetecta
                try:
                    sniffer = csv.Sniffer()
                    dialect = sniffer.sniff(sample, delimiters=[",", ";", "\t", "|"])
                    chosen_delim = dialect.delimiter
                except Exception:
                    chosen_delim = ","

            rows: List[Dict[str, Any]] = []
            reader = csv.DictReader(f, delimiter=chosen_delim)
            for r in reader:
                rows.append(r)
            return rows

    def _get_col(self, row: Dict[str, Any], col: str) -> Optional[str]:
        val = row.get(col)
        if val is None:
            # tenta variações comuns
            if col == "email":
                for alt in ("Email", "e-mail", "E-mail"):
                    if alt in row:
                        val = row.get(alt)
                        break
            if val is None:
                return None
        if isinstance(val, str):
            v = val.strip()
            return v if v else None
        return None

    def _apply_template(self, text: str, vars: Dict[str, str]) -> str:
        # Substitui placeholders simples: {name} e {email}
        try:
            return text.format_map(Default(dict(vars)))
        except Exception:
            return text

    def _make_attachment(self, file_path: Path) -> BrevoAttachment:
        raw = file_path.read_bytes()
        content_b64 = base64.b64encode(raw).decode("ascii")
        content_type, _ = mimetypes.guess_type(str(file_path))
        return BrevoAttachment(
            name=file_path.name,
            content_b64=content_b64,
            content_type=content_type,
        )


class Default(dict):
    # dict com default vazio para format_map
    def __missing__(self, key: str) -> str:  # type: ignore[override]
        return ""

