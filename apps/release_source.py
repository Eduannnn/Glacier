"""Validate and materialize Glacier source delivered by the signed OTA channel."""
import hashlib
import re
from pathlib import PurePosixPath

from preferences import decode

SOURCE_LIMIT = 1024 * 1024
SOURCE_FILES = {"flake.nix", "configuration.nix", "hardware-configuration.nix"}
SOURCE_DIRS = {"apps", "modules", "installer", "schema"}


def decode_source(data, manifest):
    version = manifest.get("sourceSequence")
    if type(version) is not int or version <= 0:
        raise ValueError("Invalid source release sequence.")
    if not data or len(data) > SOURCE_LIMIT or hashlib.sha256(data).hexdigest() != manifest.get("sourceSha256"):
        raise ValueError("Source bundle does not match the signed manifest.")
    files = decode(data)
    if not isinstance(files, dict) or not SOURCE_FILES <= files.keys():
        raise ValueError("The source bundle does not contain a Glacier configuration.")
    for name, contents in files.items():
        path = PurePosixPath(name)
        if (path.is_absolute() or name != path.as_posix() or ".." in path.parts
                or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in path.parts)
                or not (name in SOURCE_FILES or len(path.parts) > 1 and path.parts[0] in SOURCE_DIRS)
                or not isinstance(contents, str)):
            raise ValueError("Invalid file in the signed source bundle.")
    if any(str(parent) in files for name in files for parent in PurePosixPath(name).parents):
        raise ValueError("A source bundle path is both a file and a directory.")
    return files


def write_source(destination, files):
    for name, contents in files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")
