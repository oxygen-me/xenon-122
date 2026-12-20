"""Presentation helpers for external tool availability."""

from xenon.core.tool_availability import (
    FFmpegAvailability,
    ToolAvailabilityStatus,
)


def format_availability_status(
    availability: FFmpegAvailability,
) -> str:
    return availability.status.name.lower()


def format_availability_description(
    availability: FFmpegAvailability,
) -> str:
    match availability.status:
        case ToolAvailabilityStatus.UNCHECKED:
            return "FFmpeg availability has not been checked."

        case ToolAvailabilityStatus.CHECKING:
            return "Locating and validating FFmpeg and FFprobe..."

        case ToolAvailabilityStatus.AVAILABLE:
            return "FFmpeg and FFprobe are available."

        case ToolAvailabilityStatus.UNAVAILABLE:
            return "No valid FFmpeg installation was found."

        case ToolAvailabilityStatus.ERROR:
            return (
                availability.error
                or "FFmpeg discovery failed."
            )

    raise ValueError(
        f"Unknown availability status: {availability.status}"
    )