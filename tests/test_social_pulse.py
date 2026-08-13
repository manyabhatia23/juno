"""Tests for the Social Pulse pipeline: stats, digest, markdown, and run.

Stats and markdown tests are pure (no network, no LLM). Digest tests use the
scripted FakeLLM. Run tests monkeypatch the connector functions.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import requests

from agora.llm.base import FakeLLM
from agora.pipeline.social_pulse import (
    AMBIGUITY_THRESHOLD,
    MIN_STATS_N,
    TOP_N_THREADS,
    _matches_query,
    bucket_width_days,
    compute_pulse_stats,
    label_pulse_digest,
    render_pulse_markdown,
    run_social_pulse,
    select_digest_sample,
)
from agora.store.evidence import EvidenceStore
from agora.types import Evidence

_NOW = datetime(2026, 7, 15, tzinfo=UTC)
_IN_WINDOW = (_NOW - timedelta(days=1)).isoformat()


def _ev(
    source: str, text: str, ev_id: str, *, created: str | None = _IN_WINDOW, **meta: Any
) -> Evidence:
    """Build an Evidence item with a source-appropriate creation time in meta.

    ``created`` defaults to an in-window timestamp so filtered stats keep the
    post. Pass ``created=None`` to build an undated post, or an out-of-window
    ISO string to exercise the window filter.
    """
    if created is not None:
        if source == "reddit":
            meta["created_utc"] = datetime.fromisoformat(created).timestamp()
        elif source == "youtube":
            meta["published_at"] = created
        else:
            meta["created_at"] = created
    return Evidence(id=ev_id, source_type=source, text=text, url=f"https://x/{ev_id}", meta=meta)


# ---------------------------------------------------------------------------
# bucket_width_days
# ---------------------------------------------------------------------------


class TestBucketWidth:
    @pytest.mark.parametrize(
        ("window", "expected"),
        [(1, 1), (7, 1), (8, 7), (90, 7), (91, 30), (365, 30)],
    )
    def test_boundaries(self, window: int, expected: int) -> None:
        assert bucket_width_days(window) == expected


# ---------------------------------------------------------------------------
# compute_pulse_stats
# ---------------------------------------------------------------------------


class TestComputeStats:
    def test_percentiles_against_hand_computed_vector(self) -> None:
        recent = (_NOW - timedelta(days=2)).isoformat()
        posts = [
            _ev(
                "hackernews",
                f"post {i}",
                f"ev_{i}",
                created=recent,
                points=score,
                num_comments=score,
            )
            for i, score in enumerate([10, 20, 30, 40, 50])
        ]
        stats = compute_pulse_stats(
            "post",
            {"hackernews": posts},
            window_days=30,
            requested_sources=["hackernews"],
            now=_NOW,
        )
        eng = stats["sources"]["hackernews"]["engagement"]
        assert eng["n_with_engagement_fields"] == 5
        assert eng["note"] is None
        assert eng["score_median"] == 30.0
        # rank = 0.9 * 4 = 3.6 -> 40 + (50-40)*0.6 = 46.0
        assert eng["score_p90"] == 46.0

    def test_min_stats_n_floor_marks_insufficient(self) -> None:
        posts = [
            _ev("hackernews", f"post {i}", f"ev_{i}", points=10) for i in range(MIN_STATS_N - 1)
        ]
        stats = compute_pulse_stats(
            "post",
            {"hackernews": posts},
            window_days=30,
            requested_sources=["hackernews"],
            now=_NOW,
        )
        eng = stats["sources"]["hackernews"]["engagement"]
        assert eng["n_with_engagement_fields"] == MIN_STATS_N - 1
        assert eng["note"] == "insufficient_data"
        assert eng["score_median"] is None
        assert eng["score_p90"] is None

    def test_bluesky_composite_and_top_thread_fields(self) -> None:
        post = _ev("bluesky", "hi", "ev_b", likeCount=1, repostCount=2, replyCount=3, quoteCount=9)
        stats = compute_pulse_stats(
            "hi", {"bluesky": [post]}, window_days=30, requested_sources=["bluesky"], now=_NOW
        )
        thread = stats["sources"]["bluesky"]["top_threads"][0]
        assert thread["engagement_score"] == 6.0
        assert thread["score"] == 1
        assert thread["comments"] == 3
        assert thread["evidence_id"] == "ev_b"

    def test_top_threads_ranked_and_capped(self) -> None:
        posts = [
            _ev("hackernews", f"post {i}", f"ev_{i:02d}", points=i, num_comments=0)
            for i in range(12)
        ]
        stats = compute_pulse_stats(
            "post",
            {"hackernews": posts},
            window_days=30,
            requested_sources=["hackernews"],
            now=_NOW,
        )
        threads = stats["sources"]["hackernews"]["top_threads"]
        assert len(threads) == TOP_N_THREADS
        scores = [t["engagement_score"] for t in threads]
        assert scores == sorted(scores, reverse=True)
        assert threads[0]["engagement_score"] == 11.0

    def test_cross_source_url_dedup_collapses_stats_only(self) -> None:
        reddit = _ev("reddit", "first take", "ev_r", external_url="https://example.com/a?utm=1")
        hn = _ev("hackernews", "second take", "ev_h", external_url="http://www.example.com/a")
        stats = compute_pulse_stats(
            "take",
            {"reddit": [reddit], "hackernews": [hn]},
            window_days=30,
            requested_sources=["reddit", "hackernews"],
            now=_NOW,
        )
        assert stats["total_mentions_all_sources"] == 2
        assert stats["total_mentions_deduped"] == 1
        assert stats["cross_source_duplicates_removed"] == 1
        # Per-source totals are untouched.
        assert stats["sources"]["reddit"]["total_mentions"] == 1
        assert stats["sources"]["hackernews"]["total_mentions"] == 1

    def test_directional_boundary(self) -> None:
        def build(n: int) -> dict[str, list[Evidence]]:
            return {
                "hackernews": [
                    _ev("hackernews", f"unique text number {i}", f"ev_{i}") for i in range(n)
                ]
            }

        stats_24 = compute_pulse_stats(
            "text", build(24), window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        stats_25 = compute_pulse_stats(
            "text", build(25), window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        assert stats_24["total_mentions_deduped"] == 24
        assert stats_24["directional"] is True
        assert stats_25["total_mentions_deduped"] == 25
        assert stats_25["directional"] is False

    def test_share_of_voice_only_with_compare(self) -> None:
        posts = {
            "hackernews": [
                _ev("hackernews", "topic a", "ev_a"),
                _ev("hackernews", "topic b", "ev_b"),
            ]
        }
        without = compute_pulse_stats(
            "topic", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        assert without["share_of_voice"] is None

        compare = {"hackernews": [_ev("hackernews", "other topic c", "ev_c")]}
        with_compare = compute_pulse_stats(
            "topic",
            posts,
            window_days=30,
            requested_sources=["hackernews"],
            compare_query="other",
            compare_posts_by_source=compare,
            now=_NOW,
        )
        sov = with_compare["share_of_voice"]
        assert sov["query_mentions"] == 2
        assert sov["compare_mentions"] == 1
        assert sov["query_share"] == pytest.approx(2 / 3)

    def test_query_precision_and_ambiguity_boundary(self) -> None:
        # 1 of 2 posts contain the query literally -> fraction 0.5, not ambiguous.
        posts = {
            "hackernews": [
                _ev("hackernews", "we love agora tool", "ev_1"),
                _ev("hackernews", "unrelated chatter", "ev_2"),
            ]
        }
        stats = compute_pulse_stats(
            "agora", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        precision = stats["query_precision"]
        assert precision["literal_match_fraction"] == pytest.approx(0.5)
        assert AMBIGUITY_THRESHOLD == 0.5
        assert precision["ambiguous"] is False

    def test_unreachable_source_present_with_error(self) -> None:
        stats = compute_pulse_stats(
            "q",
            {"bluesky": []},
            window_days=30,
            source_errors={"bluesky": "boom"},
            requested_sources=["bluesky"],
            now=_NOW,
        )
        block = stats["sources"]["bluesky"]
        assert block["reachable"] is False
        assert block["error"] == "boom"
        assert block["total_mentions"] == 0

    def test_out_of_window_post_excluded_but_counted(self) -> None:
        posts = {
            "mastodon": [
                _ev("mastodon", "meal kit review", "ev_in"),
                _ev("mastodon", "meal kit rant", "ev_old", created="2024-02-01T00:00:00+00:00"),
            ]
        }
        stats = compute_pulse_stats(
            "meal kit", posts, window_days=30, requested_sources=["mastodon"], now=_NOW
        )
        block = stats["sources"]["mastodon"]
        assert block["fetched"] == 2
        assert block["total_mentions"] == 1
        assert block["outside_window"] == 1
        assert block["undated"] == 0
        assert stats["total_mentions_deduped"] == 1
        assert sum(b["count"] for b in block["mentions_by_bucket"]) == 1

    def test_undated_post_excluded_but_counted(self) -> None:
        posts = {
            "hackernews": [
                _ev("hackernews", "meal kit review", "ev_dated"),
                _ev("hackernews", "meal kit rumor", "ev_undated", created=None),
            ]
        }
        stats = compute_pulse_stats(
            "meal kit", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        block = stats["sources"]["hackernews"]
        assert block["fetched"] == 2
        assert block["total_mentions"] == 1
        assert block["undated"] == 1
        assert stats["total_mentions_deduped"] == 1
        assert sum(b["count"] for b in block["mentions_by_bucket"]) == 1

    def test_off_topic_post_excluded_but_counted(self) -> None:
        posts = {
            "hackernews": [
                _ev("hackernews", "meal kit delivery", "ev_on"),
                _ev("hackernews", "new phone launch review", "ev_off"),
            ]
        }
        stats = compute_pulse_stats(
            "meal kit", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        block = stats["sources"]["hackernews"]
        assert block["fetched"] == 2
        assert block["total_mentions"] == 1
        assert block["off_topic"] == 1
        assert stats["total_mentions_deduped"] == 1

    def test_hyphenated_text_matches_multiword_query(self) -> None:
        posts = {"hackernews": [_ev("hackernews", "the meal-kit market grows", "ev_h")]}
        stats = compute_pulse_stats(
            "meal kit", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        block = stats["sources"]["hackernews"]
        assert block["total_mentions"] == 1
        assert block["off_topic"] == 0

    def test_directional_computed_on_filtered_total(self) -> None:
        # 60 fetched, 24 on-topic in-window -> filtered total 24 < 25 -> directional.
        on_topic = [_ev("hackernews", f"kubernetes note {i}", f"ev_on_{i:02d}") for i in range(24)]
        off_topic = [_ev("hackernews", f"gardening tip {i}", f"ev_off_{i:02d}") for i in range(36)]
        posts = {"hackernews": on_topic + off_topic}
        stats = compute_pulse_stats(
            "kubernetes", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        block = stats["sources"]["hackernews"]
        assert block["fetched"] == 60
        assert block["off_topic"] == 36
        assert stats["total_mentions_deduped"] == 24
        assert stats["directional"] is True


class TestMatchesQuery:
    def test_multiword_requires_all_words(self) -> None:
        assert _matches_query("great meal kit service", "meal kit") is True
        assert _matches_query("meal delivery only", "meal kit") is False

    def test_hyphenated_token_matches(self) -> None:
        assert _matches_query("the meal-kit market", "meal kit") is True

    def test_single_word_query(self) -> None:
        assert _matches_query("kubernetes at scale", "kubernetes") is True
        assert _matches_query("docker at scale", "kubernetes") is False

    def test_empty_query_matches_all(self) -> None:
        assert _matches_query("anything at all", "   ") is True


# ---------------------------------------------------------------------------
# select_digest_sample
# ---------------------------------------------------------------------------


class TestSelectSample:
    def test_ranks_by_engagement_and_bounds_size(self) -> None:
        posts = {
            "hackernews": [_ev("hackernews", f"p{i}", f"ev_{i:02d}", points=i) for i in range(10)]
        }
        sample = select_digest_sample(posts, "p", window_days=30, now=_NOW, sample_size=3)
        assert [p.id for p in sample] == ["ev_09", "ev_08", "ev_07"]

    def test_excludes_out_of_window_off_topic_and_undated(self) -> None:
        # High-engagement excluded posts must never enter the sampled pool.
        posts = {
            "hackernews": [
                _ev("hackernews", "meal kit winner", "ev_keep", points=5),
                _ev(
                    "hackernews",
                    "meal kit oldie",
                    "ev_old",
                    created="2024-01-01T00:00:00+00:00",
                    points=99,
                ),
                _ev("hackernews", "phone review roundup", "ev_off", points=99),
                _ev("hackernews", "meal kit rumor", "ev_undated", created=None, points=99),
            ]
        }
        sample = select_digest_sample(posts, "meal kit", window_days=30, now=_NOW)
        assert [p.id for p in sample] == ["ev_keep"]


# ---------------------------------------------------------------------------
# label_pulse_digest
# ---------------------------------------------------------------------------


class TestLabelDigest:
    def _sample(self) -> list[Evidence]:
        return [
            _ev("bluesky", "this product is amazing and fast", "ev_1"),
            _ev("bluesky", "kind of mediocre honestly", "ev_2"),
        ]

    def test_single_call_and_tally(self) -> None:
        sample = self._sample()
        llm = FakeLLM()
        llm.push(
            json.dumps(
                {
                    "sentiment_labels": [
                        {"evidence_id": "ev_1", "sentiment": "positive"},
                        {"evidence_id": "ev_2", "sentiment": "negative"},
                    ],
                    "themes": [
                        {
                            "label": "Speed",
                            "description": "Users praise speed.",
                            "quotes": [{"evidence_id": "ev_1", "text": "amazing and fast"}],
                        }
                    ],
                }
            )
        )
        digest = label_pulse_digest(llm, "product", sample)
        assert len(llm.calls) == 1
        assert llm.calls[0]["role"] == "analyst"
        assert digest["sentiment"] == {"positive": 1, "neutral": 0, "negative": 1}
        assert digest["sentiment_sample_size"] == 2
        assert digest["themes"][0]["quotes"][0]["text"] == "amazing and fast"

    def test_fabricated_quote_dropped(self) -> None:
        sample = self._sample()
        llm = FakeLLM()
        llm.push(
            json.dumps(
                {
                    "sentiment_labels": [],
                    "themes": [
                        {
                            "label": "Made up",
                            "description": "x",
                            "quotes": [{"evidence_id": "ev_1", "text": "never said this"}],
                        }
                    ],
                }
            )
        )
        digest = label_pulse_digest(llm, "product", sample)
        assert digest["themes"][0]["quotes"] == []

    def test_unknown_evidence_id_sentiment_dropped(self) -> None:
        sample = self._sample()
        llm = FakeLLM()
        llm.push(
            json.dumps(
                {
                    "sentiment_labels": [
                        {"evidence_id": "ev_ghost", "sentiment": "positive"},
                        {"evidence_id": "ev_1", "sentiment": "bogus"},
                        {"evidence_id": "ev_2", "sentiment": "neutral"},
                    ],
                    "themes": [],
                }
            )
        )
        digest = label_pulse_digest(llm, "product", sample)
        assert digest["sentiment"] == {"positive": 0, "neutral": 1, "negative": 0}
        assert digest["sentiment_sample_size"] == 1

    def test_theme_and_quote_caps(self) -> None:
        sample = [
            _ev("bluesky", "repeated verbatim snippet text here", f"ev_{i}") for i in range(6)
        ]
        quote = {"evidence_id": "ev_0", "text": "repeated verbatim snippet text here"}
        llm = FakeLLM()
        llm.push(
            json.dumps(
                {
                    "sentiment_labels": [],
                    "themes": [
                        {
                            "label": f"T{i}",
                            "description": "d",
                            "quotes": [quote, quote, quote, quote],
                        }
                        for i in range(7)
                    ],
                }
            )
        )
        digest = label_pulse_digest(llm, "product", sample)
        assert len(digest["themes"]) == 5
        assert all(len(t["quotes"]) <= 3 for t in digest["themes"])


# ---------------------------------------------------------------------------
# render_pulse_markdown
# ---------------------------------------------------------------------------


def _base_stats(**overrides: Any) -> dict[str, Any]:
    stats = compute_pulse_stats(
        "agora",
        {"hackernews": [_ev("hackernews", "agora is great", "ev_1", points=5, num_comments=1)]},
        window_days=30,
        requested_sources=["hackernews"],
        now=_NOW,
    )
    stats.update(overrides)
    return stats


class TestRenderMarkdown:
    def test_directional_callout_conditional(self) -> None:
        directional = _base_stats(directional=True)
        md = render_pulse_markdown("agora", directional, None)
        assert "DIRECTIONAL (n < 25)" in md

        standard = _base_stats(directional=False)
        md2 = render_pulse_markdown("agora", standard, None)
        assert "DIRECTIONAL (n < 25)" not in md2
        assert "Standard" in md2

    def test_share_of_voice_conditional(self) -> None:
        no_sov = _base_stats()
        assert "## Share of voice" not in render_pulse_markdown("agora", no_sov, None)

        with_sov = _base_stats(
            share_of_voice={"query_mentions": 3, "compare_mentions": 1, "query_share": 0.75},
            compare_query="rival",
        )
        md = render_pulse_markdown("agora", with_sov, None)
        assert "## Share of voice" in md
        assert "75% vs 25%" in md

    def test_sentiment_states_sample_size_not_total(self) -> None:
        stats = _base_stats()
        digest = {
            "sentiment": {"positive": 2, "neutral": 1, "negative": 1},
            "sentiment_sample_size": 4,
            "themes": [],
        }
        md = render_pulse_markdown("agora", stats, digest)
        assert "sample of 4 posts" in md
        assert "of 4 sampled, not of" in md

    def test_unreachable_source_error_rendered(self) -> None:
        stats = compute_pulse_stats(
            "agora",
            {"bluesky": []},
            window_days=30,
            source_errors={"bluesky": "network exploded"},
            requested_sources=["bluesky"],
            now=_NOW,
        )
        md = render_pulse_markdown("agora", stats, None)
        assert "network exploded" in md
        assert "unreachable" in md

    def test_renders_filter_columns_and_limitations(self) -> None:
        posts = {
            "hackernews": [
                _ev("hackernews", "meal kit win", "ev_1", points=5, num_comments=2),
                _ev("hackernews", "phone review", "ev_off", points=1),
                _ev("hackernews", "meal kit oldie", "ev_old", created="2024-01-01T00:00:00+00:00"),
                _ev("hackernews", "meal kit rumor", "ev_und", created=None),
            ]
        }
        stats = compute_pulse_stats(
            "meal kit", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        md = render_pulse_markdown("meal kit", stats, None)
        assert "Relevant mentions" in md
        assert "Fetched" in md
        assert "In-window" in md
        assert "Off-topic" in md
        assert "1 off-topic posts" in md
        assert "outside the window / undated were excluded" in md


# ---------------------------------------------------------------------------
# run_social_pulse
# ---------------------------------------------------------------------------


def _patch_connectors(
    monkeypatch: pytest.MonkeyPatch,
    *,
    hn: Any = None,
    bsky: Any = None,
    masto: Any = None,
) -> None:
    monkeypatch.setattr("agora.connectors.hackernews.search_hn", hn or (lambda *a, **k: []))
    monkeypatch.setattr("agora.connectors.bluesky.search_bluesky", bsky or (lambda *a, **k: []))
    monkeypatch.setattr("agora.connectors.mastodon.search_mastodon", masto or (lambda *a, **k: []))


class TestRunSocialPulse:
    def test_per_source_failure_isolated(self, conn: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        def hn(*a: Any, **k: Any) -> list[Evidence]:
            return [_ev("hackernews", "agora rocks", "", points=3, num_comments=1)]

        def bsky(*a: Any, **k: Any) -> list[Evidence]:
            raise requests.RequestException("bluesky down")

        _patch_connectors(monkeypatch, hn=hn, bsky=bsky)
        store = EvidenceStore(conn)

        pulse = run_social_pulse(
            None, store, "agora", days=30, mastodon_hashtag="agora", skip_digest=True, now=_NOW
        )
        srcs = pulse.stats["sources"]
        assert srcs["hackernews"]["reachable"] is True
        assert srcs["hackernews"]["total_mentions"] == 1
        assert srcs["bluesky"]["reachable"] is False
        assert "bluesky down" in srcs["bluesky"]["error"]

    def test_evidence_persisted_and_ids_returned(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def hn(*a: Any, **k: Any) -> list[Evidence]:
            return [
                _ev("hackernews", "one", "", points=1),
                _ev("hackernews", "two", "", points=2),
            ]

        _patch_connectors(monkeypatch, hn=hn)
        store = EvidenceStore(conn)
        assert store.count() == 0

        pulse = run_social_pulse(None, store, "agora", skip_digest=True, now=_NOW)
        assert store.count() == 2
        assert len(pulse.evidence_ids) == 2
        assert all(eid.startswith("ev_") for eid in pulse.evidence_ids)
        assert pulse.id.startswith("sop_")

    def test_skip_digest_makes_zero_llm_calls(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def hn(*a: Any, **k: Any) -> list[Evidence]:
            return [_ev("hackernews", "agora chatter", "", points=1)]

        _patch_connectors(monkeypatch, hn=hn)
        store = EvidenceStore(conn)
        llm = FakeLLM()

        pulse = run_social_pulse(llm, store, "agora", skip_digest=True, now=_NOW)
        assert llm.calls == []
        assert "## Sentiment & themes" not in pulse.markdown

    def test_digest_runs_exactly_once(self, conn: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        def hn(*a: Any, **k: Any) -> list[Evidence]:
            return [_ev("hackernews", "agora is the best", "", points=5, num_comments=2)]

        _patch_connectors(monkeypatch, hn=hn)
        store = EvidenceStore(conn)
        llm = FakeLLM()
        llm.push(
            json.dumps(
                {
                    "sentiment_labels": [],
                    "themes": [],
                }
            )
        )
        pulse = run_social_pulse(llm, store, "agora", now=_NOW)
        assert len(llm.calls) == 1
        assert "## Sentiment & themes" in pulse.markdown

    def test_reddit_added_only_with_credentials(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        def reddit(*a: Any, **k: Any) -> list[Evidence]:
            calls.append("reddit")
            return [_ev("reddit", "agora on reddit", "", score=4, num_comments=1)]

        _patch_connectors(monkeypatch)
        monkeypatch.setattr("agora.connectors.reddit.search_reddit", reddit)
        store = EvidenceStore(conn)

        # Without creds: reddit not attempted, not in stats sources.
        pulse = run_social_pulse(None, store, "agora", skip_digest=True, now=_NOW)
        assert "reddit" not in pulse.stats["sources"]
        assert calls == []

        # With creds: reddit joins the effective source set.
        pulse2 = run_social_pulse(
            None,
            store,
            "agora",
            skip_digest=True,
            reddit_client_id="cid",
            reddit_client_secret="secret",
        )
        assert "reddit" in pulse2.stats["sources"]
        assert calls == ["reddit"]

    def test_compare_fetch_dispatches_per_source_with_compare_query(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Verify compare fetches use the compare query (not main query) per source."""
        queries_received: list[tuple[str, str]] = []

        def hn(query: str, *a: Any, **k: Any) -> list[Evidence]:
            queries_received.append(("hackernews", query))
            if query == "agora":
                return [
                    _ev("hackernews", "agora rocks", "ev_main_1", points=3),
                    _ev("hackernews", "agora rules", "ev_main_2", points=5),
                ]
            elif query == "competitor":
                return [_ev("hackernews", "competitor news", "ev_comp_1", points=2)]
            return []

        def bsky(query: str, *a: Any, **k: Any) -> list[Evidence]:
            queries_received.append(("bluesky", query))
            if query == "agora":
                return [_ev("bluesky", "agora mention", "ev_bsky_main", likes=10)]
            elif query == "competitor":
                return [
                    _ev("bluesky", "competitor A", "ev_bsky_comp_1", likes=5),
                    _ev("bluesky", "competitor B", "ev_bsky_comp_2", likes=7),
                ]
            return []

        _patch_connectors(monkeypatch, hn=hn, bsky=bsky)
        store = EvidenceStore(conn)

        pulse = run_social_pulse(
            None, store, "agora", compare="competitor", skip_digest=True, now=_NOW
        )

        # Verify both sources were queried with both the main query and compare query
        assert ("hackernews", "agora") in queries_received
        assert ("hackernews", "competitor") in queries_received
        assert ("bluesky", "agora") in queries_received
        assert ("bluesky", "competitor") in queries_received

        # Verify share of voice stats reflect the correct compare mentions
        sov = pulse.stats["share_of_voice"]
        assert sov is not None
        assert sov["query_mentions"] == 3  # 2 from HN + 1 from Bluesky
        assert sov["compare_mentions"] == 3  # 1 from HN + 2 from Bluesky
        assert sov["query_share"] == pytest.approx(0.5)


