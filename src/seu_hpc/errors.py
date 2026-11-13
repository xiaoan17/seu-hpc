"""Application-specific exceptions with stable error codes."""


class SeuHpcError(Exception):
    """An expected error that can be shown without a traceback."""

    def __init__(self, code: str, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code


class BridgeError(SeuHpcError):
    """A browser bridge transport or command error."""


class AuthenticationError(SeuHpcError):
    """An authentication or session error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(code, message, exit_code=3)
