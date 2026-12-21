"""Persistent storage for torrent transfer snapshots."""

import json
import os
import re

from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from xenon.core.errors import (
    FileOperationError,
    ValidationError,
)
from xenon.core.torrent import (
    TorrentFile,
    TorrentIdentity,
    TorrentMetadata,
    TorrentProgress,
    TorrentRequest,
    TorrentSource,
    TorrentSourceType,
    TorrentStatus,
    TorrentTransfer,
)
from xenon.core.torrent_validation import (
    validate_torrent_identity,
    validate_torrent_request,
)
from xenon.core.torrent_metadata_validation import (
    resolve_torrent_file_selection,
)


SCHEMA_VERSION = 1
MAX_RESUME_BYTES = 64 * 1024 * 1024
MAX_REGISTRY_BYTES = 32 * 1024 * 1024

_TRANSFER_ID = re.compile(r"[0-9a-f]{32}")


def _validate_transfer(transfer: TorrentTransfer) -> None:
    if not isinstance(transfer, TorrentTransfer):
        raise ValidationError("Invalid torrent transfer.")

    if (
        not isinstance(transfer.id, str)
        or _TRANSFER_ID.fullmatch(transfer.id) is None
    ):
        raise ValidationError("Invalid torrent transfer ID.")

    validate_torrent_request(transfer.request)

    if (
        not transfer.request.destination.is_absolute()
        or ".." in transfer.request.destination.parts
    ):
        raise ValidationError("Invalid persisted destination.")

    if not isinstance(transfer.status, TorrentStatus):
        raise ValidationError("Invalid torrent status.")

    if transfer.error is not None and not isinstance(
        transfer.error, str
    ):
        raise ValidationError("Invalid torrent error.")

    if not isinstance(transfer.progress, TorrentProgress):
        raise ValidationError("Invalid torrent progress.")

    for value in asdict(transfer.progress).values():
        if type(value) is not int or value < 0:
            raise ValidationError("Invalid progress counter.")

    if (
        transfer.progress.downloaded_bytes
        > transfer.progress.total_bytes
    ):
        raise ValidationError("Invalid downloaded byte count.")

    is_magnet = (
        transfer.request.source.source_type
        is TorrentSourceType.MAGNET
    )

    if is_magnet:
        validate_torrent_identity(transfer.magnet_identity)
    elif transfer.magnet_identity is not None:
        raise ValidationError("Unexpected magnet identity.")

    if transfer.metadata is None:
        if not is_magnet:
            raise ValidationError("Missing torrent metadata.")

        if transfer.status not in (
            TorrentStatus.FETCHING_METADATA,
            TorrentStatus.CANCELLED,
            TorrentStatus.FAILED,
        ):
            raise ValidationError("Invalid metadata-free status.")

        if transfer.progress.total_bytes != 0:
            raise ValidationError("Unexpected payload size.")

        return

    selected = resolve_torrent_file_selection(
        transfer.metadata,
        transfer.request.selected_file_indices,
    )

    if transfer.progress.total_bytes != sum(
        file.size for file in selected
    ):
        raise ValidationError("Incorrect selected payload size.")

    if is_magnet:
        for expected, actual in (
            (
                transfer.magnet_identity.v1,
                transfer.metadata.identity.v1,
            ),
            (
                transfer.magnet_identity.v2,
                transfer.metadata.identity.v2,
            ),
        ):
            if expected is not None and (
                actual is None
                or expected.lower() != actual.lower()
            ):
                raise ValidationError("Magnet identity mismatch.")


def _encode_transfer(transfer: TorrentTransfer) -> dict:
    _validate_transfer(transfer)

    record = asdict(transfer)

    record["status"] = transfer.status.name

    record["request"]["source"]["source_type"] = (
        transfer.request.source.source_type.name
    )

    record["request"]["source"]["value"] = str(
        transfer.request.source.value
    )

    record["request"]["destination"] = str(
        transfer.request.destination
    )

    if transfer.metadata is not None:
        for file in record["metadata"]["files"]:
            file["path"] = str(file["path"])

    return record


def _decode_transfer(record: dict) -> TorrentTransfer:
    try:
        request_data = record["request"]
        source_data = request_data["source"]

        source_type = TorrentSourceType[
            source_data["source_type"]
        ]

        source_value = source_data["value"]

        if not isinstance(source_value, str):
            raise ValidationError("Invalid persisted source.")

        if source_type is TorrentSourceType.FILE:
            source_value = Path(source_value)

        indices = request_data["selected_file_indices"]

        if indices is not None:
            if not isinstance(indices, list):
                raise ValidationError("Invalid file selection.")

            indices = tuple(indices)

        request = TorrentRequest(
            source=TorrentSource(source_type, source_value),
            destination=Path(request_data["destination"]),
            selected_file_indices=indices,
        )

        metadata_data = record["metadata"]
        metadata = None

        if metadata_data is not None:
            metadata = TorrentMetadata(
                identity=TorrentIdentity(
                    **metadata_data["identity"]
                ),
                name=metadata_data["name"],
                files=tuple(
                    TorrentFile(
                        index=file["index"],
                        path=Path(file["path"]),
                        size=file["size"],
                        is_padding=file["is_padding"],
                        is_symlink=file["is_symlink"],
                    )
                    for file in metadata_data["files"]
                ),
            )

        identity_data = record["magnet_identity"]

        transfer = TorrentTransfer(
            id=record["id"],
            request=request,
            metadata=metadata,
            status=TorrentStatus[record["status"]],
            progress=TorrentProgress(**record["progress"]),
            error=record["error"],
            magnet_identity=(
                TorrentIdentity(**identity_data)
                if identity_data is not None
                else None
            ),
        )

    except (KeyError, TypeError, ValueError) as error:
        raise ValidationError(
            "Invalid persisted torrent record."
        ) from error

    _validate_transfer(transfer)

    return transfer


