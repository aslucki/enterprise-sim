"""A small client for the parts of the OpenMES API the connector needs."""

import os
from pathlib import Path

import httpx

ENV_FILE = Path(__file__).resolve().parents[3] / "infra" / "openmes" / ".env"
SCOPES = ["erp:masterdata:write", "erp:masterdata:read", "erp:orders:import", "erp:production:read"]


class MesError(RuntimeError):
    pass


def _env() -> dict[str, str]:
    if not ENV_FILE.exists():
        raise MesError(f"no {ENV_FILE}: run infra/openmes/setup.sh first")
    return dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line and line[0] != "#")


class Mes:
    """Two ways in, as OpenMES has them: an administrator for the plant's layout, an API key for the ERP's data."""

    def __init__(self):
        env = _env()
        url = os.environ.get("OPENMES_URL") or f"http://127.0.0.1:{env.get('MES_PORT', '8081')}"
        self.http = httpx.Client(base_url=url, timeout=120, headers={"Accept": "application/json"})
        self.password = env["ADMIN_PASSWORD"]
        self.admin = {}
        self._sign_in()
        self.key = {}
        self.key["X-Api-Key"] = env.get("API_KEY") or self._new_key()

    def _sign_in(self) -> None:
        login = self._request("POST", "/api/auth/login", json={"username": "admin", "password": self.password})
        self.admin["Authorization"] = f"Bearer {(login.get('data') or login)['token']}"

    def _request(self, method: str, url: str, **kwargs) -> dict:
        response = self.http.request(method, url, **kwargs)
        if response.status_code == 401 and kwargs.get("headers") is self.admin:
            # A token lapses after a while unused, by OpenMES's clock, which a simulated run moves by days.
            self._sign_in()
            response = self.http.request(method, url, **kwargs)
        elif response.status_code == 401 and kwargs.get("headers") is self.key:
            # A restored snapshot has the database of its day, which does not know the key made since.
            self.key["X-Api-Key"] = self._new_key()
            response = self.http.request(method, url, **kwargs)
        if response.is_error:
            raise MesError(f"{method} {url}: {response.status_code} {response.text[:500]}")
        return response.json()

    def _new_key(self) -> str:
        """The key is shown only once, so it is kept beside the passwords."""
        body = {"name": "opslab connector", "scopes": SCOPES}
        key = self._request("POST", "/api/v1/api-keys", json=body, headers=self.admin)["plaintext_key"]
        with ENV_FILE.open("a") as file:
            file.write(f"API_KEY={key}\n")
        return key

    def get(self, path: str) -> list[dict]:
        return self._request("GET", f"/api/v1/{path}", headers=self.admin)["data"]

    def create(self, path: str, values: dict) -> dict:
        return self._request("POST", f"/api/v1/{path}", json=values, headers=self.admin)["data"]

    def post(self, path: str, values: dict) -> dict:
        return self._request("POST", f"/api/v1/{path}", json=values, headers=self.admin)

    def erp_import(self, what: str, body: dict) -> dict:
        return self._request("POST", f"/api/v1/erp/{what}/import", json=body, headers=self.key)
