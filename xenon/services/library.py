"""Background library indexing and reconciliation."""

import stat
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

from xenon.core.errors import FileOperationError, OperationCancelledError, ValidationError, XenonError
from xenon.core.library import LibraryEntry, LibraryQuery, LibraryStatistics, entry_from_media
from xenon.core.library_persistence import LibraryStore
from xenon.core.library_scanning import discover_files, inspect_path
from xenon.core.tasks import Task, TaskManager
from xenon.core.workers import TaskContext
from xenon.services.media_probe import MediaProbeService


@dataclass(frozen=True)
class LibraryIndexResult:
    indexed: int
    skipped: int
    missing: int
    failures: tuple[tuple[Path, str], ...]


class LibraryService:
    def __init__(self, store: LibraryStore, probe: MediaProbeService,
                 task_manager: TaskManager) -> None:
        self._store = store
        self._probe = probe
        self._task_manager = task_manager
        self._lock = Lock()

    def query(self, query: LibraryQuery = LibraryQuery()) -> tuple[LibraryEntry, ...]:
        return self._store.query(query)

    def statistics(self) -> LibraryStatistics:
        return self._store.statistics()

    def remove(self, paths: tuple[Path, ...]) -> int:
        if not self._lock.acquire(blocking=False):
            raise ValidationError("Library indexing is active.")
        try:
            return self._store.remove_many(paths)
        finally:
            self._lock.release()

    def submit_import(self, paths: tuple[Path, ...]) -> Task:
        if not isinstance(paths, tuple) or not paths or any(
            not isinstance(path, Path) for path in paths
        ):
            raise ValidationError('Expected a nonempty tuple of paths.')
        return self._task_manager.submit('Import media', self._import, paths)

    def submit_refresh(self) -> Task:
        return self._task_manager.submit('Refresh library', self._refresh)

    def _import(self, context: TaskContext, paths: tuple[Path, ...]):
        return self._run(context, paths)

    def _refresh(self, context: TaskContext):
        return self._run(context, None)

    def _run(self, context: TaskContext, paths):
        while not self._lock.acquire(timeout=0.1):
            context.raise_if_cancelled()
        try:
            context.raise_if_cancelled()
            failures = []
            indexed = skipped = missing = 0
            refresh = paths is None
            if refresh:
                candidates = [entry.path for entry in self._store.load()]
            else:
                candidates = list(discover_files(
                    paths, check_cancelled=context.raise_if_cancelled,
                    on_error=lambda path, error: failures.append((path, error)),
                ))
            for number, path in enumerate(candidates, 1):
                context.raise_if_cancelled()
                old = self._store.get(path)
                try:
                    before = inspect_path(path)
                except FileNotFoundError as error:
                    if refresh and old is not None:
                        self._store.save(replace(old, missing=True))
                        missing += 1
                    else:
                        failures.append((path, str(error)))
                except (OSError, ValidationError) as error:
                    failures.append((path, str(error)))
                else:
                    try:
                        if not stat.S_ISREG(before.st_mode):
                            raise ValidationError('Expected a regular file.')
                        signature = (before.st_size, before.st_mtime_ns)
                        if old is not None and signature == (old.size, old.modified_ns):
                            if old.missing:
                                self._store.save(replace(old, missing=False))
                            skipped += 1
                        else:
                            info = self._probe.probe(path, is_cancelled=lambda: context.is_cancelled)
                            context.raise_if_cancelled()
                            after = inspect_path(path)
                            if not stat.S_ISREG(after.st_mode) or signature != (after.st_size, after.st_mtime_ns):
                                raise ValidationError('File changed during inspection.')
                            entry = entry_from_media(path, info, size=signature[0], modified_ns=signature[1])
                            self._store.save(entry)
                            indexed += 1
                    except (OperationCancelledError, FileOperationError):
                        raise
                    except (OSError, XenonError) as error:
                        failures.append((path, str(error)))
                context.report_progress(number / len(candidates) * 100)
            context.raise_if_cancelled()
            return LibraryIndexResult(indexed, skipped, missing, tuple(failures))
        finally:
            self._lock.release()
