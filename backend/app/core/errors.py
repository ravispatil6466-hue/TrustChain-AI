class AppError(Exception):
    """Domain error rendered as {"detail": message, "code": code}."""

    def __init__(self, status_code: int, code: str, message: str, **extra):
        self.status_code, self.code, self.message, self.extra = status_code, code, message, extra
        super().__init__(message)
