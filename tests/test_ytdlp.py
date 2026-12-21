"""Tests for yt-dlp remote media extraction."""

import json
import subprocess

from threading import Event
from unittest.mock import Mock

import pytest

from xenon.core.errors import (
    ValidationError,
    OperationCancelledError,
    YtDlpNotFoundError,
    YtDlpExecutionError,
    YtDlpExtractionError,
    YtDlpParseError,
)
from xenon.core.remote_media import (
    RemoteMediaInfo,
    RemoteFormatType,
)
from xenon.engines.ytdlp import YtDlpEngine
from xenon.tools.ytdlp_locator import (
    YtDlpInstallation,
    YtDlpLocator,
)


URL = "https://example.com/media"


@pytest.fixture
def raw_media():
    return {
        "id": "example123",
        "title": "Example media",
        "duration": 120.5,
        "formats": [
            {
                "format_id": "22",
                "ext": "mp4",
                "vcodec": "h264",
                "acodec": "aac",
                "width": 1280,
                "height": 720,
            },
        ],
    }


@pytest.fixture
def locator(tmp_path):
    locator = Mock(spec=YtDlpLocator)

    locator.locate.return_value = YtDlpInstallation(
        executable_path=tmp_path / "yt-dlp.exe",
        version="2026.01.01",
        source="configured",
    )

    return locator


@pytest.fixture
def engine(locator):
    return YtDlpEngine(locator)


@pytest.fixture
def process(raw_media):
    return subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout=json.dumps(raw_media),
        stderr="",
    )


@pytest.fixture
def capture(monkeypatch, process):
    capture = Mock(return_value=process)

    monkeypatch.setattr(
        "xenon.engines.ytdlp.run_managed",
        capture,
    )

    return capture


def test_extract_raw_returns_dictionary(
    engine,
    raw_media,
    capture,
):
    result = engine.extract_raw(URL)

    assert result == raw_media


def test_extract_returns_media_info(
    engine,
    capture,
):
    result = engine.extract(URL)

    assert isinstance(result, RemoteMediaInfo)

    assert result.url == URL
    assert result.media_id == "example123"
    assert result.title == "Example media"
    assert result.duration == 120.5

    assert len(result.formats) == 1

    format_info = result.formats[0]

    assert format_info.format_id == "22"
    assert format_info.width == 1280
    assert format_info.height == 720

    assert (
        format_info.format_type
        == RemoteFormatType.VIDEO_AUDIO
    )


def test_extract_uses_discovered_installation(
    engine,
    locator,
    capture,
):
    engine.extract(URL)

    locator.locate.assert_called_once_with()

    command = capture.call_args.args[0]

    assert command[0] == str(
        locator.locate.return_value.executable_path
    )


def test_extract_executable_returns_media_info(
    engine,
    tmp_path,
    capture,
):
    executable = tmp_path / "custom-yt-dlp.exe"

    result = engine.extract_executable(
        executable,
        URL,
    )

    assert isinstance(result, RemoteMediaInfo)
    assert result.media_id == "example123"


def test_extract_executable_bypasses_locator(
    engine,
    locator,
    tmp_path,
    capture,
):
    executable = tmp_path / "custom-yt-dlp.exe"

    engine.extract_executable(
        executable,
        URL,
    )

    locator.locate.assert_not_called()

    command = capture.call_args.args[0]

    assert command[0] == str(executable)


def test_extraction_command(
    engine,
    locator,
    capture,
):
    engine.extract_raw(URL)

    command = capture.call_args.args[0]

    executable = (
        locator.locate.return_value.executable_path
    )

    assert command == [
        str(executable),
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cache-dir",
        "--no-playlist",
        "--simulate",
        "--skip-download",
        "--dump-single-json",
        "--no-progress",
        "--no-color",
        "--encoding",
        "utf-8",
        "--socket-timeout",
        "15",
        "--retries",
        "2",
        "--extractor-retries",
        "2",
        "--",
        URL,
    ]


def test_managed_capture_configuration(engine, capture):
    engine.extract_raw(URL)
    assert capture.call_args.kwargs == {"is_cancelled": None}


