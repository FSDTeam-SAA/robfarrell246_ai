"""Read images from presigned GET URLs and write to presigned PUT URLs; no storage credentials."""

from src.core.exceptions import ValidationError
from src.integrations.clients.http_client import HttpClient
from src.models.image_model import ImageBlob
from src.utils.url_guard import ensure_safe_url

SERVICE = "presigned_url"
_MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF8", "image/gif"),
)


def sniff_image_type(data: bytes) -> str | None:
    """Detect a supported image type from magic bytes."""
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


class PresignedUrlClient:
    """Fetch/put bytes at backend-issued URLs, enforcing scheme, host allowlist and size."""

    def __init__(
        self, http: HttpClient, *, allowed_hosts: list[str], allow_http: bool, max_bytes: int
    ) -> None:
        self._http = http
        self._allowed_hosts = allowed_hosts
        self._allow_http = allow_http
        self._max_bytes = max_bytes

    async def download_image(self, url: str) -> ImageBlob:
        """Download one image; the type is taken from magic bytes, not the header."""
        ensure_safe_url(url, self._allowed_hosts, allow_http=self._allow_http)
        data, _ = await self._http.download(url, service=SERVICE, max_bytes=self._max_bytes)
        mime = sniff_image_type(data)
        if mime is None:
            raise ValidationError("Image must be JPEG, PNG, WebP or GIF.")
        return ImageBlob(data=data, mime_type=mime)

    async def upload(self, url: str, blob: ImageBlob) -> None:
        """PUT bytes to a presigned URL."""
        ensure_safe_url(url, self._allowed_hosts, allow_http=self._allow_http)
        await self._http.request(
            "PUT",
            url,
            service=SERVICE,
            content=blob.data,
            headers={"Content-Type": blob.mime_type},
        )
