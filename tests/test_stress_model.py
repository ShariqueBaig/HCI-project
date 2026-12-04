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


def test_adapter_does_not_pass_unmeasured_features_as_zero():
    class Spy:
        def score(self, mouse, typing=None, baseline=None):
            self.mouse, self.typing = mouse, typing
            return {'abstain': True}

    spy = Spy()
    score_from_engine_features({
        'mouse_distance': 800.0, 'mouse_clicks': 2.0, 'keys_per_second': 2.0,
        'error_rate': 0.05, 'mean_dwell': 0.12, 'mean_flight': 0.1,
        'std_flight': 0.05, 'flight_count': 2,   # too few samples for a CoV
    }, model=spy)
    for name in ('reversals_s', 'jerk_mean', 'path_eff', 'idle_frac'):
        assert name not in spy.mouse
    for name in ('pause_rate', 'flight_cov'):
        assert name not in spy.typing

    score_from_engine_features({
        'mouse_distance': 800.0, 'mouse_clicks': 2.0, 'keys_per_second': 2.0,
        'error_rate': 0.05, 'mean_dwell': 0.12, 'mean_flight': 0.1,
        'std_flight': 0.05, 'flight_count': 12,
    }, model=spy)
    assert spy.typing['flight_cov'] == pytest.approx(0.5)


def test_missing_feature_is_scored_as_neutral():
    # Absent = z of 0. A feature passed as 0.0 would be a real value.
    absent = model().score({'dist_s_diag': 0.0, 'n_moves': 40})
    assert absent['score'] == pytest.approx(50.0)


def test_shipped_model_branches_are_self_consistent():
    if not os.path.exists(MODEL_FILE):
        pytest.skip('fitted model not generated yet')
    with open(MODEL_FILE, encoding='utf-8') as handle:
        spec = json.load(handle)
    for variant, block in spec['models'].items():
        for branch_name, branch in block.items():
            if branch_name == 'fusion':
                continue
            n = len(branch['features'])
            assert len(branch['w']) == n, (variant, branch_name)
            assert len(branch['mu']) == n, (variant, branch_name)
            assert len(branch['sd']) == n, (variant, branch_name)
    # The live and extended pointer branches are different models.
    live = spec['models']['live']['mouse']
    extended = spec['models']['extended']['mouse']
    assert live['features'] == spec['features']['mouse_live']
    assert extended['features'] == spec['features']['mouse_extended']
    assert live['w'] != extended['w'][:len(live['w'])]


def test_refit_keeps_live_and_extended_branches_separate():
    pytest.importorskip('numpy')
    pytest.importorskip('matplotlib')
    sys.path.insert(0, os.path.join(HERE, 'experiments'))
    csv_path = os.path.join(HERE, 'Phase_3_Submission', 'data', '09_window_predictions.csv')
    if not os.path.exists(csv_path):
        pytest.skip('released window table not present')
    from analyze_study_sessions import train_and_validate
    from train_stress_model import windows_from_csv
    fit = train_and_validate(windows_from_csv(csv_path))
    assert len(fit['models']['mouse_live']['w']) == 2
    assert len(fit['models']['mouse_extended']['w']) == 7
