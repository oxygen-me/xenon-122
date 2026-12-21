"""Conversion of native libtorrent metadata."""

from pathlib import Path

import libtorrent as lt

from xenon.core.errors import ValidationError
from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
)
from xenon.core.torrent_metadata_validation import (
    validate_torrent_metadata,
)


def parse_torrent_metadata(
    info: lt.torrent_info,
) -> TorrentMetadata:
    """Convert native metadata into a validated snapshot."""

    if not isinstance(info, lt.torrent_info):
        raise ValidationError(
            "Invalid native torrent metadata."
        )

    if not info.is_valid():
        raise ValidationError(
            "The torrent metadata is invalid."
        )

    hashes = info.info_hashes()

    identity = TorrentIdentity(
        v1=(
            str(hashes.v1).lower()
            if hashes.has_v1()
            else None
        ),
        v2=(
            str(hashes.v2).lower()
            if hashes.has_v2()
            else None
        ),
    )

    storage = info.layout()

    files: list[TorrentFile] = []

    for index in range(storage.num_files()):
        flags = storage.file_flags(index)

        files.append(
            TorrentFile(
                index=index,
                path=Path(storage.file_path(index)),
                size=storage.file_size(index),
                is_padding=bool(
                    flags & lt.file_storage.flag_pad_file
                ),
                is_symlink=bool(
                    flags & lt.file_storage.flag_symlink
                ),
            )
        )

    metadata = TorrentMetadata(
        identity=identity,
        name=info.name(),
        files=tuple(files),
    )

    validate_torrent_metadata(metadata)

    return metadata