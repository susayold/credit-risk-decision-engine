from __future__ import annotations

import argparse
import os
import stat
import tempfile
import zipfile
from pathlib import Path


SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
SKIP_FILES = {".git", ".ds_store", "thumbs.db"}


def _inspect(path: Path, *, missing_ok: bool = False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise ValueError(f"Links and reparse points are not allowed: {path}")
    return info


def _absolute_unlinked(path: Path) -> Path:
    if ".." in path.parts:
        raise ValueError("Use source and ZIP paths without parent traversal")
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        _inspect(part, missing_ok=True)
    return path.resolve()


def _collect_files(source: Path) -> list[tuple[Path, str]]:
    entries, occupied = [], {}

    def register(path):
        relative = path.relative_to(source)
        if any("\\" in part or part.rstrip(" .") != part for part in relative.parts):
            raise ValueError(f"Non-portable ZIP path: {relative}")
        arcname = relative.as_posix()
        portable_key = arcname.casefold()
        if portable_key in occupied:
            raise ValueError(f"Case-colliding ZIP path: {arcname} and {occupied[portable_key]}")
        occupied[portable_key] = arcname
        return arcname

    def walk_error(error):
        raise error

    for current, folders, files in os.walk(source, followlinks=False, onerror=walk_error):
        folders[:] = sorted(name for name in folders if name.casefold() not in SKIP_DIRS)
        base = Path(current)
        for directory in folders:
            if not stat.S_ISDIR(_inspect(base / directory).st_mode):
                raise ValueError(f"Non-directory in staging tree: {base / directory}")
            register(base / directory)
        for name in sorted(files):
            if name.casefold() in SKIP_FILES or name.casefold().endswith((".pyc", ".pyo")):
                continue
            path = base / name
            if not stat.S_ISREG(_inspect(path).st_mode):
                raise ValueError(f"Only regular staged files can be packaged: {path}")
            entries.append((path, register(path)))
    if not entries:
        raise ValueError("The staging directory has no regular release files")
    return entries


def _check_destination(target: Path) -> None:
    info = _inspect(target, missing_ok=True)
    if info is not None and not stat.S_ISREG(info.st_mode):
        raise ValueError("Existing ZIP destination must be a regular file")


def package_directory(source_dir: Path, output_zip: Path) -> int:
    source_dir = _absolute_unlinked(source_dir)
    output_zip = _absolute_unlinked(output_zip)
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source_dir}")
    if output_zip.is_relative_to(source_dir):
        raise ValueError("ZIP destination must be outside the staging directory")
    _check_destination(output_zip)
    entries = _collect_files(source_dir)

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=output_zip.parent, prefix=".portable-", suffix=".zip", delete=False,
    ) as temporary:
        candidate = Path(temporary.name)
    try:
        with zipfile.ZipFile(candidate, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_path, archive_name in entries:
                if not stat.S_ISREG(_inspect(file_path).st_mode):
                    raise ValueError(f"Staged file changed before archiving: {file_path}")
                archive.write(file_path, archive_name)

        with zipfile.ZipFile(candidate, "r") as archive:
            if archive.namelist() != [name for _, name in entries] or archive.testzip() is not None:
                raise ValueError("ZIP inventory or content check failed")
        _absolute_unlinked(output_zip)
        _check_destination(output_zip)
        os.replace(candidate, output_zip)
    finally:
        candidate.unlink(missing_ok=True)
    return len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package an already-reviewed staging directory into a portable ZIP."
    )
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output_zip", type=Path)
    args = parser.parse_args()
    try:
        file_count = package_directory(args.source_dir, args.output_zip)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(f"Created {args.output_zip} with {file_count} files and portable forward-slash paths.")


if __name__ == "__main__":
    main()
