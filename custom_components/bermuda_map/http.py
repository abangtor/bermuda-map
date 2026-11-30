"""Authenticated private image assets; no floor plans in unauthenticated /local."""

import re
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .const import DOMAIN

MAX_BYTES = 10 * 1024 * 1024


def asset_path(hass, asset_id):
    if not re.fullmatch(r"[a-f0-9]{32}", asset_id):
        raise ValueError("Invalid asset ID")
    return Path(hass.config.path("bermuda_map_assets", asset_id))


def can_read(runtime, user):
    return bool(
        user
        and user.is_active
        and (user.is_admin or runtime.model["options"]["allow_viewers"])
    )


def inspect_image(data):
    from PIL import Image

    if not (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or data[:4] == b"RIFF"
        and data[8:12] == b"WEBP"
    ):
        raise ValueError("Only PNG, JPEG or WebP images are supported")
    with Image.open(BytesIO(data)) as image:
        if image.format not in {"PNG", "JPEG", "WEBP"}:
            raise ValueError("Unsupported image")
        width, height = image.size
        if width > 8192 or height > 8192 or width * height > 32000000:
            raise ValueError("Image dimensions too large")
        image.verify()
    return width, height


class AssetsView(HomeAssistantView):
    url = "/api/bermuda_map/assets"
    extra_urls = ["/api/bermuda_map/assets/{asset_id}"]
    name = "api:bermuda_map:assets"
    requires_auth = True

    async def get(self, request, asset_id=None):
        runtime = request.app["hass"].data.get(DOMAIN)
        user = request.get("hass_user")
        if runtime is None:
            raise web.HTTPServiceUnavailable()
        if not can_read(runtime, user):
            raise web.HTTPForbidden()
        if asset_id is None:
            raise web.HTTPNotFound()
        try:
            path = asset_path(runtime.hass, asset_id)
        except ValueError:
            raise web.HTTPNotFound() from None
        # Viewers may only read images referenced by the current saved map.
        if not user.is_admin and asset_id not in {
            f["background"]["asset_id"]
            for f in runtime.model["floors"]
            if f["background"]
        }:
            raise web.HTTPForbidden()
        try:
            data = await runtime.hass.async_add_executor_job(path.read_bytes)
        except FileNotFoundError:
            raise web.HTTPNotFound() from None
        kind = (
            "image/png"
            if data.startswith(b"\x89PNG")
            else "image/jpeg"
            if data[:2] == b"\xff\xd8"
            else "image/webp"
        )
        return web.Response(
            body=data,
            content_type=kind,
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    async def post(self, request, asset_id=None):
        runtime = request.app["hass"].data.get(DOMAIN)
        user = request.get("hass_user")
        if runtime is None:
            raise web.HTTPServiceUnavailable()
        if not can_read(runtime, user) or not user.is_admin:
            raise web.HTTPForbidden()
        if asset_id is not None:
            raise web.HTTPMethodNotAllowed("POST", ["GET"])
        data = bytearray()
        async for chunk in request.content.iter_chunked(65536):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise web.HTTPRequestEntityTooLarge(
                    max_size=MAX_BYTES, actual_size=len(data)
                )
        try:
            width, height = await runtime.hass.async_add_executor_job(
                inspect_image, bytes(data)
            )
        except Exception:
            raise web.HTTPBadRequest(
                text="Invalid or oversized PNG/JPEG/WebP image"
            ) from None
        aid = uuid4().hex
        path = asset_path(runtime.hass, aid)

        def save():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
            path.chmod(0o600)

        await runtime.hass.async_add_executor_job(save)
        return web.json_response({"asset_id": aid, "width": width, "height": height})

    async def delete(self, request, asset_id=None):
        runtime = request.app["hass"].data.get(DOMAIN)
        user = request.get("hass_user")
        if runtime is None:
            raise web.HTTPServiceUnavailable()
        if not can_read(runtime, user) or not user.is_admin:
            raise web.HTTPForbidden()
        if asset_id is None:
            raise web.HTTPBadRequest()
        async with runtime.write_lock:
            if any(
                f["background"] and f["background"]["asset_id"] == asset_id
                for f in runtime.model["floors"]
            ):
                raise web.HTTPConflict(text="Asset is in use")
            try:
                path = asset_path(runtime.hass, asset_id)
            except ValueError:
                raise web.HTTPBadRequest() from None
            await runtime.hass.async_add_executor_job(
                lambda: path.unlink(missing_ok=True)
            )
        return web.json_response({"deleted": True})
