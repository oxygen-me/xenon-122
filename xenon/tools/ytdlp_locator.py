"""Discovery and validation of yt-dlp installations."""

import re
import shutil
import subprocess

from xenon.tools.managed_capture import run_managed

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
        *, freeze_missing_managed: bool = False,
    ) -> None:
        self._managed_directory = managed_directory
        self._managed_enabled = not freeze_missing_managed or managed_directory.is_dir()
        self._configured_path = configured_path

    @staticmethod
    def _validate_executable(
            path: Path,
            source: str,
    ) -> YtDlpInstallation | None:
        try:
            path = path.expanduser().resolve()

            if not path.is_file():
                return None

            result = run_managed(
                [
                    str(path),
                    "--ignore-config",
                    "--version",
                ],
                timeout=5,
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

    def _candidate_allowed(self, path: Path) -> bool:
        if self._managed_enabled:
            return True

        managed_path = self._managed_directory / "yt-dlp.exe"

        return (
                path.expanduser().resolve()
                != managed_path.expanduser().resolve()
        )

    def locate(self) -> YtDlpInstallation | None:
        """Find the first valid yt-dlp installation."""

        candidates = (
            (self._configured_path, "configured"),
            (
                self._managed_directory / "yt-dlp.exe",
                "managed",
            ),
        )

        for path, source in candidates:
            if path is None:
                continue

            if not self._candidate_allowed(path):
                continue

            installation = self._validate_executable(
                path,
                source,
            )

            if installation is not None:
                return installation

        return self._locate_from_path()

    def _locate_from_path(self) -> YtDlpInstallation | None:
        executable = shutil.which("yt-dlp.exe")

        if executable is None:
            return None

        path = Path(executable)

        if not self._candidate_allowed(path):
            return None

        return self._validate_executable(
            path,
            "path",
        )
