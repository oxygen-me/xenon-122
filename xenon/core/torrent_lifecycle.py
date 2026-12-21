"""Explicit, owner-thread torrent persistence coordination."""

from dataclasses import replace
from time import monotonic
from math import isfinite

from xenon.core.errors import XenonError, TorrentTransferError
from xenon.core.torrent import TorrentStatus
from xenon.core.torrent_persistence import TorrentStore
from xenon.engines.torrent import TorrentEngine


class TorrentPersistenceService:
    def __init__(self, engine: TorrentEngine, store: TorrentStore, *, interval=30.0, timeout=10.0):
        if not all(isfinite(value) and value > 0 for value in (interval, timeout)):
            raise ValueError("Persistence intervals must be positive.")
        self._engine = engine
        self._store = store
        self._interval = interval
        self._timeout = timeout
        self._next = 0.0
        self._pending = {}
        self._timed_out = set()
        self._unsaved = {}
        self._shutdown_complete = False
        self._shutdown = False
        self._shutdown_deadline = None
        self._errors = []
        self._restore_failed = False
        self._metadata_saved = set()

    def take_errors(self) -> tuple[str, ...]:
        errors = tuple(self._errors)
        self._errors.clear()
        return errors

    def restore(self) -> None:
        """Restore records individually; retain unrecoverable records as failed."""
        if self._engine.get_all_transfers():
            raise TorrentTransferError("Restore requires an empty engine.")
        self._restore_failed = True
        for snapshot in self._store.load():
            try:
                try:
                    data = self._store.load_resume(snapshot.id)
                except XenonError as error:
                    self._errors.append(str(error))
                    data = None
                self._engine.restore(snapshot, data)
                if data is not None:
                    self._metadata_saved.add(snapshot.id)
            except XenonError as error:
                self._errors.append(f"{snapshot.id}: {error}")
                try:
                    self._engine.restore(replace(snapshot, status=TorrentStatus.FAILED, error=str(error)))
                except XenonError:
                    self._restore_failed = True
                    raise

        self._restore_failed = False

    def save_registration(self, transfer_id: str) -> None:
        if self._restore_failed:
            raise TorrentTransferError("Incomplete restoration; registry will not be overwritten.")
        self._next = 0.0
        self._save()

    def _save_metadata(self, snapshots):
        for transfer in snapshots:
            # Queued transfers need durable native metadata before activation.
            if transfer.status is not TorrentStatus.QUEUED:
                continue
            if transfer.id not in self._metadata_saved:
                self._store.save_resume(transfer.id, self._engine.export_metadata(transfer.id))
                self._metadata_saved.add(transfer.id)

    def _collect(self, now):
        for transfer_id, deadline in tuple(self._pending.items()):
            try:
                data = self._engine.take_checkpoint(transfer_id)
                if data is not None:
                    self._unsaved[transfer_id] = data
                    del self._pending[transfer_id]
                    self._timed_out.discard(transfer_id)
                elif now >= deadline and transfer_id not in self._timed_out:
                    self._timed_out.add(transfer_id)
                    self._errors.append(f"{transfer_id}: checkpoint timed out.")
            except XenonError as error:
                self._errors.append(f"{transfer_id}: {error}")
                del self._pending[transfer_id]
                self._timed_out.discard(transfer_id)

        live = {t.id for t in self._engine.get_all_transfers()}
        for transfer_id, data in tuple(self._unsaved.items()):
            if transfer_id not in live:
                del self._unsaved[transfer_id]
                continue
            try:
                self._store.save_resume(transfer_id, data)
            except XenonError as error:
                self._errors.append(f"{transfer_id}: {error}")
            else:
                del self._unsaved[transfer_id]

    def _request(self, now):
        removals = self._engine.pending_removal_ids()
        for transfer in self._engine.get_all_transfers():
            if (transfer.id in removals or transfer.id in self._pending or transfer.id in self._unsaved
                    or transfer.status not in (
                TorrentStatus.CHECKING_FILES, TorrentStatus.DOWNLOADING,
                TorrentStatus.PAUSED, TorrentStatus.COMPLETED, TorrentStatus.SEEDING,
            )):
                continue
            try:
                self._engine.request_checkpoint(transfer.id)
                self._pending[transfer.id] = now + self._timeout
            except XenonError as error:
                self._errors.append(f"{transfer.id}: {error}")

    def _save(self):
        if self._restore_failed:
            raise TorrentTransferError("Incomplete restoration; registry will not be overwritten.")
        snapshots = self._engine.get_all_transfers()
        self._next = 0.0
        self._save_metadata(snapshots)
        self._store.save(snapshots)
        self._metadata_saved.intersection_update(t.id for t in snapshots)
        try:
            self._store.prune_resume(tuple(t.id for t in snapshots))
        except XenonError as error:
            self._errors.append(str(error))

    def poll(self) -> None:
        self._engine.poll()
        now = monotonic()
        self._collect(now)
        if not self._shutdown and (now >= self._next or any(
                t.status is TorrentStatus.QUEUED and t.id not in self._metadata_saved
                for t in self._engine.get_all_transfers())):
            self._save()
            self._request(now)
            self._next = now + self._interval

    def prepare_shutdown(self) -> bool:
        """Bound checkpoint waiting; preserve existing registry on incomplete removal."""
        if self._shutdown_complete:
            return True
        if not self._shutdown:
            self._shutdown = True
            now = monotonic()
            self._shutdown_deadline = now + self._timeout
            self._request(now)
        self.poll()
        removals = self._engine.pending_removal_ids()
        if self._pending or self._unsaved or removals:
            if monotonic() < self._shutdown_deadline:
                return False
            self._errors.append("Shutdown deadline reached; some torrent state may not be saved.")
            self._engine.abandon_checkpoints()
            self._pending.clear()
            self._unsaved.clear()
        if not removals and not self._restore_failed:
            try:
                self._save()
            except XenonError as error:
                if monotonic() < self._shutdown_deadline:
                    return False
                self._errors.append(str(error))
        elif removals:
            self._errors.append("Pending removals; previous registry preserved.")
        self._shutdown_complete = True
        return True
