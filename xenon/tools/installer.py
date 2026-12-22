"""First-install staging for managed dependencies."""
import hashlib
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from xenon.core.errors import OperationError

from xenon.tools.ffmpeg_locator import FFmpegLocator
from xenon.tools.ytdlp_locator import YtDlpLocator

FFMPEG = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
YTDLP = 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/'
LIMIT = 512 * 1024 * 1024


def download(context, url, destination, limit):
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(url, timeout=15) as response, destination.open('xb') as output:
        if not response.geturl().startswith('https://'):
            raise OperationError('Insecure download redirect.')
        while True:
            context.raise_if_cancelled()
            chunk = response.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise OperationError('Download exceeds size limit.')
            digest.update(chunk)
            output.write(chunk)
    return digest.hexdigest()


def checksum(text, name=None):
    matches = []
    for line in text.splitlines():
        fields = line.split()
        if fields and re.fullmatch(r'[a-fA-F0-9]{64}', fields[0]):
            if name is None or (len(fields) == 2 and fields[1].lstrip('*') == name):
                matches.append(fields[0].lower())
    if len(matches) != 1:
        raise OperationError('Missing or ambiguous checksum.')
    return matches[0]


def extract_pair(context, archive, destination):
    destination.mkdir()
    with zipfile.ZipFile(archive) as source:
        for name in ('ffmpeg.exe', 'ffprobe.exe'):
            matches = [i for i in source.infolist() if i.filename.split('/')[-2:] == ['bin', name]]
            if len(matches) != 1:
                raise OperationError('Missing or duplicate executable in archive.')
            member = matches[0]
            mode = stat.S_IFMT(member.external_attr >> 16)
            if mode not in (0, stat.S_IFREG) or not 0 < member.file_size <= LIMIT:
                raise OperationError('Invalid archive executable.')
            with source.open(member) as stream, (destination / name).open('xb') as output:
                while True:
                    context.raise_if_cancelled()
                    chunk = stream.read(65536)
                    if not chunk:
                        break
                    output.write(chunk)


def install(context, root: Path, tool: str):
    if tool not in ('ffmpeg', 'yt-dlp'):
        raise OperationError('Unknown dependency.')

    root.mkdir(parents=True, exist_ok=True)
    target = root / tool

    if target.exists() or target.is_symlink():
        raise OperationError('Managed installation already exists.')

    with tempfile.TemporaryDirectory(
        prefix='.install-', dir=root
    ) as temporary:
        work = Path(temporary)
        manifest = work / 'checksum'
        payload = work / 'payload'

        url = (
            FFMPEG if tool == 'ffmpeg'
            else YTDLP + 'yt-dlp.exe'
        )
        manifest_url = (
            FFMPEG + '.sha256' if tool == 'ffmpeg'
            else YTDLP + 'SHA2-256SUMS'
        )

        download(context, manifest_url, manifest, 65536)

        expected = checksum(
            manifest.read_text(encoding='utf-8'),
            None if tool == 'ffmpeg' else 'yt-dlp.exe',
        )

        actual = download(context, url, payload, LIMIT)

        if actual != expected:
            raise OperationError('Download checksum mismatch.')

        context.report_progress(80)

        staged = work / 'staged'
        staged.mkdir()

        if tool == 'ffmpeg':
            directory = staged / 'bin'
            extract_pair(context, payload, directory)

            context.raise_if_cancelled()

            if FFmpegLocator._validate_directory(
                directory, 'managed'
            ) is None:
                raise OperationError(
                    'Staged FFmpeg installation failed validation.'
                )
        else:
            executable = staged / 'yt-dlp.exe'
            shutil.move(payload, executable)

            context.raise_if_cancelled()

            if YtDlpLocator._validate_executable(
                executable, 'managed'
            ) is None:
                raise OperationError(
                    'Staged yt-dlp installation failed validation.'
                )

        context.raise_if_cancelled()
        context.report_progress(95)

        if target.exists() or target.is_symlink():
            raise OperationError(
                'Managed installation already exists.'
            )

        staged.rename(target)

    context.report_progress(100)
    return target
