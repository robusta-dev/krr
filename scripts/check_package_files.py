#!/usr/bin/env python3
"""Fail when a built package holds a file that git does not track.

    check_package_files.py [--root DIR] [--strip PREFIX]... [--allow GLOB]...
                           [--dependency CHART_ARCHIVE]... ARCHIVE...

Each file in ARCHIVE must be a file git tracks under DIR (default: the current
directory). Tar archives (.tgz, .tar.gz: Helm charts, sdists) have one top-level
folder, which is dropped before comparing. --strip PREFIX also accepts a tracked
path with PREFIX removed, for a wheel built from a src/ layout. --allow GLOB
accepts files the build generates or downloads. --dependency accepts the files of
a Helm dependency archive, which helm package unpacks under charts/. Files the
build always generates are accepted without --allow: a wheel's *.dist-info/, and
the PKG-INFO and setup.py of an sdist (.tar.gz; Helm writes .tgz).

A file that ARCHIVE holds more than once fails the check too: helm package writes
a dependency twice when its unpacked folder sits next to its archive in charts/.
"""

import argparse
import fnmatch
import posixpath
import subprocess
import sys
import tarfile
import zipfile
from typing import Iterable, List, Set, Tuple


def archive_files(path: str) -> List[Tuple[str, str]]:
    """(name in the archive, path to compare with git) for each file."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            names = [i.filename for i in zf.infolist() if not i.is_dir()]
        return [(n, posixpath.normpath(n)) for n in names]
    with tarfile.open(path, "r:*") as tf:
        names = [m.name for m in tf.getmembers() if not m.isdir()]
    files = []
    for name in names:
        parts = posixpath.normpath(name).split("/", 1)
        # A member at the top level has no folder to drop; keep it so it is reported.
        files.append((name, parts[1] if len(parts) == 2 else parts[0]))
    return files


def tracked_files(root: str, strip: Iterable[str]) -> Set[str]:
    cmd = ["git", "-C", root, "ls-files", "-z"]
    out = subprocess.run(cmd, check=True, capture_output=True).stdout.decode()
    tracked = {p for p in out.split("\0") if p}
    for prefix in strip:
        n = len(prefix)
        tracked |= {p[n:] for p in tracked if p.startswith(prefix)}
    return tracked


def generated(path: str, name: str) -> bool:
    if zipfile.is_zipfile(path):
        top, sep, _ = name.partition("/")
        return bool(sep) and top.endswith(".dist-info")
    return path.endswith(".tar.gz") and name in ("PKG-INFO", "setup.py")


def dependency_files(archives: Iterable[str]) -> Set[str]:
    files: Set[str] = set()
    for path in archives:
        with tarfile.open(path, "r:*") as tf:
            names = [m.name for m in tf.getmembers() if not m.isdir()]
        files |= {posixpath.join("charts", posixpath.normpath(n)) for n in names}
    return files


def unexpected_files(
    path: str,
    files: Iterable[Tuple[str, str]],
    tracked: Set[str],
    allow: List[str],
) -> List[str]:
    bad = []
    for name, norm in files:
        if norm in tracked:
            continue
        if generated(path, norm) or any(fnmatch.fnmatchcase(norm, g) for g in allow):
            continue
        bad.append(name)
    return bad


def repeated_files(files: Iterable[Tuple[str, str]]) -> List[str]:
    seen: Set[str] = set()
    repeated = []
    for name, norm in files:
        if norm in seen and name not in repeated:
            repeated.append(name)
        seen.add(norm)
    return repeated


def error(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--strip", action="append", default=[])
    parser.add_argument("--allow", action="append", default=[])
    parser.add_argument("--dependency", action="append", default=[])
    parser.add_argument("archives", nargs="+")
    args = parser.parse_args(argv)

    try:
        tracked = tracked_files(args.root, args.strip)
    except (OSError, subprocess.CalledProcessError) as e:
        error(f"cannot list the files git tracks in {args.root}: {e}")
        return 2
    if not tracked:
        error(f"git tracks no files in {args.root}")
        return 2
    try:
        tracked |= dependency_files(args.dependency)
    except (OSError, tarfile.TarError) as e:
        error(f"cannot read a dependency archive: {e}")
        return 2

    failed = False
    for path in args.archives:
        try:
            files = archive_files(path)
        except (OSError, tarfile.TarError, zipfile.BadZipFile) as e:
            error(f"cannot read {path}: {e}")
            failed = True
            continue
        if not files:
            error(f"{path} holds no files")
            failed = True
            continue
        untracked = unexpected_files(path, files, tracked, args.allow)
        problems = [
            ("holds files that git does not track", untracked),
            ("holds files more than once", repeated_files(files)),
        ]
        for problem, names in problems:
            if names:
                error(f"{path} {problem}:")
                for name in names:
                    print(f"  {name}", file=sys.stderr)
                failed = True
        if not any(names for _, names in problems):
            print(f"{path}: every file is tracked by git")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
