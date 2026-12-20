"""Execution-time validation for media conversion requests."""

from dataclasses import replace
from pathlib import Path

from xenon.core.conversion import (
    ConversionRequest,
    StreamMode,
)
from xenon.core.conversion_validation import (
    validate_conversion_request,
)
from xenon.core.errors import ValidationError
from xenon.core.ffmpeg_capabilities import (
    CodecType,
    FFmpegCapabilities,
)
from xenon.core.local_paths import validate_local_path


def validate_conversion_execution(
    request: ConversionRequest,
    capabilities: FFmpegCapabilities,
) -> ConversionRequest:
    """Validate execution requirements and normalize paths."""

    validate_conversion_request(request)

    input_path = _resolve_input(request.input_path)
    output_path = _resolve_output(request.output_path)

    validate_output_destination(
        input_path,
        output_path,
        overwrite=request.overwrite,
    )

    _validate_capabilities(
        request,
        capabilities,
    )

    return replace(
        request,
        input_path=input_path,
        output_path=output_path,
    )


def _resolve_input(path: Path) -> Path:
    validate_local_path(path)

    try:
        expanded = path.expanduser()

        validate_local_path(expanded)

        resolved = expanded.resolve(strict=True)

        validate_local_path(resolved)

        if not resolved.is_file():
            raise ValidationError(
                f"Input is not a regular file: {path}"
            )

        return resolved

    except (OSError, RuntimeError, ValueError) as error:
        raise ValidationError(
            f"Unable to resolve input file: {path}"
        ) from error


def _resolve_output(path: Path) -> Path:
    validate_local_path(path)

    try:
        expanded = path.expanduser()

        validate_local_path(expanded)

        if not expanded.name:
            raise ValidationError(
                "An output filename is required."
            )

        parent = expanded.parent.resolve(strict=True)

        validate_local_path(parent)

        if not parent.is_dir():
            raise ValidationError(
                f"Output directory is invalid: {parent}"
            )

        resolved = parent / expanded.name

        validate_local_path(resolved)

        return resolved

    except (OSError, RuntimeError, ValueError) as error:
        raise ValidationError(
            f"Unable to resolve output path: {path}"
        ) from error


def validate_output_destination(
    input_path: Path,
    output_path: Path,
    *,
    overwrite: bool,
) -> None:
    """Validate the destination without modifying it."""

    validate_local_path(input_path)
    validate_local_path(output_path)

    try:
        if input_path == output_path:
            raise ValidationError(
                "Input and output must be different files."
            )

        if not output_path.parent.is_dir():
            raise ValidationError(
                "The output directory does not exist."
            )

        if output_path.is_symlink():
            raise ValidationError(
                "Symbolic link output destinations "
                "are not supported."
            )

        if output_path.exists():
            if not output_path.is_file():
                raise ValidationError(
                    "The output destination is not "
                    "a regular file."
                )

            if input_path.samefile(output_path):
                raise ValidationError(
                    "Input and output refer to the same file."
                )

            if not overwrite:
                raise ValidationError(
                    f"Output already exists: {output_path}"
                )

    except OSError as error:
        raise ValidationError(
            f"Unable to validate output destination: "
            f"{output_path}"
        ) from error


def _validate_capabilities(
    request: ConversionRequest,
    capabilities: FFmpegCapabilities,
) -> None:
    categories = (
        (request.video, CodecType.VIDEO),
        (request.audio, CodecType.AUDIO),
        (request.subtitles, CodecType.SUBTITLE),
    )

    for options, codec_type in categories:
        if options.mode != StreamMode.ENCODE:
            continue

        assert options.encoder is not None

        encoder = capabilities.find_encoder(
            options.encoder
        )

        if encoder is None:
            raise ValidationError(
                f"Encoder '{options.encoder}' "
                "is not available."
            )

        if encoder.codec_type != codec_type:
            raise ValidationError(
                f"Encoder '{options.encoder}' is not "
                f"a {codec_type.value} encoder."
            )

    if request.container is not None:
        muxer = capabilities.find_muxer(
            request.container
        )

        if muxer is None:
            raise ValidationError(
                f"Muxer '{request.container}' "
                "is not available."
            )