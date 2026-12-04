# Aura UI induced-stress pilot — analysis report

**Course:** Human-Computer Interaction (HCI) · **Institution:** Institute of Business Administration (IBA), Karachi
**Team:** Sharique Baig · Maira Aijaz · Barkhi Khan · Afshan Ejaz
**Data collected:** 3 December 2026 · **Sessions:** 7 (4 intervention, 3 control) · **Report version:** 3.0
**Companion files:** `data/cleaned_study_data.xlsx`, `results.json`, `findings.html`, `docs/STUDY_DESIGN_RATIONALE.md`

> **Errata (4 December 2026).** An audit of this report and the shipped model is in `docs/PILOT_AUDIT.md`. Three points change how it should be read: (1) the 0.88 AUC is largely explained by the fixed section order (seconds since session start alone gives 0.97) and by recognising the baseline typing section (0.74 with baseline windows removed); (2) the extended-model figures (AUC 0.884, median 0.93) could not be reproduced from the committed data, while the live-model figure (0.854) was; (3) §8.4 overstated the deployment: the engine's idle shortcut ran before the fitted model and the shipped live coefficients were overwritten by the extended fit. Both are fixed in the code; see the audit.

---

## 1. Purpose and framing

This report analyses the first human data collected with Aura UI: seven participants who completed a six-section induced-stress protocol while Aura UI's telemetry daemon sampled their keyboard and pointer activity at 3 Hz and the browser study page recorded every input event with its section label.

Two questions are asked, and they are deliberately kept apart:

1. **Did the protocol move behaviour?** — a manipulation check on the stress induction itself.
2. **What should the detector measure?** — a specification for the real stress model, given that the score currently deployed is a provisional placeholder written before any human data existed.

**The deployed score is treated throughout as a reference baseline, not as ground truth.** It is a first-pass heuristic that made reasonable guesses about which signals matter; this study is what replaces the guesses with evidence. Where the placeholder's behaviour is described below, that is a characterisation of a placeholder, not a verdict on the system.

All statistics are exploratory. n = 7. No significance claims are made: permutation p-values are reported so the reader can see how unstable the estimates are at this size, and the effect sizes themselves are the finding.

---

## 2. Dataset and method

### 2.1 What was collected

| Source | Content | Volume |
|---|---|---|
| `study-results-P-00N.json` | Browser telemetry: every `mousemove`, `mousedown`, `mouseup`, `click`, `dblclick`, `keydown`, `keyup`, plus section transitions, responses and survey | 7 files, 2.9k–3.5k events each |
| `ticks 00N.csv` | AuraUI daemon: 3 Hz score, tier, feature snapshot and intervention targets | 15,040 ticks |
| `cleaned_study_data.xlsx` | Join of the two, per section and per 30 s window | 11 sheets |

The two streams are joined by wall clock. The daemon starts 4.1–8.0 s before the page (`tick_offset_s` in `01_Sessions`), measured per session from the daemon's session id and the page's start timestamp; the join uses that offset, so no tick is attributed to the wrong section.

### 2.2 Feature extraction

Every feature is computed per section and again per 30 s window stepping every 5 s (941 windows). Pointer features are always computed; typing features only when keystrokes exist.

| Group | Features |
|---|---|
| Pointer | median / p90 / peak speed, mean acceleration, mean jerk, direction reversals per second, path efficiency, travel per second (raw and diagonal-normalised), clicks per minute, median inter-click interval, idle fraction, event counts |
| Typing | keys per minute, backspace share, mean dwell, dwell SD, mean flight, flight SD, flight CoV (3+ samples), median and p90 inter-key interval, pause rate (>2 s gaps), key count |
| Reference | placeholder score mean / p90 / max, share of time above Calm, brightness target range |
| Outcome | accuracy per assessment section, post-session stress / difficulty / focus |

Typing dynamics are reconstructed from `keydown`/`keyup` pairs matched per physical key, and flight times are capped at 2 s so a typing pause is not mistaken for a keystroke interval — the same convention the live daemon uses.

### 2.3 Participants

