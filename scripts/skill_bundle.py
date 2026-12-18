"""Stable public skill inventory and digest, shared by evaluation and coverage."""

import hashlib


def skill_files(directory):
    """Match the public-file filter used when staging native evaluations."""
    # Sort text components, not Path objects (which fold case on Windows).
    ordered = sorted(directory.rglob("*"), key=lambda f: f.relative_to(directory).parts)
    return [p for p in ordered if p.is_file() and not p.is_symlink()
            and not any(part.startswith(".") or part == "__pycache__"
                        for part in p.relative_to(directory).parts)]


def bundle_hash(directory):
    checksum = hashlib.sha256()
    for path in skill_files(directory):
        checksum.update(path.relative_to(directory).as_posix().encode() + b"\0")
        checksum.update(hashlib.sha256(path.read_bytes()).digest())
    return checksum.hexdigest()
