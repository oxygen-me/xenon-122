"""Native BitTorrent session ownership."""

from math import isfinite
from threading import get_ident
from tempfile import TemporaryDirectory
from time import monotonic

import libtorrent as lt

from dataclasses import replace
from pathlib import Path, PureWindowsPath
from uuid import uuid4

from xenon.core.errors import (
    TorrentMetadataError,
    TorrentTransferError,
    ValidationError,
    TorrentSessionError,
)
from xenon.core.torrent import (
    TorrentIdentity,
    TorrentMetadata,
    TorrentSource,
    TorrentProgress,
    TorrentRequest,
    TorrentSourceType,
    TorrentStatus,
    TorrentTransfer,
)
from xenon.core.torrent_destination import (
    resolve_torrent_destination,
    validate_torrent_destination,
    validate_torrent_recovery_destination,
)
from xenon.core.torrent_metadata_validation import (
    resolve_torrent_file_selection,
)
from xenon.core.torrent_validation import (
    validate_torrent_request,
    validate_torrent_identity,
    validate_torrent_source,
)
from xenon.core.torrent_persistence import _validate_transfer
from xenon.engines.torrent_metadata import (
    parse_torrent_metadata,
)


class TorrentEngine:
    """Owns a single native libtorrent session."""

    def __init__(self, *, experimental_magnets: bool = False,
                 peer_discovery: bool = False, metadata_timeout: float = 120.0) -> None:
        if not isfinite(metadata_timeout) or metadata_timeout <= 0:
            raise ValueError("Metadata timeout must be positive and finite.")
        self._peer_discovery = peer_discovery
        self._metadata_timeout = metadata_timeout
        self._owner_thread = get_ident()
        self._experimental_magnets = experimental_magnets
        self._session: lt.session | None = None
        self._closed = False
        self._closing = False

        self._transfers: dict[str, TorrentTransfer] = {}
        self._metadata: dict[str, lt.torrent_info] = {}
        self._magnet_dirs: dict[str, TemporaryDirectory] = {}
        self._magnet_deadlines: dict[str, float] = {}
        self._removal_results: dict[str, TorrentTransfer] = {}
        self._handles: dict[str, lt.torrent_handle] = {}
        self._pending_removals: dict[str, bool] = {}
        self._restored: set[str] = set()
        self._checkpoint_pending: set[str] = set()
        self._checkpoint_results: dict[str, bytes | TorrentTransferError] = {}
        self._reserved_files: set[tuple[str, ...]] = set()
        self._reserved_directories: dict[tuple[str, ...], int] = {}

    @property
    def is_initialized(self) -> bool:
        return self._session is not None

    @property
    def is_closed(self) -> bool:
        return self._closed

    def initialize(self) -> None:
        """Initialize the native session."""

        self._assert_thread()

        if self._closed or self._closing:
            raise TorrentSessionError(
                "The torrent engine is closed."
            )

        if self._session is not None:
            return

        try:
            self._session = lt.session(
                {
                    "listen_interfaces": "0.0.0.0:0,[::]:0" if self._peer_discovery else "",
                    "alert_mask": int(lt.alert.category_t.status_notification | lt.alert.category_t.error_notification),
                    "enable_dht": self._peer_discovery,
                    "enable_lsd": False,
                    "enable_upnp": False,
                    "enable_natpmp": False,
                }
            )

        except Exception as error:
            raise TorrentSessionError(
                "Unable to initialize the torrent session."
            ) from error

    def close(self) -> None:
        """Release registered metadata and the native session."""

        self._assert_thread()

        if self._closed:
            return

        if self._checkpoint_pending:
            raise TorrentSessionError("Resume-data requests are pending; poll before closing.")
        self._closing = True
        self._checkpoint_results.clear()
        self._restored.clear()
        self._handles.clear()
        self._session = None
        for transfer_id, directory in tuple(self._magnet_dirs.items()):
            try:
                directory.cleanup()
            except OSError as error:
                raise TorrentSessionError("Unable to clean metadata storage; retry close.") from error
            del self._magnet_dirs[transfer_id]
        self._magnet_deadlines.clear()
        self._removal_results.clear()
        self._pending_removals.clear()
        self._reserved_files.clear()
        self._reserved_directories.clear()
        self._transfers.clear()
        self._metadata.clear()
        self._closed = True

    def _assert_thread(self) -> None:
        if get_ident() != self._owner_thread:
            raise TorrentSessionError(
                "Torrent engine operations must run "
                "on the owning thread."
            )

    def inspect(self, source: Path) -> TorrentMetadata:
        """Read local metadata without registering or activating a transfer."""
        self._assert_thread()
        self._assert_open()
        validate_torrent_source(TorrentSource(TorrentSourceType.FILE, source))
        try:
            info = lt.torrent_info(str(source))
        except Exception as error:
            raise TorrentMetadataError("Unable to load the torrent metadata.") from error
        return parse_torrent_metadata(info)

    def pending_removal_ids(self) -> frozenset[str]:
        self._assert_thread()
        return frozenset(self._pending_removals)

    def register(
            self,
            request: TorrentRequest,
    ) -> TorrentTransfer:
        """Register a validated local torrent."""

        self._assert_thread()
        self._assert_open()

        validate_torrent_request(request)

        if request.source.source_type is TorrentSourceType.MAGNET:
            return self._register_magnet(request)

        source = request.source.value

        if not isinstance(source, Path):
            raise ValidationError(
                "Invalid torrent source path."
            )

        try:
            info = lt.torrent_info(str(source))

        except Exception as error:
            raise TorrentMetadataError(
                "Unable to load the torrent metadata."
            ) from error

        metadata = parse_torrent_metadata(info)

        destination = resolve_torrent_destination(
            request.destination
        )

        request = replace(
            request,
            destination=destination,
        )

        selected = resolve_torrent_file_selection(
            metadata,
            request.selected_file_indices,
        )

        validate_torrent_destination(
            destination,
            metadata,
        )

        self._validate_unique_identity(
            metadata.identity
        )

        transfer = TorrentTransfer(
            id=uuid4().hex,
            request=request,
            metadata=metadata,
            status=TorrentStatus.QUEUED,
            progress=TorrentProgress(total_bytes=sum(file.size for file in selected)),
        )

        self._validate_reservations(transfer)

        self._metadata[transfer.id] = info
        self._transfers[transfer.id] = transfer
        self._reserve(transfer)

        return transfer

    def _register_magnet(self, request: TorrentRequest) -> TorrentTransfer:
        if not self._experimental_magnets:
            raise ValidationError("Only local torrent files are currently supported by default.")
        request = replace(request, destination=resolve_torrent_destination(request.destination))
        try:
            params = lt.parse_magnet_uri(request.source.value)
            hashes = params.info_hashes
            identity = TorrentIdentity(
                v1=str(hashes.v1).lower() if hashes.has_v1() else None,
                v2=str(hashes.v2).lower() if hashes.has_v2() else None,
            )
        except Exception as error:
            raise TorrentMetadataError("Unable to parse magnet metadata.") from error
        validate_torrent_identity(identity)
        self._validate_unique_identity(identity)
        self.initialize()
        directory = TemporaryDirectory(prefix="xenon-metadata-")
        transfer = TorrentTransfer(
            id=uuid4().hex, request=request, metadata=None,
            status=TorrentStatus.FETCHING_METADATA, magnet_identity=identity,
        )
        try:
            params.save_path = directory.name
            params.flags = (
                (params.flags | lt.torrent_flags.upload_mode
                 | lt.torrent_flags.default_dont_download
                 | lt.torrent_flags.duplicate_is_error)
                & ~lt.torrent_flags.auto_managed & ~lt.torrent_flags.paused
            )
            handle = self._session.add_torrent(params)
        except Exception as error:
            directory.cleanup()
            raise TorrentTransferError("Unable to add native magnet.") from error
        self._magnet_deadlines[transfer.id] = monotonic() + self._metadata_timeout
        self._magnet_dirs[transfer.id] = directory
        self._handles[transfer.id] = handle
        self._transfers[transfer.id] = transfer
        return transfer

    def _finish_magnet(self, transfer_id: str) -> None:
        transfer = self._transfers[transfer_id]
        try:
            info = self._handles[transfer_id].torrent_file()
            metadata = parse_torrent_metadata(info)
            for expected, actual in ((transfer.identity.v1, metadata.identity.v1),
                                     (transfer.identity.v2, metadata.identity.v2)):
                if expected is not None and expected != actual:
                    raise ValidationError("Magnet identity mismatch.")
            self._validate_unique_identity(metadata.identity, exclude_id=transfer_id)
            selected = resolve_torrent_file_selection(metadata, transfer.request.selected_file_indices)
            validate_torrent_destination(transfer.request.destination, metadata)
            result = replace(transfer, metadata=metadata, status=TorrentStatus.QUEUED,
                             progress=TorrentProgress(total_bytes=sum(f.size for f in selected)))
            self._validate_reservations(result)
        except Exception as error:
            result = replace(transfer, status=TorrentStatus.FAILED, error=str(error))
        self._request_removal(transfer_id, discard=False)
        if result.metadata is not None:
            self._metadata[transfer_id] = info
            self._reserve(result)
            # Keep reservations visible while awaiting native removal.
            self._transfers[transfer_id] = replace(result, status=TorrentStatus.FETCHING_METADATA)
        self._removal_results[transfer_id] = result

    def _fail_magnet(self, transfer_id: str, message: str) -> None:
        transfer = self._transfers[transfer_id]
        self._request_removal(transfer_id, discard=False)
        self._removal_results[transfer_id] = replace(
            transfer, status=TorrentStatus.FAILED, error=message
        )

    def get_transfer(
            self,
            transfer_id: str,
    ) -> TorrentTransfer | None:
        """Return a registered transfer snapshot."""

        self._assert_thread()

        return self._transfers.get(transfer_id)

    def get_all_transfers(
            self,
    ) -> tuple[TorrentTransfer, ...]:
        """Return all registered transfer snapshots."""

        self._assert_thread()

        return tuple(self._transfers.values())

    def _require_transfer(self, transfer_id: str) -> TorrentTransfer:
        self._assert_thread()
        self._assert_open()
        transfer = self._transfers.get(transfer_id)
        if transfer is None:
            raise TorrentTransferError("The torrent transfer does not exist.")
        if transfer_id in self._pending_removals:
            raise TorrentTransferError("Torrent removal is pending.")
        return transfer

    def _set_status(self, transfer: TorrentTransfer, status: TorrentStatus) -> TorrentTransfer:
        progress = transfer.progress
        if status in (TorrentStatus.PAUSED, TorrentStatus.CANCELLED, TorrentStatus.FAILED):
            progress = replace(progress, download_rate=0, upload_rate=0)
        updated = replace(transfer, status=status, progress=progress)
        self._transfers[transfer.id] = updated
        return updated

    def restore(self, transfer: TorrentTransfer, resume_data: bytes | None = None) -> TorrentTransfer:
        """Restore an application-owned record without native activation.

        The caller must authorize reuse of the recorded payload paths.
        Resume data supplies metadata only, never trusted piece state.
        """
        self._assert_thread()
        self._assert_open()
        _validate_transfer(transfer)
        if transfer.id in self._transfers:
            raise TorrentTransferError("Transfer ID already registered.")
        self._validate_unique_identity(transfer.identity)
        terminal = transfer.status in (TorrentStatus.CANCELLED, TorrentStatus.FAILED)
        info = None
        if transfer.request.source.source_type is TorrentSourceType.MAGNET:
            if not self._experimental_magnets and not terminal:
                raise ValidationError("Magnet recovery is experimental.")
            params = lt.parse_magnet_uri(transfer.request.source.value)
            hashes = params.info_hashes
            identity = TorrentIdentity(
                v1=str(hashes.v1).lower() if hashes.has_v1() else None,
                v2=str(hashes.v2).lower() if hashes.has_v2() else None,
            )
            if identity != transfer.magnet_identity:
                raise ValidationError("Magnet identity mismatch.")
        if not terminal:
            if transfer.metadata is None:
                raise TorrentMetadataError("Interrupted metadata acquisition must be registered again.")
            if resume_data is not None:
                try:
                    info = lt.read_resume_data(resume_data).ti
                except Exception:
                    info = None
                if info is not None and parse_torrent_metadata(info) != transfer.metadata:
                    raise ValidationError("Resume metadata mismatch.")
            if info is None:
                if transfer.request.source.source_type is not TorrentSourceType.FILE:
                    raise TorrentMetadataError("Saved native metadata is unavailable.")
                try:
                    info = lt.torrent_info(str(transfer.request.source.value))
                except Exception as error:
                    raise TorrentMetadataError("Unable to recover torrent metadata.") from error
            if parse_torrent_metadata(info) != transfer.metadata:
                raise ValidationError("Recovered metadata mismatch.")
            validate_torrent_recovery_destination(transfer.request.destination, transfer.metadata)
        self._validate_reservations(transfer)
        result = replace(
            transfer,
            status=transfer.status if terminal else TorrentStatus.QUEUED,
            progress=replace(transfer.progress, download_rate=0, upload_rate=0,
                             peer_count=0, seed_count=0),
        )
        if info is not None:
            self._metadata[result.id] = info
            self._restored.add(result.id)
        self._transfers[result.id] = result
        self._reserve(result)
        return result

    def abandon_checkpoints(self) -> None:
        """Abandon outstanding results immediately before final shutdown only."""
        self._assert_thread()
        self._assert_open()
        self._checkpoint_pending.clear()
        self._checkpoint_results.clear()

    def export_metadata(self, transfer_id: str) -> bytes:
        """Serialize native metadata without activating a transfer."""
        self._require_transfer(transfer_id)
        try:
            params = lt.add_torrent_params()
            params.ti = self._metadata[transfer_id]
            return bytes(lt.write_resume_data_buf(params))
        except Exception as error:
            raise TorrentMetadataError("Unable to serialize torrent metadata.") from error

    def request_checkpoint(self, transfer_id: str) -> None:
        """Request native resume data; poll before collecting the result."""
        self._require_transfer(transfer_id)
        if (transfer_id not in self._handles or transfer_id in self._magnet_deadlines
                or transfer_id in self._checkpoint_pending
                or transfer_id in self._checkpoint_results):
            raise TorrentTransferError("Checkpoint unavailable or already requested.")
        try:
            self._handles[transfer_id].save_resume_data(
                lt.torrent_handle.save_info_dict | lt.torrent_handle.flush_disk_cache
            )
        except Exception as error:
            raise TorrentTransferError("Unable to request resume data.") from error
        self._checkpoint_pending.add(transfer_id)

    def take_checkpoint(self, transfer_id: str) -> bytes | None:
        self._assert_thread()
        self._assert_open()
        result = self._checkpoint_results.pop(transfer_id, None)
        if isinstance(result, TorrentTransferError):
            raise result
        return result

    def select_files(self, transfer_id: str, indices: tuple[int, ...] | None) -> TorrentTransfer:
        """Update a queued transfer before native activation."""
        transfer = self._require_transfer(transfer_id)
        if transfer.status is not TorrentStatus.QUEUED:
            raise TorrentTransferError("Only queued transfers can change file selection.")
        selected = resolve_torrent_file_selection(transfer.metadata, indices)
        updated = replace(transfer, request=replace(transfer.request, selected_file_indices=indices),
                          progress=replace(transfer.progress, downloaded_bytes=0,
                                           total_bytes=sum(f.size for f in selected)))
        self._transfers[transfer_id] = updated
        return updated

    def start(self, transfer_id: str) -> TorrentTransfer:
        """Activate a queued transfer with its initial file priorities."""
        transfer = self._require_transfer(transfer_id)
        if transfer.status is not TorrentStatus.QUEUED:
            raise TorrentTransferError("Only queued transfers can start.")
        validator = (validate_torrent_recovery_destination if transfer_id in self._restored
                     else validate_torrent_destination)
        validator(transfer.request.destination, transfer.metadata)
        selected = resolve_torrent_file_selection(
            transfer.metadata, transfer.request.selected_file_indices
        )
        indices = {file.index for file in selected}
        self.initialize()
        try:
            params = (lt.parse_magnet_uri(transfer.request.source.value)
                      if transfer.request.source.source_type is TorrentSourceType.MAGNET
                      else lt.add_torrent_params())
            params.ti = self._metadata[transfer_id]
            params.save_path = str(transfer.request.destination)
            params.file_priorities = [
                4 if index in indices else 0
                for index in range(transfer.metadata.file_count)
            ]
            params.flags = (
                (params.flags | lt.torrent_flags.paused | lt.torrent_flags.duplicate_is_error)
                & ~lt.torrent_flags.auto_managed
                & ~lt.torrent_flags.upload_mode
                & ~lt.torrent_flags.default_dont_download
            )
            handle = self._session.add_torrent(params)
        except Exception as error:
            raise TorrentTransferError("Unable to add native torrent.") from error
        self._handles[transfer_id] = handle
        try:
            handle.resume()
        except Exception as error:
            self._transfers[transfer_id] = replace(
                transfer, status=TorrentStatus.FAILED, error="Unable to start native torrent."
            )
            # Keep ownership and reservations until native removal is confirmed.
            raise TorrentTransferError("Unable to start native torrent.") from error
        return self._set_status(transfer, TorrentStatus.CHECKING_FILES)

    def pause(self, transfer_id: str) -> TorrentTransfer:
        transfer = self._require_transfer(transfer_id)
        if transfer.status not in (TorrentStatus.CHECKING_FILES, TorrentStatus.DOWNLOADING,
                                   TorrentStatus.SEEDING, TorrentStatus.COMPLETED):
            raise TorrentTransferError("The torrent cannot be paused in its current state.")
        try:
            self._handles[transfer_id].pause()
        except Exception as error:
            raise TorrentTransferError("Unable to pause native torrent.") from error
        return self._set_status(transfer, TorrentStatus.PAUSED)

    def resume(self, transfer_id: str) -> TorrentTransfer:
        transfer = self._require_transfer(transfer_id)
        if transfer.status is not TorrentStatus.PAUSED:
            raise TorrentTransferError("Only paused transfers can resume.")
        try:
            self._handles[transfer_id].resume()
        except Exception as error:
            raise TorrentTransferError("Unable to resume native torrent.") from error
        return self._set_status(transfer, TorrentStatus.CHECKING_FILES)

    def cancel(self, transfer_id: str) -> None:
        transfer = self._require_transfer(transfer_id)
        if transfer.status in (TorrentStatus.CANCELLED, TorrentStatus.FAILED):
            raise TorrentTransferError("The torrent cannot be cancelled in its current state.")
        if transfer_id in self._handles:
            self._request_removal(transfer_id, discard=False)
        else:
            self._set_status(transfer, TorrentStatus.CANCELLED)

    def remove(self, transfer_id: str) -> None:
        """Remove a transfer without deleting files; native removal is asynchronous."""
        self._require_transfer(transfer_id)
        if transfer_id in self._handles:
            self._request_removal(transfer_id, discard=True)
        else:
            self._discard(transfer_id)

    def _request_removal(self, transfer_id: str, *, discard: bool) -> None:
        try:
            self._session.remove_torrent(self._handles[transfer_id])
        except Exception as error:
            raise TorrentTransferError("Unable to remove native torrent.") from error
        self._pending_removals[transfer_id] = discard

    def poll(self) -> None:
        """Process native removal acknowledgements on the owning thread."""
        self._assert_thread()
        self._assert_open()
        if self._session is None:
            return
        for alert in self._session.pop_alerts():
            if isinstance(alert, (lt.save_resume_data_alert, lt.save_resume_data_failed_alert)):
                for transfer_id in tuple(self._checkpoint_pending):
                    if alert.handle != self._handles[transfer_id]:
                        continue
                    self._checkpoint_pending.remove(transfer_id)
                    try:
                        if isinstance(alert, lt.save_resume_data_failed_alert):
                            raise TorrentTransferError(alert.message())
                        self._checkpoint_results[transfer_id] = bytes(lt.write_resume_data_buf(alert.params))
                    except Exception as error:
                        self._checkpoint_results[transfer_id] = TorrentTransferError(str(error))
                    break
                continue
            if isinstance(alert, lt.metadata_failed_alert):
                for transfer_id in tuple(self._magnet_dirs):
                    if (transfer_id in self._magnet_deadlines
                            and transfer_id not in self._pending_removals
                            and alert.handle == self._handles[transfer_id]):
                        self._fail_magnet(transfer_id, "Native metadata acquisition failed.")
                        break
                continue
            if isinstance(alert, lt.metadata_received_alert):
                for transfer_id in tuple(self._magnet_dirs):
                    if transfer_id in self._magnet_deadlines and transfer_id not in self._pending_removals and alert.handle == self._handles[transfer_id]:
                        self._finish_magnet(transfer_id)
                        break
                continue
            if isinstance(alert, (lt.torrent_error_alert, lt.file_error_alert)):
                for transfer_id, handle in tuple(self._handles.items()):
                    if transfer_id in self._pending_removals or alert.handle != handle:
                        continue
                    if transfer_id in self._magnet_deadlines:
                        self._fail_magnet(transfer_id, alert.message())
                    else:
                        self._fail_active(transfer_id, alert.message())
                    break
                continue
            if not isinstance(alert, lt.torrent_removed_alert):
                continue
            for transfer_id, discard in tuple(self._pending_removals.items()):
                if alert.handle != self._handles[transfer_id]:
                    continue
                del self._pending_removals[transfer_id]
                del self._handles[transfer_id]
                if transfer_id in self._checkpoint_pending:
                    self._checkpoint_pending.remove(transfer_id)
                    self._checkpoint_results[transfer_id] = TorrentTransferError(
                        "Transfer removed before checkpoint completed."
                    )
                self._magnet_deadlines.pop(transfer_id, None)
                directory = self._magnet_dirs.get(transfer_id)
                if directory is not None:
                    try:
                        directory.cleanup()
                    except OSError:
                        # Keep the directory for cleanup retry at close.
                        pass
                    else:
                        del self._magnet_dirs[transfer_id]
                result = self._removal_results.pop(transfer_id, None)
                if result is not None:
                    self._transfers[transfer_id] = result
                elif discard:
                    self._discard(transfer_id)
                else:
                    self._set_status(self._transfers[transfer_id], TorrentStatus.CANCELLED)
                break

        for transfer_id, directory in tuple(self._magnet_dirs.items()):
            if transfer_id not in self._magnet_deadlines:
                try:
                    directory.cleanup()
                except OSError:
                    continue
                del self._magnet_dirs[transfer_id]

        now = monotonic()
        for transfer_id, deadline in tuple(self._magnet_deadlines.items()):
            if now >= deadline and transfer_id not in self._pending_removals:
                self._fail_magnet(transfer_id, "Metadata acquisition timed out.")

        for transfer_id, handle in tuple(self._handles.items()):
            if transfer_id in self._pending_removals or transfer_id in self._magnet_deadlines:
                continue
            transfer = self._transfers[transfer_id]
            if transfer.status is TorrentStatus.FAILED:
                continue
            try:
                native = handle.status()
                message = native.errc.message() if native.errc.value() else None
                if message is None:
                    self._sync_progress(transfer, native)
            except Exception as error:
                message = str(error) or "Native status unavailable."
            if message is not None:
                self._fail_active(transfer_id, message)

    def _fail_active(self, transfer_id: str, message: str) -> None:
        transfer = self._transfers[transfer_id]
        self._transfers[transfer_id] = replace(
            transfer, status=TorrentStatus.FAILED, error=message,
            progress=replace(transfer.progress, download_rate=0, upload_rate=0),
        )
        # Retain ownership until explicit removal, even if pause fails.
        try:
            self._handles[transfer_id].pause()
        except Exception:
            self._request_removal(transfer_id, discard=False)
            self._removal_results[transfer_id] = self._transfers[transfer_id]

    def _sync_progress(self, transfer: TorrentTransfer, native) -> None:
        states = lt.torrent_status.states
        status = transfer.status
        if status is not TorrentStatus.PAUSED:
            if native.state == states.seeding:
                status = TorrentStatus.SEEDING
            elif native.state == states.finished:
                status = TorrentStatus.COMPLETED
            elif native.state == states.downloading:
                status = TorrentStatus.DOWNLOADING
            elif native.state in (states.checking_files, states.checking_resume_data):
                status = TorrentStatus.CHECKING_FILES
        total = transfer.progress.total_bytes
        progress = TorrentProgress(
            total_bytes=total,
            downloaded_bytes=min(total, max(0, native.total_wanted_done)),
            uploaded_bytes=max(0, native.all_time_upload),
            download_rate=0 if status is TorrentStatus.PAUSED else max(0, native.download_payload_rate),
            upload_rate=0 if status is TorrentStatus.PAUSED else max(0, native.upload_payload_rate),
            peer_count=max(0, native.num_peers),
            seed_count=max(0, native.num_seeds),
        )
        self._transfers[transfer.id] = replace(transfer, status=status, progress=progress)

    def _discard(self, transfer_id: str) -> None:
        transfer = self._transfers[transfer_id]
        for path in self._reserved_paths(transfer):
            self._reserved_files.remove(path)
            for parent in self._parents(path):
                count = self._reserved_directories[parent] - 1
                if count:
                    self._reserved_directories[parent] = count
                else:
                    del self._reserved_directories[parent]
        self._restored.discard(transfer_id)
        self._metadata.pop(transfer_id, None)
        del self._transfers[transfer_id]

    def _assert_open(self) -> None:
        if self._closed or self._closing:
            raise TorrentSessionError(
                "The torrent engine is closed."
            )

    def _validate_unique_identity(
            self,
            identity: TorrentIdentity,
            *, exclude_id: str | None = None,
    ) -> None:
        for transfer in self._transfers.values():
            if transfer.id == exclude_id:
                continue
            existing = transfer.identity

            for first, second in (
                    (identity.v1, existing.v1),
                    (identity.v2, existing.v2),
            ):
                if (
                        first is not None
                        and second is not None
                        and first.lower() == second.lower()
                ):
                    raise TorrentTransferError(
                        "The torrent is already registered."
                    )

    @staticmethod
    def _reserved_paths(
            transfer: TorrentTransfer,
    ) -> set[tuple[str, ...]]:
        if transfer.metadata is None:
            return set()
        return {
            tuple(
                part.casefold()
                for part in PureWindowsPath(
                    transfer.request.destination / file.path
                ).parts
            )
            for file in transfer.metadata.files
        }

    @staticmethod
    def _parents(path: tuple[str, ...]):
        return (path[:length] for length in range(1, len(path)))

    def _validate_reservations(self, candidate: TorrentTransfer) -> None:
        for path in self._reserved_paths(candidate):
            if (path in self._reserved_files
                    or path in self._reserved_directories
                    or any(parent in self._reserved_files for parent in self._parents(path))):
                raise TorrentTransferError(
                    "The torrent destination conflicts with another registered transfer."
                )

    def _reserve(self, transfer: TorrentTransfer) -> None:
        for path in self._reserved_paths(transfer):
            self._reserved_files.add(path)
            for parent in self._parents(path):
                self._reserved_directories[parent] = self._reserved_directories.get(parent, 0) + 1