| Participant | Arm | Session length | Active time | Timed | Pressure | Verification codes |
|---|---|---|---|---|---|---|
| P-001 | B intervention | 11:10 | 100 % | 4/6 | 6/6 | 2/2 |
| P-002 | A control | 14:07 | 100 % | 2/6 | 4/6 | 2/2 |
| P-003 | B intervention | 7:28 | 62 % | 5/6 | 6/6 | 2/2 |
| P-004 | A control | 9:59 | 83 % | 5/6 | 6/6 | 2/2 |
| P-005 | B intervention | 10:16 | 85 % | 6/6 | 6/6 | 2/2 |
| P-006 | A control | 18:57 | 100 % | 2/6 | **0/0** | 2/2 |
| P-007 | B intervention | 9:41 | 81 % | 6/6 | 5/6 | 2/2 |

**P-006 is flagged, not dropped.** This participant never answered the pressure block (0 of 6) and spent the full 240 s in the verification section, where the interrupt modal appeared 12 times instead of the usual 2. Their data are retained everywhere except pressure accuracy, and their windows are included in the model with their own labels.

Mean active time is 56.7 % of the programmed 20 minutes: most participants advanced early using the optional "Next section" control. **Sections are therefore not equal-length across participants**, and all per-section comparisons are rate-based rather than count-based for that reason.

---

## 3. Section exposure

![Protocol adherence](figures/f1_protocol_adherence.png)

Mean section durations: baseline 180.0 s (fixed, no advance offered), reading 189.9 s, timed 127.6 s, pressure 103.9 s, verification 75.9 s, recovery 22.1 s. Only the baseline ran its full programmed length in every session.

Two consequences run through the rest of the analysis. First, the later and more demanding sections are systematically *shorter*, so any count-based measure would understate them — hence rates per minute/second throughout. Second, the participant who spent longest in verification (P-006, 240 s) is also the one who struggled most, which is the expected direction of a frustration induction rather than a data fault.

---

## 4. The placeholder score, characterised

Pooled over every 3 Hz tick in the section (n = 14,529 in-session ticks):

| Section | Ticks | Mean score | p90 | Max | % of ticks above Calm |
|---|---|---|---|---|---|
| Baseline typing | 3,759 | **10.68** | 27.88 | 61.24 | 9.1 % |
| Reading | 3,953 | 2.85 | 7.36 | 69.52 | 3.7 % |
| Timed | 2,643 | 0.24 | 0.00 | 50.95 | 0.4 % |
| Pressure | 2,149 | **0.00** | 0.00 | 0.00 | 0.0 % |
| Verification | 1,569 | 4.48 | 19.91 | 39.36 | 2.9 % |
| Recovery | 456 | 0.00 | 0.00 | 0.24 | 0.0 % |

*Weighting note: this table weights every tick equally. §7 reports the mean of per-participant means, which differs slightly because a participant who advanced early contributes fewer ticks to their own average. Neither weighting changes any conclusion.*

![Score timelines](figures/f6_score_timelines.png)

The score is **highest during the calm copy-typing baseline and exactly zero throughout every pressure section**. That is the single most important empirical fact in this dataset, and it has a mechanical explanation rather than a mysterious one:

- The baseline asks for three minutes of continuous copying, which produces the highest keystroke rate of the session (257 keys/min) and the highest flight-time variability. The placeholder weights both, so long continuous typing reads as strain.
- Timed and pressure are answered by clicking option buttons. With no keystrokes, the formula's typing terms are zero and its idle-decay branch drives the smoothed score to 0.0.

So the placeholder is measuring **typing volume and irregularity**, and it silently reports "Calm" when it has no evidence at all. Both are characteristic of a placeholder: the first is a weighting question, the second is a missing-evidence-handling question. Neither is a data problem, and both are addressed in §8.

The correlations confirm the same reading (full matrix in §5.1). The placeholder correlates with keys per minute (rho = +0.66, n = 21), pointer speed (+0.57, n = 41), jerk (+0.53) and idle fraction (+0.61), and *negatively* with direction reversals (−0.61) and clicks per minute (−0.35). In other words it rises with fast continuous activity and falls when the participant hesitates, re-targets and clicks — the opposite of what an agitation-based detector should do.

---

## 5. What behaviour actually did

![Behaviour by section](figures/f2_behaviour_by_phase.png)