def test_url_passed_as_single_argument(
    engine,
    capture,
):
    url = (
        "https://example.com/watch"
        "?v=example&source=test"
    )

    engine.extract_raw(url)

    command = capture.call_args.args[0]

    assert command[-2:] == ["--", url]


def test_successful_extraction_calls_capture_once(engine, capture):
    engine.extract_raw(URL)
    capture.assert_called_once()


def test_successful_extraction_with_warnings(
    engine,
    process,
    raw_media,
    capture,
):
    process.stdout = json.dumps(raw_media)
    process.stderr = "WARNING: Example extractor warning"

    result = engine.extract_raw(URL)

    assert result == raw_media


def test_drm_metadata_preserved(
    engine,
    process,
    raw_media,
    capture,
):
    raw_media["formats"][0]["has_drm"] = True

    process.stdout = json.dumps(raw_media)
    process.stderr = ""

    result = engine.extract(URL)

    assert len(result.formats) == 1
    assert result.formats[0].has_drm is True


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "invalid",
        "https://",
        "file:///example.mp4",
        "ftp://example.com/media",
        "https://example.com/media file",
        "https://user:password@example.com/media",
    ],
)
def test_invalid_url_rejected_before_discovery(
    engine,
    locator,
    capture,
    url,
):
    with pytest.raises(ValidationError):
        engine.extract_raw(url)

    locator.locate.assert_not_called()
    capture.assert_not_called()


def test_extract_executable_rejects_invalid_url(
    engine,
    locator,
    tmp_path,
    capture,
):
    with pytest.raises(ValidationError):
        engine.extract_executable(
            tmp_path / "yt-dlp.exe",
            "invalid",
        )

    locator.locate.assert_not_called()
    capture.assert_not_called()


def test_missing_installation(
    engine,
    locator,
    capture,
):
    locator.locate.return_value = None

    with pytest.raises(
        YtDlpNotFoundError,
        match="yt-dlp is not available",
    ):
        engine.extract_raw(URL)

    capture.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        OSError("Cannot start process"),
        FileNotFoundError("Executable missing"),
        PermissionError("Access denied"),
    ],
)
def test_process_start_failure(
    engine,
    capture,
    error,
):
    capture.side_effect = error

    with pytest.raises(
        YtDlpExecutionError,
        match="Failed to execute yt-dlp",
    ) as raised:
        engine.extract_raw(URL)

    assert raised.value.__cause__ is error


def test_extraction_failure_reports_stderr(
    engine,
    process,
    capture,
):
    process.returncode = 1
    process.stdout = ""
    process.stderr = "ERROR: Unsupported URL"

    with pytest.raises(
        YtDlpExtractionError,
        match="Unsupported URL",
    ):
        engine.extract_raw(URL)


@pytest.mark.parametrize(
    "stderr",
    [
        "",
        " ",
        "\n\t",
    ],
)
def test_extraction_failure_without_stderr(
    engine,
    process,
    capture,
    stderr,
):
    process.returncode = 2

    process.stdout = ""
    process.stderr = stderr

    with pytest.raises(
        YtDlpExtractionError,
        match="yt-dlp exited with code 2",
    ):
        engine.extract_raw(URL)


def test_extraction_failure_takes_precedence_over_json(
    engine,
    process,
    raw_media,
    capture,
):
    process.returncode = 1

    process.stdout = json.dumps(raw_media)
    process.stderr = "Extraction failed"

    with pytest.raises(YtDlpExtractionError):
        engine.extract_raw(URL)


def test_capture_failure(engine, capture):
    error = OSError("Pipe failure")
    capture.side_effect = error
    with pytest.raises(YtDlpExecutionError, match="Pipe failure") as raised:
        engine.extract_raw(URL)
    assert raised.value.__cause__ is error


@pytest.mark.parametrize(
    "output",
    [
        "",
        " ",
        "invalid JSON",
        "{",
        '{"id": "example"',
        "{}\n{}",
        "<html>Example</html>",
    ],
)
def test_invalid_json(
    engine,
    process,
    capture,
    output,
):
    process.stdout = output
    process.stderr = ""

    with pytest.raises(
        YtDlpParseError,
        match="yt-dlp returned invalid JSON",
    ):
        engine.extract_raw(URL)


