class ApiError(Exception):
    """계약의 Error 형식(code, message)으로 변환되는 예외."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def invalid(message: str) -> ApiError:
    return ApiError(422, "INVALID_INPUT", message)


def not_found(message: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", message)


def stale(message: str) -> ApiError:
    return ApiError(409, "STALE_CONTEXT", message)


def model_failed(message: str) -> ApiError:
    return ApiError(502, "MODEL_FAILED", message)
