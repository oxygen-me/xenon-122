"""Cleanup of managed subprocesses and output readers."""

import logging

from collections.abc import Sequence
from threading import Thread

from xenon.tools.managed_process import ManagedProcess


logger = logging.getLogger(__name__)


def cleanup_process(
    process: ManagedProcess,
    readers: Sequence[Thread],
    *,
    preserve_exception: bool = False,
) -> None:
    """Terminate a process tree and release its resources."""

    failures: list[BaseException] = []

    try:
        process.terminate_tree()
        process.wait()

        for reader in readers:
            try:
                reader.join()

            except BaseException as error:
                failures.append(error)

                logger.exception(
                    "Unable to join managed process reader."
                )

    except BaseException as error:
        failures.append(error)

        logger.exception(
            "Unable to terminate managed process."
        )

    finally:
        try:
            process.close()

        except BaseException as error:
            failures.append(error)

            logger.exception(
                "Unable to close managed process."
            )

    if failures and not preserve_exception:
        raise failures[0]