"""Minimal, production HTTP client for Ojanvu Quantum Cloud REST API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import requests

from .exceptions import OjanvuAPIError, OjanvuAuthError
from .version import __version__

DEFAULT_BASE_URL = "https://api.ojanvu.com"
VERIFY_BASE_URL = "https://cloud.ojanvu.com/verify?job="


class OjanvuAPIClient:
    """Thread-safe REST client targeting https://api.ojanvu.com."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> None:
        if not api_key or not api_key.strip():
            raise OjanvuAuthError(
                "Missing Ojanvu API key. Pass api_key=... to OjanvuProvider "
                "or set the OJANVU_API_KEY environment variable."
            )
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-API-Key": self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": f"qiskit-ojanvu/{__version__}",
            }
        )

    def _request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            resp = self._session.request(
                method=method,
                url=url,
                json=json_body,
                timeout=timeout or self.timeout,
            )
        except requests.RequestException as exc:
            raise OjanvuAPIError(f"Network error calling {url}: {exc}") from exc

        if resp.status_code in (401, 403):
            detail = self._extract_detail(resp)
            raise OjanvuAuthError(f"Authentication failed ({resp.status_code}): {detail}")
        if resp.status_code >= 400:
            detail = self._extract_detail(resp)
            raise OjanvuAPIError(
                f"Ojanvu Cloud API error ({resp.status_code}) on {path}: {detail}",
                status_code=resp.status_code,
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise OjanvuAPIError(
                f"Invalid JSON response from {url}", status_code=resp.status_code
            ) from exc

    @staticmethod
    def _extract_detail(resp: requests.Response) -> str:
        try:
            body = resp.json()
            if isinstance(body, dict):
                return str(body.get("detail") or body.get("error") or body)
            return str(body)
        except ValueError:
            return resp.text[:300]

    def list_devices(self) -> List[Dict[str, Any]]:
        data = self._request("GET", "/v1/devices")
        return list(data.get("devices") or [])

    def get_device(self, device_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/devices/{device_id}")

    def submit_job(
        self,
        circuit_qasm: str,
        shots: int = 1024,
        name: Optional[str] = None,
        device_id: Optional[str] = None,
        allow_fallback: bool = True,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "circuit": circuit_qasm,
            "shots": int(shots),
            "name": name or "qiskit-ojanvu-job",
            "allow_fallback": bool(allow_fallback),
        }
        if device_id:
            payload["device_id"] = device_id
        return self._request("POST", "/v1/jobs", json_body=payload)

    def submit_batch(
        self,
        jobs: List[Dict[str, Any]],
        device_id: Optional[str] = None,
        allow_fallback: bool = True,
        pack: bool = True,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "jobs": jobs,
            "allow_fallback": bool(allow_fallback),
            "pack": bool(pack),
        }
        if device_id:
            payload["device_id"] = device_id
        return self._request("POST", "/v1/jobs/batch", json_body=payload)

    def get_job(self, job_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/jobs/{job_id}")

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/v1/jobs/{job_id}")

    def analyze(
        self,
        circuit_qasm: str,
        shots: int = 1024,
        include_ideal: bool = False,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            "/v1/analyze",
            json_body={
                "type": "circuit",
                "circuit": circuit_qasm,
                "shots": int(shots),
                "include_ideal": bool(include_ideal),
            },
        )
