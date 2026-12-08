"""Duplicate detection.

Exact duplicates: SHA-256 of normalized text.
Near duplicates: 64-bit SimHash over word 3-shingles. Two pages whose
fingerprints differ in at most ``max_distance`` bits (default 6 of 64) are treated as the same
content (for example, the same article with a different date or footer).
"""

import hashlib
import re
from dataclasses import dataclass

WORD_RE = re.compile(r"\w+", re.UNICODE)
BITS = 64


def words(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def content_hash(text: str) -> str:
    return hashlib.sha256(" ".join(words(text)).encode("utf-8")).hexdigest()


def _hash64(value: str) -> int:
    return int.from_bytes(hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest(), "big")


def simhash(tokens: list[str], shingle: int = 3) -> int:
    """64-bit SimHash of ``tokens`` using overlapping word shingles."""
    if not tokens:
        return 0
    if len(tokens) < shingle:
        features = [" ".join(tokens)]
    else:
        features = [" ".join(tokens[i : i + shingle]) for i in range(len(tokens) - shingle + 1)]
    vector = [0] * BITS
    for feature in features:
        h = _hash64(feature)
        for bit in range(BITS):
            vector[bit] += 1 if (h >> bit) & 1 else -1
    return sum(1 << bit for bit in range(BITS) if vector[bit] > 0)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass(frozen=True)
class Fingerprint:
    content_hash: str
    simhash: int | None  # None for short pages: SimHash is unreliable on few words
    word_count: int


@dataclass(frozen=True)
class DuplicateMatch:
    original_url: str
    kind: str  # "exact" or "near"
    distance: int = 0


class DuplicateDetector:
    def __init__(self, min_words: int = 50, max_distance: int = 6) -> None:
        self._min_words = min_words
        self._max_distance = max_distance
        self._by_hash: dict[str, str] = {}
        self._simhashes: list[tuple[int, str]] = []

    def fingerprint(self, text: str) -> Fingerprint:
        tokens = words(text)
        digest = hashlib.sha256(" ".join(tokens).encode("utf-8")).hexdigest()
        sim = simhash(tokens) if len(tokens) >= self._min_words else None
        return Fingerprint(content_hash=digest, simhash=sim, word_count=len(tokens))

    def check(self, fingerprint: Fingerprint) -> DuplicateMatch | None:
        original = self._by_hash.get(fingerprint.content_hash)
        if original is not None:
            return DuplicateMatch(original_url=original, kind="exact")
        if fingerprint.simhash is not None:
            for other, url in self._simhashes:
                distance = hamming(fingerprint.simhash, other)
                if distance <= self._max_distance:
                    return DuplicateMatch(original_url=url, kind="near", distance=distance)
        return None

    def add(self, url: str, fingerprint: Fingerprint) -> None:
        self._by_hash.setdefault(fingerprint.content_hash, url)
        if fingerprint.simhash is not None:
            self._simhashes.append((fingerprint.simhash, url))
