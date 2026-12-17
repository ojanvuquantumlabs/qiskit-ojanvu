"""Qiskit Provider for Ojanvu Quantum Cloud."""

from __future__ import annotations

import os
from typing import Any, Callable, List, Optional

from .backend import OjanvuBackend
from .client import DEFAULT_BASE_URL, OjanvuAPIClient
from .exceptions import OjanvuError


class OjanvuProvider:
    """
    Entry point for accessing Ojanvu Quantum Cloud backends from Qiskit.

    Example:
        >>> from qiskit_ojanvu import OjanvuProvider
        >>> provider = OjanvuProvider()  # reads OJANVU_API_KEY env var
        >>> backend = provider.get_backend("planck2")
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> None:
        resolved_key = api_key or os.environ.get("OJANVU_API_KEY", "")
        self._client = OjanvuAPIClient(
            api_key=resolved_key,
            base_url=base_url,
            timeout=timeout,
        )
        self._backends_cache: Optional[List[OjanvuBackend]] = None

    def backends(
        self,
        name: Optional[str] = None,
        filters: Optional[Callable[[OjanvuBackend], bool]] = None,
        refresh: bool = False,
    ) -> List[OjanvuBackend]:
        """Return available OjanvuBackend instances registered on Ojanvu Quantum Cloud."""
        if self._backends_cache is None or refresh:
            devices = self._client.list_devices()
            self._backends_cache = [
                OjanvuBackend(provider=self, client=self._client, device_info=dev)
                for dev in devices
            ]

        result = list(self._backends_cache)
        if name is not None:
            key = name.strip().lower()
            result = [
                b
                for b in result
                if b.name.lower() == key
                or b.device_id.lower() == key
                or str(b.device_info.get("device_model") or "").lower().replace(" ", "")
                == key.replace(" ", "").replace("-", "")
            ]
        if filters is not None:
            result = [b for b in result if filters(b)]
        return result

    def get_backend(self, name: str = "planck2", **kwargs: Any) -> OjanvuBackend:
        """
        Retrieve a single OjanvuBackend by name, device ID, or model alias
        (e.g. 'planck2', 'alpha', or 'qpu_254f9eac3455').
        """
        matches = self.backends(name=name, **kwargs)
        if matches:
            # Prefer ONLINE backend when matching a model alias like 'planck2'
            for b in matches:
                if str(b.device_info.get("status") or "").upper() == "ONLINE":
                    return b
            return matches[0]
        available = [f"{b.name} ({b.device_id})" for b in self.backends()]
        raise OjanvuError(
            f"Backend '{name}' not found on Ojanvu Quantum Cloud. "
            f"Available backends: {available}"
        )
