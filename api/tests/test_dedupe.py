from app.crawler.dedupe import DuplicateDetector, content_hash, hamming, simhash, words

ARTICLE = (
    "Our company builds solar powered water pumps for small farms across Bangladesh. "
    "Each pump is designed to run all day without diesel, cutting costs for farmers "
    "and reducing emissions. We install, maintain and finance the pumps so that even "
    "the smallest farm can afford clean irrigation. Since 2019 we have installed more "
    "than four thousand pumps in twenty districts and trained local technicians to "
    "keep them running for many years."
)


def test_content_hash_ignores_case_and_whitespace() -> None:
    assert content_hash("Hello   World") == content_hash("hello world")
    assert content_hash("Hello world") != content_hash("Hello there")


def test_simhash_is_stable_and_close_for_small_edits() -> None:
    edited = ARTICLE.replace("four thousand", "five thousand")
    a, b = simhash(words(ARTICLE)), simhash(words(edited))
    assert a == simhash(words(ARTICLE))
    assert hamming(a, b) <= 6


def test_simhash_is_far_for_different_text() -> None:
    other = (
        "The annual conference on distributed databases returns to Dhaka this winter with "
        "talks about consensus protocols, storage engines, query planning, replication "
        "lag, observability, and the cost of running large clusters in the cloud. "
        "Registration opens next week and student tickets are free for the first day."
    )
    assert hamming(simhash(words(ARTICLE)), simhash(words(other))) > 10


def test_simhash_edge_cases() -> None:
    assert simhash([]) == 0
    assert simhash(["one", "two"]) == simhash(["one", "two"])


def test_detector_finds_exact_and_near_duplicates() -> None:
    detector = DuplicateDetector(min_words=50, max_distance=6)
    original = detector.fingerprint(ARTICLE)
    assert detector.check(original) is None
    detector.add("https://example.com/a", original)

    exact = detector.check(detector.fingerprint(ARTICLE.upper()))
    assert exact is not None and exact.kind == "exact"
    assert exact.original_url == "https://example.com/a"

    near = detector.check(detector.fingerprint(ARTICLE.replace("2019", "2018")))
    assert near is not None and near.kind == "near"
    assert near.distance <= 6


def test_short_pages_only_get_exact_checks() -> None:
    detector = DuplicateDetector(min_words=50)
    short = detector.fingerprint("Contact us at the office.")
    assert short.simhash is None and short.word_count == 5
    detector.add("https://example.com/contact", short)
    assert detector.check(detector.fingerprint("Contact us at the shop.")) is None
    assert detector.check(detector.fingerprint("contact us at the office")) is not None
