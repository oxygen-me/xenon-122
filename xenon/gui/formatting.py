"""Human-readable presentation of media values."""


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"

    total_ms = round(seconds * 1000)

    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)

    return (
        f"{hours:02d}:{minutes:02d}:"
        f"{seconds:02d}.{milliseconds:03d}"
    )


def format_file_size(size: int | None) -> str:
    if size is None:
        return "—"

    value = float(size)

    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(value) < 1024 or unit == "TiB":
            if unit == "B":
                return f"{size:,} B"

            return f"{value:,.2f} {unit}"

        value /= 1024

    raise AssertionError("Unreachable size unit.")


def format_bit_rate(bit_rate: int | None) -> str:
    if bit_rate is None:
        return "—"

    if bit_rate >= 1_000_000:
        return f"{bit_rate / 1_000_000:,.2f} Mbps"

    if bit_rate >= 1000:
        return f"{bit_rate / 1000:,.2f} kbps"

    return f"{bit_rate:,} bps"


def format_frame_rate(frame_rate: float | None) -> str:
    if frame_rate is None:
        return "—"

    value = f"{frame_rate:.3f}".rstrip("0").rstrip(".")

    return f"{value} fps"


def format_sample_rate(sample_rate: int | None) -> str:
    if sample_rate is None:
        return "—"

    return f"{sample_rate:,} Hz"


def format_resolution(
    width: int | None,
    height: int | None,
) -> str:
    if width is None or height is None:
        return "—"

    return f"{width} × {height}"


def format_value(value: object | None) -> str:
    if value is None or value == "":
        return "—"

    return str(value)