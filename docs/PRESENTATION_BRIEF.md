# Aura UI — presentation brief

A short, honest pitch. Target: 8 to 10 slides, about 6 minutes. Numbers come from [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## The one-line pitch

> **Adapt the form, not the facts.** Aura UI changes how an answer is presented when you are under strain, and never changes what the answer says.

## Why this is novel

1. **Facts first, then form.** Existing generative search computes layout from the query alone. Aura separates a state-blind, cited fact pass from a state-aware layout pass, so adaptation cannot alter truth.
2. **A grounding validator.** Every widget is checked against the cited facts before it renders. In our benchmark the LLM drifted in 14 of 36 layouts. The validator caught all 14.
3. **Calm technology, not a stress app.** Silent by default. It offers, it never insists. The user can override with one click, and the labels are non-diagnostic ("Simple View", not "you are stressed").
4. **Privacy by construction.** It uses rhythm and movement, never characters, key codes or window titles.
5. **We tested our own detector on people and reported that it failed.** That negative result is the contribution that makes the next design credible.

## Slide outline

| # | Slide | Message | Visual |
|---|---|---|---|
| 1 | Title | Adapt the form, not the facts | App screenshot (`Phase_1_Submission/Aura UI pictue.png`) |
| 2 | The problem | Search gives a calm user and a rushed user the same dense page | Two identical results pages side by side |
| 3 | The idea | State in, presentation out, facts unchanged | Diagram: telemetry → state → layout; facts pass runs separately |
| 4 | How it works | Stage A (cited facts) then Stage B (layout) then validator | Pipeline diagram |
| 5 | The same answer, three ways | Standard, Focused, Simple views of one query | Three screenshots from the mood simulator |
| 6 | It never lies | 14 of 36 drifted, 14 of 14 caught, 100 % truth invariance | One big number, small table |
| 7 | Respectful by design | Silent first, then an offer; one-click override; no keystroke content stored | Ring, nudge pill, view-mode menu |
| 8 | We tested on people | 7 participants, 6 induced-stress sections | `Phase_3_Submission/figures/f2_behaviour_by_phase.png` |
| 9 | What we learned | Our first score failed (AUC 0.25). Hesitation and correction carry the signal, not speed. | `f6_score_timelines.png` plus a single reversals feature (AUC 0.81) |
| 10 | Where we are and next | Built and verified. Next: counterbalanced Study 0 on whether adaptive layouts help | Roadmap strip |

If you need to cut to 8 slides, merge 3 and 4, and merge 9 and 10.

## Say this, not that

| Say | Do not say |
|---|---|
| "Behavioural strain proxy" | "Detects stress" |
| "Our pilot falsified our first score and showed what to measure" | "Our model reaches 0.88 AUC" (it is mostly task order; 0.74 with baseline removed) |
| "The validator intercepted every fabricated claim in the benchmark" | "Adaptive layouts improve performance" (untested) |
| "Pilot of 7, exploratory" | "Validated" |

## Likely questions

- **Does it actually work?** The design and the validator are measured. The detector is a work in progress. A pilot of 7 showed the first score was wrong and which signals to use. The effect on users is the next study.
- **Why not just ask the user how they feel?** We do, through a one-click override and a check-in. Telemetry only decides when to offer, never what to claim.
- **Is it surveillance?** No characters, key codes or window titles are stored. Telemetry stays local unless the participant opts into upload, and withdrawal deletes both copies.
- **What if it guesses wrong?** The default is silent, the change is reversible, and the facts are the same either way, so a wrong guess costs a layout, not an answer.
- **Why the pilot AUC of 0.25?** The first score rewarded typing volume. It peaked during calm copy-typing and read zero under pressure. That is why we replaced it.
- **Why is the model's AUC not the headline?** Section order was fixed, so "later in the session" and "stressed" are the same label. We found that ourselves and report it.

## Assets already in the repo

- Screenshots: `Phase_1_Submission/` (UI at each tier, breathing screen, session charts).
- Pilot figures: `Phase_3_Submission/figures/` (f1 to f8), `findings.html`.
- Paper figures: `paper/figures/`.
- An earlier slide file: `Phase_1_Submission/presentation.html`.
- Live demo: `python run.py --lab`, then Lab → Sim & Demo and the **Moods** bar to switch states on stage.
