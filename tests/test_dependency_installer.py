import pytest
from xenon.core.errors import OperationError
from xenon.tools.installer import checksum, extract_pair
import zipfile
from unittest.mock import Mock


def test_checksum_exact_name():
    assert checksum('a' * 64 + '  yt-dlp.exe', 'yt-dlp.exe') == 'a' * 64


def test_checksum_missing():
    with pytest.raises(OperationError):
        checksum('a' * 64 + '  other.exe', 'yt-dlp.exe')


def test_extract_fixed_paths(tmp_path):
    archive = tmp_path / 'archive.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        output.writestr('release/bin/ffmpeg.exe', b'ffmpeg')
        output.writestr('release/bin/ffprobe.exe', b'ffprobe')
        output.writestr('../escape', b'ignored')
    extract_pair(Mock(), archive, tmp_path / 'bin')
    assert (tmp_path / 'bin/ffmpeg.exe').read_bytes() == b'ffmpeg'
    assert not (tmp_path / 'escape').exists()