def _validate_registry(
    transfers: tuple[TorrentTransfer, ...],
) -> None:
    if not isinstance(transfers, tuple):
        raise ValidationError("Expected a tuple of transfers.")

    ids = set()
    v1_hashes = set()
    v2_hashes = set()

    for transfer in transfers:
        _validate_transfer(transfer)

        if transfer.id in ids:
            raise ValidationError("Duplicate transfer ID.")

        ids.add(transfer.id)

        for value, hashes in (
            (transfer.identity.v1, v1_hashes),
            (transfer.identity.v2, v2_hashes),
        ):
            if value is None:
                continue

            normalized = value.lower()

            if normalized in hashes:
                raise ValidationError("Duplicate torrent identity.")

            hashes.add(normalized)


def _unique_object(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValidationError("Duplicate JSON key.")

        result[key] = value

    return result


class TorrentStore:
    """Store application-owned torrent snapshots."""

    def __init__(self, path: Path) -> None:
        if not isinstance(path, Path):
            raise ValidationError("Invalid registry path.")

        self._path = path

    def load(self) -> tuple[TorrentTransfer, ...]:
        try:
            with self._path.open("rb") as stream:
                data = stream.read(MAX_REGISTRY_BYTES + 1)

        except FileNotFoundError:
            return ()

        except OSError as error:
            raise FileOperationError(
                "Unable to read torrent registry."
            ) from error

        if len(data) > MAX_REGISTRY_BYTES:
            raise ValidationError("Torrent registry is too large.")

        try:
            document = json.loads(
                data.decode("utf-8"),
                object_pairs_hook=_unique_object,
            )

            if not isinstance(document, dict):
                raise ValidationError("Invalid torrent registry.")

            version = document.get("version")

            if type(version) is not int or version != SCHEMA_VERSION:
                raise ValidationError(
                    "Unsupported torrent registry version."
                )

            records = document.get("transfers")

            if not isinstance(records, list):
                raise ValidationError("Invalid transfer inventory.")

            transfers = tuple(
                _decode_transfer(record)
                for record in records
            )

        except (
            UnicodeError,
            ValueError,
            RecursionError,
        ) as error:
            raise ValidationError(
                "Unable to decode torrent registry."
            ) from error

        _validate_registry(transfers)

        return transfers

    def save(
        self,
        transfers: tuple[TorrentTransfer, ...],
    ) -> None:
        _validate_registry(transfers)

        document = {
            "version": SCHEMA_VERSION,
            "transfers": [
                _encode_transfer(transfer)
                for transfer in transfers
            ],
        }

        data = json.dumps(
            document,
            ensure_ascii=True,
            indent=2,
            allow_nan=False,
        ).encode("utf-8")

        if len(data) > MAX_REGISTRY_BYTES:
            raise ValidationError("Torrent registry is too large.")

        self._atomic_write(self._path, data)

    def _resume_path(self, transfer_id: str) -> Path:
        if not isinstance(transfer_id, str) or not _TRANSFER_ID.fullmatch(transfer_id):
            raise ValidationError("Invalid torrent transfer ID.")
        return self._path.parent / (self._path.name + ".resume") / (transfer_id + ".bin")

    def load_resume(self, transfer_id: str) -> bytes | None:
        path = self._resume_path(transfer_id)
        try:
            with path.open("rb") as stream:
                data = stream.read(MAX_RESUME_BYTES + 1)
        except FileNotFoundError:
            return None
        except OSError as error:
            raise FileOperationError("Unable to read resume data.") from error
        if not data or len(data) > MAX_RESUME_BYTES:
            raise ValidationError("Invalid resume data size.")
        return data

    def save_resume(self, transfer_id: str, data: bytes) -> None:
        path = self._resume_path(transfer_id)
        if not isinstance(data, bytes) or not data or len(data) > MAX_RESUME_BYTES:
            raise ValidationError("Invalid resume data size.")
        self._atomic_write(path, data)

    def prune_resume(self, transfer_ids: tuple[str, ...]) -> None:
        """Remove only recognized resume files absent from the saved registry."""
        keep = {self._resume_path(value).name for value in transfer_ids}
        directory = self._path.parent / (self._path.name + ".resume")
        try:
            for path in directory.iterdir():
                if (path.suffix == ".bin" and _TRANSFER_ID.fullmatch(path.stem)
                        and path.name not in keep):
                    path.unlink(missing_ok=True)
        except FileNotFoundError:
            return
        except OSError as error:
            raise FileOperationError("Unable to prune resume data.") from error

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        temporary_path = None

        try:
            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with NamedTemporaryFile(
                mode="wb",
                prefix=".torrent-registry-",
                suffix=".tmp",
                dir=path.parent,
                delete=False,
            ) as stream:
                temporary_path = Path(stream.name)

                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary_path, path)

        except OSError as error:
            raise FileOperationError(
                "Unable to save torrent storage."
            ) from error

        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
