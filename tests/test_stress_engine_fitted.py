"""StressEngine integration tests for the opt-in fitted model."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from backend.stress_engine import DEFAULT_SETTINGS, StressEngine  # noqa: E402

BUSY = {
    'keys_per_second': 3.0, 'error_rate': 0.1, 'mean_dwell': 0.15,
    'mean_flight': 0.09, 'std_flight': 0.04, 'flight_count': 12,
    'mouse_distance': 5000.0, 'mouse_clicks': 6.0,
}

SPARSE = {
    'keys_per_second': 0.5, 'error_rate': 0.0, 'mean_dwell': 0.0,
    'mean_flight': 0.0, 'std_flight': 0.0, 'flight_count': 0,
    'mouse_distance': 0.0, 'mouse_clicks': 0.0,
}


def test_default_settings_stay_on_the_original_formula():
    engine = StressEngine(DEFAULT_SETTINGS)
    assert engine.model_mode == 'formula'
    assert engine.confidence is None
    engine.update(dict(BUSY))
    assert engine.score > 0.0


def test_fitted_mode_scores_and_reports_confidence():
    engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode='fitted'))
    assert engine.model_mode == 'fitted'
    engine.update(dict(BUSY))
    assert engine.abstained is False
    assert engine.confidence is not None
    assert 0.0 < engine.confidence <= 1.0
    assert 0.0 <= engine.score <= 100.0
    assert engine.tier in (0, 1, 2)


def test_fitted_mode_holds_instead_of_reporting_calm_without_evidence():
    engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode='fitted'))
    engine.update(dict(BUSY))
    before = engine.score
    engine.update(dict(SPARSE))
    assert engine.abstained is True
    assert engine.score == pytest.approx(before)


def test_fitted_mode_falls_back_to_formula_when_the_model_file_is_missing():
    engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode='fitted',
                               model_path='no/such/model.json'))
    assert engine.model_mode == 'formula'
    assert engine.load_error
    engine.update(dict(BUSY))
    assert engine.score > 0.0


def test_unknown_model_mode_is_ignored():
    engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode='nonsense'))
    assert engine.model_mode == 'formula'


# A button-only pressure section: no typing, a little pointer travel, no click
# in this window. Under the old shortcut this counted as idle and decayed to 0.
PRESSURE_LIKE = {
    'keys_per_second': 0.0, 'error_rate': 0.0, 'mean_dwell': 0.0,
    'mean_flight': 0.0, 'std_flight': 0.0, 'flight_count': 0,
    'mouse_distance': 120.0, 'mouse_clicks': 0.0,
}

NOTHING = dict(PRESSURE_LIKE, mouse_distance=0.0)


def _raised_engine(**extra):
    engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode='fitted', **extra))
    for _ in range(12):
        engine.update(dict(BUSY))
    assert engine.score > 20.0
    return engine


def test_fitted_mode_does_not_read_low_activity_as_idle():
    engine = _raised_engine()
    before = engine.score
    engine.update(dict(PRESSURE_LIKE))
    assert engine.abstained is True
    assert engine.score == pytest.approx(before)


def test_formula_mode_still_decays_on_low_activity():
    engine = StressEngine(dict(DEFAULT_SETTINGS))
    for _ in range(12):
        engine.update(dict(BUSY))
    before = engine.score
    engine.update(dict(PRESSURE_LIKE))
    assert engine.score < before


def test_fitted_mode_decays_when_there_is_no_activity_at_all():
    engine = _raised_engine()
    before = engine.score
    engine.update(dict(NOTHING))
    assert engine.score < before


def test_abstain_hold_is_bounded():
    engine = _raised_engine(abstain_hold_ticks=3)
    before = engine.score
    for _ in range(3):
        engine.update(dict(PRESSURE_LIKE))
    assert engine.score == pytest.approx(before)
    for _ in range(5):
        engine.update(dict(PRESSURE_LIKE))
    assert engine.score < before


def test_an_informative_window_resets_the_abstain_run():
    engine = _raised_engine(abstain_hold_ticks=3)
    for _ in range(3):
        engine.update(dict(PRESSURE_LIKE))
    engine.update(dict(BUSY))
    assert engine.abstained is False
    before = engine.score
    for _ in range(3):
        engine.update(dict(PRESSURE_LIKE))
    assert engine.score == pytest.approx(before)
