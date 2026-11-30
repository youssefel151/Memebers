"""Persistent, private file storage for uploads made on Vercel."""

import mimetypes
import os
import posixpath
import secrets
from datetime import datetime
from pathlib import PurePosixPath
from urllib.parse import quote

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.text import get_valid_filename


class VercelBlobStorageError(Exception):
    """Raised when a Vercel Blob operation cannot be completed."""


class VercelBlobStorage(Storage):
    """Store Django files in a private Vercel Blob store."""

    def _blob_api(self):
        has_oidc_credentials = bool(
            os.environ.get("VERCEL_OIDC_TOKEN", "").strip()
            and os.environ.get("BLOB_STORE_ID", "").strip()
        )
        has_read_write_token = bool(
            os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
            or os.environ.get("VERCEL_BLOB_READ_WRITE_TOKEN", "").strip()
        )
        if not (has_oidc_credentials or has_read_write_token):
            raise VercelBlobStorageError(
                "Vercel Blob is not connected to this deployment. Connect a Blob "
                "store to the project for this environment, then redeploy."
            )
        try:
            from vercel.blob import sync as blob
        except ImportError:
            raise VercelBlobStorageError(
                "Vercel Blob support is unavailable. Install the vercel-blob package."
            ) from None
        return blob

    @staticmethod
    def _store_id():
        store_id = os.environ.get("BLOB_STORE_ID", "").strip()
        if store_id.startswith("store_"):
            store_id = store_id[len("store_"):]
        if store_id:
            return store_id

        token = (
            os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
            or os.environ.get("VERCEL_BLOB_READ_WRITE_TOKEN", "").strip()
        )
        parts = token.split("_")
        if len(parts) >= 5 and parts[:3] == ["vercel", "blob", "rw"]:
            return parts[3]
        raise VercelBlobStorageError(
            "Vercel Blob is not connected to this deployment. Connect a Blob "
            "store to the project for this environment, then redeploy."
        )

    def _save(self, name, content):
        blob = self._blob_api()
        folder = posixpath.dirname(name).replace("\\", "/")
        original = PurePosixPath(name.replace("\\", "/")).name
        suffix = PurePosixPath(original).suffix[:10]
        stem = get_valid_filename(PurePosixPath(original).stem)[:25] or "resource"
        date_folder = datetime.utcnow().strftime("%Y/%m")
        pathname = f"resources/{date_folder}/{secrets.token_hex(4)}_{stem}{suffix}"

        if folder and folder != "." and not folder.startswith("resources/"):
            pathname = f"{folder}/{pathname.rsplit('/', 1)[-1]}"

        if hasattr(content, "chunks"):
            body = b"".join(content.chunks())
        else:
            body = content.read()

        content_type = getattr(content, "content_type", None) or mimetypes.guess_type(pathname)[0] or "application/octet-stream"
        try:
            uploaded = blob.put_blob(
                pathname,
                body,
                access="private",
                content_type=content_type,
                add_random_suffix=True,
            )
            return uploaded.pathname
        except Exception:
            raise VercelBlobStorageError(
                "Vercel Blob could not store the library file. Check the Blob "
                "store connection and try again."
            ) from None

    def _open(self, name, mode="rb"):
        if mode not in ("r", "rb"):
            raise ValueError("Vercel Blob files can only be opened for reading.")
        blob = self._blob_api()
        try:
            result = blob.get_blob(name, access="private")
            return ContentFile(result.body, name=PurePosixPath(name).name)
        except Exception:
            raise VercelBlobStorageError(
                "Vercel Blob could not retrieve the library file. Check the Blob "
                "store connection and try again."
            ) from None

    def delete(self, name):
        blob = self._blob_api()
        try:
            blob.delete_blob(name)
        except Exception:
            raise VercelBlobStorageError(
                "Vercel Blob could not remove the library file. Check the Blob "
                "store connection and try again."
            ) from None

    def exists(self, name):
        # Upload names contain a random component generated in _save(), so a
        # remote existence lookup is unnecessary for Django's save() collision check.
        return False

    def url(self, name):
        store_id = self._store_id()
        return f"https://{store_id}.private.blob.vercel-storage.com/{quote(name, safe='/')}"
