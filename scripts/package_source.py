#!/usr/bin/env python3
"""Create a deterministic, complete source distribution from a committed tree."""
import argparse
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile


def git(*args):
    return subprocess.check_output(["git", *args])


def package(commit, output):
    tree = {}
    for entry in git("ls-tree", "-rz", "--full-tree", commit).split(b"\0"):
        if not entry:
            continue
        info, raw_path = entry.split(b"\t", 1)
        mode, kind, oid = info.decode("ascii").split()
        path = raw_path.decode("utf-8")
        if path.startswith(".github/"):
            continue
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError(f"Unsupported source entry: {path}")
        tree[path] = (mode, oid)
    expected = git("show", f"{commit}:scripts/source_manifest.txt").decode().splitlines()
    if expected != sorted(set(expected)) or set(expected) != set(tree):
        raise ValueError(f"Source manifest mismatch: missing={sorted(set(tree)-set(expected))}, extra={sorted(set(expected)-set(tree))}")

    checksums = []
    with tarfile.open(output, "w", format=tarfile.USTAR_FORMAT) as archive:
        def add(path, data, mode):
            member = tarfile.TarInfo("nexus-source/" + path)
            member.size = len(data)
            member.mode = mode
            member.mtime = 946684800  # Fixed 2000-01-01 UTC; Fantom treats epoch zero as unset.
            member.uid = member.gid = 0
            member.uname = member.gname = ""
            archive.addfile(member, io.BytesIO(data))

        for path in expected:
            mode, oid = tree[path]
            data = git("cat-file", "blob", oid)
            checksums.append(f"{hashlib.sha256(data).hexdigest()}  {path}\n")
            add(path, data, int(mode[-3:], 8))
        add("SHA256SUMS", "".join(checksums).encode(), 0o644)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"{len(expected)} source files; {output.stat().st_size} bytes; SHA256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--commit", default="HEAD")
    args = parser.parse_args()
    package(args.commit, args.output)
