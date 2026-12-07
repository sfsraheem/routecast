import pytest
from hypothesis import given
from hypothesis import strategies as st

from routecast.domain.formatting import format_duration, format_miles
from routecast.domain.recommendation import (
    RouteCandidate,
    ranking_key,
    recommend,
)
from routecast.tests.factories import metrics


def cand(route_id: str, **kw) -> RouteCandidate:
    return RouteCandidate(route_id=route_id, label=f"Route {route_id}", metrics=metrics(**kw))


def ranked_ids(*candidates: RouteCandidate) -> list[str]:
    return [r.route_id for r in recommend(candidates).routes]


# ---------------------------------------------------------------- ordering


def test_no_travel_routes_always_rank_last():
    # B has fewer severe miles in total, but part of them is No Travel.
    a = cand("A", severe=80)
    b = cand("B", severe=20, no_travel=5)
    assert ranked_ids(a, b) == ["A", "B"]


def test_fewest_severe_miles_wins_over_everything_below_it():
    a = cand("A", severe=10, high=0, avg=0.1, hours=8)
    b = cand("B", severe=0, high=200, avg=2.0, hours=14)
    assert ranked_ids(a, b) == ["B", "A"]


def test_high_miles_break_severe_ties():
    a = cand("A", severe=10, high=50, hours=8)
    b = cand("B", severe=10, high=20, hours=12)
    assert ranked_ids(a, b) == ["B", "A"]


def test_average_risk_breaks_high_ties():
    a = cand("A", high=20, avg=0.9, hours=8)
    b = cand("B", high=20, avg=0.4, hours=12)
    assert ranked_ids(a, b) == ["B", "A"]


def test_travel_time_is_the_last_tiebreaker():
    a = cand("A", hours=12)
    b = cand("B", hours=10)
    assert ranked_ids(a, b) == ["B", "A"]


def test_float_noise_does_not_decide_the_ranking():
    a = cand("A", severe=10.0000001, hours=9)
    b = cand("B", severe=10.0, hours=10)
    assert ranked_ids(a, b) == ["A", "B"]  # severe ties after rounding -> faster A wins


def test_unknown_average_ranks_after_known():
    a = cand("A", avg=None, hours=1)
    b = cand("B", avg=3.9, hours=20)
    assert ranked_ids(a, b) == ["B", "A"]


def test_full_ties_keep_provider_order():
    assert ranked_ids(cand("A"), cand("B"), cand("C")) == ["A", "B", "C"]


@given(
    st.lists(
        st.tuples(
            st.floats(0, 50),
            st.floats(0, 300),
            st.floats(0, 300),
            st.floats(0, 4),
            st.floats(1, 40),
        ),
        min_size=1,
        max_size=4,
    )
)
def test_ranking_is_sorted_by_key(rows):
    candidates = [
        cand(str(i), no_travel=nt, severe=nt + sv, high=hi, avg=avg, hours=h)
        for i, (nt, sv, hi, avg, h) in enumerate(rows)
    ]
    result = recommend(candidates)
    keys = [ranking_key(r.metrics) for r in result.routes]
    assert keys == sorted(keys)
    assert [r.rank for r in result.routes] == list(range(1, len(rows) + 1))
    assert result.recommended.recommended
    assert sum(r.recommended for r in result.routes) == 1


def test_empty_input_rejected():
    with pytest.raises(ValueError, match="At least one"):
        recommend([])


# ---------------------------------------------------------------- explanations


def test_reason_for_severe_decision_mentions_time_tradeoff():
    result = recommend([cand("A", severe=75, hours=10), cand("B", severe=0, hours=10.4)])
    assert result.recommended.reason == (
        "Fewest severe miles: 0 mi vs 75 mi on Route A; Route A is 24 min faster."
    )
    assert result.routes[1].reason == "75 mi of severe weather vs 0 mi on Route B."


def test_reason_when_safest_is_also_fastest():
    result = recommend([cand("A", high=40, hours=10), cand("B", hours=9)])
    assert result.recommended.reason == (
        "Same severe miles; fewest high-risk miles: 0 mi vs 40 mi on Route A; "
        "also the fastest route."
    )
    assert result.routes[1].reason == "40 mi of high-risk weather vs 0 mi on Route B."


