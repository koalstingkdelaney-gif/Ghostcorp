import pytest

from app.clipper import Segment, rank_candidates, render_plan


def sample_segments():
    return [
        Segment(0, 8, "Today I want to explain a surprising mistake."),
        Segment(8, 17, "Why does it happen? Because the first step is wrong."),
        Segment(17, 29, "We tested 3 approaches, but only one worked."),
        Segment(29, 42, "The result changed everything for the team."),
        Segment(42, 55, "That is the lesson we learned."),
    ]


def test_rank_candidates_returns_bounded_non_overlapping_windows():
    result = rank_candidates(sample_segments(), min_seconds=20, max_seconds=60)
    assert result
    assert all(20 <= item.end - item.start <= 60 for item in result)
    assert all(result[i].end <= result[i + 1].start
               for i in range(len(result) - 1))
    assert result[0].score > 0


def test_rank_candidates_is_deterministic():
    first = rank_candidates(sample_segments(), min_seconds=20, max_seconds=60)
    second = rank_candidates(sample_segments(), min_seconds=20, max_seconds=60)
    assert first == second


def test_render_plan_defaults_to_review_not_publication():
    candidate = rank_candidates(sample_segments(), min_seconds=20, max_seconds=60)[0]
    plan = render_plan(candidate, title="A useful lesson",
                       platforms=["youtube_shorts", "tiktok"])
    assert plan["aspect_ratio"] == "9:16"
    assert plan["resolution"] == {"width": 1080, "height": 1920}
    assert plan["requires_human_review"] is True
    assert plan["auto_publish"] is False


@pytest.mark.parametrize("minimum,maximum", [(0, 60), (30, 20), (10, 181)])
def test_invalid_duration_bounds_are_rejected(minimum, maximum):
    with pytest.raises(ValueError):
        rank_candidates(sample_segments(), min_seconds=minimum, max_seconds=maximum)


def test_invalid_segments_and_platforms_are_rejected():
    with pytest.raises(ValueError):
        rank_candidates([Segment(4, 4, "bad")])
    candidate = rank_candidates(sample_segments(), min_seconds=20, max_seconds=60)[0]
    with pytest.raises(ValueError):
        render_plan(candidate, title="Clip", platforms=["unknown_platform"])
