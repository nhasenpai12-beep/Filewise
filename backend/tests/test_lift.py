"""The lift for better-known films must never turn into a lift for superstars."""

from types import SimpleNamespace

import numpy as np

from app.recommenders.hybrid import Recommender


def lift(scores, counts, seed_count, newcomer=1.0):
    recommender = Recommender.__new__(Recommender)
    recommender.data = SimpleNamespace(reach=np.array([seed_count, *counts]))
    return recommender.lift_known(np.array([-np.inf, *scores]), [0], newcomer)[1:]


def test_known_film_passes_an_obscure_one():
    obscure, known = lift([0.6, 0.5], [100, 20_000], seed_count=50_000)
    assert known > obscure


def test_superstars_gain_nothing_over_well_known_films():
    known, superstar = lift([0.6, 0.5], [20_000, 100_000], seed_count=50_000)
    assert np.isclose(known - superstar, 0.1)


def test_obscure_choice_keeps_the_cap_low():
    known, superstar = lift([0.5, 0.5], [2_000, 100_000], seed_count=499)
    assert known == superstar


def test_no_lift_with_a_long_history_and_hidden_films_stay_hidden():
    hidden, shown = lift([-np.inf, 0.5], [20_000, 20_000], seed_count=50_000, newcomer=0)
    assert hidden == -np.inf and shown == 0.5
