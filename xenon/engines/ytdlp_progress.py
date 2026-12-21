"""Machine-readable yt-dlp progress parsing."""

import json
import math

from dataclasses import dataclass

from xenon.engines.ytdlp_command import (
    DOWNLOAD_PROGRESS_PREFIX,
)


@dataclass(frozen=True)
class YtDlpProgress:
    """A single yt-dlp download progress snapshot."""

    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    total_bytes_estimate: int | None = None
    speed: float | None = None
    eta: float | None = None
    fragment_index: int | None = None
    fragment_count: int | None = None
    ended: bool = False

    @property
    def expected_bytes(self) -> int | None:
        """Return the best available total byte count."""

        if (
            self.total_bytes is not None
            and self.total_bytes > 0
        ):
            return self.total_bytes

        if (
            self.total_bytes_estimate is not None
            and self.total_bytes_estimate > 0
        ):
            return self.total_bytes_estimate

        return None

    @property
    def is_size_estimated(self) -> bool:
        return (
            self.expected_bytes is not None
            and (
                self.total_bytes is None
                or self.total_bytes <= 0
            )
        )

    def percentage(self) -> float | None:
        """Estimate progress without reporting completion."""

        expected = self.expected_bytes

        if (
            expected is not None
            and self.downloaded_bytes is not None
        ):
            return _percentage(
                self.downloaded_bytes,
                expected,
            )

        if (
            self.fragment_index is not None
            and self.fragment_count is not None
            and self.fragment_count > 0
        ):
            return _percentage(
                self.fragment_index,
                self.fragment_count,
            )

        return None


class YtDlpProgressParser:
    """Parses individual structured download progress records."""

    def feed(
        self,
        line: str,
    ) -> YtDlpProgress | None:
        """Return a progress record from a matching line."""

        line = line.strip()

        if not line.startswith(
            DOWNLOAD_PROGRESS_PREFIX
        ):
            return None

        payload = line.removeprefix(
            DOWNLOAD_PROGRESS_PREFIX
        )

        try:
            data = json.loads(payload)

        except (ValueError, RecursionError):
            return None

        if not isinstance(data, dict):
            return None

        status = data.get("status")

        if status not in (
            "downloading",
            "finished",
        ):
            return None

        return YtDlpProgress(
            downloaded_bytes=_parse_int(
                data.get("downloaded_bytes")
            ),
            total_bytes=_parse_int(
                data.get("total_bytes")
            ),
            total_bytes_estimate=_parse_int(
                data.get("total_bytes_estimate")
            ),
            speed=_parse_float(
                data.get("speed")
            ),
            eta=_parse_float(
                data.get("eta")
            ),
            fragment_index=_parse_int(
                data.get("fragment_index")
            ),
            fragment_count=_parse_int(
                data.get("fragment_count")
            ),
            ended=status == "finished",
        )


def _parse_int(value: object) -> int | None:
    if type(value) is not int:
        return None

    if value < 0:
        return None

    return value


def _parse_float(value: object) -> float | None:
    if type(value) not in (int, float):
        return None

    try:
        result = float(value)

    except (ValueError, TypeError, OverflowError):
        return None

    if not math.isfinite(result) or result < 0:
        return None

    return result


def _percentage(
    current: int,
    total: int,
) -> float:
    if current <= 0:
        return 0.0

    if current >= total:
        return 99.0

    return min(
        99.0,
        current / total * 100,
    )