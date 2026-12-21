"""Tests for transactional download orchestration."""

from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.download import (
    DownloadMode,
    DownloadRequest,
    DownloadResult,
)
from xenon.core.errors import (
    FFmpegExecutionError,
    FFmpegNotFoundError,
    FileOperationError,
    OperationCancelledError,
    ValidationError,
    YtDlpExecutionError,
    YtDlpExtractionError,
    YtDlpNotFoundError,
    YtDlpVerificationError,
)
from xenon.core.ffmpeg_capabilities import (
    FFmpegCapabilities,
    FormatCapability,
)
from xenon.core.remote_media import (
    RemoteFormat,
    RemoteMediaInfo,
)
from xenon.engines.download import DownloadEngine
from xenon.engines.ffmpeg_progress import FFmpegProgress
from xenon.engines.ytdlp_progress import YtDlpProgress
from xenon.tools.ffmpeg_locator import (
    FFmpegInstallation,
    FFmpegLocator,
)
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


URL = "https://example.com/media"

SOURCE_DATA = b"downloaded source"
OUTPUT_DATA = b"processed output"


@pytest.fixture
def request_model(tmp_path):
    return DownloadRequest(
        url=URL,
        output_path=tmp_path.resolve() / "output.mp4",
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
def remote_media(combined_format):
    return RemoteMediaInfo(
        url=URL,
        media_id="example123",
        title="Example media",
        duration=120.0,
        formats=(combined_format,),
    )


@pytest.fixture
def ytdlp_locator(tmp_path):
    locator = Mock(spec=YtDlpLocator)

    locator.locate.return_value = YtDlpInstallation(
        executable_path=tmp_path / "yt-dlp.exe",
        version="2026.01.01",
        source="configured",
    )

    return locator


@pytest.fixture
def ffmpeg_locator(tmp_path):
    locator = Mock(spec=FFmpegLocator)

    locator.locate.return_value = FFmpegInstallation(
        directory=tmp_path,
        ffmpeg_path=tmp_path / "ffmpeg.exe",
        ffprobe_path=tmp_path / "ffprobe.exe",
        source="configured",
    )

    return locator


@pytest.fixture
def engine(
    ytdlp_locator,
    ffmpeg_locator,
    remote_media,
):
    engine = DownloadEngine(
        ytdlp_locator,
        ffmpeg_locator,
    )

    engine._extraction_engine = Mock()

    engine._extraction_engine.extract_executable.return_value = (
        remote_media
    )

    engine._discovery = Mock()

    engine._discovery.discover_executable.return_value = (
        FFmpegCapabilities(
            muxers=(
                FormatCapability(
                    names=("mp4",),
                    description="MP4",
                ),
                FormatCapability(
                    names=("matroska",),
                    description="Matroska",
                ),
                FormatCapability(
                    names=("ipod",),
                    description="M4A",
                ),
            ),
        )
    )

    engine._process_runner = Mock()
    engine._media_processor = Mock()

    def run(
        command,
        *,
        is_cancelled=None,
        on_progress=None,
    ):
        path = Path(
            command[
                command.index("--output") + 1
            ].replace("%%", "%")
        )

        path.write_bytes(SOURCE_DATA)

        if on_progress is not None:
            on_progress(
                YtDlpProgress(
                    downloaded_bytes=50,
                    total_bytes=100,
                )
            )

    def stream_copy(
        executable,
        plan,
        sources,
        output_path,
        *,
        is_cancelled=None,
        on_progress=None,
    ):
        output_path.write_bytes(OUTPUT_DATA)

        if on_progress is not None:
            on_progress(
                FFmpegProgress(
                    output_time=60.0,
                )
            )

    def verify_output(
        executable,
        path,
        plan,
        *,
        is_cancelled=None,
    ):
        return path.stat().st_size

    engine._process_runner.run.side_effect = run

    engine._media_processor.stream_copy.side_effect = (
        stream_copy
    )

    engine._media_processor.verify_output.side_effect = (
        verify_output
    )

    return engine


def select_separate_formats(
    engine,
    remote_media,
    video_format,
    audio_format,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(
            remote_media,
            formats=(
                video_format,
                audio_format,
            ),
        )
    )


def assert_no_staging_files(request):
    assert not list(
        request.output_path.parent.glob(
            ".xenon-download-*"
        )
    )


def test_native_download(engine, request_model):
    result = engine.download(request_model)

    assert isinstance(result, DownloadResult)

    assert result.url == request_model.url
    assert result.output_path == request_model.output_path
    assert result.output_size == len(SOURCE_DATA)
    assert result.elapsed_time >= 0

    assert result.output_path.read_bytes() == SOURCE_DATA

    assert_no_staging_files(request_model)


def test_native_download_skips_stream_copy(
    engine,
    request_model,
):
    engine.download(request_model)

    engine._media_processor.stream_copy.assert_not_called()


def test_native_download_skips_capability_discovery(
    engine,
    request_model,
):
    engine.download(request_model)

    engine._discovery.discover_executable.assert_not_called()


def test_native_download_verifies_source(
    engine,
    request_model,
    combined_format,
):
    engine.download(request_model)

    call = (
        engine._media_processor.verify_source.call_args
    )

    assert call.args[1].name == "output.mp4"
    assert call.args[2] == combined_format


def test_native_download_verifies_output(
    engine,
    request_model,
):
    engine.download(request_model)

    engine._media_processor.verify_output.assert_called_once()


def test_separate_format_download(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    result = engine.download(request_model)

    assert result.output_size == len(OUTPUT_DATA)
    assert result.output_path.read_bytes() == OUTPUT_DATA

    assert engine._process_runner.run.call_count == 2

    assert (
        engine._media_processor.verify_source.call_count
        == 2
    )

    engine._media_processor.stream_copy.assert_called_once()

    assert_no_staging_files(request_model)


def test_separate_format_source_paths(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    engine.download(request_model)

    sources = (
        engine._media_processor.stream_copy.call_args.args[2]
    )

    assert len(sources) == 2
    assert sources[0].name == "source-0.mp4"
    assert sources[1].name == "source-1.m4a"
    assert sources[0].parent == sources[1].parent


def test_remux_download(engine, request_model):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    result = engine.download(request)

    assert result.output_path.read_bytes() == OUTPUT_DATA

    engine._process_runner.run.assert_called_once()
    engine._media_processor.stream_copy.assert_called_once()

    assert_no_staging_files(request)


def test_unknown_source_extension(
    engine,
    request_model,
    remote_media,
    combined_format,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(
            remote_media,
            formats=(
                replace(
                    combined_format,
                    extension=None,
                ),
            ),
        )
    )

    engine.download(request_model)

    source = (
        engine._media_processor.verify_source.call_args.args[1]
    )

    assert source.name == "source-0.media"

    engine._media_processor.stream_copy.assert_called_once()


@pytest.mark.parametrize(
    "mode",
    [
        DownloadMode.VIDEO_ONLY,
        DownloadMode.AUDIO_ONLY,
    ],
)
def test_single_stream_download(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
    mode,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    request = replace(
        request_model,
        mode=mode,
    )

    if mode == DownloadMode.AUDIO_ONLY:
        request = replace(
            request,
            output_path=request.output_path.with_suffix(
                ".m4a"
            ),
        )

    result = engine.download(request)

    assert result.output_path.read_bytes() == SOURCE_DATA

    engine._process_runner.run.assert_called_once()
    engine._media_processor.stream_copy.assert_not_called()


def test_explicit_combined_format(
    engine,
    request_model,
    remote_media,
    combined_format,
    video_format,
    audio_format,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(
            remote_media,
            formats=(
                combined_format,
                video_format,
                audio_format,
            ),
        )
    )

    request = replace(
        request_model,
        format_ids=("22",),
    )

    engine.download(request)

    engine._process_runner.run.assert_called_once()
    engine._media_processor.stream_copy.assert_not_called()


def test_relative_destination(
    engine,
    request_model,
    monkeypatch,
):
    monkeypatch.chdir(
        request_model.output_path.parent
    )

    request = replace(
        request_model,
        output_path=Path("output.mp4"),
    )

    result = engine.download(request)

    assert result.output_path == request_model.output_path


def test_percent_in_destination_directory(
    engine,
    request_model,
):
    directory = (
        request_model.output_path.parent / "100% media"
    )

    directory.mkdir()

    request = replace(
        request_model,
        output_path=directory / "output.mp4",
    )

    result = engine.download(request)

    assert result.output_path.read_bytes() == SOURCE_DATA

    assert_no_staging_files(request)


def test_successful_overwrite(engine, request_model):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    engine.download(request)

    assert request.output_path.read_bytes() == SOURCE_DATA


def test_request_not_modified(engine, request_model):
    original = replace(request_model)

    engine.download(request_model)

    assert request_model == original


def test_repeated_downloads(
    engine,
    request_model,
):
    first = engine.download(request_model)

    second_request = replace(
        request_model,
        output_path=request_model.output_path.with_name(
            "second.mp4"
        ),
    )

    second = engine.download(second_request)

    assert first.output_path != second.output_path

    assert first.output_path.read_bytes() == SOURCE_DATA
    assert second.output_path.read_bytes() == SOURCE_DATA

    assert_no_staging_files(request_model)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "invalid",
        "file:///media.mp4",
        "ftp://example.com/media",
    ],
)
def test_invalid_request(
    engine,
    request_model,
    ytdlp_locator,
    url,
):
    request = replace(
        request_model,
        url=url,
    )

    with pytest.raises(ValidationError):
        engine.download(request)

    ytdlp_locator.locate.assert_not_called()


def test_existing_destination_rejected(
    engine,
    request_model,
    ytdlp_locator,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    with pytest.raises(ValidationError):
        engine.download(request_model)

    ytdlp_locator.locate.assert_not_called()

    assert request_model.output_path.read_bytes() == (
        b"existing media"
    )


def test_missing_destination_directory(
    engine,
    request_model,
    ytdlp_locator,
):
    request = replace(
        request_model,
        output_path=(
            request_model.output_path.parent
            / "missing"
            / "output.mp4"
        ),
    )

    with pytest.raises(ValidationError):
        engine.download(request)

    ytdlp_locator.locate.assert_not_called()


def test_missing_ytdlp(
    engine,
    request_model,
    ytdlp_locator,
    ffmpeg_locator,
):
    ytdlp_locator.locate.return_value = None

    with pytest.raises(YtDlpNotFoundError):
        engine.download(request_model)

    ffmpeg_locator.locate.assert_not_called()

    engine._process_runner.run.assert_not_called()


def test_missing_ffmpeg(
    engine,
    request_model,
    ffmpeg_locator,
):
    ffmpeg_locator.locate.return_value = None

    with pytest.raises(FFmpegNotFoundError):
        engine.download(request_model)

    engine._extraction_engine.extract_executable.assert_not_called()

    engine._process_runner.run.assert_not_called()


def test_installations_discovered_once(
    engine,
    request_model,
    ytdlp_locator,
    ffmpeg_locator,
):
    engine.download(request_model)

    ytdlp_locator.locate.assert_called_once_with()
    ffmpeg_locator.locate.assert_called_once_with()


def test_selected_extraction_executable(
    engine,
    request_model,
    ytdlp_locator,
):
    engine.download(request_model)

    engine._extraction_engine.extract_executable.assert_called_once_with(
        ytdlp_locator.locate.return_value.executable_path,
        request_model.url,
        is_cancelled=None,
    )


def test_selected_download_executable(
    engine,
    request_model,
    ytdlp_locator,
):
    engine.download(request_model)

    command = (
        engine._process_runner.run.call_args.args[0]
    )

    assert command[0] == str(
        ytdlp_locator.locate.return_value.executable_path
    )


def test_selected_ffmpeg_location(
    engine,
    request_model,
    ffmpeg_locator,
):
    engine.download(request_model)

    command = (
        engine._process_runner.run.call_args.args[0]
    )

    assert command[
        command.index("--ffmpeg-location") + 1
    ] == str(
        ffmpeg_locator.locate.return_value.ffmpeg_path
    )


def test_selected_ffprobe_executable(
    engine,
    request_model,
    ffmpeg_locator,
):
    engine.download(request_model)

    expected = (
        ffmpeg_locator.locate.return_value.ffprobe_path
    )

    assert (
        engine._media_processor.verify_source.call_args.args[0]
        == expected
    )

    assert (
        engine._media_processor.verify_output.call_args.args[0]
        == expected
    )


def test_selected_capability_executable(
    engine,
    request_model,
    ffmpeg_locator,
):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    engine.download(request)

    engine._discovery.discover_executable.assert_called_once_with(
        ffmpeg_locator.locate.return_value.ffmpeg_path,
        is_cancelled=None,
    )


def test_missing_muxer(
    engine,
    request_model,
):
    engine._discovery.discover_executable.return_value = (
        FFmpegCapabilities()
    )

    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    with pytest.raises(
        ValidationError,
        match="muxer",
    ):
        engine.download(request)

    engine._process_runner.run.assert_not_called()

    assert_no_staging_files(request)


def test_unavailable_explicit_format(
    engine,
    request_model,
):
    request = replace(
        request_model,
        format_ids=("unavailable",),
    )

    with pytest.raises(ValidationError):
        engine.download(request)

    engine._process_runner.run.assert_not_called()


def test_no_compatible_formats(
    engine,
    request_model,
    remote_media,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(remote_media, formats=())
    )

    with pytest.raises(ValidationError):
        engine.download(request_model)

    engine._process_runner.run.assert_not_called()


def test_mismatched_remote_url(
    engine,
    request_model,
    remote_media,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(
            remote_media,
            url="https://example.com/other",
        )
    )

    with pytest.raises(ValidationError):
        engine.download(request_model)

    engine._process_runner.run.assert_not_called()


def test_extraction_failure(
    engine,
    request_model,
):
    engine._extraction_engine.extract_executable.side_effect = (
        YtDlpExtractionError("Extraction failed")
    )

    with pytest.raises(YtDlpExtractionError):
        engine.download(request_model)

    engine._process_runner.run.assert_not_called()

    assert_no_staging_files(request_model)


def test_native_download_progress(
    engine,
    request_model,
):
    progress = []

    engine.download(
        request_model,
        on_progress=progress.append,
    )

    assert progress == [
        0.0,
        5.0,
        50.0,
        95.0,
        99.0,
    ]


def test_merge_download_progress(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    progress = []

    engine.download(
        request_model,
        on_progress=progress.append,
    )

    assert progress == [
        0.0,
        5.0,
        25.0,
        45.0,
        65.0,
        85.0,
        90.0,
        95.0,
        99.0,
    ]


def test_remux_progress(
    engine,
    request_model,
):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    progress = []

    engine.download(
        request,
        on_progress=progress.append,
    )

    assert progress == [
        0.0,
        5.0,
        45.0,
        85.0,
        90.0,
        95.0,
        99.0,
    ]


def test_progress_never_decreases(
    engine,
    request_model,
):
    original = engine._process_runner.run.side_effect

    def run(command, **kwargs):
        callback = kwargs["on_progress"]

        for downloaded in (20, 80, 30, 80, 90):
            callback(
                YtDlpProgress(
                    downloaded_bytes=downloaded,
                    total_bytes=100,
                )
            )

        original(command, **kwargs)

    engine._process_runner.run.side_effect = run

    progress = []

    engine.download(
        request_model,
        on_progress=progress.append,
    )

    assert progress == sorted(set(progress))


def test_unknown_download_progress(
    engine,
    request_model,
):
    original = engine._process_runner.run.side_effect

    def run(command, **kwargs):
        kwargs["on_progress"](
            YtDlpProgress()
        )

        original(
            command,
            is_cancelled=kwargs["is_cancelled"],
            on_progress=None,
        )

    engine._process_runner.run.side_effect = run

    progress = []

    engine.download(
        request_model,
        on_progress=progress.append,
    )

    assert progress == [
        0.0,
        5.0,
        95.0,
        99.0,
    ]


def test_unknown_processing_duration(
    engine,
    request_model,
    remote_media,
):
    engine._extraction_engine.extract_executable.return_value = (
        replace(remote_media, duration=None)
    )

    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    progress = []

    engine.download(
        request,
        on_progress=progress.append,
    )

    assert progress == [
        0.0,
        5.0,
        45.0,
        85.0,
        95.0,
        99.0,
    ]


def test_no_progress_callback(
    engine,
    request_model,
):
    engine.download(request_model)

    assert (
        engine._process_runner.run.call_args.kwargs[
            "on_progress"
        ]
        is None
    )


def test_progress_does_not_report_completion(
    engine,
    request_model,
):
    progress = []

    engine.download(
        request_model,
        on_progress=progress.append,
    )

    assert all(
        0 <= value < 100
        for value in progress
    )


def test_progress_callback_failure(
    engine,
    request_model,
):
    def report(percentage):
        if percentage > 5:
            raise RuntimeError(
                "Progress callback failed"
            )

    with pytest.raises(
        RuntimeError,
        match="Progress callback failed",
    ):
        engine.download(
            request_model,
            on_progress=report,
        )

    assert not request_model.output_path.exists()

    assert_no_staging_files(request_model)


@pytest.mark.parametrize(
    ("component", "method", "exception_type"),
    [
        (
            "_process_runner",
            "run",
            YtDlpExecutionError,
        ),
        (
            "_media_processor",
            "verify_source",
            YtDlpVerificationError,
        ),
        (
            "_media_processor",
            "verify_output",
            YtDlpVerificationError,
        ),
    ],
)
@pytest.mark.parametrize(
    "overwrite",
    [True, False],
)
def test_execution_failure_cleanup(
    engine,
    request_model,
    component,
    method,
    exception_type,
    overwrite,
):
    request = replace(
        request_model,
        overwrite=overwrite,
    )

    if overwrite:
        request.output_path.write_bytes(
            b"existing media"
        )

    target = getattr(
        getattr(engine, component),
        method,
    )

    target.side_effect = exception_type(
        "Operation failed"
    )

    with pytest.raises(exception_type):
        engine.download(request)

    if overwrite:
        assert request.output_path.read_bytes() == (
            b"existing media"
        )

    else:
        assert not request.output_path.exists()

    assert_no_staging_files(request)


def test_stream_copy_failure(
    engine,
    request_model,
):
    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    engine._media_processor.stream_copy.side_effect = (
        FFmpegExecutionError("Processing failed")
    )

    with pytest.raises(FFmpegExecutionError):
        engine.download(request)

    assert not request.output_path.exists()

    engine._media_processor.verify_output.assert_not_called()

    assert_no_staging_files(request)


def test_second_download_failure(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    original = engine._process_runner.run.side_effect

    def run(command, **kwargs):
        if engine._process_runner.run.call_count == 2:
            raise YtDlpExecutionError(
                "Second download failed"
            )

        original(command, **kwargs)

    engine._process_runner.run.side_effect = run

    with pytest.raises(YtDlpExecutionError):
        engine.download(request_model)

    engine._media_processor.stream_copy.assert_not_called()

    assert not request_model.output_path.exists()

    assert_no_staging_files(request_model)


def test_partial_download_cleanup(
    engine,
    request_model,
):
    def run(command, **kwargs):
        path = Path(
            command[
                command.index("--output") + 1
            ].replace("%%", "%")
        )

        partial = path.with_suffix(
            path.suffix + ".part"
        )

        partial.write_bytes(b"partial media")

        raise YtDlpExecutionError(
            "Download interrupted"
        )

    engine._process_runner.run.side_effect = run

    with pytest.raises(YtDlpExecutionError):
        engine.download(request_model)

    assert_no_staging_files(request_model)


def test_destination_preserved_during_verification(
    engine,
    request_model,
):
    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    original = (
        engine._media_processor.verify_output.side_effect
    )

    def verify(*args, **kwargs):
        assert request.output_path.read_bytes() == (
            b"existing media"
        )

        return original(*args, **kwargs)

    engine._media_processor.verify_output.side_effect = (
        verify
    )

    engine.download(request)

    assert request.output_path.read_bytes() == SOURCE_DATA


def test_destination_created_during_download(
    engine,
    request_model,
):
    original = engine._process_runner.run.side_effect

    def run(command, **kwargs):
        original(command, **kwargs)

        request_model.output_path.write_bytes(
            b"external media"
        )

    engine._process_runner.run.side_effect = run

    with pytest.raises(ValidationError):
        engine.download(request_model)

    assert request_model.output_path.read_bytes() == (
        b"external media"
    )

    assert_no_staging_files(request_model)


def test_commit_failure(
    engine,
    request_model,
    monkeypatch,
):
    def fail(path, target):
        raise PermissionError(
            "Destination locked"
        )

    monkeypatch.setattr(
        Path,
        "rename",
        fail,
    )

    with pytest.raises(FileOperationError):
        engine.download(request_model)

    assert not request_model.output_path.exists()

    assert_no_staging_files(request_model)


def test_cancel_before_execution(
    engine,
    request_model,
    ytdlp_locator,
):
    with pytest.raises(OperationCancelledError):
        engine.download(
            request_model,
            is_cancelled=lambda: True,
        )

    ytdlp_locator.locate.assert_not_called()

    assert_no_staging_files(request_model)


@pytest.mark.parametrize(
    ("component", "method"),
    [
        ("_ytdlp_locator", "locate"),
        ("_ffmpeg_locator", "locate"),
        ("_extraction_engine", "extract_executable"),
        ("_process_runner", "run"),
        ("_media_processor", "verify_source"),
        ("_media_processor", "verify_output"),
    ],
)
def test_cancellation_after_execution_phase(
    engine,
    request_model,
    component,
    method,
):
    cancellation = Event()

    target = getattr(
        getattr(engine, component),
        method,
    )

    original = target.side_effect

    def execute(*args, **kwargs):
        if original is not None:
            result = original(*args, **kwargs)

        else:
            result = target.return_value

        cancellation.set()

        return result

    target.side_effect = execute

    with pytest.raises(OperationCancelledError):
        engine.download(
            request_model,
            is_cancelled=cancellation.is_set,
        )

    assert not request_model.output_path.exists()

    assert_no_staging_files(request_model)


@pytest.mark.parametrize(
    ("component", "method"),
    [
        ("_discovery", "discover_executable"),
        ("_media_processor", "stream_copy"),
    ],
)
def test_cancellation_during_processing(
    engine,
    request_model,
    component,
    method,
):
    cancellation = Event()

    request = replace(
        request_model,
        output_path=request_model.output_path.with_suffix(
            ".mkv"
        ),
    )

    target = getattr(
        getattr(engine, component),
        method,
    )

    original = target.side_effect

    def execute(*args, **kwargs):
        if original is not None:
            result = original(*args, **kwargs)

        else:
            result = target.return_value

        cancellation.set()

        return result

    target.side_effect = execute

    with pytest.raises(OperationCancelledError):
        engine.download(
            request,
            is_cancelled=cancellation.is_set,
        )

    assert not request.output_path.exists()

    assert_no_staging_files(request)


def test_cancel_between_source_downloads(
    engine,
    request_model,
    remote_media,
    video_format,
    audio_format,
):
    select_separate_formats(
        engine,
        remote_media,
        video_format,
        audio_format,
    )

    cancellation = Event()

    def report(percentage):
        if percentage >= 45.0:
            cancellation.set()

    with pytest.raises(OperationCancelledError):
        engine.download(
            request_model,
            is_cancelled=cancellation.is_set,
            on_progress=report,
        )

    engine._process_runner.run.assert_called_once()
    engine._media_processor.stream_copy.assert_not_called()

    assert_no_staging_files(request_model)


def test_cancel_immediately_before_commit(
    engine,
    request_model,
):
    cancellation = Event()

    def report(percentage):
        if percentage >= 99.0:
            cancellation.set()

    with pytest.raises(OperationCancelledError):
        engine.download(
            request_model,
            is_cancelled=cancellation.is_set,
            on_progress=report,
        )

    engine._media_processor.verify_output.assert_called_once()

    assert not request_model.output_path.exists()

    assert_no_staging_files(request_model)


def test_cancelled_overwrite_preserves_destination(
    engine,
    request_model,
):
    cancellation = Event()

    request_model.output_path.write_bytes(
        b"existing media"
    )

    request = replace(
        request_model,
        overwrite=True,
    )

    def report(percentage):
        if percentage >= 99.0:
            cancellation.set()

    with pytest.raises(OperationCancelledError):
        engine.download(
            request,
            is_cancelled=cancellation.is_set,
            on_progress=report,
        )

    assert request.output_path.read_bytes() == (
        b"existing media"
    )

    assert_no_staging_files(request)


def test_cancellation_callback_forwarded(
    engine,
    request_model,
):
    def cancelled():
        return False

    engine.download(
        request_model,
        is_cancelled=cancelled,
    )

    calls = (
        engine._extraction_engine.extract_executable,
        engine._process_runner.run,
        engine._media_processor.verify_source,
        engine._media_processor.verify_output,
    )

    for target in calls:
        assert (
            target.call_args.kwargs["is_cancelled"]
            is cancelled
        )


def test_subprocess_cancellation_propagated(
    engine,
    request_model,
):
    engine._process_runner.run.side_effect = (
        OperationCancelledError("Cancelled")
    )

    with pytest.raises(OperationCancelledError):
        engine.download(request_model)

    engine._media_processor.verify_source.assert_not_called()

    assert_no_staging_files(request_model)