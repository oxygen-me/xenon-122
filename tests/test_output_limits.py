import io
from collections import deque
from queue import Queue

import pytest

from xenon.tools.output_limits import bounded_lines, read_reporting_errors
from xenon.tools import managed_capture
from xenon.engines.ffmpeg_process import FFmpegProcessRunner
from xenon.core.errors import FFmpegExecutionError


@pytest.mark.parametrize("text, expected", [
    ("abcd\nnext\n", [("abcd", False), ("next", False)]),
    ("abcde\nnext\n", [("abcd", True), ("next", False)]),
    ("a" * 10000, [("aaaa", True)]),
    ("abc", [("abc", False)]),
    ("", []),
])
def test_bounded_lines(text, expected):
    assert list(bounded_lines(io.StringIO(text), 4)) == expected


def test_capture_limit(monkeypatch):
    monkeypatch.setattr(managed_capture, "CAPTURE_CHARACTER_LIMIT", 4)
    output, errors = [], Queue()
    managed_capture._read_stream(io.StringIO("abcde"), output, errors)
    assert not output
    with pytest.raises(OSError, match="exceeded"):
        managed_capture._check_reader_errors(errors)


def test_capture_exact_limit(monkeypatch):
    monkeypatch.setattr(managed_capture, "CAPTURE_CHARACTER_LIMIT", 4)
    output, errors = [], Queue()
    managed_capture._read_stream(io.StringIO("abcd"), output, errors)
    assert output == ["abcd"]
    assert errors.empty()


def test_complete_progress_queue():
    output = Queue(maxsize=2)
    FFmpegProcessRunner()._read_stdout(io.StringIO(
        "frame=1\nprogress=continue\nframe=2\nprogress=continue\nframe=3\nprogress=end\n"
    ), output)
    assert output.get_nowait().frame == 2
    last = output.get_nowait()
    assert last.frame == 3 and last.ended


def test_diagnostic_line_limit():
    output = deque()
    runner = FFmpegProcessRunner()
    runner._read_stderr(io.StringIO("x" * 100000 + "\nlast\n"), output)
    assert list(output) == ["x" * runner.ERROR_LINE_LIMIT, "last"]


def test_reader_close_failure():
    class Broken(io.StringIO):
        def close(self):
            if not self.closed:
                super().close()
                raise OSError("close failed")

    errors = Queue()

    read_reporting_errors(
        lambda stream: None,
        Broken(),
        errors,
    )

    with pytest.raises(
        FFmpegExecutionError,
        match="close failed",
    ):
        FFmpegProcessRunner._check_reader_errors(errors)
