import pytest

from app.config import ScoreWeights
from app.crawler.frontier import (
    Frontier,
    keyword_bonus,
    locale_of,
    low_value_penalty,
    score_url,
    section_of,
)

W = ScoreWeights()
BASE = "https://example.com"


@pytest.mark.parametrize(
    ("path", "bonus"),
    [
        ("/about", 1.0),
        ("/pricing", 1.0),
        ("/en/contact-us", 1.0),  # locale prefix is ignored
        ("/products/widget", 1.0),
        ("/blog/about-our-trip", 0.0),  # keyword only counts as a whole segment
        ("/blog/post", 0.0),
        ("/a/b/faq", 0.0),  # only the first two segments count
    ],
)
def test_keyword_bonus(path: str, bonus: float) -> None:
    assert keyword_bonus(BASE + path) == bonus


@pytest.mark.parametrize(
    ("path", "penalty"),
    [
        ("/blog/page/7", 1.0),
        ("/tag/python", 1.0),
        ("/category/news/", 1.0),
        ("/2024/05/hello", 1.0),
        ("/search?q=x", 1.0),
        ("/products?sort=price", 0.5),
        ("/about", 0.0),
    ],
)
def test_low_value_penalty(path: str, penalty: float) -> None:
    assert low_value_penalty(BASE + path) == penalty


def test_locale_of() -> None:
    assert locale_of(BASE + "/fr/about") == "fr"
    assert locale_of(BASE + "/pt-br/") == "pt-br"
    assert locale_of(BASE + "/blog/x") is None


def test_score_prefers_key_topics_over_pagination() -> None:
    about = score_url(BASE + "/about", 1, 1, None, None, W)
    pricing = score_url(BASE + "/pricing", 1, 1, None, None, W)
    page7 = score_url(BASE + "/blog/page/7", 2, 1, None, None, W)
    post = score_url(BASE + "/blog/my-post", 2, 1, None, None, W)
    assert about > post > page7
    assert pricing > post


def test_score_rewards_inlinks_and_sitemap_priority() -> None:
    lonely = score_url(BASE + "/x", 1, 1, None, None, W)
    popular = score_url(BASE + "/x", 1, 5, None, None, W)
    capped = score_url(BASE + "/x", 1, 50, None, None, W)
    in_sitemap = score_url(BASE + "/x", 1, 1, 1.0, None, W)
    assert popular > lonely
    assert capped == popular
    assert in_sitemap > lonely


def test_score_penalizes_foreign_locale_only() -> None:
    home_en = score_url(BASE + "/en/x", 1, 1, None, "en", W)
    foreign = score_url(BASE + "/fr/x", 1, 1, None, "en", W)
    assert home_en > foreign


def test_frontier_pops_highest_score_first() -> None:
    frontier = Frontier(W)
    for path, depth in [("/blog/page/7", 2), ("/blog/post", 2), ("/about", 1), ("/", 0)]:
        frontier.add(BASE + path, depth)
    order = []
    while (entry := frontier.pop()) is not None:
        order.append(entry.url.removeprefix(BASE))
    assert order.index("/about") < order.index("/blog/post") < order.index("/blog/page/7")
    assert len(frontier) == 0
    assert not frontier


def test_frontier_rescores_on_new_inlinks_and_keeps_shallowest_depth() -> None:
    frontier = Frontier(W)
    frontier.add(BASE + "/x", 3)
    frontier.add(BASE + "/y", 3)
    for _ in range(4):
        frontier.add(BASE + "/y", 2)  # more inlinks, shallower
    first = frontier.pop()
    assert first is not None and first.url == BASE + "/y"
    assert first.depth == 2 and first.inlinks == 5
    assert len(frontier) == 1


def test_frontier_ignores_done_urls_and_tracks_seen() -> None:
    frontier = Frontier(W)
    frontier.add(BASE + "/a", 1)
    frontier.mark_done(BASE + "/a")
    frontier.add(BASE + "/a", 1)
    assert frontier.pop() is None
    assert frontier.seen(BASE + "/a")
    assert not frontier.seen(BASE + "/b")


def test_sitemap_seed_does_not_count_as_inlink() -> None:
    frontier = Frontier(W)
    frontier.add(BASE + "/s", 1, from_link=False, sitemap_priority=0.4)
    frontier.add(BASE + "/s", 1, from_link=False, sitemap_priority=0.9)
    entry = frontier.pop()
    assert entry is not None
    assert entry.inlinks == 0
    assert entry.sitemap_priority == 0.9


def test_section_of() -> None:
    assert section_of(BASE + "/jobs/type/cloud/") == "jobs"
    assert section_of(BASE + "/en/blog/post") == "blog"
    assert section_of(BASE + "/about") == ""  # top-level pages are not a section
    assert section_of(BASE + "/") == ""


def test_diversity_spreads_picks_across_sections() -> None:
    frontier = Frontier(W)
    for i in range(6):
        frontier.add(f"{BASE}/jobs/listing-{i}", 2)  # keyword section, high score
    frontier.add(BASE + "/news/launch", 2)  # lower score, different section
    order = []
    while (entry := frontier.pop()) is not None:
        order.append(entry.url.removeprefix(BASE))
    jobs = [u for u in order if u.startswith("/jobs/")]
    # Without the penalty /news would come last; with it, it beats the later job pages.
    assert order.index("/news/launch") < order.index(jobs[4])


def test_take_removes_a_specific_url() -> None:
    frontier = Frontier(W)
    frontier.add(BASE + "/", 0, from_link=False)
    frontier.add(BASE + "/about", 1)  # scores higher than the home page
    taken = frontier.take(BASE + "/")
    assert taken is not None and taken.url == BASE + "/"
    assert frontier.take(BASE + "/") is None
    assert frontier.take(BASE + "/unknown") is None
    next_entry = frontier.pop()
    assert next_entry is not None and next_entry.url == BASE + "/about"