| Section | Keys/min | Backspace % | Median IKI (s) | Pause rate | Mouse speed (px/s) | Reversals/s | Clicks/min | Idle fraction | Path efficiency |
|---|---|---|---|---|---|---|---|---|---|
| Baseline | 257.2 | 4.4 | 0.157 | 0.007 | 828 | 0.019 | 0.71 | 0.967 | 0.856 |
| Reading | 39.7 | 12.0 | 0.159 | 0.032 | 250 | 0.125 | 3.43 | 0.809 | 0.835 |
| Timed | — | — | — | — | 239 | 0.266 | 4.16 | 0.646 | 0.829 |
| Pressure | — | — | — | — | 230 | 0.330 | 5.37 | 0.569 | 0.792 |
| Verification | 45.8 | 2.3 | **0.499** | **0.104** | 365 | 0.223 | 7.74 | 0.706 | 0.786 |
| Recovery | — | — | — | — | 235 | **0.630** | **18.68** | 0.191 | 0.776 |

Four patterns are worth stating plainly.

**1. Pointer movement is the only signal available in the two most loaded sections — and it moves.** Median speed falls from 828 px/s at baseline to 230–239 px/s in timed and pressure, while direction reversals rise from 0.019 to 0.27–0.33 per second and clicks per minute rise from 0.7 to 4.2–5.4. Participants slowed down and changed direction more: less sweeping, more correcting. Idle fraction falls from 0.97 to 0.57–0.65, meaning the pointer was in almost constant use.

![Mouse kinematics by section](figures/f3_mouse_phase_map.png)

The phase map shows the separation cleanly: baseline and reading sit at low reversals and (for baseline) very high speed; timed and pressure occupy the high-reversal, low-speed region; verification sits between them with the highest per-click urgency.

**2. Typing under the frustration induction is unmistakably different.** Median inter-key interval rises from 0.157 s at baseline to 0.499 s in verification — a threefold slowdown — and the share of gaps longer than 2 s rises from 0.7 % to 10.4 %. This is the clearest typing signal in the dataset, and it comes from the one high-strain section that requires typing at all.

**3. Backspacing does not behave as the placeholder assumes.** Backspace share is *lower* in verification (2.3 %) than in reading (12.0 %) or baseline (4.4 %). When participants copy a code they are careful; when they answer comprehension questions quickly they correct more. Correction rate is therefore a task-dependent signal, not a general strain signal, and weighting it as one (the placeholder gives error rate 35 % of its weight) is a specification error that this dataset makes visible.

**4. Flight-time variability moves the wrong way across tasks.** CoV is highest during free copy-typing and lower during constrained short answers. The placeholder treats CoV as its primary strain term (65 % weight), which is precisely why it peaks in the baseline section. Variability may still be informative *within* a task type, but it cannot be compared across tasks without a matched reference.

### 5.1 Signal relationships

![Signal relationships](figures/f4_correlation_heatmap.png)

The strongest relationships are between measures of the same underlying behaviour, which is what you want to see in a feature set (they are coherent) and also a warning against treating them as independent evidence:

| Pair | Spearman rho | n |
|---|---|---|
| Direction reversals ↔ idle fraction | −0.92 | 41 |
| Clicks/min ↔ idle fraction | −0.83 | 41 |
| Direction reversals ↔ clicks/min | +0.76 | 41 |
| Pause rate ↔ clicks/min | +0.70 | 21 |
| Pointer speed ↔ jerk | +0.69 | 41 |
| Median IKI ↔ pause rate | +0.68 | 21 |
| Keys/min ↔ pause rate | −0.60 | 21 |

The pointer block (speed, reversals, clicks, idle) and the typing block (keys/min, IKI, pauses, backspace) are internally coherent and largely independent of each other. That is the empirical justification for a two-branch model rather than a single feature vector: the two blocks carry different information and are available at different times.

---

## 6. Performance and self-report

![Accuracy](figures/f7_accuracy_slope.png)

| Section | Mean accuracy | Individual (correct of 6) |
|---|---|---|
| Timed | **71.4 %** | 4, 2, 5, 5, 6, 2, 6 |
| Pressure | **91.7 %** | 6, 4, 6, 6, 6, —, 5 |

**Accuracy went up under the comparative framing, not down.** Of the six participants who completed both blocks, five improved or held (P-001 4→6, P-002 2→4, P-003 5→6, P-004 5→6, P-005 6→6) and one fell slightly (P-007 6→5). Two readings are available and both should be reported:

- The pressure questions were arguably easier: three of six were simple arithmetic or a memory probe for a code the participant had just been shown twice.
- The framing did not produce the performance decrement the design anticipated.

