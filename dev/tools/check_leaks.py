"""Fail when a file in this repository names something that belongs to the private side.

The forbidden terms are the data source, the acquisition provider, storage and account identifiers.
They are listed as SHA-256 digests of the lower-cased term, so the list can be public without
spelling them out. This is a guard against accidents, not a secret: a short word's digest is easy to
reverse by guessing.

A term matches as a whole token, either a word (split on anything that is not a letter or digit) or
a dotted/hyphenated identifier, so both a domain's first label and a bucket name are caught.

A second pass refuses the source's feature wordings of ``src/silver/source_patterns.csv``: every run
of three to twelve words of a line, normalised as Silver does it, is compared by digest. Wordings of
one or two words are ordinary Spanish and pass; so does a wording that is split over two lines.

Usage: ``python dev/tools/check_leaks.py`` from the repository root; exit 1 on any leak.
"""

from __future__ import annotations

import csv
import hashlib
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DIGESTS_FILE = Path(__file__).with_name("forbidden_digests.txt")

PHRASES_FILE = REPO_ROOT / "src" / "silver" / "source_patterns.csv"

PHRASE_WORDS = range(3, 13)
_NUMBER = re.compile(r"[0-9]+([.,][0-9]+)*")
_SURROUNDING = " \t\"'`.,;:()[]{}|*<>«»“”"
_WORD = re.compile(r"[a-z0-9]+")
_IDENTIFIER = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)+")
_DIGEST_LINE = re.compile(r"[0-9a-f]{64}")


def load_digests(path: Path) -> set[str]:
    """Read one hex SHA-256 per line; ``#`` comments and blank lines are ignored."""
    digests: set[str] = set()
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if not _DIGEST_LINE.fullmatch(line):
            raise ValueError(f"{path}:{number}: not a lower-case hex SHA-256 digest")
        digests.add(line)
    return digests


def _tokens(line: str) -> Iterable[str]:
    lowered = line.lower()
    yield from _WORD.findall(lowered)
    yield from _IDENTIFIER.findall(lowered)


def find_leaks(text: str, digests: set[str]) -> list[int]:
    """Return the 1-based numbers of the lines that contain a forbidden token."""
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if any(hashlib.sha256(token.encode()).hexdigest() in digests for token in _tokens(line))
    ]


def load_phrase_digests(path: Path) -> set[str]:
    """Read the digests of the source's feature wordings."""
    with path.open(encoding="utf-8", newline="") as lines:
        return {row["pattern_sha256"] for row in csv.DictReader(lines)}


def normalised_wording(feature: str) -> str:
    """The wording of a feature, as ``src/silver/sql/feature_wording.sql`` defines it."""
    return _NUMBER.sub("#", feature.strip(" ")).lower()


def _phrases(line: str) -> Iterable[str]:
    """Every run of words, as written and without the quotes or punctuation around it."""
    words = normalised_wording(line).split()
    for start in range(len(words)):
        for count in PHRASE_WORDS:
            if start + count > len(words):
                break
            phrase = " ".join(words[start : start + count])
            yield phrase
            bare = phrase.strip(_SURROUNDING)
            if bare != phrase and len(bare.split()) >= PHRASE_WORDS.start:
                yield bare


def find_phrases(text: str, digests: set[str]) -> list[int]:
    """Return the 1-based numbers of the lines that write out a feature wording of the source."""
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if any(hashlib.sha256(phrase.encode()).hexdigest() in digests for phrase in _phrases(line))
    ]


def _utf8_or_empty(content: bytes) -> str:
    """The phrase digests are taken over UTF-8; a binary file holds no phrase to compare."""
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return ""


def _repository_files(repo: Path) -> list[str]:
    """Tracked files plus untracked ones not ignored, so a leak is caught before its first commit."""
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return [name for name in listing.stdout.decode().split("\0") if name]


def main(
    repo: Path = REPO_ROOT,
    digests_file: Path = DIGESTS_FILE,
    *,
    phrases_file: Path = PHRASES_FILE,
    files: list[str] | None = None,
    out: Callable[[str], None] = print,
) -> int:
    """Report every leaking line as ``path:line``, never the term itself; return the exit status."""
    digests = load_digests(digests_file)
    phrase_digests = load_phrase_digests(phrases_file)
    leaks = []
    for name in files if files is not None else _repository_files(repo):
        path = repo / name
        if not path.is_file():
            continue
        # latin-1 decodes any byte sequence, so a binary file is scanned rather than skipped.
        content = path.read_bytes()
        leaks.extend(
            f"forbidden term at {name}:{number}"
            for number in find_leaks(content.decode("latin-1"), digests)
        )
        leaks.extend(
            f"feature wording of the source at {name}:{number}"
            for number in find_phrases(_utf8_or_empty(content), phrase_digests)
        )
    for leak in leaks:
        out(leak)
    if leaks:
        out(f"{len(leaks)} line(s) name something that belongs to the private side.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
