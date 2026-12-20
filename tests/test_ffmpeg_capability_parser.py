"""Tests for FFmpeg capability listing parsers."""

import pytest

from xenon.core.ffmpeg_capabilities import CodecType
from xenon.engines.ffmpeg_capability_parser import (
    parse_codecs,
    parse_formats,
    parse_hardware_accelerators,
)


ENCODER_OUTPUT = """
Encoders:
 V..... = Video
 A..... = Audio
 S..... = Subtitle
 .F.... = Frame-level multithreading
 ------
 V....D libx264              H.264 / AVC
 V....D libx265              H.265 / HEVC
 A..... aac                  AAC
 A....D flac                 FLAC
 S..... mov_text             Timed Text
"""

DECODER_OUTPUT = """
Decoders:
 V..... = Video
 A..... = Audio
 S..... = Subtitle
 ------
 VFS..D h264                 H.264 / AVC
 A....D aac                  AAC
 S..... subrip               SubRip subtitle
"""

MUXER_OUTPUT = """
File formats:
 D. = Demuxing supported
 .E = Muxing supported
 --
  E matroska        Matroska
  E mp4             MP4
  E wav             WAV / WAVE
"""

DEMUXER_OUTPUT = """
File formats:
 D. = Demuxing supported
 .E = Muxing supported
 --
 D  matroska,webm   Matroska / WebM
 D  mov,mp4,m4a     QuickTime / MOV
 D  wav             WAV / WAVE
"""

HWACCEL_OUTPUT = """
Hardware acceleration methods:
cuda
dxva2
qsv
d3d11va
vulkan
"""


def test_parse_encoders():
    encoders = parse_codecs(ENCODER_OUTPUT)

    assert len(encoders) == 5

    assert [
        encoder.name
        for encoder in encoders
    ] == [
        "libx264",
        "libx265",
        "aac",
        "flac",
        "mov_text",
    ]


def test_parse_decoders():
    decoders = parse_codecs(DECODER_OUTPUT)

    assert len(decoders) == 3
    assert decoders[0].name == "h264"
    assert decoders[0].flags == "VFS..D"


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ("V.....", CodecType.VIDEO),
        ("A.....", CodecType.AUDIO),
        ("S.....", CodecType.SUBTITLE),
    ],
)
def test_codec_type(flags, expected):
    codecs = parse_codecs(
        f"{flags} example Description"
    )

    assert codecs[0].codec_type == expected


def test_codec_description():
    codecs = parse_codecs(
        "V..... example A description with spaces"
    )

    assert (
        codecs[0].description
        == "A description with spaces"
    )


def test_codec_flags_preserved():
    codecs = parse_codecs(
        "VFS..D example Description"
    )

    assert codecs[0].flags == "VFS..D"


def test_duplicate_codecs():
    codecs = parse_codecs(
        """
        V..... example First
        V..... example Second
        """
    )

    assert len(codecs) == 1
    assert codecs[0].description == "First"


def test_invalid_codec_lines():
    assert parse_codecs(
        """
        Encoders:
        V..... = Video
        unrelated output
        V..... missing_description
        """
    ) == ()


def test_parse_muxers():
    muxers = parse_formats(MUXER_OUTPUT)

    assert len(muxers) == 3

    assert [
        muxer.name
        for muxer in muxers
    ] == [
        "matroska",
        "mp4",
        "wav",
    ]


def test_parse_demuxers():
    demuxers = parse_formats(DEMUXER_OUTPUT)

    assert len(demuxers) == 3

    assert demuxers[0].names == (
        "matroska",
        "webm",
    )


def test_format_aliases():
    formats = parse_formats(
        " D mov,mp4,m4a QuickTime"
    )

    assert formats[0].names == (
        "mov",
        "mp4",
        "m4a",
    )


def test_combined_format_flags():
    formats = parse_formats(
        " DE wav WAV / WAVE"
    )

    assert formats[0].name == "wav"


def test_format_description():
    formats = parse_formats(
        " E wav WAV / WAVE (Waveform Audio)"
    )

    assert (
        formats[0].description
        == "WAV / WAVE (Waveform Audio)"
    )


def test_duplicate_formats():
    formats = parse_formats(
        """
        E mp4 First
        E mp4 Second
        """
    )

    assert len(formats) == 1
    assert formats[0].description == "First"


def test_invalid_format_lines():
    assert parse_formats(
        """
        File formats:
        D. = Demuxing supported
        .E = Muxing supported
        unrelated output
        """
    ) == ()


def test_parse_hardware_accelerators():
    assert parse_hardware_accelerators(
        HWACCEL_OUTPUT
    ) == (
        "cuda",
        "dxva2",
        "qsv",
        "d3d11va",
        "vulkan",
    )


def test_duplicate_hardware_accelerators():
    assert parse_hardware_accelerators(
        """
        Hardware acceleration methods:
        cuda
        cuda
        qsv
        """
    ) == (
        "cuda",
        "qsv",
    )


def test_hardware_accelerator_header_required():
    assert parse_hardware_accelerators(
        "cuda\nqsv"
    ) == ()


def test_hardware_accelerator_invalid_lines():
    assert parse_hardware_accelerators(
        """
        Hardware acceleration methods:
        cuda
        unrelated output
        qsv
        """
    ) == (
        "cuda",
        "qsv",
    )


@pytest.mark.parametrize(
    "parser",
    [
        parse_codecs,
        parse_formats,
        parse_hardware_accelerators,
    ],
)
def test_empty_output(parser):
    assert parser("") == ()