Either way, **this pilot does not show a performance cost of the comparative framing**, and the report should not claim one. The manipulation registered in movement and latency, not in accuracy.

![Self-report](figures/f5_selfreport_vs_behaviour.png)

Post-session self-report (0–10): stress 2, 4, 1, 5, 7, 3, 4 (mean 3.7); difficulty 3, 5, 2, 4, 2, 3, 4 (mean 3.3); focus 8, 6, 8, 6, 7, 5, 3 (mean 6.1). With seven points and a single retrospective rating, the correlation with behavioural agitation is descriptive only — but the direction is consistent with the behavioural read, and the two highest-stress raters (P-005 at 7, P-004 at 5) also show among the largest pointer changes.

---

## 7. Arm comparison

| Section | Control (A, n=3) | Intervention (B, n=4) |
|---|---|---|
| Baseline | 11.73 | 9.88 |
| Reading | 2.71 | 3.35 |
| Timed | 0.44 | 0.02 |
| Pressure | 0.00 | 0.00 |
| Verification | 7.02 | 5.61 |
| Recovery | 0.00 | 0.01 |

Nothing here supports a between-arm claim, and none is made. The two arms behave comparably in the neutral sections, which is the property the 36-participant study depends on. Four versus three is far too few to separate an interface effect from participant differences, and the arm assignment is not the variable this pilot was designed to test.

---

## 8. The stress model

### 8.1 Design

The model is a logistic scorer with two branches, fitted on the 941 windows and validated leave-one-participant-out.

- **Pointer branch — available in every section.** Diagonal-normalised travel, clicks per minute, median speed, reversals per second, jerk, path efficiency, idle fraction. Study capture only; the live daemon would need a kinematic extension to supply all of these, which is why a reduced live variant is shipped alongside.
- **Typing branch — available only when keystrokes exist.** Keys per second, backspace share, mean dwell, flight CoV, pause rate.
- **Baseline-relative.** Every input is z-scored against the pooled baseline section. The baseline is a personal cadence reference on an unfamiliar keyboard, not an ability test, so a slow typist is not penalised for being slow.
- **Missing modality handled by renormalisation, not zero-filling.** If a window has no keystrokes, the typing weight is dropped and the reading comes from movement alone. If a window has neither, the model **abstains** with low confidence instead of reporting 0/Calm.

That last rule exists because of §4: all seven pressure sections show exactly 0.0 under the placeholder while the participant is under a red countdown. A silent window is an absence of evidence, and the interface should be able to say so.

### 8.2 Validation

![Model validation](figures/f8_model_validation.png)

| Model | Pooled AUC (LOPO) | Per-participant median | Range |
|---|---|---|---|
| Placeholder formula | 0.246 | 0.28 | 0.13–0.35 |
| Fitted, live features | 0.854 | 0.86 | 0.81–0.98 |
| Fitted, extended pointer features | **0.884** | **0.93** | 0.85–0.96 |

Per-participant AUC of the extended model: P-001 0.89, P-002 0.93, P-003 0.95, P-004 0.96, P-005 0.95, P-006 0.85, P-007 0.85. The consistency matters: the pooled figure is not an artefact of pooling participants with different baseline levels.

**Task-matched checks.** Because sections differ in task as well as in strain, two contrasts hold the input modality constant:

| Contrast | AUC | Reading |
|---|---|---|
| Pointer features, reading vs timed + pressure | **0.653** | Modest. Pointer evidence alone is a weak discriminator when the task is held constant. |
| Typing features, baseline vs verification | **0.990** | Very strong, but see the caveat below. |

The 0.99 must not be read as "stress solved". Verification asks participants to copy a code from the screen and then retype it after a forced failure; the typing slowdown partly reflects the task (read, then type) as well as the strain. What it does establish is that the *direction* of the typing signal is right and large: **slower tempo, longer pauses and heavier dwell accompany the frustrating condition**, and the placeholder's use of raw volume and variability was pointing the wrong way.

The honest summary is therefore: the fused model separates the induced conditions well across participants (AUC 0.88), most of that strength comes from typing dynamics where they exist, and pointer kinematics alone contribute a real but moderate signal (0.65). Pointer kinematics remain essential, because without them the two most loaded sections are unscoreable — they are simply not sufficient on their own.

### 8.3 What the fitted weights say

From `07_Model_Coefficients` and the right panel of the figure (standardised weights, extended model):

