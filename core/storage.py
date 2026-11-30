"""Persistent, private file storage for uploads made on Vercel."""

import json
import mimetypes
import os
import posixpath
import secrets
from datetime import datetime
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.text import get_valid_filename


class VercelBlobStorageError(Exception):
    """Raised when a Vercel Blob operation cannot be completed."""


class VercelBlobStorage(Storage):
    """Store Django files in a private Vercel Blob store using its HTTP API."""

    api_url = "https://vercel.com/api/blob"
    api_version = "13"

    def _credentials(self):
        token = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        parts = token.split("_")
        if not token or len(parts) < 5 or parts[:3] != ["vercel", "blob", "rw"]:
            raise VercelBlobStorageError(
                "File storage is not configured. Connect a Vercel Blob store and "
                "set its BLOB_READ_WRITE_TOKEN environment variable."
            )
        return token, parts[3]

    def _api_headers(self, token, store_id):
        return {
            "Authorization": f"Bearer {token}",
            "x-api-version": self.api_version,
            "x-api-blob-request-id": f"{store_id}:{secrets.token_hex(12)}",
            "x-vercel-blob-store-id": store_id,
            "x-api-blob-request-attempt": "0",
        }

    def _request(self, url, *, method="GET", data=None, headers=None):
        try:
            with urlopen(Request(url, data=data, headers=headers or {}, method=method), timeout=30) as response:
                return response.read(), response.headers
        except HTTPError as exc:
            # Do not include response text or request headers: provider errors may
            # contain operational details, while request headers include secrets.
            raise VercelBlobStorageError(
                f"Vercel Blob returned HTTP {exc.code} while handling a library file."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise VercelBlobStorageError(
                "Vercel Blob could not be reached. Please try again."
            ) from exc

    def _save(self, name, content):
        token, store_id = self._credentials()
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
        headers = self._api_headers(token, store_id)
        headers.update({
            "x-vercel-blob-access": "private",
            "x-add-random-suffix": "1",
            "x-content-type": content_type,
        })
        url = f"{self.api_url}/?{urlencode({'pathname': pathname})}"
        response_body, _ = self._request(url, method="PUT", data=body, headers=headers)
        try:
            return json.loads(response_body.decode("utf-8"))["pathname"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
            raise VercelBlobStorageError(
                "Vercel Blob returned an invalid response for the uploaded file."
            ) from exc

    def _open(self, name, mode="rb"):
        if mode not in ("r", "rb"):
            raise ValueError("Vercel Blob files can only be opened for reading.")
        token, store_id = self._credentials()
        url = f"https://{store_id}.private.blob.vercel-storage.com/{quote(name, safe='/')}"
        body, _ = self._request(url, headers={"Authorization": f"Bearer {token}"})
        return ContentFile(body, name=PurePosixPath(name).name)

    def delete(self, name):
        token, store_id = self._credentials()
        url = f"{self.api_url}/delete"
        headers = self._api_headers(token, store_id)
        headers["Content-Type"] = "application/json"
        self._request(
            url,
            method="POST",
            data=json.dumps({"urls": [name]}).encode("utf-8"),
            headers=headers,
        )

    def exists(self, name):
        # Upload names contain a random component generated in _save(), so a
        # remote existence lookup is unnecessary for Django's save() collision check.
        return False

    def url(self, name):
        token, store_id = self._credentials()
        del token
        return f"https://{store_id}.private.blob.vercel-storage.com/{quote(name, safe='/')}"
