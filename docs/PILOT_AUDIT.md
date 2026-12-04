# Aura UI — audit of the experiments and what they support

**Date:** 4 December 2026 · **Scope:** `experiments/`, `Phase_2_Submission/`, `Phase_3_Submission/`, the stress engine and fitted model, and the exports on disk.
**Reproduce every number below:** `python experiments/audit_pilot_validity.py` (uses only committed data).

---

## 1. Bottom line

| Question | Answer |
|---|---|
| Did the pilot show the old stress score is wrong? | **Yes.** On real people it scores AUC 0.25 (below chance), peaks during calm copy-typing and reads exactly 0 in every pressure block. |
| Did it show the new model works? | **Not yet.** Most of the 0.88 AUC is explained by task order and "is this the typing baseline". On the contrast that is not confounded, a single feature beats the fitted model. |
| Does it support the app's premise (behaviour carries a strain signal)? | **Partly.** Pointer direction reversals and typing pauses rise under the induced conditions. This is consistent with the premise, but it cannot separate strain from engagement or task switching. |
| Does it say anything about Aura's adaptive UI or adaptive search? | **No.** Nothing in the pilot tested a layout, nudge or intervention. The search-study exports on disk are empty. |
| Is the fitted mode in the app working? | **It was not.** Three defects (section 4) meant it behaved like the old score in the pressure blocks. Fixed in this change, see section 7. |

---

## 2. What each experiment actually is

| Phase | Design | What it can and cannot show |
|---|---|---|
| **Phase 2** (14 Nov) | Synthetic feature vectors, built to match what the engine's formula consumes, replayed through that formula. AUC 0.994, accuracy 93.3 %. | Shows the code runs and the collector is privacy-safe. It is circular as evidence of validity, because the inputs encode "fast, erratic typing = stress", which is the formula's own assumption. The report says this itself. |
| **Phase 3** (3 Dec) | 7 participants (4 intervention, 3 control), 6 induced-stress sections in a fixed order, browser telemetry plus the 3 Hz daemon. | The first real data. It contradicts Phase 2: the formula that scored 0.994 on synthetic input scores 0.25 on people. |
| **Aura Search study** | `exports/` holds 13 folders. | **All empty.** Each is one 3-second test session with 0 ticks and 0 searches. There is no search-adaptation data. |
| **Offline benchmark** (`paper/data/`) | 36 LLM-composed layouts over 3 tasks. | Shows the validator catches fabricated claims (14 of 36 specs drifted, all caught, 42 ungrounded elements). That is a system property and is unrelated to the stress question. |

Note that the raw study files (`dist/raw data/`) are gitignored and not on disk, so `analyze_study_sessions.py` and `train_stress_model.py` cannot be re-run from the repo today.

---

## 3. What the Phase 3 data does support

- **The placeholder is measuring typing volume.** Mean score: baseline 10.7, reading 2.8, timed 0.2, pressure 0.0, verification 4.5. It is highest during the calm copy-typing section.
- **Hesitation and correction in movement and typing carry signal.** Direction reversals per second, pause rate and mean dwell rise under strain. Keys per second and flight-time variability point the other way across tasks.
- **Typing slows clearly under the frustration induction.** Median gap between keys 0.157 s (baseline) to 0.499 s (verification), with 10.4 % of gaps over 2 s.
- **No performance cost from the comparative framing** (71.4 % timed vs 91.7 % pressure). The report is right not to claim one.
- **The report's limitations section is honest.** The weaknesses below are mostly ones it names in part; this audit measures how large they are.

---

## 4. Where it falls short

### 4.1 The headline AUC is mostly task order and typing

All figures from `audit_pilot_validity.py`, 941 windows, leave-one-participant-out predictions as released.

| Check | AUC |
|---|---|
| Fitted extended model, as reported | 0.885 (participant-bootstrap 95 % CI 0.844 to 0.926) |
| **Seconds since session start, nothing else** | **0.968** |
| Fitted extended model asked "is this *not* the baseline section?" | 0.975 |
| Fitted extended model, baseline windows removed | 0.743 |
| Fitted live model, baseline windows removed | 0.706 |
| **Single feature, reversals per second, baseline removed** | **0.741** |

The sections run in a fixed order, so "stress" and "later in the session" are the same label. The model scores baseline copy-typing near zero (mean 7) and everything else high, so it largely recognises the baseline.

The low-load control shows the same thing. Reading, the section meant to be calm, gets a mean extended score of **53**, with **45 %** of windows at or above the Elevated cut-off of 60.

### 4.2 On the contrast that is not confounded with typing, a single feature wins

Pointer-only windows, reading (0) vs timed and pressure (1), n = 475:

