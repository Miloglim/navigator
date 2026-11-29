"""Public route adapters for the Prospector installer page and manifest."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict
from urllib.parse import unquote

from core.contracts import fail, ok
from core.download_contracts import (
    DOWNLOAD_FILE_PREFIX,
    DOWNLOAD_MANIFEST_ROUTE,
    DOWNLOAD_PAGE_ROUTE,
    DOWNLOAD_SCRIPT_ROUTE,
    DOWNLOAD_STYLE_ROUTE,
)
from services.download_catalog import (
    DownloadCatalog,
    DownloadManifestInvalid,
    DownloadNotFound,
    DownloadUnavailable,
)


DownloadAsset = tuple[Path, str, Dict[str, str]]


class InvalidByteRange(ValueError):
    """The client supplied a malformed or unsatisfiable single byte range."""


def parse_single_byte_range(value: str | None, total: int) -> tuple[int, int] | None:
    """Return an inclusive byte range for HTTP single-range downloads."""
    if not value:
        return None
    unit, separator, spec = value.strip().partition("=")
    if separator != "=" or unit.lower() != "bytes" or not spec or "," in spec:
        raise InvalidByteRange("only one bytes range is supported")
    start_text, dash, end_text = spec.partition("-")
    if dash != "-" or (not start_text and not end_text):
        raise InvalidByteRange("invalid bytes range")
    try:
        if start_text:
            start = int(start_text)
            end = total - 1 if not end_text else int(end_text)
        else:
            suffix = int(end_text)
            if suffix <= 0:
                raise InvalidByteRange("invalid suffix range")
            start = max(0, total - suffix)
            end = total - 1
    except ValueError as error:
        raise InvalidByteRange("invalid bytes range") from error
    if start < 0 or end < start or start >= total:
        raise InvalidByteRange("bytes range is outside the file")
    return start, min(end, total - 1)


def build_download_routes(catalog: DownloadCatalog) -> Dict[str, Callable[[Dict[str, str]], Dict[str, Any]]]:
    def manifest(_: Dict[str, str]) -> Dict[str, Any]:
        try:
            value = catalog.manifest()
        except DownloadUnavailable as error:
            return fail(str(error), "not_found")
        except DownloadManifestInvalid as error:
            return fail(str(error), "unavailable")
        return ok({
            **value,
            "downloadUrl": f"{DOWNLOAD_FILE_PREFIX}{value['fileName']}",
        })

    return {DOWNLOAD_MANIFEST_ROUTE: manifest}


def resolve_download_asset(
    catalog: DownloadCatalog,
    path: str,
    web_root: Path,
) -> DownloadAsset | None:
    web_root = web_root.resolve()
    if path in {DOWNLOAD_PAGE_ROUTE, f"{DOWNLOAD_PAGE_ROUTE}/"}:
        return web_root / "download.html", "text/html; charset=utf-8", {}
    if path == DOWNLOAD_SCRIPT_ROUTE:
        return web_root / "download.js", "application/javascript; charset=utf-8", {}
    if path == DOWNLOAD_STYLE_ROUTE:
        return web_root / "download.css", "text/css; charset=utf-8", {}
    if not path.startswith(DOWNLOAD_FILE_PREFIX):
        return None
    file_name = unquote(path[len(DOWNLOAD_FILE_PREFIX):])
    if file_name == "latest.yml" or file_name.endswith(".blockmap"):
        try:
            artifact = catalog.update_file(file_name)
        except DownloadNotFound:
            raise
        except (DownloadUnavailable, DownloadManifestInvalid) as error:
            raise DownloadManifestInvalid(str(error)) from error
        content_type = "text/yaml; charset=utf-8" if file_name.endswith(".yml") else "application/octet-stream"
        return artifact, content_type, {"Cache-Control": "no-store"}
    try:
        artifact = catalog.installer(file_name)
    except DownloadNotFound:
        raise DownloadNotFound("安装包不存在") from None
    except (DownloadUnavailable, DownloadManifestInvalid) as error:
        raise DownloadManifestInvalid(str(error)) from error
    headers = {
        "Content-Disposition": f'attachment; filename="{artifact.name}"',
        "Cache-Control": "public, max-age=31536000, immutable",
        "Accept-Ranges": "bytes",
    }
    return artifact, "application/vnd.microsoft.portable-executable", headers

