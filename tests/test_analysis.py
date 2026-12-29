"""Each analysis must reach the conclusion that is true in the simulated world."""

import pytest

from product_analytics import analysis
from product_analytics.simulate import World


def test_the_invite_jump_is_a_false_alarm(con):
    r = analysis.false_alarm(con)
    assert r["raw_change"] > 0.3
    assert abs(r["clean_change"] - r["backend_change"]) < 0.05
    assert r["raw_change"] - r["backend_change"] > 0.3


def test_the_activation_drop_is_mix_not_product(con):
    r = analysis.why_activation_fell(con)
    drop = r["after"] - r["before"]
    assert drop < -0.05
    assert r["mix"] + r["rate"] == pytest.approx(drop)
    assert r["mix"] / drop > 0.7


def test_the_funnel_finds_the_weak_step(con):
    r = analysis.invite_funnel(con)
    assert r["finish_rate"] == pytest.approx(World.invite_finished, abs=0.05)
    assert r["usual_finish_rate"] == pytest.approx(0.78, abs=0.04)


def test_the_cohort_forecast_beats_the_simple_ones(con):
    r = analysis.forecast_active_users(con)
    assert r["error_cohort"] < 0.05
    assert r["error_cohort"] < min(r["error_same"], r["error_growth"])


def test_matching_on_past_activity_shrinks_the_sharing_gap(con):
    r = analysis.sharers_and_retention(con)
    assert r["sharers"] > 100
    assert r["adjusted_gap"] < r["naive_gap"]


def test_options_are_sized_from_the_funnel(con):
    funnel = analysis.invite_funnel(con)
    r = analysis.size_options(con, funnel)
    assert r["fix_joins"] / r["joins_per_week"] == pytest.approx(r["fix_lift"])
    assert funnel["finish_rate"] < r["break_even_finish_rate"] < r["target_finish_rate"]