def test_reason_for_no_travel_decision():
    result = recommend([cand("A", no_travel=12, severe=12), cand("B", severe=30)])
    assert result.recommended.reason.startswith("Only route without No-Travel conditions")
    assert result.routes[1].reason == "Crosses 12 mi of No-Travel conditions."


def test_reason_for_average_risk_decision():
    result = recommend([cand("A", avg=0.8), cand("B", avg=0.35)])
    assert result.recommended.reason.startswith(
        "Same severe and high miles; lowest average risk: 0.35 vs 0.80 on Route A"
    )
    assert result.routes[1].reason == "Higher average risk: 0.80 vs 0.35 on Route B."


def test_reason_for_time_decision():
    result = recommend([cand("A", hours=11.5), cand("B", hours=10)])
    assert result.recommended.reason == "Same weather risk as Route A and 1 h 30 min faster."
    assert result.routes[1].reason == "Same weather risk as Route B but 1 h 30 min slower."


def test_reason_explains_why_the_fastest_route_lost_even_when_it_is_not_the_runner_up():
    # Seen live (Denver -> Salt Lake City): B and C tie on risk, B is quicker than C,
    # but A is the fastest of all and was ranked last for a little Moderate wind.
    result = recommend([cand("A", avg=0.06, hours=7.0), cand("B", hours=8.0), cand("C", hours=9.0)])
    assert [r.route_id for r in result.routes] == ["B", "C", "A"]
    assert result.recommended.reason == (
        "Same weather risk as Route C and 1 h faster; "
        "Route A is 1 h faster but has higher average risk (0.06 vs 0.00)."
    )


@pytest.mark.parametrize(
    ("fastest", "drawback"),
    [
        ({"no_travel": 4, "severe": 4}, "crosses 4.0 mi of No-Travel conditions"),
        ({"severe": 30}, "has 30 mi of severe weather"),
        ({"high": 12}, "has 12 mi of high-risk weather"),
    ],
)
def test_fastest_route_drawbacks(fastest, drawback):
    result = recommend(
        [
            cand("A", hours=7.0, **fastest),
            cand("B", hours=8.0, avg=0.5),
            cand("C", hours=9.0, avg=0.6),
        ]
    )
    assert result.recommended.route_id == "B"
    assert result.recommended.reason.endswith(f"Route A is 1 h faster but {drawback}.")


def test_reason_for_full_tie_and_single_route():
    tie = recommend([cand("A"), cand("B")])
    assert tie.recommended.reason == "Tied with Route B on weather risk and travel time."
    assert tie.routes[1].reason == "Tied with Route A."
    assert recommend([cand("A")]).recommended.reason == "Only route available."


def test_reason_handles_unknown_average():
    result = recommend([cand("A", avg=None), cand("B", avg=1.0)])
    assert result.routes[1].reason == "Higher average risk: n/a vs 1.00 on Route B."


# ---------------------------------------------------------------- warnings


def test_warning_when_every_route_has_no_travel():
    result = recommend([cand("A", no_travel=5, severe=5), cand("B", no_travel=9, severe=9)])
    assert result.warnings[0].startswith("Every route crosses No-Travel conditions")


def test_warning_when_recommended_route_still_has_severe_weather():
    result = recommend([cand("A", severe=15), cand("B", severe=40)])
    assert result.warnings == ("The recommended route still has 15 mi of severe weather.",)


def test_warning_for_unknown_miles():
    result = recommend([cand("A", unknown=50), cand("B")])
    assert result.warnings == (
        "No forecast for 50 mi of Route A; those miles are excluded from its risk score.",
    )


def test_no_warnings_for_a_clean_trip():
    assert recommend([cand("A"), cand("B")]).warnings == ()


# ---------------------------------------------------------------- formatting


@pytest.mark.parametrize(
    ("miles", "text"), [(0, "0 mi"), (0.44, "0.4 mi"), (9.94, "9.9 mi"), (1234.4, "1,234 mi")]
)
def test_format_miles(miles, text):
    assert format_miles(miles) == text


@pytest.mark.parametrize(
    ("seconds", "text"), [(0, "0 min"), (1440, "24 min"), (3600, "1 h"), (5430, "1 h 30 min")]
)
def test_format_duration(seconds, text):
    assert format_duration(seconds) == text
