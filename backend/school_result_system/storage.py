"""
Private Supabase Storage backend for Django ImageField/FileField.
Used only on the server side when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY
are configured; generates short-lived signed URLs without exposing credentials.
"""

import json
import logging
import mimetypes
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

logger = logging.getLogger(__name__)
_SIGNED_URL_LOCK = threading.Lock()
_SIGNED_URL_CACHE = {}


@deconstructible
class SupabasePrivateStorage(Storage):
    """Django Storage backend backed by a private Supabase Storage bucket."""

    def __init__(self, bucket=None, signed_url_ttl=None):
        self.base_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        self.service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        self.bucket = (bucket or os.getenv("SUPABASE_STORAGE_BUCKET", "profile-photo")).strip()
        self.signed_url_ttl = int(
            signed_url_ttl or os.getenv("SUPABASE_SIGNED_URL_TTL", "3600")
        )

    def _headers(self, extra=None):
        headers = {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
        }
        if extra:
            headers.update(extra)
        return headers

    def _encode_path(self, name):
        clean = str(name).lstrip("/").replace("\\", "/")
        return urllib.parse.quote(clean, safe="/")

    def _request(self, method, path, data=None, headers=None, timeout=15):
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers=self._headers(headers),
        )
        return urllib.request.urlopen(req, timeout=timeout)

    def _open(self, name, mode="rb"):
        encoded = self._encode_path(name)
        with self._request("GET", f"/storage/v1/object/{self.bucket}/{encoded}") as resp:
            return ContentFile(resp.read(), name=name)

    def _save(self, name, content):
        clean_name = str(name).lstrip("/").replace("\\", "/")
        encoded = self._encode_path(clean_name)
        content.seek(0)
        raw = content.read()
        mime_type, _ = mimetypes.guess_type(clean_name)
        headers = {
            "Content-Type": mime_type or "application/octet-stream",
            "x-upsert": "true",
        }
        with self._request(
            "POST",
            f"/storage/v1/object/{self.bucket}/{encoded}",
            data=raw,
            headers=headers,
        ):
            pass
        with _SIGNED_URL_LOCK:
            _SIGNED_URL_CACHE.pop((self.bucket, clean_name), None)
        return clean_name

    def exists(self, name):
        if not name:
            return False
        encoded = self._encode_path(name)
        try:
            with self._request("HEAD", f"/storage/v1/object/info/authenticated/{self.bucket}/{encoded}"):
                return True
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 404):
                return False
            # Fallback check via authenticated download range/header if info endpoint differs
            try:
                with self._request("GET", f"/storage/v1/object/{self.bucket}/{encoded}", headers={"Range": "bytes=0-0"}):
                    return True
            except urllib.error.HTTPError:
                return False

    def delete(self, name):
        if not name:
            return
        clean_name = str(name).lstrip("/").replace("\\", "/")
        with _SIGNED_URL_LOCK:
            _SIGNED_URL_CACHE.pop((self.bucket, clean_name), None)
        payload = json.dumps({"prefixes": [clean_name]}).encode("utf-8")
        try:
            with self._request(
                "DELETE",
                f"/storage/v1/object/{self.bucket}",
                data=payload,
                headers={"Content-Type": "application/json"},
            ):
                pass
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise

    def size(self, name):
        encoded = self._encode_path(name)
        with self._request("GET", f"/storage/v1/object/info/authenticated/{self.bucket}/{encoded}") as resp:
            info = json.loads(resp.read().decode("utf-8"))
            return int(info.get("metadata", {}).get("size") or info.get("size") or 0)

    def url(self, name):
        if not name:
            return ""
        clean_name = str(name).lstrip("/").replace("\\", "/")
        cache_key = (self.bucket, clean_name)
        now = time.monotonic()
        with _SIGNED_URL_LOCK:
            cached = _SIGNED_URL_CACHE.get(cache_key)
            if cached and cached[1] > now:
                return cached[0]

        encoded = self._encode_path(clean_name)
        payload = json.dumps({"expiresIn": self.signed_url_ttl}).encode("utf-8")
        try:
            with self._request(
                "POST",
                f"/storage/v1/object/sign/{self.bucket}/{encoded}",
                data=payload,
                headers={"Content-Type": "application/json"},
            ) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            logger.warning("Failed to sign Supabase Storage URL for %s: %s", clean_name, exc)
            if exc.code in (400, 404):
                with _SIGNED_URL_LOCK:
                    _SIGNED_URL_CACHE[cache_key] = ("", now + 60)
            return ""
        except (urllib.error.URLError, TimeoutError) as exc:
            logger.warning("Failed to sign Supabase Storage URL for %s: %s", clean_name, exc)
            return ""

        signed_path = data.get("signedURL") or data.get("signedUrl") or ""
        if not signed_path:
            return ""
        if signed_path.startswith("http"):
            final_url = signed_path
        elif signed_path.startswith("/storage/v1"):
            final_url = f"{self.base_url}{signed_path}"
        else:
            final_url = f"{self.base_url}/storage/v1{signed_path}"

        ttl = max(60, min(self.signed_url_ttl - 60, 1800))
        with _SIGNED_URL_LOCK:
            _SIGNED_URL_CACHE[cache_key] = (final_url, now + ttl)
        return final_url
