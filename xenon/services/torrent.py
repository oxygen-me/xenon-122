"""Application-facing torrent operations on the owning thread."""

from pathlib import Path

from xenon.core.errors import ValidationError, XenonError, TorrentTransferError
from xenon.core.torrent_lifecycle import TorrentPersistenceService
import logging
from xenon.core.torrent import TorrentMetadata, TorrentRequest, TorrentTransfer
from xenon.engines.torrent import TorrentEngine


class TorrentService:
    def __init__(self, engine: TorrentEngine, persistence: TorrentPersistenceService | None = None) -> None:
        self._engine = engine
        self._persistence = persistence
        self._closing = False
        self._startup_error = None
        if persistence is not None:
            try:
                persistence.restore()
            except XenonError as error:
                self._startup_error = str(error)

    def _require_mutable(self) -> None:
        if self._closing or self._startup_error is not None:
            raise TorrentTransferError("Torrent operations unavailable during shutdown or failed restoration.")

    def inspect(self, source: Path) -> TorrentMetadata:
        return self._engine.inspect(source)

    def register(self, request: TorrentRequest) -> TorrentTransfer:
        self._require_mutable()
        transfer = self._engine.register(request)
        if self._persistence is not None:
            self._persistence.save_registration(transfer.id)
        return transfer

    def select_files(self, transfer_id: str, indices: tuple[int, ...] | None) -> TorrentTransfer:
        self._require_mutable()
        transfer = self._engine.select_files(transfer_id, indices)
        if self._persistence is not None:
            self._persistence.save_registration(transfer_id)
        return transfer

    def action(self, action: str, transfer_id: str) -> None:
        self._require_mutable()
        operations = {
            "start": self._engine.start,
            "pause": self._engine.pause,
            "resume": self._engine.resume,
            "cancel": self._engine.cancel,
            "remove": self._engine.remove,
        }
        if action not in operations:
            raise ValidationError("Unknown torrent action.")
        if action == "start" and self._persistence is not None:
            self._persistence.save_registration(transfer_id)
        operations[action](transfer_id)

    def poll(self) -> None:
        if self._persistence is None:
            self._engine.poll()
            return
        if self._startup_error is not None:
            raise TorrentTransferError(self._startup_error)
        self._persistence.poll()
        errors = self._persistence.take_errors()
        if errors:
            raise TorrentTransferError("\n".join(errors))

    def snapshots(self) -> tuple[TorrentTransfer, ...]:
        return self._engine.get_all_transfers()

    def pending_ids(self) -> frozenset[str]:
        return self._engine.pending_removal_ids()

    def close(self) -> bool:
        self._closing = True
        if self._engine.is_closed:
            return True
        if self._persistence is not None:
            if not self._persistence.prepare_shutdown():
                return False
            for error in self._persistence.take_errors():
                logging.getLogger(__name__).warning("%s", error)
        self._engine.close()
        return True
