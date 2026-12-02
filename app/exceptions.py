class AppError(Exception):
    status_code: int = 500
    default_message: str = "Erro interno do servidor."
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    default_message = "Recurso não encontrado."


class ConflictError(AppError):
    status_code = 409
    default_message = "Conflito com o estado atual do recurso."


class UnauthorizedError(AppError):
    status_code = 401
    default_message = "Não autenticado."
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = 403
    default_message = "Acesso negado."