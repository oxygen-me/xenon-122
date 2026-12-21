"""Discovery and validation of yt-dlp installations."""

import re
import shutil
import subprocess

from dataclasses import dataclass
from pathlib import Path


_VERSION_PATTERN = re.compile(
    r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}"
    r"(?:[.a-zA-Z0-9+_-]*)"
)


@dataclass(frozen=True)
class YtDlpInstallation:
    """Represents a validated yt-dlp installation."""

    executable_path: Path
    version: str
    source: str


class YtDlpLocator:
    """Discovers existing yt-dlp installations."""

    def __init__(
        self,
        managed_directory: Path,
        configured_path: Path | None = None,
    ) -> None:
        self._managed_directory = managed_directory
        self._configured_path = configured_path

    def locate(self) -> YtDlpInstallation | None:
        """Find the first valid yt-dlp installation."""

        candidates = (
            (
                self._configured_path,
                "configured",
            ),
            (
                self._managed_directory / "yt-dlp.exe",
                "managed",
            ),
        )

        for path, source in candidates:
            if path is None:
                continue

            installation = self._validate_executable(
                path,
                source,
            )

            if installation is not None:
                return installation

        return self._locate_from_path()

    @staticmethod
    def _validate_executable(
        path: Path,
        source: str,
    ) -> YtDlpInstallation | None:
        try:
            path = path.expanduser().resolve()

            if not path.is_file():
                return None

            result = subprocess.run(
                [
                    str(path),
                    "--ignore-config",
                    "--version",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )

        except (
            OSError,
            RuntimeError,
            ValueError,
            subprocess.TimeoutExpired,
        ):
            return None

        if result.returncode != 0:
            return None

        version = result.stdout.strip()

        if _VERSION_PATTERN.fullmatch(version) is None:
            return None

        return YtDlpInstallation(
            executable_path=path,
            version=version,
            source=source,
        )

    @staticmethod
    def _locate_from_path() -> YtDlpInstallation | None:
        executable = shutil.which("yt-dlp.exe")

        if executable is None:
            return None

        return YtDlpLocator._validate_executable(
            Path(executable),
            "path",
        )