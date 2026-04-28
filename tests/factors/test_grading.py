from __future__ import annotations

import math

import pytest

from sp_score.factors.quality.grading import (
    GRADE_RANK,
    boost_grade,
    grade_from_percentile,
    peer_z,
    percentile_rank,
    winsorise,
)


def test_grade_rank_order():
    assert GRADE_RANK["D"] < GRADE_RANK["C"] < GRADE_RANK["B"] < GRADE_RANK["A+"]


def test_grade_from_percentile_boundaries():
    assert grade_from_percentile(0.95) == "A+"
    assert grade_from_percentile(0.90) == "A"
    assert grade_from_percentile(0.65) == "B+"
    assert grade_from_percentile(0.50) == "B"
    assert grade_from_percentile(0.00) == "D"


def test_grade_from_percentile_nan():
    assert grade_from_percentile(float("nan")) == "D"


def test_percentile_rank_basic():
    universe = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentile_rank(3.0, universe) == pytest.approx(0.4)
    assert percentile_rank(1.0, universe) == pytest.approx(0.0)
    assert percentile_rank(5.0, universe) == pytest.approx(0.8)


def test_percentile_rank_empty():
    assert math.isnan(percentile_rank(1.0, []))


def test_peer_z_basic():
    peers = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    z = peer_z(5.5, peers)
    assert not math.isnan(z)
    assert abs(z) < 1.0


def test_peer_z_too_few_peers():
    assert math.isnan(peer_z(5.0, [1.0, 2.0, 3.0]))


def test_peer_z_nan_value():
    peers = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert math.isnan(peer_z(float("nan"), peers))


def test_winsorise():
    assert winsorise(5.0) == 3.0
    assert winsorise(-5.0) == -3.0
    assert winsorise(2.0) == 2.0
    assert math.isnan(winsorise(float("nan")))


def test_boost_grade():
    assert boost_grade("B") == "B+"
    assert boost_grade("A") == "A+"
    assert boost_grade("A+") == "A+"
