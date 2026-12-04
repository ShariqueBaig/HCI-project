# Aura UI — where we stand

**As of:** 4 December 2026 · **Team:** Sharique Baig · Maira Aijaz · Barkhi Khan · supervisor Afshan Ejaz
**Detail behind every number here:** [`PILOT_AUDIT.md`](PILOT_AUDIT.md) (reproduce with `python experiments/audit_pilot_validity.py`).

---

## 1. One-paragraph summary

Aura UI is a desktop ambient-computing and search system that adapts **how** an answer is presented (density, widgets, interaction load) to a user's inferred interaction state, while the **facts** stay identical. The system is built and tested. The generative-UI half has a measured technical result (a validator that stops fabricated claims). The state-detection half has a real-data pilot that **showed the first detector was wrong and pointed to what to measure instead**; the replacement detector is built but not yet validated. Nothing yet shows that adapting the interface helps people. That is the next study.

## 2. What is built

| Part | State |
|---|---|
| Headless tray daemon, 3 Hz telemetry (keys, pointer, clicks), privacy-first (no characters, key codes or window titles stored) | Working |
| Stress engine: 3 tiers (Calm, Mild, Elevated) with hysteresis | Working. Default is the original formula. A data-fitted mode is opt-in (`model_mode: "fitted"`). |
| Silent focus mode, digest banner, tiered mixed-initiative nudge (sigh, check-in, snooze) | Working |
| Generative search: facts first (cited, state-blind), then form (widgets under policy guardrails) | Working |
| Grounding validator: every widget checked against the cited facts before rendering | Working, measured (section 3) |
| Six non-diagnostic view modes, user can override auto-adapt at any time | Working |
| 5 WCAG-checked themes, ambient sound, breathing guide, journal | Working |
| Research tooling: consent, blinding, hash-chained exports, integrity audit, lab station scripts | Working |
| Tests | 187 passing |

## 3. What we measured

### 3.1 Technical benchmark (offline, `paper/data/`)

36 search layouts composed by an LLM across 3 recorded tasks and 6 policies.

- 14 of 36 (38.9 %) drifted from the cited facts before validation (42 ungrounded elements in total, worst in exploratory layouts).
- The validator caught all of them: **100 % claim-level truth invariance**.
- Median composition time 3.21 s with the LLM, under 1 ms with deterministic templates.

This supports "adapting the form without changing the facts is safe to ship". It says nothing about stress.

### 3.2 Human pilot (3 Dec 2026, 7 participants, 6 induced-stress sections)

What held up:

- **The original stress score is wrong on real people.** AUC 0.25 (below chance), highest during calm copy-typing, and exactly 0 in every pressure block. It had scored 0.994 on synthetic input in Phase 2, which was circular.
- **Hesitation and correction carry the signal, not speed and volume.** Pointer direction reversals, typing pauses and dwell time rise under induced strain.
- **Typing slows clearly under the frustration induction.** Median gap between keys went from 0.157 s to 0.499 s.
- **No performance cost from the pressure framing** (71.4 % timed vs 91.7 % pressure correct).

What did not hold up (found by our own audit):

- The headline fitted-model AUC (0.88) is mostly **task order**: seconds since session start alone gives 0.97. With the baseline section removed it is 0.74.
- On the one contrast not confounded with typing, **a single feature (reversals per second, AUC 0.81) beats the fitted model (0.66)**.
- The extended-model figure (0.884) could not be reproduced from the committed data. The live-model figure (0.854) could.

### 3.3 Live detector, before and after our fixes

Real engine replayed over the 14,529 logged ticks. Share of ticks the app called Calm:

| Section | Before | After |
|---|---|---|
| Timed | 99.2 % | 67.6 % |
| Pressure | 99.7 % | 67.3 % |
| Verification | 83.8 % | 48.1 % |

Pooled AUC 0.30 to 0.55. Better ordering, still a weak detector, because the daemon supplies only pointer distance and clicks.

## 4. What we can and cannot claim

| We can claim | We cannot claim |
|---|---|
| A two-stage design that keeps facts invariant, with a validator that intercepted every fabricated claim in the benchmark | That Aura detects stress |
| A real-data pilot that falsified our first detector and identified better signals | That the fitted model is validated (n = 7, confounded design) |
| Behaviour under induced strain shifts toward hesitation and correction | That adaptive layouts or ambient interventions help users |
| A privacy-first, user-overridable, silent-by-default interaction model | That the five-state fusion rules are right |

Call the output a **behavioural strain proxy**, not a stress measurement.

## 5. Open work, in priority order

1. **Daemon capture of reversals and pause statistics.** The strongest signals exist only in the browser study page. Needs a `research.py` whitelist change (schema decision).
2. **Keep the raw sessions somewhere durable.** They were in a gitignored `dist/` and are not on disk, so the original analysis cannot be re-run.
3. **Refit the `state_fusion.py` cut-offs (60, 45, 30)** to the new score scale before `model_mode` becomes the default.
4. **Redesign the protocol for the 36-person study:** counterbalance section order, add task-matched neutral controls, put typed answers in the timed and pressure sections, log the arm, collect self-report per section.
5. **Study 0 (8 to 12 people):** do state-aware layouts help under time pressure? Ethics approval and pre-registration gate it (`EXPERIMENT_EXECUTION_PLAYBOOK.md`).
6. **Paper:** report the order confound next to the 0.88; replace the no-human-data statement with the pilot's honest result.

## 6. Where things live

| Need | File |
|---|---|
| Audit of the pilot and fixes | `docs/PILOT_AUDIT.md`, `experiments/audit_pilot_validity.py` |
| Pilot report (read with its errata) | `Phase_3_Submission/analysis_report.md`, `findings.html` |
| Why each UI behaviour exists | `docs/EVIDENCE_MATRIX.md`, `docs/STUDY_DESIGN_RATIONALE.md` |
| How to run the next study | `docs/EXPERIMENT_EXECUTION_PLAYBOOK.md`, `docs/AURA_SEARCH_STUDY_PROTOCOL.md` |
| Paper draft (CHI 2027 demo/poster) | `paper/main.tex` |
| Refit the model | `python experiments/train_stress_model.py --from-windows` |
| Presentation brief | `docs/PRESENTATION_BRIEF.md` |
