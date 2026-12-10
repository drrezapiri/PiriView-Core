"""Remote data-source utilities for PiriView.

The first implementation intentionally handles direct HTTP/HTTPS resources.
Authenticated cloud-folder providers (Google Drive, OneDrive, DICOMweb, etc.)
can later use the same manager/provider boundary without changing the viewer's
existing DICOM/NIfTI/NRRD interpretation code.
"""

import hashlib
import os
import re
import shutil
import tempfile
import zipfile
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen


class RemoteDataSourceError(RuntimeError):
    """Raised when a remote resource cannot be downloaded or prepared."""


class RemoteDownloadCancelled(RemoteDataSourceError):
    """Raised when the user cancels an in-progress remote download."""


class RemoteDataSourceManager:
    """Download/cache direct remote imaging resources for PiriView."""

    def __init__(self, app_version="", cache_root=None):
        self.app_version = str(app_version or "").strip()
        self.cache_root = cache_root or self._default_cache_root()
        os.makedirs(self.cache_root, exist_ok=True)

    @staticmethod
    def _default_cache_root():
        local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
        if not local_appdata:
            local_appdata = tempfile.gettempdir()
        return os.path.join(local_appdata, "PiriView-Core", "RemoteCache")

    @staticmethod
    def validate_url(url):
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme.lower() not in ("http", "https"):
            raise RemoteDataSourceError(
                "Only direct HTTP or HTTPS URLs are supported in this version."
            )
        if not parsed.netloc:
            raise RemoteDataSourceError("The URL does not contain a valid host.")
        return parsed

    @staticmethod
    def is_google_drive_folder_url(url):
        parsed = urlparse(str(url or "").strip())
        return (
            "drive.google.com" in str(parsed.netloc or "").lower()
            and "/folders/" in str(parsed.path or "").lower()
        )

    @staticmethod
    def classify_path(path):
        lower = str(path or "").lower()
        if lower.endswith(".zip"):
            return "dicom_zip"
        if lower.endswith(".nii") or lower.endswith(".nii.gz"):
            return "nifti"
        if lower.endswith(".nrrd"):
            return "nrrd"
        if lower.endswith(".nhdr"):
            return "nhdr"
        if lower.endswith(".dcm") or lower.endswith(".dicom"):
            return "dicom"
        return "unknown"

    def _destination_for_url(self, url):
        parsed = self.validate_url(url)
        leaf = unquote(os.path.basename(parsed.path or "")).strip()
        if not leaf:
            leaf = "remote_source.bin"
        leaf = re.sub(r"[^A-Za-z0-9._()\- ]+", "_", leaf).strip(" .")
        if not leaf:
            leaf = "remote_source.bin"

        url_hash = hashlib.sha256(
            str(url).encode("utf-8", errors="replace")
        ).hexdigest()[:20]
        cache_dir = os.path.join(self.cache_root, url_hash)
        os.makedirs(cache_dir, exist_ok=True)
        return os.path.join(cache_dir, leaf)

    def download(
        self,
        url,
        progress_callback=None,
        cancel_callback=None,
        timeout=60,
    ):
        """Download one direct resource and return its persistent cache path."""
        self.validate_url(url)
        destination = self._destination_for_url(url)
        partial = destination + ".part"

        user_agent = "PiriView"
        if self.app_version:
            user_agent += "/" + self.app_version
        request = Request(str(url), headers={"User-Agent": user_agent})

        try:
            with urlopen(request, timeout=float(timeout)) as response:
                try:
                    total = int(response.headers.get("Content-Length") or 0)
                except Exception:
                    total = 0

                received = 0
                if progress_callback is not None:
                    progress_callback(received, total)

                with open(partial, "wb") as handle:
                    while True:
                        if cancel_callback is not None and cancel_callback():
                            raise RemoteDownloadCancelled(
                                "Remote data download cancelled."
                            )

                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        received += len(chunk)
                        if progress_callback is not None:
                            progress_callback(received, total)

            os.replace(partial, destination)
            return destination

        except RemoteDownloadCancelled:
            raise
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise RemoteDataSourceError(
                f"The remote resource could not be downloaded: {error}"
            ) from error
        finally:
            if os.path.isfile(partial):
                try:
                    os.remove(partial)
                except Exception:
                    pass

    @staticmethod
    def safely_extract_zip(archive_path):
        """Extract a ZIP beside the cached archive, rejecting path traversal."""
        archive_path = os.path.abspath(str(archive_path))
        archive_hash = hashlib.sha256(
            archive_path.encode("utf-8", errors="replace")
        ).hexdigest()[:16]
        extract_dir = os.path.join(
            os.path.dirname(archive_path),
            "extracted_" + archive_hash,
        )

        if os.path.isdir(extract_dir):
            shutil.rmtree(extract_dir, ignore_errors=True)
        os.makedirs(extract_dir, exist_ok=True)
        extract_root = os.path.realpath(extract_dir)

        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                for member in archive.infolist():
                    target = os.path.realpath(
                        os.path.join(extract_dir, member.filename)
                    )
                    if not (
                        target == extract_root
                        or target.startswith(extract_root + os.sep)
                    ):
                        raise RemoteDataSourceError(
                            "The downloaded ZIP contains an unsafe file path."
                        )
                archive.extractall(extract_dir)
        except zipfile.BadZipFile as error:
            raise RemoteDataSourceError(
                "The downloaded file is not a valid ZIP archive."
            ) from error

        return extract_dir

