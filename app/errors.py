from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def validation_error(message: str) -> AppError:
    return AppError("VALIDATION_ERROR", message, status.HTTP_400_BAD_REQUEST)


def not_found(message: str = "Resource not found.") -> AppError:
    return AppError("NOT_FOUND", message, status.HTTP_404_NOT_FOUND)


def forbidden(message: str = "You don't have permission to do that.") -> AppError:
    return AppError("FORBIDDEN", message, status.HTTP_403_FORBIDDEN)


def insufficient_points(message: str) -> AppError:
    return AppError("INSUFFICIENT_POINTS", message, status.HTTP_400_BAD_REQUEST)


def conflict(code: str, message: str) -> AppError:
    return AppError(code, message, status.HTTP_409_CONFLICT)


def already_leading(message: str = "This team is already the highest bidder.") -> AppError:
    return AppError("ALREADY_LEADING", message, status.HTTP_409_CONFLICT)


def no_player_on_block(message: str = "There is no player currently on the block.") -> AppError:
    return AppError("NO_PLAYER_ON_BLOCK", message, status.HTTP_409_CONFLICT)


def no_players_available(message: str = "No players are available to pick from.") -> AppError:
    return AppError("NO_PLAYERS_AVAILABLE", message, status.HTTP_409_CONFLICT)


def _envelope(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=_envelope(exc.code, exc.message))


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=_envelope("VALIDATION_ERROR", str(exc)),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_envelope("INTERNAL_ERROR", "An unexpected error occurred."),
    )
