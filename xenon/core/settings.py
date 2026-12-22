"""Immutable application configuration."""

from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path


@dataclass(frozen=True)
class ApplicationSettings:
    ffmpeg_directory: Path | None = None
    ytdlp_path: Path | None = None


def validate_settings(settings: ApplicationSettings) -> None:
    if not isinstance(settings, ApplicationSettings):
        raise ValidationError("Invalid application settings.")
    for path in (settings.ffmpeg_directory, settings.ytdlp_path):
        if path is None:
            continue
        if not isinstance(path, Path):
            raise ValidationError("Expected a dependency path.")
        validate_local_path(path)
        windows = PureWindowsPath(path)
        if not windows.is_absolute() or ".." in windows.parts:
            raise ValidationError("Expected an absolute local dependency path.")
    if settings.ytdlp_path is not None and PureWindowsPath(settings.ytdlp_path).suffix.lower() != ".exe":
        raise ValidationError("Expected a yt-dlp executable path.")