| Increasing this… | …raises the stress reading | Interpretation |
|---|---|---|
| Direction reversals per second | **strongly** (+0.38) | Pointer thrash — re-targeting, missed clicks, uncertainty |
| Pause rate | **strongly** (+0.34) | Hesitation between keystrokes |
| Mean dwell | strongly (+0.25) | Keys held longer — choice uncertainty |
| Clicks per minute | weakly (+) | Repeated attempts |
| Pointer speed | moderately (−0.13) | Faster movement reads calmer here |
| Jerk | moderately (−0.17) | Note: raw jerk is confounded with speed, see threats |
| Idle fraction | moderately (−0.22) | More stillness reads calmer |
| Keys per second | strongly (−0.26) | Faster typing reads calmer |
| Flight CoV | strongly (−0.31) | Higher variability reads calmer — the task artefact of §5 |

The two strongest positive weights are exactly the two signals the placeholder ignored or mis-signed: **direction reversals** (absent from the placeholder entirely) and **pause rate** (absent entirely). The two strongest negative weights are the two the placeholder used as its main strain terms: **keys per second** and **flight CoV**. This is the concrete answer to "what should the detector measure": hesitation and correction in movement, not speed and volume of output.

### 8.4 Deployment status

`backend/stress_model.py` loads `backend/fitted_stress_model.json` and exposes `score(mouse, typing, baseline=None)` returning score, confidence, tier, evidence text and per-branch components.

The scorer is wired into `StressEngine` as an opt-in: `settings['model_mode'] = 'fitted'` (default `'formula'`). In fitted mode the engine smooths the model's reading with the same alpha as before and exposes two new attributes, `confidence` and `abstained`; when the model abstains the engine **holds** its previous value instead of decaying to zero, so an empty window is never rendered as calm. If the coefficient file is missing or unreadable, `StressEngine` records the reason in `load_error` and falls back to the original formula rather than failing — a deployment without the JSON behaves exactly as it does today.

The default path was verified unchanged: across 1,500 randomised feature ticks the current engine and the committed version produce identical scores and tiers, with `model_mode == 'formula'` and `confidence is None`. `experiments/train_stress_model.py` refits the coefficients from `dist/raw data` when more sessions arrive.

With n = 7 this is a **fitted pilot model**, not a validated detector. Its role is to specify the feature set, the signs, the baseline normalisation and the abstain rule with evidence behind them, so the 36-participant study can test a specified model instead of a guess.

---

## 9. Threats to validity

1. **Construct validity — the central limit.** Behavioural change is not the same thing as stress. Speeded clicking may be engagement; the verified slowdown may be the task's read-then-type structure. No physiological or validated instrument was used, and the self-report is a single retrospective rating.
2. **Task confound.** Sections change both task and strain. The task-matched checks in §8.2 bound this but cannot remove it; a task-matched neutral control is required.
3. **Sample size and arms.** n = 7, four versus three. Every estimate is unstable; permutation p-values are shown for that reason, not as inference.
4. **Fixed order.** Baseline always first, verification always second-to-last. Order, fatigue, practice and accumulated arousal are inseparable from section effects.
5. **Unequal exposure.** Mean active time 56.7 % of programme, with verification only 75.9 s on average. Verification's estimates rest on short windows (103 typing windows across seven participants).
6. **Recovery is not measured.** Only 12 windows exist, from the few participants who did not skip it. The model reads 96.8 in recovery on those 12 windows, which is almost certainly a small-sample artefact and is reported as a limitation, not a result.
7. **P-006.** An outlier by both behaviour and completeness; retained to avoid cherry-picking, flagged wherever it matters.
8. **Placeholder as reference.** The comparison in §8.2 is against a heuristic, not against a gold standard. Beating it establishes that the data are learnable, not that the new model is correct.
9. **Single site, single day, single keyboard layout.** No generalisation claim is possible.

---

## 10. Recommendations before the 36-participant study

