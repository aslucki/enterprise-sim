"""A small client for the parts of the Frappe REST API the loader needs."""

import json
import os
from pathlib import Path
from urllib.parse import quote

import httpx

ENV_FILE = Path(__file__).resolve().parents[3] / "infra" / "erpnext" / ".env"


class ErpError(RuntimeError):
    pass


def _reason(response: httpx.Response) -> str:
    try:
        body = response.json()
        messages = [json.loads(m)["message"] for m in json.loads(body.get("_server_messages", "[]"))]
        return "; ".join(messages) or body.get("exception") or response.text[:500]
    except ValueError:
        return response.text[:500]


def _settings() -> tuple[str, str]:
    env = {}
    if ENV_FILE.exists():
        env = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line and line[0] != "#")
    url = os.environ.get("ERPNEXT_URL") or f"http://127.0.0.1:{env.get('ERP_PORT', '8080')}"
    password = os.environ.get("ERPNEXT_PASSWORD") or env.get("ADMIN_PASSWORD")
    if not password:
        raise ErpError(f"no password: set ERPNEXT_PASSWORD or ADMIN_PASSWORD in {ENV_FILE}")
    return url, password


class Client:
    def __init__(self):
        url, password = _settings()
        self.http = httpx.Client(base_url=url, timeout=600)
        self._password = password
        self.login()

    def login(self) -> None:
        """Again after ERPNext's clock has moved: it takes a session from before as expired."""
        self.http.cookies.clear()
        self._request("POST", "/api/method/login", data={"usr": "Administrator", "pwd": self._password})

    def _request(self, method: str, url: str, **kwargs) -> dict:
        response = self.http.request(method, url, **kwargs)
        if response.is_error:
            raise ErpError(f"{method} {url}: {response.status_code} {_reason(response)}")
        return response.json()

    def call(self, method: str, /, **params):
        return self._request("POST", f"/api/method/{method}", json=params).get("message")

    def get(self, doctype: str, name: str) -> dict | None:
        response = self.http.get(f"/api/resource/{quote(doctype)}/{quote(name, safe='')}")
        if response.status_code == 404:
            return None
        if response.is_error:
            raise ErpError(f"get {doctype} {name}: {response.status_code} {_reason(response)}")
        return response.json()["data"]

    def list(self, doctype: str, filters: dict | None = None, fields: tuple[str, ...] = ("name",)) -> list[dict]:
        params = {"filters": json.dumps(filters or {}), "fields": json.dumps(fields), "limit_page_length": 0}
        return self._request("GET", f"/api/resource/{quote(doctype)}", params=params)["data"]

    def insert(self, doctype: str, values: dict) -> dict:
        return self._request("POST", f"/api/resource/{quote(doctype)}", json=values)["data"]

    def update(self, doctype: str, name: str, values: dict) -> dict:
        return self._request("PUT", f"/api/resource/{quote(doctype)}/{quote(name, safe='')}", json=values)["data"]

    def delete(self, doctype: str, name: str) -> None:
        self._request("DELETE", f"/api/resource/{quote(doctype)}/{quote(name, safe='')}")

    def pdf(self, doctype: str, name: str) -> bytes:
        params = {"doctype": doctype, "name": name, "no_letterhead": 1, "pdf_generator": "wkhtmltopdf"}
        response = self.http.get("/api/method/frappe.utils.print_format.download_pdf", params=params)
        if response.is_error:
            raise ErpError(f"print {doctype} {name}: {response.status_code} {_reason(response)}")
        return response.content

    def upload(self, filename: str, content: bytes) -> str:
        files = {"file": (filename, content)}
        return self._request("POST", "/api/method/upload_file", files=files, data={"is_private": "1"})["message"][
            "file_url"
        ]

    def ensure(self, doctype: str, name: str, values: dict) -> dict:
        """Create the document, or bring the given fields of an existing one up to date."""
        current = self.get(doctype, name)
        if current is None:
            return self.insert(doctype, values)
        changed = {key: value for key, value in values.items() if not _matches(current.get(key), value)}
        return self.update(doctype, name, changed) if changed else current


def _matches(current, wanted) -> bool:
    """Compare only what we set: ERPNext adds many fields of its own to documents and child rows."""
    if isinstance(wanted, list):
        return (
            isinstance(current, list)
            and len(current) == len(wanted)
            and all(all(_matches(c.get(k), v) for k, v in w.items()) for c, w in zip(current, wanted, strict=True))
        )
    if isinstance(wanted, (int, float)) and current is not None:
        return abs(float(current) - wanted) < 1e-6
    return current == wanted
