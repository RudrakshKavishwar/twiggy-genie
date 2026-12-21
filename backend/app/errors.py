from typing import NoReturn

from fastapi import HTTPException


def fail(code: str, message: str, suggestion: str, status: int = 400) -> NoReturn:
    raise HTTPException(status, detail={"code": code, "message": message, "suggestion": suggestion})