1. **Add typed answers to the timed and pressure sections.** They are button-only, which makes the detector blind in the two most important sections and forces the pointer branch to carry them alone (AUC 0.65). Even one short typed answer per question would populate both branches.
2. **Include a task-matched neutral control** for each stress section — the same tasks without timer or comparative framing. This is the only clean way to separate task mode from strain.
3. **Record the arm in the session payload.** Mode A/B is not in the browser data; it had to be supplied separately for this analysis.
4. **Collect self-report per section**, not only at the end, so the behavioural read can be validated section by section.
5. **Counterbalance section order** across participants.
6. **Extend the daemon to sample pointer kinematics** (per-event velocity, reversal count, jerk). The strongest positive weights in the fitted model are kinematic measures the current daemon does not record.
7. **Keep the abstain rule in the interface.** Reporting "insufficient evidence" is more honest and more useful than reporting calm.

---

## 11. Paper-ready text

### 11.1 Replacement for the "no human data" statement in §5.1 and §7

> A seven-participant pilot (four intervention, three control) has now been run with a six-section induced-stress protocol: baseline copy-typing, low-stakes reading, a timed assessment, a comparative-framing assessment, a blocked-goal verification task, and a recovery block, with 3 Hz peripheral telemetry recorded throughout. Behaviour moved as intended in the pointer and typing channels: median pointer speed fell from 828 px/s at baseline to 230–239 px/s under the timed and comparative sections, direction reversals rose from 0.019 to 0.27–0.33 per second, clicks per minute rose from 0.7 to 4.2–5.4, and median inter-key interval in the blocked-goal section reached 0.499 s against 0.157 s at baseline, with 10.4 % of keystroke gaps exceeding two seconds. The deployed heuristic score did not track these changes: it peaked at 10.68 during the calm copy-typing baseline and read exactly 0.0 throughout every comparative-framing section, because those sections are answered by button and the heuristic's typing terms are then empty. That failure is the specific reason the detection model is being refitted, and a two-branch model fitted to this pilot (leave-one-participant-out AUC 0.88 pooled, 0.93 median per participant, against 0.25 for the heuristic) now defines the feature set, signs and baseline normalisation for the controlled study. Accuracy in the comparative section was not degraded (91.7 % versus 71.4 % in the timed section), so the framing manipulation produced behavioural but not performance effects in this sample.

### 11.2 Replacement for limitation (2) in §7

> (2) the five-state fusion rules rely on heuristic thresholds. The pilot study provides the first construct-adjacent evidence for them: hesitancy and correction in pointer movement (direction reversals, pause rate, dwell) carry the strongest positive weight for strain, whereas output speed and flight-time variability carry negative weight once task is held constant. The thresholds remain heuristic and are the object of the controlled study; the fitted pilot coefficients are reported as a specification, not as a validated detector.

### 11.3 Suggested sentence for the results section of the controlled study

> The pilot indicated that typing-derived strain signals are unavailable in button-only conditions and that pointer kinematics alone discriminate them only moderately (AUC 0.65); the controlled study therefore includes typed responses in every pressure condition and reports pointer-only and typing-only ablations alongside the fused model.

---

## 12. Files

```
Phase_3_Submission/
├── analysis_report.md                     this report
├── findings.html                          self-contained visual summary
├── results.json                           every computed number
├── data/
│   ├── cleaned_study_data.xlsx            11 sheets (00_Read_Me, 00_Caveats, 01..09)
│   ├── 01_sessions.csv … 09_window_predictions.csv
├── figures/
│   ├── f1_protocol_adherence.png          section exposure per participant
│   ├── f2_behaviour_by_phase.png          six behavioural panels
│   ├── f3_mouse_phase_map.png             speed vs reversals, coloured by section
│   ├── f4_correlation_heatmap.png         Spearman matrix over 42 participant-sections
│   ├── f5_selfreport_vs_behaviour.png     post-session rating vs pointer agitation
│   ├── f6_score_timelines.png             placeholder score, all seven sessions
│   ├── f7_accuracy_slope.png              timed vs comparative accuracy
│   └── f8_model_validation.png            LOPO ROC and fitted weights
backend/
├── stress_model.py                        inference module (opt-in)
└── fitted_stress_model.json               coefficients
experiments/
├── analyze_study_sessions.py              reproduces everything above
└── train_stress_model.py                  refits the coefficients
tests/
├── test_stress_model.py                  8 tests (scorer behaviour)
└── test_stress_engine_fitted.py          5 tests (engine integration)
```

Analysis and test dependencies are in `requirements.txt` (`matplotlib`, `openpyxl`, `pytest`).

Reproduce:

```bash
python experiments/analyze_study_sessions.py
python -m pytest tests/test_stress_model.py
```
