"""Machine-readable FFmpeg progress parsing."""

import math

from dataclasses import dataclass


@dataclass(frozen=True)
class FFmpegProgress:
    """A single FFmpeg progress snapshot."""

    frame: int | None = None
    fps: float | None = None
    output_size: int | None = None
    output_time: float | None = None
    speed: float | None = None
    ended: bool = False

    def percentage(
        self,
        duration: float | None,
    ) -> float | None:
        """Estimate progress from the input duration."""

        if (
            duration is None
            or not math.isfinite(duration)
            or duration <= 0
            or self.output_time is None
        ):
            return None

        return max(
            0.0,
            min(
                99.0,
                self.output_time / duration * 100,
            ),
        )


class FFmpegProgressParser:
    """Incrementally parses FFmpeg progress records."""

    def __init__(self) -> None:
        self._values: dict[str, str] = {}

    def feed(
        self,
        line: str,
    ) -> FFmpegProgress | None:
        """Consume a line and return a completed record."""

        key, separator, value = line.strip().partition("=")

        if not separator or not key:
            return None

        if key != "progress":
            if key in {"frame", "fps", "total_size", "out_time_us", "speed"}:
                self._values[key] = value
            return None

        values = self._values
        self._values = {}

        if value not in {"continue", "end"}:
            return None

        output_time = _parse_int(
            values.get("out_time_us")
        )

        speed = values.get("speed")

        return FFmpegProgress(
            frame=_parse_int(values.get("frame")),
            fps=_parse_float(values.get("fps")),
            output_size=_parse_int(
                values.get("total_size")
            ),
            output_time=(
                output_time / 1_000_000
                if output_time is not None
                else None
            ),
            speed=_parse_float(
                speed.removesuffix("x")
                if speed is not None
                else None
            ),
            ended=value == "end",
        )


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None

    try:
        return int(value)

    except ValueError:
        return None


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None

    try:
        result = float(value)

    except ValueError:
        return None

    return result if math.isfinite(result) else None