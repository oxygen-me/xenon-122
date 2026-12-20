"""FFmpeg installation directory."""

import shutil
import subprocess

from dataclasses import dataclass
from pathlib import Path


@dataclass
class FFmpegInstallation:
    """Represents a validated FFmpeg installation."""

    directory: Path
    ffmpeg_path: Path
    ffprobe_path: Path
    source: str


class FFmpegLocator:
    """Discovers existing FFmpeg installations."""

    def __init__(
        self,
        managed_directory: Path,
        configured_directory: Path | None = None,
    ) -> None:
        self._managed_directory = managed_directory
        self._configured_directory = configured_directory

    def locate(self) -> FFmpegInstallation | None:
        """Find the first valid FFmpeg installation."""

        candidates = (
            (self._configured_directory, "configured"),
            (self._managed_directory, "managed"),
        )

        for directory, source in candidates:
            if directory is None:
                continue

            installation = self._validate_directory(
                directory,
                source,
            )

            if installation is not None:
                return installation

        return self._locate_from_path()

    @staticmethod
    def _validate_directory(
            directory: Path,
            source: str,
    ) -> FFmpegInstallation | None:
        directory = directory.expanduser().resolve()

        ffmpeg_path = directory / "ffmpeg.exe"
        ffprobe_path = directory / "ffprobe.exe"

        if not ffmpeg_path.is_file() or not ffprobe_path.is_file():
            return None

        if not FFmpegLocator._validate_executable(ffmpeg_path, "ffmpeg"):
            return None

        if not FFmpegLocator._validate_executable(ffprobe_path, "ffprobe"):
            return None

        return FFmpegInstallation(
            directory=directory,
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            source=source,
        )

    @staticmethod
    def _locate_from_path() -> FFmpegInstallation | None:
        ffmpeg = shutil.which("ffmpeg.exe")
        ffprobe = shutil.which("ffprobe.exe")

        if ffmpeg is None or ffprobe is None:
            return None

        ffmpeg_path = Path(ffmpeg).resolve()
        ffprobe_path = Path(ffprobe).resolve()

        if ffmpeg_path.parent != ffprobe_path.parent:
            return None

        return FFmpegLocator._validate_directory(
            directory=ffmpeg_path.parent,
            source="path",
        )

    @staticmethod
    def _validate_executable(
            executable: Path,
            expected_name: str,
    ) -> bool:
        try:
            result = subprocess.run(
                [str(executable), "-version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False

        return (
                result.returncode == 0
                and result.stdout.startswith(f"{expected_name} version ")
        )