@pytest.mark.parametrize(
    "value",
    [
        [],
        [1, 2],
        None,
        True,
        False,
        123,
        "example",
    ],
)
def test_unexpected_json_structure(
    engine,
    process,
    capture,
    value,
):
    process.stdout = json.dumps(value)
    process.stderr = ""

    with pytest.raises(
        YtDlpParseError,
        match="yt-dlp returned an invalid response",
    ):
        engine.extract_raw(URL)


def test_raw_extraction_preserves_empty_dictionary(
    engine,
    process,
    capture,
):
    process.stdout = "{}"
    process.stderr = ""

    assert engine.extract_raw(URL) == {}


def test_typed_extraction_rejects_empty_dictionary(
    engine,
    process,
    capture,
):
    process.stdout = "{}"
    process.stderr = ""

    with pytest.raises(YtDlpParseError):
        engine.extract(URL)


def test_unicode_metadata(
    engine,
    process,
    raw_media,
    capture,
):
    raw_media["title"] = "日本語 — Café"

    process.stdout = json.dumps(
            raw_media,
            ensure_ascii=False,
        )
    process.stderr = ""

    result = engine.extract(URL)

    assert result.title == "日本語 — Café"


def test_json_surrounding_whitespace(
    engine,
    process,
    raw_media,
    capture,
):
    process.stdout = f"\n  {json.dumps(raw_media)}  \n"
    process.stderr = ""

    assert engine.extract_raw(URL) == raw_media


def test_raw_extraction_preserves_playlist_response(
    engine,
    process,
    capture,
):
    data = {
        "_type": "playlist",
        "id": "example",
        "title": "Example playlist",
        "entries": [],
    }

    process.stdout = json.dumps(data)
    process.stderr = ""

    assert engine.extract_raw(URL) == data


def test_typed_extraction_rejects_playlist(
    engine,
    process,
    capture,
):
    data = {
        "_type": "playlist",
        "id": "example",
        "title": "Example playlist",
        "entries": [],
    }

    process.stdout = json.dumps(data)
    process.stderr = ""

    with pytest.raises(
        YtDlpExtractionError,
        match="Playlist and multi-video",
    ):
        engine.extract(URL)


def test_typed_extraction_rejects_live_media(
    engine,
    process,
    raw_media,
    capture,
):
    raw_media["is_live"] = True

    process.stdout = json.dumps(raw_media)
    process.stderr = ""

    with pytest.raises(
        YtDlpExtractionError,
        match="Live and upcoming media",
    ):
        engine.extract(URL)


def test_explicit_executable_uses_parser(
    engine,
    process,
    tmp_path,
    capture,
):
    process.stdout = "{}"
    process.stderr = ""

    with pytest.raises(YtDlpParseError):
        engine.extract_executable(
            tmp_path / "yt-dlp.exe",
            URL,
        )


def test_excessively_nested_json(
    engine,
    process,
    capture,
):
    output = (
        "[" * 10000
        + "0"
        + "]" * 10000
    )

    process.stdout = output
    process.stderr = ""

    with pytest.raises(YtDlpParseError):
        engine.extract_raw(URL)


@pytest.mark.parametrize(
    "method",
    [
        "extract",
        "extract_raw",
    ],
)
def test_cancellation_before_discovery(
    engine,
    locator,
    capture,
    method,
):
    extract = getattr(engine, method)

    with pytest.raises(OperationCancelledError):
        extract(
            URL,
            is_cancelled=lambda: True,
        )

    locator.locate.assert_not_called()
    capture.assert_not_called()


def test_explicit_executable_cancelled_before_execution(
    engine,
    locator,
    tmp_path,
    capture,
):
    with pytest.raises(OperationCancelledError):
        engine.extract_executable(
            tmp_path / "yt-dlp.exe",
            URL,
            is_cancelled=lambda: True,
        )

    locator.locate.assert_not_called()
    capture.assert_not_called()


