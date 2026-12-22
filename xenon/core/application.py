"""xenon-122 application composition and lifecycle."""

from pathlib import Path
import logging

from platformdirs import user_data_dir
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from xenon.core.settings_persistence import SettingsStore
from xenon.services.settings import SettingsService
from xenon.core.library_persistence import LibraryStore
from xenon.services.library import LibraryService
from xenon.engines.torrent import TorrentEngine
from xenon.core.torrent_persistence import TorrentStore
from xenon.core.torrent_lifecycle import TorrentPersistenceService
from xenon.services.torrent import TorrentService
from xenon.services.download import DownloadService
from xenon.services.remote_extraction import RemoteExtractionService
from xenon.engines.download import DownloadEngine
from xenon.engines.ytdlp import YtDlpEngine
from xenon.core.events import EventBus
from xenon.core.tasks import TaskManager
from xenon.engines.ffprobe import FFprobeEngine
from xenon.engines.ffmpeg import FFmpegEngine
from xenon.services.conversion import ConversionService
from xenon.gui.shell import Shell
from xenon.gui.styles.stylesheet import apply_styles
from xenon.metadata import (
    APPLICATION_NAME,
    ORGANIZATION_NAME,
    VERSION,
)
from xenon.services.media_probe import MediaProbeService
from xenon.services.ffmpeg_availability import (
    FFmpegAvailabilityService,
)
from xenon.services.ffmpeg_capabilities import (
    FFmpegCapabilityService,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator

from xenon.services.ytdlp_availability import (
    YtDlpAvailabilityService,
)
from xenon.tools.ytdlp_locator import YtDlpLocator


class XenonApplication:
    def __init__(self, argv: list[str]) -> None:
        self.qt_app = QApplication(argv)
        self._configure_metadata()

        apply_styles(self.qt_app)

        self.data_directory = Path(
            user_data_dir(
                APPLICATION_NAME,
                ORGANIZATION_NAME,
            )
        )

        self.settings_service = SettingsService(
            SettingsStore(self.data_directory / "settings.json")
        )
        if self.settings_service.startup_error is not None:
            logging.getLogger(__name__).warning(
                "Using default dependency settings: %s",
                self.settings_service.startup_error,
            )
        settings = self.settings_service.active

        self.event_bus = EventBus()
        self.task_manager = TaskManager(self.event_bus)

        self.ffmpeg_locator = FFmpegLocator(
            managed_directory=(
                self.data_directory / "tools" / "ffmpeg" / "bin"
            ),
            configured_directory=settings.ffmpeg_directory,
            freeze_missing_managed=True,
        )

        self._ffmpeg_availability_service = (
            FFmpegAvailabilityService(
                event_bus=self.event_bus,
                locator=self.ffmpeg_locator,
            )
        )

        self._ffmpeg_capability_service = (
            FFmpegCapabilityService(
                event_bus=self.event_bus,
                locator=self.ffmpeg_locator,
            )
        )

        self.ffprobe_engine = FFprobeEngine(
            self.ffmpeg_locator,
        )

        self.media_probe_service = MediaProbeService(
            engine=self.ffprobe_engine,
            task_manager=self.task_manager,
        )

        self._library_service = LibraryService(
            LibraryStore(self.data_directory / "library.sqlite3"),
            self.media_probe_service, self.task_manager,
        )

        self._ffmpeg_engine = FFmpegEngine(
            self.ffmpeg_locator
        )

        self._conversion_service = ConversionService(
            engine=self._ffmpeg_engine,
            task_manager=self.task_manager,
        )

        self.ytdlp_locator = YtDlpLocator(
            managed_directory=(
                    self.data_directory / "tools" / "yt-dlp"
            ),
            configured_path=settings.ytdlp_path,
            freeze_missing_managed=True,
        )

        self._ytdlp_availability_service = (
            YtDlpAvailabilityService(
                event_bus=self.event_bus,
                locator=self.ytdlp_locator,
            )
        )

        self._remote_extraction_service = RemoteExtractionService(
            YtDlpEngine(self.ytdlp_locator), self.task_manager,
        )
        self._download_service = DownloadService(
            DownloadEngine(self.ytdlp_locator, self.ffmpeg_locator),
            self.task_manager,
        )

        engine = TorrentEngine(experimental_magnets=True, peer_discovery=True)
        persistence = TorrentPersistenceService(
            engine, TorrentStore(self.data_directory / "torrents.json")
        )
        self._torrent_service = TorrentService(engine, persistence)
        self.shell: Shell | None = None

    def run(self) -> int:
        self.shell = Shell(
            event_bus=self.event_bus,
            task_manager=self.task_manager,
            media_probe_service=self.media_probe_service,
            ffmpeg_availability_service=(
                self._ffmpeg_availability_service
            ),
            ffmpeg_capability_service=(
                self._ffmpeg_capability_service
            ),
            conversion_service=self._conversion_service,
            extraction_service=self._remote_extraction_service,
            download_service=self._download_service,
            torrent_service=self._torrent_service,
            allow_magnets=True,
            library_service=self._library_service,
            settings_service=self.settings_service,
            tools_root=self.data_directory / "tools",
            ytdlp_availability_service=(
                self._ytdlp_availability_service
            ),
        )

        self.shell.show()

        self._ffmpeg_availability_service.check()

        return self.qt_app.exec()
    
    @staticmethod
    def _configure_metadata() -> None:
        QCoreApplication.setApplicationName(APPLICATION_NAME)
        QCoreApplication.setApplicationVersion(VERSION)
        QCoreApplication.setOrganizationName(ORGANIZATION_NAME)