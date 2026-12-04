"""Data-fitted behavioural stress scorer for Aura UI (Phase 3).

This module replaces the hand-tuned weights in :mod:`backend.stress_engine`
with coefficients fitted to the seven pilot study sessions. It is opt-in:
`StressEngine` keeps using the original formula unless the settings dict sets
`model_mode = "fitted"`.

Design notes that matter for correctness:

* Two branches. Mouse activity is available in every phase of every session,
  so the mouse branch always contributes. Typing features only exist while the
  participant is at a keyboard, so the typing branch is optional and its
  weight is dropped (not zero-filled) when there is no keystroke evidence.
* Baseline relative. All inputs are z-scored against the participant's own
  baseline-phase means and standard deviations. The baseline phase is a
  natural-cadence reference, not an ability test: participants typed on
  keyboards they were not used to.
* Abstain instead of reporting calm. When neither branch has evidence, the
  scorer returns `score = None` with low confidence instead of 0.0, because a
  silent window is not evidence of a calm user.

Coefficients live in `backend/fitted_stress_model.json`, produced by
`experiments/train_stress_model.py`.
"""
import json
import math
import os

MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fitted_stress_model.json')

# Feature order used by the shipped model. Keep in step with the JSON file.
MOUSE_LIVE = ['dist_s_diag', 'click_rate']
MOUSE_EXTENDED = ['dist_s_diag', 'click_rate', 'v_med', 'reversals_s', 'jerk_mean', 'path_eff', 'idle_frac']
TYPING = ['kps', 'err_rate', 'dwell_mean', 'flight_cov', 'pause_rate']

TIER_LABELS = ['Calm', 'Mild', 'Elevated']

# Below this confidence the reading is suppressed rather than reported.
DEFAULT_MIN_CONFIDENCE = 0.35
# A window needs this many mouse events (moves + clicks) before it counts.
MIN_MOUSE_EVENTS = 8
# ...and this many keystrokes before the typing branch counts.
MIN_TYPING_KEYS = 5


def _sigmoid(z):
    if z < -30.0:
        return 0.0
    if z > 30.0:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def _z(value, mu, sd):
    if not sd:
        return 0.0
    return (float(value) - float(mu)) / float(sd)


