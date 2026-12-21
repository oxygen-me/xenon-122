"""Domain models for BitTorrent transfers."""

from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path


class TorrentSourceType(Enum):
    MAGNET = auto()
    FILE = auto()


class TorrentStatus(Enum):
    QUEUED = auto()
    FETCHING_METADATA = auto()
    CHECKING_FILES = auto()
    DOWNLOADING = auto()
    PAUSED = auto()
    COMPLETED = auto()
    SEEDING = auto()
    CANCELLED = auto()
    FAILED = auto()


@dataclass(frozen=True)
class TorrentSource:
    source_type: TorrentSourceType
    value: str | Path


@dataclass(frozen=True)
class TorrentIdentity:
    v1: str | None = None
    v2: str | None = None


@dataclass(frozen=True)
class TorrentRequest:
    source: TorrentSource
    destination: Path
    selected_file_indices: tuple[int, ...] | None = None


@dataclass(frozen=True)
class TorrentFile:
    index: int
    path: Path
    size: int
    is_padding: bool = False
    is_symlink: bool = False


@dataclass(frozen=True)
class TorrentMetadata:
    identity: TorrentIdentity
    name: str
    files: tuple[TorrentFile, ...]

    @property
    def total_size(self) -> int:
        return sum(
            file.size
            for file in self.files
            if not file.is_padding
        )

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def selectable_files(self) -> tuple[TorrentFile, ...]:
        return tuple(
            file
            for file in self.files
            if not file.is_padding
            and not file.is_symlink
        )

    def find_file(self, index: int) -> TorrentFile | None:
        return next(
            (
                file
                for file in self.files
                if file.index == index
            ),
            None,
        )


@dataclass(frozen=True)
class TorrentProgress:
    downloaded_bytes: int = 0
    uploaded_bytes: int = 0
    total_bytes: int = 0
    download_rate: int = 0
    upload_rate: int = 0
    peer_count: int = 0
    seed_count: int = 0

    @property
    def percentage(self) -> float:
        if self.total_bytes <= 0:
            return 0.0

        return min(
            100.0,
            max(
                0.0,
                self.downloaded_bytes
                / self.total_bytes
                * 100.0,
            ),
        )


@dataclass(frozen=True)
class TorrentTransfer:
    """Application-facing snapshot of a registered transfer."""

    id: str
    request: TorrentRequest
    metadata: TorrentMetadata | None
    status: TorrentStatus
    progress: TorrentProgress = TorrentProgress()
    error: str | None = None
    magnet_identity: TorrentIdentity | None = None

    @property
    def identity(self) -> TorrentIdentity:
        if self.metadata is not None:
            return self.metadata.identity
        if self.magnet_identity is None:
            raise ValueError("Transfer has no identity.")
        return self.magnet_identity