def test_cancellation_during_discovery(
    engine,
    locator,
    capture,
):
    cancellation = Event()

    installation = locator.locate.return_value

    def locate():
        cancellation.set()
        return installation

    locator.locate.side_effect = locate

    with pytest.raises(OperationCancelledError):
        engine.extract_raw(
            URL,
            is_cancelled=cancellation.is_set,
        )

    locator.locate.assert_called_once_with()
    capture.assert_not_called()


def test_cancellation_precedes_missing_installation(
    engine,
    locator,
    capture,
):
    cancellation = Event()

    def locate():
        cancellation.set()
        return None

    locator.locate.side_effect = locate

    with pytest.raises(OperationCancelledError):
        engine.extract_raw(
            URL,
            is_cancelled=cancellation.is_set,
        )

    capture.assert_not_called()


def test_cancellation_during_execution(engine, capture):
    cancellation = Event()

    def execute(command, *, is_cancelled):
        cancellation.set()
        assert is_cancelled()
        raise OperationCancelledError("Subprocess execution was cancelled.")

    capture.side_effect = execute
    with pytest.raises(OperationCancelledError, match="Remote media extraction was cancelled"):
        engine.extract_raw(URL, is_cancelled=cancellation.is_set)
    capture.assert_called_once()


def test_capture_receives_cancellation_callback(engine, raw_media, capture):
    def cancelled():
        return False

    assert engine.extract_raw(URL, is_cancelled=cancelled) == raw_media
    capture.assert_called_once()
    assert capture.call_args.kwargs["is_cancelled"] is cancelled


@pytest.mark.parametrize("returncode", [0, 1])
def test_cancellation_after_capture(engine, process, capture, returncode):
    cancellation = Event()
    process.returncode = returncode

    def execute(command, *, is_cancelled):
        cancellation.set()
        return process

    capture.side_effect = execute
    with pytest.raises(OperationCancelledError):
        engine.extract_raw(URL, is_cancelled=cancellation.is_set)


def test_cancellation_after_json_decoding(
    engine,
    raw_media,
    capture,
    monkeypatch,
):
    cancellation = Event()

    def loads(output):
        cancellation.set()
        return raw_media

    monkeypatch.setattr(
        "xenon.engines.ytdlp.json.loads",
        loads,
    )

    with pytest.raises(OperationCancelledError):
        engine.extract_raw(
            URL,
            is_cancelled=cancellation.is_set,
        )


def test_cancellation_after_typed_parsing(
    engine,
    capture,
    monkeypatch,
):
    cancellation = Event()

    result = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example",
    )

    def parse(data, *, url):
        cancellation.set()
        return result

    monkeypatch.setattr(
        "xenon.engines.ytdlp.parse_remote_media",
        parse,
    )

    with pytest.raises(OperationCancelledError):
        engine.extract(
            URL,
            is_cancelled=cancellation.is_set,
        )


def test_explicit_executable_cancelled_after_parsing(
    engine,
    tmp_path,
    capture,
    monkeypatch,
):
    cancellation = Event()

    result = RemoteMediaInfo(
        url=URL,
        media_id="example",
        title="Example",
    )

    def parse(data, *, url):
        cancellation.set()
        return result

    monkeypatch.setattr(
        "xenon.engines.ytdlp.parse_remote_media",
        parse,
    )

    with pytest.raises(OperationCancelledError):
        engine.extract_executable(
            tmp_path / "yt-dlp.exe",
            URL,
            is_cancelled=cancellation.is_set,
        )


def test_cancellation_callback_failure_propagates(engine, capture):
    cancellation = Mock(return_value=False)

    def execute(command, *, is_cancelled):
        cancellation.side_effect = RuntimeError("Cancellation callback failed")
        is_cancelled()

    capture.side_effect = execute
    with pytest.raises(RuntimeError, match="Cancellation callback failed"):
        engine.extract_raw(URL, is_cancelled=cancellation)
    capture.assert_called_once()


def test_extraction_with_inactive_cancellation(
    engine,
    raw_media,
    capture,
):
    result = engine.extract_raw(
        URL,
        is_cancelled=lambda: False,
    )

    assert result == raw_media