| Predictor | AUC |
|---|---|
| Fitted extended model | 0.656 |
| Fitted live model | 0.626 |
| **reversals per second alone** | **0.809** |
| distance per second alone | 0.773 |

The report quotes 0.65 for this contrast and calls it modest. It is modest, and it is also worse than one feature. Refitting only reversals gives 0.79 under leave-one-participant-out, while the 7-feature pointer model gives 0.70. Jerk, idle fraction and speed add noise at n = 7.

Also, the typing-branch figure of 0.99 (baseline vs verification) compares copying a paragraph with copying a code after a forced failure. The report flags this correctly. It should not be used as evidence for the typing weights.

### 4.3 The fitted model in the app had three defects

1. **The shipped "live" model is not the validated one.** `write_model_json` stores each branch under the key `<first feature>_branch`. The live and extended mouse branches share a first feature (`dist_s_diag`), so the extended fit overwrote the live fit. The shipped live branch has 2 features, 7 weights, 7 standardisation values and the extended intercept. For realistic pointer input it can only move between about 16 and 63. The reported live AUC of 0.854 belongs to a model that was never written out.
   Refitting from the released window table reproduces the *live* predictions almost exactly (correlation 0.99999 with the released `fitted_live` column), so the 0.854 itself is sound.
   It does **not** reproduce the *extended* predictions: the refit correlates 0.92 with the released `fitted_extended` column and gives a pooled AUC of 0.854, not 0.884 (0.688 with baseline windows removed). The old shipped extended weights are not the full-fit of this data either. The 0.884 and 0.93 median figures therefore cannot be reproduced from the committed data and code, and should not be quoted until the raw sessions are available to re-run.
2. **Fitted mode still ran the old idle shortcut first.** `StressEngine.update` returns early when `keys_per_second < 0.2` and pointer travel is under 1.36 screen diagonals per 5 s, before the model is consulted. That condition holds for **99 %** of timed and pressure ticks. The report says the engine "holds the previous value" when the model abstains, but the early return preempted that. Replaying the real engine over the logged ticks in fitted mode gave AUC 0.30, against 0.29 for the logged formula, with the pressure blocks 99.7 % Calm.
3. **The live adapter filled missing features with zeros.** `pause_rate`, `reversals_s`, `jerk_mean`, `path_eff` and `idle_frac` were passed as `0.0`, and flight CoV was `0.0` whenever fewer than three flight times existed. The scorer reads a zero as a measured value, not a missing one. Flight CoV has a large negative weight and a baseline mean of 1.28 (sd 0.27), so a CoV of 0 is 4.7 standard deviations below baseline and added about +3 to the logit towards stress. Omitting an unmeasured feature is neutral.

Replay caveat: the exported ticks have no `std_flight`, so flight CoV cannot be computed in the replay. The audit script marks it unmeasured, which is neutral.

### 4.4 Documentation inconsistencies

- `STUDY_DESIGN_RATIONALE.md` says every feature is z-scored against **the participant's own baseline**. The model standardises against the **pooled baseline across participants** (`fitted_stress_model.json`, `analyze_study_sessions.baseline_stats`). The live path never receives a personal baseline either.
- `analysis_report.md` §8.4 describes the abstain-and-hold behaviour as working in the engine. See 4.3 (2).
- The validation figures in the model JSON and report came from the analysis script's in-memory fits, not from the shipped file (see 4.3 (1)).

### 4.5 Downstream: the search layer assumes the old score scale

`backend/search/state_fusion.py` branches on stress of 60, 45 and 30. The old formula spends most of its time under 30. The fitted extended model scores reading at 53, and the live model scores it at 34. Replacing the score without refitting those cut-offs would change which layouts fire (for example, "energized" requires stress under 30).

### 4.6 What this audit did not establish

- It did not verify that the daemon's pointer features match the browser features used for fitting. An earlier note in this review suggested the daemon was coarser. That was not shown: the browser median speed (while moving) and the daemon distance per 5 s window are different quantities, so they cannot be compared directly. What is true is that the daemon records no reversals or pause statistics, so the strongest features cannot be computed live.
- It could not re-run the original pipeline (raw files absent).

---

## 5. Does this support Aura?

**The premise is plausible and the current implementation does not yet deliver it.** The data supports "behaviour changes under induced strain, in hesitation and correction more than speed and volume". It does not support the claim that the score measures stress, and it does not touch the claim that adapting the interface helps.

The evidence the paper can currently cite for the system is:

- the grounding validator result (a system property),
- the evidence-matrix design rationale (literature, not an effect of Aura),
- the pilot's finding that the placeholder fails, which is a useful negative result.

