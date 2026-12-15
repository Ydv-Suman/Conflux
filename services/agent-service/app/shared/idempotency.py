import hashlib
import json
from datetime import datetime, timedelta, timezone

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware

from app.database import async_session
from app.shared.models import CommandReceipt

# Idempotency receipts expire after 30 days
_RECEIPT_TTL = timedelta(days=30)


class IdempotencyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in ("POST", "DELETE"):
            return await call_next(request)

        key = request.headers.get("Idempotency-Key")
        if not key:
            return await call_next(request)

        body = await request.body()
        digest = hashlib.sha256(body).hexdigest()

        async with async_session() as session:
            result = await session.execute(
                select(CommandReceipt).where(CommandReceipt.idempotency_key == key)
            )
            existing = result.scalar_one_or_none()

            if existing is not None:
                if existing.request_digest != digest:
                    return JSONResponse(
                        status_code=409,
                        content={
                            "code": "IDEMPOTENCY_CONFLICT",
                            "message": "Idempotency key reused with different request body",
                            "details": {},
                        },
                    )
                return JSONResponse(
                    status_code=200,
                    content=existing.result,
                )

        response = await call_next(request)

        if 200 <= response.status_code < 300:
            resp_body = b""
            async for chunk in response.body_iterator:
                resp_body += chunk if isinstance(chunk, bytes) else chunk.encode()

            try:
                result_json = json.loads(resp_body)
            except (json.JSONDecodeError, UnicodeDecodeError):
                result_json = {}

            # Extract actor_id from request state if set by auth dependency
            actor_id = getattr(request.state, "user_id", None)
            if actor_id:
                async with async_session() as session:
                    receipt = CommandReceipt(
                        idempotency_key=key,
                        actor_id=actor_id,
                        scope=str(request.url.path),
                        method=request.method,
                        path=str(request.url.path),
                        request_digest=digest,
                        result=result_json,
                        expires_at=datetime.now(timezone.utc) + _RECEIPT_TTL,
                    )
                    session.add(receipt)
                    await session.commit()

            return Response(
                content=resp_body,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )

        return response
