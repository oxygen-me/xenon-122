"""Versioned, atomic application settings storage."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from xenon.core.errors import ConfigurationError, ValidationError
from xenon.core.settings import ApplicationSettings, validate_settings

SCHEMA_VERSION = 1
MAX_SETTINGS_BYTES = 256 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigurationError("Duplicate settings key.")
        result[key] = value
    return result


class SettingsStore:
    def __init__(self, path: Path) -> None:
        if not isinstance(path, Path):
            raise ValidationError("Invalid settings storage path.")
        self._path = path

    def load(self) -> ApplicationSettings:
        try:
            with self._path.open("rb") as stream:
                data = stream.read(MAX_SETTINGS_BYTES + 1)
        except FileNotFoundError:
            return ApplicationSettings()
        except OSError as error:
            raise ConfigurationError("Unable to read settings.") from error
        if len(data) > MAX_SETTINGS_BYTES:
            raise ConfigurationError("Settings file is too large.")
        try:
            document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
            if not isinstance(document, dict):
                raise ConfigurationError("Invalid settings document.")
            version = document.get("version")
            if type(version) is not int or version != SCHEMA_VERSION:
                raise ConfigurationError("Unsupported settings version.")
            if set(document) != {"version", "ffmpeg_directory", "ytdlp_path"}:
                raise ConfigurationError("Invalid settings fields.")
            paths = {}
            for key in ("ffmpeg_directory", "ytdlp_path"):
                value = document[key]
                if value is not None and (not isinstance(value, str) or not value):
                    raise ConfigurationError("Invalid dependency path.")
                paths[key] = Path(value) if value is not None else None
            settings = ApplicationSettings(**paths)
            validate_settings(settings)
            return settings
        except (ValueError, UnicodeError, RecursionError, ValidationError) as error:
            raise ConfigurationError("Unable to decode settings.") from error

    def save(self, settings: ApplicationSettings) -> None:
        validate_settings(settings)
        document = {"version": SCHEMA_VERSION}
        for key in ("ffmpeg_directory", "ytdlp_path"):
            value = getattr(settings, key)
            document[key] = str(value) if value is not None else None
        data = json.dumps(document, indent=2, ensure_ascii=True).encode("utf-8") + b"\n"
        if len(data) > MAX_SETTINGS_BYTES:
            raise ValidationError("Settings file is too large.")
        # Refuse to overwrite unreadable or unsupported existing configuration.
        self.load()
        temporary_path = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="wb", prefix=".settings-", suffix=".tmp",
                                    dir=self._path.parent, delete=False) as stream:
                temporary_path = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self._path)
        except OSError as error:
            raise ConfigurationError("Unable to save settings.") from error
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