class TestRunSocialPulseConcurrency:
    """Per-source fetches run through ``parallel_map``; verify isolation and
    order-independent equivalence to a forced-serial run.
    """

    def _patch_three_sources(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def hn(*a: Any, **k: Any) -> list[Evidence]:
            return [
                _ev("hackernews", "agora rocks", "", points=3, num_comments=1),
                _ev("hackernews", "agora again", "", points=5, num_comments=2),
            ]

        def bsky(*a: Any, **k: Any) -> list[Evidence]:
            raise requests.RequestException("bluesky down")

        def masto(*a: Any, **k: Any) -> list[Evidence]:
            return [_ev("mastodon", "agora on mastodon", "", favourites_count=1)]

        _patch_connectors(monkeypatch, hn=hn, bsky=bsky, masto=masto)

    def test_default_workers_isolates_failure_and_matches_serial_totals(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Default (concurrent) worker count: per-source reachable flags and
        totals are order-independent and match the counts each connector
        returned, and the one failing source never aborts the others.
        """
        self._patch_three_sources(monkeypatch)
        store = EvidenceStore(conn)

        pulse = run_social_pulse(None, store, "agora", days=30, skip_digest=True, now=_NOW)

        sources = pulse.stats["sources"]
        assert sources["hackernews"]["reachable"] is True
        assert sources["hackernews"]["total_mentions"] == 2
        assert sources["mastodon"]["reachable"] is True
        assert sources["mastodon"]["total_mentions"] == 1
        assert sources["bluesky"]["reachable"] is False
        assert "bluesky down" in sources["bluesky"]["error"]
        assert pulse.stats["total_mentions_all_sources"] == 3
        assert store.count() == 3
        assert len(pulse.evidence_ids) == 3

    def test_forced_serial_matches_default_worker_stats(
        self, conn: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``AGORA_MAX_WORKERS=1`` forces FIFO serial fetch order; the
        resulting per-source stats are identical to the concurrent run above,
        proving parallelization changed only wall-clock behavior, not output.
        """
        self._patch_three_sources(monkeypatch)
        monkeypatch.setenv("AGORA_MAX_WORKERS", "1")
        store = EvidenceStore(conn)

        pulse = run_social_pulse(None, store, "agora", days=30, skip_digest=True, now=_NOW)

        sources = pulse.stats["sources"]
        assert sources["hackernews"]["reachable"] is True
        assert sources["hackernews"]["total_mentions"] == 2
        assert sources["mastodon"]["reachable"] is True
        assert sources["mastodon"]["total_mentions"] == 1
        assert sources["bluesky"]["reachable"] is False
        assert "bluesky down" in sources["bluesky"]["error"]
        assert pulse.stats["total_mentions_all_sources"] == 3
        assert store.count() == 3
        assert len(pulse.evidence_ids) == 3


# ---------------------------------------------------------------------------
# Regression tests for the two stats-integrity bugs a live run exposed
# ---------------------------------------------------------------------------


class TestLiveArtifactRegressions:
    """Miniatures of the live artifact data shapes that broke the mocked suite."""

    def test_hn_off_topic_newest_bucket_not_inflated(self) -> None:
        # Live: HN's date-sorted search returned recent but off-topic hits
        # (Claude Code, OnePlus, Sony) that all landed in the newest bucket and
        # inflated the mention count. Only query-relevant posts may count.
        relevant = [
            _ev("hackernews", f"agora release notes {i}", f"ev_rel_{i}", points=i) for i in range(3)
        ]
        off_topic = [
            _ev("hackernews", "Claude Code tips", "ev_cc", points=500),
            _ev("hackernews", "OnePlus 13 review", "ev_op", points=400),
            _ev("hackernews", "Sony WH-1000XM6", "ev_sony", points=300),
        ]
        posts = {"hackernews": relevant + off_topic}
        stats = compute_pulse_stats(
            "agora", posts, window_days=30, requested_sources=["hackernews"], now=_NOW
        )
        block = stats["sources"]["hackernews"]
        assert block["fetched"] == 6
        assert block["total_mentions"] == 3
        assert block["off_topic"] == 3
        assert stats["total_mentions_deduped"] == 3
        # Only the three relevant posts occupy the (newest) bucket.
        assert sum(b["count"] for b in block["mentions_by_bucket"]) == 3
        # High-engagement off-topic posts must not dominate the top threads.
        titles = [t["title"] for t in block["top_threads"]]
        assert "Claude Code tips" not in titles

    def test_mastodon_out_of_window_not_counted(self) -> None:
        # Live: 40 Mastodon posts dated 2023-2024 fell into zero buckets yet
        # still counted in the totals. They must be excluded and surfaced.
        in_window = [_ev("mastodon", f"agora chatter {i}", f"ev_m_{i}") for i in range(2)]
        stale = [
            _ev(
                "mastodon",
                f"agora old {i}",
                f"ev_old_{i}",
                created=f"2023-{(i % 12) + 1:02d}-05T00:00:00+00:00",
            )
            for i in range(40)
        ]
        posts = {"mastodon": in_window + stale}
        stats = compute_pulse_stats(
            "agora", posts, window_days=30, requested_sources=["mastodon"], now=_NOW
        )
        block = stats["sources"]["mastodon"]
        assert block["fetched"] == 42
        assert block["total_mentions"] == 2
        assert block["outside_window"] == 40
        assert stats["total_mentions_deduped"] == 2
        assert sum(b["count"] for b in block["mentions_by_bucket"]) == 2
