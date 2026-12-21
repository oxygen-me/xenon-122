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
    """A media inspection operation failed."""


class FFprobeNotFoundError(MediaProbeError):
    """No usable FFprobe installation was found."""


class FFprobeExecutionError(MediaProbeError):
    """FFprobe failed to execute successfully."""


class FFprobeParseError(MediaProbeError):
    """FFprobe returned invalid or unexpected output."""


class FFmpegError(ExternalToolError):
    """Base error for FFmpeg operations."""


class FFmpegNotFoundError(FFmpegError):
    """No valid FFmpeg installation was found."""


class FFmpegExecutionError(FFmpegError):
    """FFmpeg execution failed."""


class FFmpegCapabilityError(FFmpegError):
    """FFmpeg capability discovery failed."""


class FFmpegVerificationError(FFmpegExecutionError):
    """The generated media failed output verification."""


class YtDlpError(ExternalToolError):
    """Base error for yt-dlp operations."""


class YtDlpNotFoundError(YtDlpError):
    """No valid yt-dlp installation was found."""


class YtDlpExecutionError(YtDlpError):
    """yt-dlp execution failed."""


class YtDlpExtractionError(YtDlpError):
    """Media information extraction failed."""


class YtDlpParseError(YtDlpExtractionError):
    """yt-dlp returned invalid or unexpected information."""


class YtDlpVerificationError(YtDlpExecutionError):
    """The downloaded media failed output verification."""


class TorrentError(OperationError):
    """Base exception for torrent operations."""


class TorrentSessionError(TorrentError):
    """The native torrent session could not operate."""


class TorrentMetadataError(TorrentError):
    """Torrent metadata could not be loaded."""


class TorrentTransferError(TorrentError):
    """A torrent transfer operation failed."""