The evidence it cannot cite: validated detection, any benefit of adaptive layouts, any benefit of ambient interventions, or the five-state fusion rules.

---

## 6. Way forward

1. **Fix the pipeline defects** (done in this change, section 7) and keep the raw session files somewhere durable (not `dist/`), so the analysis can be re-run.
2. **Simplify the detector.** Start with reversals per second, pause rate, clicks per minute and pointer distance, each normalised per person. Drop jerk, speed, idle fraction and flight CoV until a larger sample supports them.
3. **Make the daemon match the model.** Add per-window direction reversals and pause statistics to `TelemetryDaemon`, and add them to the `research.py` field whitelist. Without this the strongest signals exist only in the browser study page. This was not done here because it changes the data schema.
4. **Rewrite the protocol for the 36-person study** (as the report already recommends):
   - counterbalance section order,
   - add task-matched neutral controls,
   - put typed answers in the timed and pressure sections,
   - log the arm in the session payload,
   - collect self-report per section,
   - report pointer-only, typing-only and fused models separately.
5. **Frame the output honestly.** Call it a behavioural strain proxy. Keep the abstain state visible. Refit the `state_fusion` cut-offs on the new score before it becomes the default.
6. **Run Study 0 (8 to 12 people).** It is the first test of what the app is for: whether state-aware layouts help under time pressure. Ethics approval and pre-registration still gate it (see `EXPERIMENT_EXECUTION_PLAYBOOK.md`).
7. **Fix the paper text.** The "replacement for the no-human-data statement" in `analysis_report.md` §11.1 should report the confound (AUC 0.74 with baseline removed, order alone 0.97) alongside the 0.88.

---

## 7. Fixes applied in this change

| Defect | Fix | Where |
|---|---|---|
| Live and extended pointer models overwrote each other | Branches are keyed by explicit name (`mouse_live`, `mouse_extended`, `typing`). The coefficient file was refit with `--from-windows`. The live pointer branch now has 2 features, 2 weights and its own intercept and standardisation. | `experiments/analyze_study_sessions.py`, `experiments/train_stress_model.py`, `backend/fitted_stress_model.json` |
| Fitted mode took the formula's idle shortcut first | In fitted mode the model decides. Only a window with no keys, no pointer travel and no clicks decays. | `backend/stress_engine.py` |
| Abstain-and-hold could in principle pin a reading | The hold is bounded (`abstain_hold_ticks`, default 90, about 30 s at 3 Hz), after which the reading releases as it does when idle. | `backend/stress_engine.py` |
| Adapter passed unmeasured features as 0 | Pause rate, reversals, jerk, path efficiency, idle fraction and under-sampled flight CoV are omitted, which scores neutral. | `backend/stress_model.py` |
| No way to refit without the raw sessions | `train_stress_model.py --from-windows` (and `--dry-run`). Records its provenance in the JSON. | `experiments/train_stress_model.py` |

Not changed: the default `model_mode` stays `formula`. Formula-mode output is bit-identical to before over 5000 random ticks.

### Before and after, live engine replayed over the 14,529 logged in-session ticks

Pointer distance and clicks are the only pointer inputs the daemon has, so this is the ceiling of the live pipeline, not of the model.

| Section | Before: Calm % | Before: mean | After: Calm % | After: mean |
|---|---|---|---|---|
| Baseline | 96.1 | 14.8 | 89.3 | 8.3 |
| Reading | 97.1 | 3.2 | 79.8 | 17.6 |
| Timed | 99.2 | 0.6 | 67.6 | 27.2 |
| Pressure | 99.7 | 0.3 | 67.3 | 27.8 |
| Verification | 83.8 | 10.9 | 48.1 | 37.7 |
| Recovery | 94.3 | 3.7 | 36.6 | 60.4 |

Pooled AUC against the stress label went from 0.30 to 0.55 (0.47 to 0.56 with baseline removed). The pressure blocks no longer read as calm, and the section ordering is now sensible. It is still a weak detector: two pointer features cannot do what reversals and pauses do in the study capture. The recovery figure rests on 456 ticks of a click-heavy debrief and should be read as an artefact.

### Tests

22 stress tests pass (9 new). Five of the new ones fail on the previous code (the idle shortcut, the bounded hold, the hold reset, the zero-filled adapter, the inconsistent coefficient file). The full suite passes (187).

### Still open

- Daemon capture of reversals and pause statistics (needs a `research.py` whitelist change, so it is a schema decision for the team).
- Raw sessions are still not in the repo, so the extended-model figures cannot be reproduced.
- The `state_fusion.py` cut-offs have not been re-fitted to the new score scale. The default stays on the formula, so nothing changes until `model_mode` is switched.
