"""Tests for download media processing and verification."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from xenon.core.conversion_compatibility import (
    get_container_compatibility,
)
from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
)
from xenon.core.download_output_validation import (
    validate_download_output,
    validate_download_source,
)
from xenon.core.download_selection import DownloadPlan
from xenon.core.errors import (
    FFmpegExecutionError,
    FFprobeExecutionError,
    OperationCancelledError,
    ValidationError,
    YtDlpVerificationError,
)
from xenon.core.media import (
    AudioStream,
    MediaFormat,
    MediaInfo,
    MediaStream,
    VideoStream,
)
from xenon.core.remote_media import RemoteFormat
from xenon.engines.download_media_processor import (
    DownloadMediaProcessor,
)
from xenon.engines.ffmpeg_stream_copy import (
    FFmpegStreamCopyCommandBuilder,
)
from xenon.tools.ffmpeg_locator import FFmpegLocator


FFMPEG = Path("ffmpeg.exe")
FFPROBE = Path("ffprobe.exe")


@pytest.fixture
def video_format():
    return RemoteFormat(
        format_id="137",
        extension="mp4",
        video_codec="avc1.640028",
        audio_codec="none",
    )


@pytest.fixture
def audio_format():
    return RemoteFormat(
        format_id="140",
        extension="m4a",
        video_codec="none",
        audio_codec="mp4a.40.2",
    )


@pytest.fixture
def combined_format():
    return RemoteFormat(
        format_id="22",
        extension="mp4",
        video_codec="avc1.640028",
        audio_codec="mp4a.40.2",
    )


@pytest.fixture
def video_stream():
    return VideoStream(
        index=0,
        codec_type="video",
        codec_name="h264",
    )


@pytest.fixture
def audio_stream():
    return AudioStream(
        index=1,
        codec_type="audio",
        codec_name="aac",
    )


@pytest.fixture
def media(video_stream, audio_stream):
    return MediaInfo(
        format=MediaFormat(
            filename="output.mp4",
            format_name="mov,mp4,m4a,3gp,3g2,mj2",
            duration=120.0,
        ),
        streams=(
            video_stream,
            audio_stream,
        ),
    )


@pytest.fixture
def plan(tmp_path, video_format, audio_format):
    return DownloadPlan(
        request=DownloadRequest(
            url="https://example.com/media",
            output_path=tmp_path / "output.mp4",
        ),
        formats=(
            video_format,
            audio_format,
        ),
        container=get_container_compatibility(".mp4"),
    )


@pytest.fixture
def builder():
    return FFmpegStreamCopyCommandBuilder()


@pytest.fixture
def sources(tmp_path):
    paths = (
        tmp_path / "source-0.mp4",
        tmp_path / "source-1.m4a",
    )

    for path in paths:
        path.write_bytes(b"source media")

    return paths


@pytest.fixture
def processor():
    processor = DownloadMediaProcessor(
        Mock(spec=FFmpegLocator)
    )

    processor._probe_engine = Mock()
    processor._process_runner = Mock()

    return processor


def option_values(command, option):
    return [
        command[index + 1]
        for index, argument in enumerate(command)
        if argument == option
    ]


def test_valid_combined_source(
    combined_format,
    media,
):
    validate_download_source(
        combined_format,
        media,
    )


def test_valid_video_source(
    video_format,
    media,
    video_stream,
):
    validate_download_source(
        video_format,
        replace(media, streams=(video_stream,)),
    )


def test_valid_audio_source(
    audio_format,
    media,
    audio_stream,
):
    validate_download_source(
        audio_format,
        replace(media, streams=(audio_stream,)),
    )


def test_valid_output(plan, media):
    validate_download_output(plan, media)


@pytest.mark.parametrize(
    "indices",
    [
        (),
        (0,),
        (1,),
        (0, 0, 1),
        (0, 1, 1),
        (0, 0, 1, 1),
    ],
)
def test_invalid_stream_composition(
    plan,
    media,
    indices,
):
    invalid = replace(
        media,
        streams=tuple(
            media.streams[index]
            for index in indices
        ),
    )

    with pytest.raises(YtDlpVerificationError):
        validate_download_output(plan, invalid)


@pytest.mark.parametrize(
    "codec_type",
    [
        "subtitle",
        "data",
        "attachment",
        "unknown",
    ],
)
def test_unexpected_additional_stream(
    plan,
    media,
    codec_type,
):
    extra = MediaStream(
        index=2,
        codec_type=codec_type,
    )

    invalid = replace(
        media,
        streams=media.streams + (extra,),
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="additional",
    ):
        validate_download_output(plan, invalid)


@pytest.mark.parametrize(
    "codec",
    [
        None,
        "",
        "hevc",
        "vp9",
        "av1",
        "mpeg4",
        "unknown",
    ],
)
def test_unexpected_video_codec(
    plan,
    media,
    video_stream,
    audio_stream,
    codec,
):
    invalid = replace(
        media,
        streams=(
            replace(video_stream, codec_name=codec),
            audio_stream,
        ),
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="video codec",
    ):
        validate_download_output(plan, invalid)


@pytest.mark.parametrize(
    "codec",
    [
        None,
        "",
        "mp3",
        "opus",
        "flac",
        "ac3",
        "unknown",
    ],
)
def test_unexpected_audio_codec(
    plan,
    media,
    video_stream,
    audio_stream,
    codec,
):
    invalid = replace(
        media,
        streams=(
            video_stream,
            replace(audio_stream, codec_name=codec),
        ),
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="audio codec",
    ):
        validate_download_output(plan, invalid)


@pytest.mark.parametrize(
    "format_name",
    [
        None,
        "",
        "matroska,webm",
        "avi",
        "mpegts",
        "mp3",
        "wav",
        "unknown",
    ],
)
def test_invalid_output_container(
    plan,
    media,
    format_name,
):
    invalid = replace(
        media,
        format=replace(
            media.format,
            format_name=format_name,
        ),
    )

    with pytest.raises(YtDlpVerificationError):
        validate_download_output(plan, invalid)


@pytest.mark.parametrize(
    "format_name",
    [
        "mov",
        "mp4",
        "mov,mp4,m4a,3gp,3g2,mj2",
        "mov, mp4",
    ],
)
def test_valid_mp4_container(
    plan,
    media,
    format_name,
):
    output = replace(
        media,
        format=replace(
            media.format,
            format_name=format_name,
        ),
    )

    validate_download_output(plan, output)


def test_video_only_output(
    plan,
    media,
    video_format,
    video_stream,
):
    plan = replace(
        plan,
        request=replace(
            plan.request,
            mode=DownloadMode.VIDEO_ONLY,
        ),
        formats=(video_format,),
    )

    validate_download_output(
        plan,
        replace(media, streams=(video_stream,)),
    )


def test_audio_only_output(
    plan,
    media,
    audio_format,
    audio_stream,
):
    plan = replace(
        plan,
        request=replace(
            plan.request,
            mode=DownloadMode.AUDIO_ONLY,
        ),
        formats=(audio_format,),
    )

    validate_download_output(
        plan,
        replace(media, streams=(audio_stream,)),
    )


def test_combined_output(
    plan,
    media,
    combined_format,
):
    validate_download_output(
        replace(plan, formats=(combined_format,)),
        media,
    )


def test_unknown_source_codecs(media):
    selected = RemoteFormat(
        format_id="unknown",
    )

    with pytest.raises(YtDlpVerificationError):
        validate_download_source(selected, media)


def test_video_source_with_unexpected_audio(
    video_format,
    media,
):
    with pytest.raises(YtDlpVerificationError):
        validate_download_source(video_format, media)


def test_audio_source_with_unexpected_video(
    audio_format,
    media,
):
    with pytest.raises(YtDlpVerificationError):
        validate_download_source(audio_format, media)


def test_missing_expected_video_codec(
    plan,
    media,
    audio_format,
):
    invalid = replace(
        plan,
        formats=(audio_format,),
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="video codec is unknown",
    ):
        validate_download_output(invalid, media)


def test_missing_expected_audio_codec(
    plan,
    media,
    video_format,
):
    invalid = replace(
        plan,
        formats=(video_format,),
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="audio codec is unknown",
    ):
        validate_download_output(invalid, media)


@pytest.mark.parametrize(
    ("extension", "codec", "format_name"),
    [
        (".m4a", "aac", "mov,mp4,m4a"),
        (".aac", "aac", "aac"),
        (".mp3", "mp3", "mp3"),
        (".opus", "opus", "ogg"),
        (".ogg", "vorbis", "ogg"),
        (".flac", "flac", "flac"),
        (".wav", "pcm_s16le", "wav"),
        (".aiff", "pcm_s16be", "aiff"),
        (".wma", "wmav2", "asf"),
        (".mka", "aac", "matroska,webm"),
    ],
)
def test_audio_container_families(
    plan,
    media,
    audio_stream,
    extension,
    codec,
    format_name,
):
    selected = RemoteFormat(
        format_id="audio",
        video_codec="none",
        audio_codec=codec,
    )

    plan = replace(
        plan,
        request=replace(
            plan.request,
            mode=DownloadMode.AUDIO_ONLY,
            output_path=plan.request.output_path.with_suffix(
                extension
            ),
        ),
        formats=(selected,),
        container=get_container_compatibility(extension),
    )

    output = replace(
        media,
        format=replace(
            media.format,
            format_name=format_name,
        ),
        streams=(
            replace(audio_stream, codec_name=codec),
        ),
    )

    validate_download_output(plan, output)


def test_complete_merge_command(
    builder,
    plan,
    sources,
):
    output = plan.request.output_path

    assert builder.build(
        FFMPEG,
        plan,
        sources,
        output,
    ) == [
        str(FFMPEG),
        "-hide_banner",
        "-nostdin",
        "-n",
        "-progress",
        "pipe:1",
        "-nostats",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file",
        "-i",
        str(sources[0]),
        "-protocol_whitelist",
        "file",
        "-i",
        str(sources[1]),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c",
        "copy",
        "-map_metadata",
        "0",
        "-map_chapters",
        "-1",
        "-f",
        "mp4",
        str(output),
    ]


def test_combined_remux(
    builder,
    plan,
    sources,
    combined_format,
):
    plan = replace(
        plan,
        formats=(combined_format,),
    )

    command = builder.build(
        FFMPEG,
        plan,
        sources[:1],
        plan.request.output_path,
    )

    assert option_values(command, "-map") == [
        "0:v:0",
        "0:a:0",
    ]


@pytest.mark.parametrize(
    ("mode", "index", "mapping"),
    [
        (DownloadMode.VIDEO_ONLY, 0, "0:v:0"),
        (DownloadMode.AUDIO_ONLY, 1, "0:a:0"),
    ],
)
def test_single_stream_remux(
    builder,
    plan,
    sources,
    mode,
    index,
    mapping,
):
    plan = replace(
        plan,
        request=replace(plan.request, mode=mode),
        formats=(plan.formats[index],),
    )

    command = builder.build(
        FFMPEG,
        plan,
        (sources[index],),
        plan.request.output_path,
    )

    assert option_values(command, "-map") == [
        mapping
    ]


def test_reversed_input_order(
    builder,
    plan,
    sources,
):
    plan = replace(
        plan,
        formats=plan.formats[::-1],
    )

    command = builder.build(
        FFMPEG,
        plan,
        sources[::-1],
        plan.request.output_path,
    )

    assert option_values(command, "-map") == [
        "1:v:0",
        "0:a:0",
    ]


@pytest.mark.parametrize(
    "option",
    [
        "-y",
        "-vf",
        "-af",
        "-filter_complex",
        "-b:v",
        "-b:a",
        "-crf",
        "-preset",
        "-shortest",
    ],
)
def test_unwanted_options_absent(
    builder,
    plan,
    sources,
    option,
):
    command = builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert option not in command


def test_protocol_whitelist_per_input(
    builder,
    plan,
    sources,
):
    command = builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert option_values(
        command,
        "-protocol_whitelist",
    ) == ["file", "file"]


def test_no_optional_stream_mappings(
    builder,
    plan,
    sources,
):
    command = builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert all(
        "?" not in mapping
        for mapping in option_values(command, "-map")
    )


@pytest.mark.parametrize(
    "count",
    [0, 1, 3, 4],
)
def test_invalid_source_count(
    builder,
    plan,
    sources,
    count,
):
    paths = tuple(
        sources[0].with_name(f"source-{i}.mp4")
        for i in range(count)
    )

    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            paths,
            plan.request.output_path,
        )


def test_sources_must_be_tuple(
    builder,
    plan,
    sources,
):
    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            list(sources),
            plan.request.output_path,
        )


def test_duplicate_sources(
    builder,
    plan,
    sources,
):
    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            (sources[0], sources[0]),
            plan.request.output_path,
        )


def test_source_matches_output(
    builder,
    plan,
    sources,
):
    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            sources,
            sources[0],
        )


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "output.mp4",
        Path("output.mp4"),
        Path("."),
    ],
)
def test_invalid_output_path(
    builder,
    plan,
    sources,
    path,
):
    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            sources,
            path,
        )


@pytest.mark.parametrize(
    "extension",
    [".webm", ".mkv", ".mp3", ".unknown"],
)
def test_output_container_mismatch(
    builder,
    plan,
    sources,
    extension,
):
    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            plan,
            sources,
            plan.request.output_path.with_suffix(
                extension
            ),
        )


def test_invalid_source_composition(
    builder,
    plan,
    sources,
    video_format,
):
    invalid = replace(
        plan,
        formats=(video_format, video_format),
    )

    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            invalid,
            sources,
            plan.request.output_path,
        )


def test_unknown_source_composition(
    builder,
    plan,
    sources,
):
    invalid = replace(
        plan,
        formats=(
            RemoteFormat(format_id="unknown"),
            plan.formats[1],
        ),
    )

    with pytest.raises(ValidationError):
        builder.build(
            FFMPEG,
            invalid,
            sources,
            plan.request.output_path,
        )


def test_command_does_not_create_output(
    builder,
    plan,
    sources,
):
    builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert not plan.request.output_path.exists()


def test_deterministic_command(
    builder,
    plan,
    sources,
):
    first = builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    second = builder.build(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert first == second
    assert first is not second


def test_verify_source(
    processor,
    sources,
    video_format,
    video_stream,
    media,
):
    expected = replace(
        media,
        streams=(video_stream,),
    )

    processor._probe_engine.probe_executable.return_value = (
        expected
    )

    result = processor.verify_source(
        FFPROBE,
        sources[0],
        video_format,
    )

    assert result is expected

    processor._probe_engine.probe_executable.assert_called_once_with(
        FFPROBE,
        sources[0],
        is_cancelled=None,
    )


def test_verify_output(
    processor,
    plan,
    media,
):
    path = plan.request.output_path
    path.write_bytes(b"verified media")

    processor._probe_engine.probe_executable.return_value = (
        media
    )

    assert processor.verify_output(
        FFPROBE,
        path,
        plan,
    ) == len(b"verified media")


@pytest.mark.parametrize(
    "state",
    ["missing", "empty", "directory"],
)
def test_invalid_source_file(
    processor,
    video_format,
    tmp_path,
    state,
):
    path = tmp_path / "source.mp4"

    if state == "empty":
        path.touch()

    elif state == "directory":
        path.mkdir()

    with pytest.raises(YtDlpVerificationError):
        processor.verify_source(
            FFPROBE,
            path,
            video_format,
        )

    processor._probe_engine.probe_executable.assert_not_called()


@pytest.mark.parametrize(
    "state",
    ["missing", "empty", "directory"],
)
def test_invalid_output_file(
    processor,
    plan,
    state,
):
    path = plan.request.output_path

    if state == "empty":
        path.touch()

    elif state == "directory":
        path.mkdir()

    with pytest.raises(YtDlpVerificationError):
        processor.verify_output(
            FFPROBE,
            path,
            plan,
        )

    processor._probe_engine.probe_executable.assert_not_called()


@pytest.mark.parametrize(
    "exception_type",
    [
        FFprobeExecutionError,
        ValidationError,
    ],
)
def test_probe_failure_wrapped(
    processor,
    sources,
    video_format,
    exception_type,
):
    original = exception_type("Probe failed")

    processor._probe_engine.probe_executable.side_effect = (
        original
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="Unable to inspect",
    ) as error:
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
        )

    assert error.value.__cause__ is original


def test_probe_cancellation_propagated(
    processor,
    sources,
    video_format,
):
    processor._probe_engine.probe_executable.side_effect = (
        OperationCancelledError("Cancelled")
    )

    with pytest.raises(OperationCancelledError):
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
        )


def test_cancel_before_source_verification(
    processor,
    sources,
    video_format,
):
    with pytest.raises(OperationCancelledError):
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
            is_cancelled=lambda: True,
        )

    processor._probe_engine.probe_executable.assert_not_called()


def test_cancel_before_output_verification(
    processor,
    plan,
):
    with pytest.raises(OperationCancelledError):
        processor.verify_output(
            FFPROBE,
            plan.request.output_path,
            plan,
            is_cancelled=lambda: True,
        )

    processor._probe_engine.probe_executable.assert_not_called()


def test_cancel_during_probe(
    processor,
    sources,
    video_format,
    video_stream,
    media,
):
    cancelled = False

    def probe(*args, **kwargs):
        nonlocal cancelled

        cancelled = True

        return replace(
            media,
            streams=(video_stream,),
        )

    processor._probe_engine.probe_executable.side_effect = (
        probe
    )

    with pytest.raises(OperationCancelledError):
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
            is_cancelled=lambda: cancelled,
        )


def test_stream_copy(
    processor,
    plan,
    sources,
):
    processor.stream_copy(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    processor._process_runner.run.assert_called_once()

    command = (
        processor._process_runner.run.call_args.args[0]
    )

    assert command[0] == str(FFMPEG)
    assert command[-1] == str(plan.request.output_path)
    assert option_values(command, "-c") == ["copy"]


def test_stream_copy_callbacks_forwarded(
    processor,
    plan,
    sources,
):
    def cancelled():
        return False

    progress = Mock()

    processor.stream_copy(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
        is_cancelled=cancelled,
        on_progress=progress,
    )

    kwargs = (
        processor._process_runner.run.call_args.kwargs
    )

    assert kwargs["is_cancelled"] is cancelled
    assert kwargs["on_progress"] is progress


def test_stream_copy_failure(
    processor,
    plan,
    sources,
):
    processor._process_runner.run.side_effect = (
        FFmpegExecutionError("Processing failed")
    )

    with pytest.raises(FFmpegExecutionError):
        processor.stream_copy(
            FFMPEG,
            plan,
            sources,
            plan.request.output_path,
        )


def test_stream_copy_missing_source(
    processor,
    plan,
    sources,
):
    sources[0].unlink()

    with pytest.raises(YtDlpVerificationError):
        processor.stream_copy(
            FFMPEG,
            plan,
            sources,
            plan.request.output_path,
        )

    processor._process_runner.run.assert_not_called()


def test_cancel_before_stream_copy(
    processor,
    plan,
    sources,
):
    with pytest.raises(OperationCancelledError):
        processor.stream_copy(
            FFMPEG,
            plan,
            sources,
            plan.request.output_path,
            is_cancelled=lambda: True,
        )

    processor._process_runner.run.assert_not_called()


def test_cancel_after_stream_copy(
    processor,
    plan,
    sources,
):
    cancelled = False

    def run(*args, **kwargs):
        nonlocal cancelled
        cancelled = True

    processor._process_runner.run.side_effect = run

    with pytest.raises(OperationCancelledError):
        processor.stream_copy(
            FFMPEG,
            plan,
            sources,
            plan.request.output_path,
            is_cancelled=lambda: cancelled,
        )


def test_stream_copy_preserves_sources(
    processor,
    plan,
    sources,
):
    original = tuple(
        path.read_bytes()
        for path in sources
    )

    processor.stream_copy(
        FFMPEG,
        plan,
        sources,
        plan.request.output_path,
    )

    assert tuple(
        path.read_bytes()
        for path in sources
    ) == original


def test_symbolic_link_source_rejected(
    processor,
    sources,
    video_format,
    monkeypatch,
):
    original = Path.is_symlink

    def is_symlink(path):
        if path == sources[0]:
            return True

        return original(path)

    monkeypatch.setattr(
        Path,
        "is_symlink",
        is_symlink,
    )

    with pytest.raises(YtDlpVerificationError):
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
        )

    processor._probe_engine.probe_executable.assert_not_called()


def test_file_inspection_failure(
    processor,
    sources,
    video_format,
    monkeypatch,
):
    def fail(path):
        raise PermissionError("Access denied")

    monkeypatch.setattr(
        Path,
        "is_file",
        fail,
    )

    with pytest.raises(
        YtDlpVerificationError,
        match="Unable to access",
    ):
        processor.verify_source(
            FFPROBE,
            sources[0],
            video_format,
        )