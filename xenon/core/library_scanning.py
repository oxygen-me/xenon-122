"""Discovery of ordinary local media files."""

import stat
from pathlib import Path

from xenon.core.errors import ValidationError
from xenon.core.local_paths import validate_local_path

MEDIA_EXTENSIONS = frozenset(
    '.mp4 .mkv .mov .avi .webm .m4v .mpg .mpeg .ts .m2ts .wmv .flv '
    '.mp3 .wav .flac .aac .m4a .ogg .opus .wma .aiff .ac3 .mka'.split()
)


def inspect_path(path: Path):
    """Reject reparse points in the path and its ancestors."""
    validate_local_path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise ValidationError('Expected an absolute local path.')
    for component in (*reversed(path.parents), path):
        result = component.lstat()
        if stat.S_ISLNK(result.st_mode) or (
            getattr(result, 'st_file_attributes', 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValidationError('Reparse points are not supported.')
    return result


def discover_files(paths, *, check_cancelled, on_error):
    """Yield candidates without following directory links."""
    stack = [(path, True) for path in reversed(paths)]
    seen = set()
    while stack:
        check_cancelled()
        path, explicit = stack.pop()
        try:
            result = inspect_path(path)
            key = str(path).lower()
            if key in seen:
                continue
            if stat.S_ISDIR(result.st_mode):
                seen.add(key)
                children = []
                for child in path.iterdir():
                    check_cancelled()
                    children.append((child, False))
                stack.extend(reversed(children))
            elif stat.S_ISREG(result.st_mode):
                if explicit or path.suffix.lower() in MEDIA_EXTENSIONS:
                    seen.add(key)
                    yield path
            elif explicit:
                raise ValidationError('Expected a regular file or directory.')
        except (OSError, ValidationError) as error:
            on_error(path, str(error))
