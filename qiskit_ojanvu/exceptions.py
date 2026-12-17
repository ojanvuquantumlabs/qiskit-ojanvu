"""Exception hierarchy for qiskit-ojanvu."""


class OjanvuError(Exception):
    """Base exception for all qiskit-ojanvu errors."""


class OjanvuAuthError(OjanvuError):
    """Raised when an API key is missing, invalid, or lacks permission."""


class OjanvuAPIError(OjanvuError):
    """Raised when the Ojanvu Quantum Cloud API returns an unexpected error."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class OjanvuJobError(OjanvuError):
    """Raised when a hardware job fails or is cancelled on Ojanvu Cloud."""


class OjanvuTimeoutError(OjanvuError):
    """Raised when polling for job completion exceeds the requested timeout."""
