import re
import uuid
from pathlib import Path

from app.core.config import get_settings

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
MAX_FILENAME_LENGTH = 100


def safe_filename(filename: str | None, default: str = "file") -> str:
    """Reduce a client-supplied filename to a safe basename.

    Drops any directory part (both / and \\ separators), replaces everything except
    letters, digits, dot, dash and underscore, and caps the length. The result can
    never contain a path separator or be "." / "..", so it cannot escape the upload folder.
    """
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].lstrip(".")
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = _UNSAFE_CHARS.sub("_", stem).strip("._-") or default
    ext = re.sub(r"[^A-Za-z0-9]", "", ext)[:10]
    suffix = f".{ext}" if ext else ""
    return stem[: MAX_FILENAME_LENGTH - len(suffix)] + suffix


class StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def upload(self, folder: str, filename: str, data: bytes, content_type: str) -> str:
        if self.settings.supabase_url and self.settings.supabase_service_role_key:
            return await self._upload_supabase(folder, filename, data, content_type)
        return self._upload_local(folder, filename, data)

    def _upload_local(self, folder: str, filename: str, data: bytes) -> str:
        base = Path(self.settings.local_storage_path) / folder
        base.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4().hex}_{safe_filename(filename)}"
        path = base / safe_name
        path.write_bytes(data)
        return str(path.as_posix())

    async def _upload_supabase(self, folder: str, filename: str, data: bytes, content_type: str) -> str:
        from supabase import create_client

        client = create_client(self.settings.supabase_url, self.settings.supabase_service_role_key)
        safe_name = f"{folder}/{uuid.uuid4().hex}_{safe_filename(filename)}"
        bucket = self.settings.supabase_storage_bucket
        client.storage.from_(bucket).upload(safe_name, data, {"content-type": content_type})
        return safe_name

    def public_url(self, path: str) -> str:
        if self.settings.supabase_url and not path.startswith(str(Path(self.settings.local_storage_path))):
            bucket = self.settings.supabase_storage_bucket
            return f"{self.settings.supabase_url}/storage/v1/object/public/{bucket}/{path}"
        return f"/static/{path}"