class FittedStressModel:
    """Logistic scorer over baseline-relative mouse and typing features."""

    def __init__(self, spec, variant='live'):
        if variant not in spec['models']:
            raise ValueError('unknown model variant: {}'.format(variant))
        self.spec = spec
        self.variant = variant
        self.model = spec['models'][variant]
        self.std = spec['standardisation']
        self.features = spec.get('features', {})
        self.min_confidence = float(spec.get('abstain', {}).get('min_confidence', DEFAULT_MIN_CONFIDENCE))
        self.tiers = spec.get('tiers', {'mild': 30, 'elevated': 60})

    # -- construction ----------------------------------------------------
    @classmethod
    def load(cls, path=None, variant='live'):
        path = path or MODEL_FILE
        with open(path, encoding='utf-8') as handle:
            return cls(json.load(handle), variant=variant)

    @classmethod
    def from_dict(cls, spec, variant='live'):
        return cls(spec, variant=variant)

    # -- inference ------------------------------------------------------
    def score(self, mouse, typing=None, baseline=None):
        """Score one observation window.

        `mouse` is a dict of mouse features; `typing` is a dict of typing
        features or None. `baseline` optionally overrides the population
        baseline used for z-scoring with the participant's own values.
        Returns a dict: score (0-100 or None), confidence, tier, evidence.
        """
        mouse = dict(mouse or {})
        typing = dict(typing or {}) if typing else None

        stats = self.std
        if baseline:
            for branch in ('mouse_live', 'mouse_extended', 'typing'):
                if branch in stats and baseline.get(branch):
                    stats = dict(stats)
                    stats[branch] = baseline[branch]

        # Availability is evidence-based: an empty window is not calm.
        mouse_events = int(mouse.get('n_moves', 0)) + int(mouse.get('n_clicks', 0))
        mouse_ok = mouse_events >= MIN_MOUSE_EVENTS
        typing_keys = int((typing or {}).get('n_keys', 0))
        typing_ok = bool(typing) and typing_keys >= MIN_TYPING_KEYS

        parts = []
        if mouse_ok:
            stats_key = 'mouse_live' if self.variant == 'live' else 'mouse_extended'
            logit = self._branch_with_stats('mouse', stats_key, mouse, stats)
            parts.append((logit, float(self.model['fusion']['w_mouse']), 'mouse'))
        if typing_ok:
            logit = self._branch_with_stats('typing', 'typing', typing, stats)
            parts.append((logit, float(self.model['fusion']['w_typing']), 'typing'))

        if not parts:
            return {
                'score': None,
                'confidence': 0.0,
                'tier': None,
                'label': 'Unknown',
                'abstain': True,
                'evidence': 'No keystroke or mouse evidence in this window; stress is not reported.',
                'components': {},
            }

        # Confidence: how much evidence, and how many branches agree to speak.
        coverage = min(1.0, mouse_events / 40.0) if mouse_ok else 0.0
        if typing_ok:
            coverage = max(coverage, min(1.0, typing_keys / 40.0))
        confidence = min(1.0, 0.55 * coverage + (0.25 if len(parts) == 2 else 0.0))

        total_w = sum(w for _, w, _ in parts)
        fused = sum(logit * w for logit, w, _ in parts) / total_w
        probability = _sigmoid(fused)

        if confidence < self.min_confidence:
            return {
                'score': None,
                'confidence': round(confidence, 2),
                'tier': None,
                'label': 'Unknown',
                'abstain': True,
                'evidence': 'Too little activity to read stress reliably.',
                'components': {name: round(_sigmoid(logit), 3) for logit, _, name in parts},
            }

        score = 100.0 * probability
        tier = 2 if score >= self.tiers['elevated'] else (1 if score >= self.tiers['mild'] else 0)
        evidence = []
        if mouse_ok:
            evidence.append('Mouse movement in this window: {:.0f} px/s, {:.1f} direction changes/s.'.format(
                float(mouse.get('dist_s', 0.0)), float(mouse.get('reversals_s', 0.0))))
        if typing_ok:
            evidence.append('Typing: {:.1f} keys/s, {:.0f} ms per key, {:.0f}% backspaces.'.format(
                float(typing.get('kps', 0.0)), 1000.0 * float(typing.get('dwell_mean', 0.0)),
                100.0 * float(typing.get('err_rate', 0.0))))
        if not typing_ok:
            evidence.append('No keystrokes in this window, so the reading is from movement alone.')

        return {
            'score': round(score, 1),
            'confidence': round(confidence, 2),
            'tier': tier,
            'label': TIER_LABELS[tier],
            'abstain': False,
            'evidence': ' '.join(evidence),
            'components': {name: round(_sigmoid(logit), 3) for logit, _, name in parts},
        }

    def _branch_with_stats(self, branch, stats_branch, values, stats):
        model = self.model[branch]
        stat = stats[stats_branch]
        z = float(model['b'])
        for idx, name in enumerate(model['features']):
            mu = stat['mu'][idx]
            sd = stat['sd'][idx]
            z += float(model['w'][idx]) * _z(values.get(name, mu), mu, sd)
        return z


def score_from_engine_features(features, baseline=None, variant='live', model=None):
    """Adapter for the live `TelemetryDaemon.get_features()` dict.

    The daemon reports mouse travel in pixels and click counts over its 5 s
    window, so the mouse branch sees DPI-normalised distance per second and
    clicks per minute. Kinematic extras (velocity, reversals, jerk) are only
    available in the study capture and are used by the `extended` variant.
    The daemon does not measure them, so they are left out rather than zeroed.
    """
    model = model or FittedStressModel.load(variant=variant)
    diag = 2203.0
    window = 5.0
    distance = float(features.get('mouse_distance', 0.0) or 0.0)
    clicks = float(features.get('mouse_clicks', 0.0) or 0.0)
    flight_mean = float(features.get('mean_flight', 0.0) or 0.0)
    flight_sd = float(features.get('std_flight', 0.0) or 0.0)
    flight_count = int(features.get('flight_count', 0) or 0)
    keys = float(features.get('keys_per_second', 0.0) or 0.0) * window

    # Only features the daemon actually measures are passed. A feature that is
    # absent is scored as neutral (z = 0); passing 0.0 for something unmeasured
    # (pause rate, reversals, ...) would read as a real value below the baseline
    # mean and bias the score.
    mouse = {
        'dist_s_diag': (distance / diag) / window,
        'click_rate': clicks * (60.0 / window),
        'n_moves': int(max(0, round(distance / 40.0))),  # proxy: ~40 px per sampled move
        'n_clicks': int(clicks),
        'dist_s': distance / window,
    }
    typing = {
        'kps': keys / window,
        'err_rate': float(features.get('error_rate', 0.0) or 0.0),
        'dwell_mean': float(features.get('mean_dwell', 0.0) or 0.0),
        'n_keys': int(round(keys)),
    }
    # Flight CoV needs a few samples; with fewer it is unmeasured, not zero.
    if flight_mean > 0 and flight_count >= 3:
        typing['flight_cov'] = flight_sd / flight_mean
    return model.score(mouse, typing, baseline=baseline)
