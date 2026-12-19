"""Application exception hierarchy."""


class XenonError(Exception):
    """Base exception for all application-specific errors."""


class ValidationError(XenonError):
    """Raised when supplied input fails validation."""


class OperationError(XenonError):
    """Raised when an application operation cannot complete."""


class ExternalToolError(OperationError):
    """Raised when an external tool fails or cannot execute."""


class FileOperationError(OperationError):
    """Raised when a file operation fails."""


class OperationCancelledError(OperationError):
    """Raised when an operation is cancelled."""


class ConfigurationError(XenonError):
    """Raised when application configuration is invalid or unavailable."""


class MediaProbeError(OperationError):
    """Base error for media probing operations."""


class FFprobeNotFoundError(MediaProbeError):
    """FFprobe executable could not be located."""


class FFprobeExecutionError(MediaProbeError):
    """FFprobe failed while processing a media file."""


class FFprobeParseError(MediaProbeError):
    """FFprobe returned invalid or unexpected JSON data."""
