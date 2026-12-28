"""Refuse oversized request bodies while they arrive, before multipart parsing stores them."""

from contextlib import suppress

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response

MULTIPART_OVERHEAD = 64 * 1024  # boundaries, part headers and small form fields


class _BodyTooLargeError(Exception):
    pass


class UploadLimitMiddleware:
    def __init__(self, app: ASGIApp, max_upload_mb: int) -> None:
        self.app = app
        self.max_upload_mb = max_upload_mb
        self.max_bytes = max_upload_mb * 2**20 + MULTIPART_OVERHEAD

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await self._refuse(scope, receive, send)
            return

        received = 0
        too_large = started = False

        async def limited_receive() -> Message:
            nonlocal received, too_large
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:  # chunked upload, or a false Content-Length
                too_large = True
                raise _BodyTooLargeError
            return message

        async def limited_send(message: Message) -> None:
            nonlocal started
            # FastAPI turns any error raised while reading the body into a vague 400: drop it.
            if not too_large:
                started = True
                await send(message)

        with suppress(_BodyTooLargeError):
            await self.app(scope, limited_receive, limited_send)
        if too_large and not started:
            await self._refuse(scope, receive, send)

    async def _refuse(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = error_response(
            413, "FILE_TOO_LARGE", f"The image is larger than {self.max_upload_mb} MB."
        )
        await response(scope, receive, send)
