from fastapi import Header, HTTPException

from app.auth.jwt import AuthenticatedUser, decode_token


async def get_current_user(authorization: str = Header()) -> AuthenticatedUser:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization[7:]
    try:
        return decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
