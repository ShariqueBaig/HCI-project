"""Tests for the data-fitted stress scorer."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from backend.stress_model import (  # noqa: E402
    FittedStressModel, MODEL_FILE, score_from_engine_features,
)

SPEC = {
    'features': {'mouse_live': ['dist_s_diag'], 'mouse_extended': ['dist_s_diag'],
                 'typing': ['kps']},
    'standardisation': {
        'mouse_live': {'mu': [0.0], 'sd': [1.0]},
        'mouse_extended': {'mu': [0.0], 'sd': [1.0]},
        'typing': {'mu': [0.0], 'sd': [1.0]},
    },
    'models': {
        'live': {
            'mouse': {'features': ['dist_s_diag'], 'w': [1.0], 'b': 0.0},
            'typing': {'features': ['kps'], 'w': [-1.0], 'b': 0.0},
            'fusion': {'w_mouse': 1.0, 'w_typing': 0.6},
        },
        'extended': {
            'mouse': {'features': ['dist_s_diag'], 'w': [1.0], 'b': 0.0},
            'typing': {'features': ['kps'], 'w': [-1.0], 'b': 0.0},
            'fusion': {'w_mouse': 1.0, 'w_typing': 0.6},
        },
    },
    'abstain': {'min_confidence': 0.35},
    'tiers': {'mild': 30, 'elevated': 60},
}


def model():
    return FittedStressModel.from_dict(SPEC)


def test_mouse_only_window_is_scored():
    result = model().score({'dist_s_diag': 1.0, 'n_moves': 40, 'n_clicks': 2})
    assert result['abstain'] is False
    assert result['score'] is not None
    assert 0.0 <= result['score'] <= 100.0
    assert result['tier'] in (0, 1, 2)


def test_empty_window_abstains_instead_of_reporting_calm():
    result = model().score({'n_moves': 0, 'n_clicks': 0})
    assert result['abstain'] is True
    assert result['score'] is None
    assert result['label'] == 'Unknown'
    assert result['confidence'] == 0.0


def test_sparse_mouse_evidence_does_not_count_as_mouse_evidence():
    result = model().score({'dist_s_diag': 2.0, 'n_moves': 3, 'n_clicks': 0})
    assert result['abstain'] is True


def test_fast_typing_scores_below_slow_typing():
    fast = model().score({'n_moves': 0, 'n_clicks': 0}, {'kps': 2.0, 'n_keys': 40})
    slow = model().score({'n_moves': 0, 'n_clicks': 0}, {'kps': 0.2, 'n_keys': 40})
    assert fast['abstain'] is False and slow['abstain'] is False
    assert slow['score'] > fast['score']


def test_fusion_dilutes_a_single_branch():
    mouse_only = model().score({'dist_s_diag': 1.0, 'n_moves': 40})
    fused = model().score({'dist_s_diag': 1.0, 'n_moves': 40}, {'kps': 0.0, 'n_keys': 40})
    assert mouse_only['components'].keys() == {'mouse'}
    assert set(fused['components']) == {'mouse', 'typing'}
    assert fused['components']['typing'] < fused['components']['mouse']


def test_tier_thresholds_follow_the_spec():
    low = model().score({'dist_s_diag': -4.0, 'n_moves': 40})
    high = model().score({'dist_s_diag': 4.0, 'n_moves': 40})
    assert low['tier'] == 0
    assert high['tier'] == 2
    assert low['score'] < 30 <= high['score']


def test_engine_adapter_scores_and_abstains():
    model_instance = model()
    idle = score_from_engine_features({
        'mouse_distance': 0.0, 'mouse_clicks': 0.0, 'keys_per_second': 0.0,
        'error_rate': 0.0, 'mean_dwell': 0.0, 'mean_flight': 0.0,
        'std_flight': 0.0, 'flight_count': 0,
    }, model=model_instance)
    assert idle['abstain'] is True

    busy = score_from_engine_features({
        'mouse_distance': 6000.0, 'mouse_clicks': 4.0, 'keys_per_second': 3.0,
        'error_rate': 0.1, 'mean_dwell': 0.15, 'mean_flight': 0.1,
        'std_flight': 0.05, 'flight_count': 12,
    }, model=model_instance)
    assert busy['abstain'] is False
    assert 0.0 <= busy['score'] <= 100.0


def test_shipped_model_loads_and_scores():
    if not os.path.exists(MODEL_FILE):
        pytest.skip('fitted model not generated yet; run experiments/analyze_study_sessions.py')
    with open(MODEL_FILE, encoding='utf-8') as handle:
        spec = json.load(handle)
    assert spec['validation']['windows'] > 0
    for variant in ('live', 'extended'):
        instance = FittedStressModel.load(variant=variant)
        result = instance.score(
            {'dist_s_diag': 0.4, 'click_rate': 20.0, 'n_moves': 60, 'n_clicks': 3,
             'v_med': 400.0, 'reversals_s': 1.5, 'jerk_mean': 9000.0,
             'path_eff': 0.5, 'idle_frac': 0.2},
            {'kps': 2.0, 'err_rate': 0.06, 'dwell_mean': 0.12,
             'flight_cov': 0.5, 'pause_rate': 0.1, 'n_keys': 30},
        )
        assert result['abstain'] is False
        assert 0.0 <= result['score'] <= 100.0
