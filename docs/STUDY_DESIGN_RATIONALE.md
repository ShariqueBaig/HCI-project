# Study design rationale — why each task exists

**Project:** Aura UI, state-aware generative interfaces under cognitive strain
**Institution:** Institute of Business Administration (IBA), Karachi
**Team:** Sharique Baig · Maira Aijaz · Barkhi Khan · Afshan Ejaz
**Document version:** 1.0 · 3 December 2026
**Companion files:** `Phase_3_Submission/analysis_report.md`, `Phase_3_Submission/data/cleaned_study_data.xlsx`, `study-site/`

---

## 1. What this study is for

The study has two jobs at once, and confusing them is the easiest way to misuse the results.

1. **It is a manipulation check.** Before a 36-participant evaluation of Aura UI's adaptive search layouts can mean anything, the protocol has to actually move people: the stress sections must produce measurable behavioural change, and the neutral sections must not. This pilot tests whether the induction works.
2. **It is the training data for the detection model.** Aura UI infers strain from keystroke and pointer telemetry. The currently deployed score is a provisional placeholder — a first formula written before any human data existed. This study supplies the first human data with known ground truth about which section a participant was in, which is exactly what is needed to fit a real detector instead of guessing weights.

The deployed score is therefore treated throughout as a **reference baseline**, not as truth. The question is not "is the app right" but "what does behaviour actually do, and what should the detector measure".

---

## 2. The measurement problem

Aura UI has no access to physiology. It sees timing: how long a key is held, how long the gap to the next key is, how fast and how erratically the pointer moves, how often someone clicks, how often they backspace. The claim under test is that these timings carry information about cognitive strain.

Two facts shape the whole design:

- **Absolute timing is person-specific.** One participant types at 4 keys/s calmly; another at 1.5 keys/s calmly. A raw speed threshold would classify the second person as permanently stressed. Every measurement therefore has to be read *against that person's own reference*.
- **Timing is also task-specific.** A 3-minute copy-typing task produces fast, rhythmic keystrokes; answering six multiple-choice questions produces almost no keystrokes and a lot of pointer movement. A detector that ignores task mode will read "task type" and call it "stress". This is the single largest threat to validity in the dataset, and §6 explains how the analysis handles it.

---

## 3. Section-by-section design

Seven sections, roughly 20 minutes of programmed activity, run in a fixed order on one station.

| # | Section | Time | What the participant does | What it manipulates |
|---|---|---|---|---|
| 0 | Consent | — | Reads the disclosure, enters a participant code, ticks consent | Nothing (control over start) |
| 1 | Baseline typing | 180 s | Copies a 930-character academic passage | Nothing — reference state |
| 2 | Reading | 240 s | Reads a passage, answers 3 radio and 2 short questions | Sustained attention, low motor load |
| 3 | Timed assessment | 240 s | 6 reasoning questions, visible countdown | Time pressure + working memory |
| 4 | Performance pressure | 180 s | 6 questions framed against a "peer average of 84%" and own score | Social-evaluative threat |
| 5 | Session verification | 240 s | Copies verification codes, retries failed validation | Blocked goal / uncontrollability |
| 6 | Recovery | 120 s | Reads debrief, rates stress, difficulty, focus | Return toward baseline |

### 3.1 Section 0 — Consent, user-controlled

**Task.** Read the disclosure, type or accept a participant code, tick the consent box, start.
**Why.** Two reasons. Ethically, recording must not begin before consent, so the telemetry recorder only starts on the consent action. Methodologically, giving the participant control of the start means the first recorded keystroke is not a surprise keystroke: the baseline begins with someone already settled at the machine.
**Targeted signal.** None. This section exists to make the rest legitimate.
**What it cannot prove.** Nothing about stress.

### 3.2 Section 1 — Baseline typing: the cadence reference

**Task.** Copy a neutral academic passage for three minutes. No timer pressure, no scoring, no comparison.
**Why.** This is the most important section in the protocol, and it is routinely misunderstood as a typing test. It is not. Participants typed on lab keyboards they were not used to, in an unfamiliar room, with a researcher nearby. Their baseline speed here is *not* their normal speed at home — it is their speed under these conditions. That is precisely what makes it useful: every later section is scored **relative to this person's own rhythm on this machine**, so unfamiliarity, keyboard layout and individual tempo all cancel out. A detector calibrated this way does not need to know that someone is a slow typist; it only needs to know when they deviate from themselves.
**Targeted signals.** Keys per minute, inter-key interval distribution, dwell time, flight time and its coefficient of variation, backspace rate — the personal reference values for all of them.
**Expected signature.** The highest and most stable typing rate of the session, low pause rate, low pointer activity. In this dataset: 257 keys/min with a median inter-key interval of 0.15 s and essentially no pointer movement (0.02 direction changes/s).
**What it can prove.** A within-subject reference for rhythm, and a check that the participant is actually typing.
**What it cannot prove.** Anything about stress by itself — this is the low-strain anchor, not a stress measurement. It also cannot separate "calm" from "merely first".

### 3.3 Section 2 — Reading comprehension: the low-load control

**Task.** Read an 800–930 character passage, then answer three multiple-choice and two short-answer questions about it, with a four-minute limit that is generous.
**Why.** Without this section, every non-baseline section would be a stress section, and "stress" would be indistinguishable from "not copying text". Reading holds the task demanding but the stakes low, and — critically — it is the first section that involves the pointer: scrolling, selecting options, clicking into fields, typing one-word answers. That makes it the honest comparison condition for the button-driven sections later.
**Targeted signals.** Pointer speed and idle fraction under low strain; typing rate for short constrained answers rather than continuous copy.
**Expected signature.** Typing collapses relative to baseline (40 keys/min), pointer activity rises modestly, accuracy high. This is exactly what the data show.
**What it can prove.** The behavioural floor for a task that requires attention but carries no evaluation.
**What it cannot prove.** That reading is stress-free for everyone — for some participants an unfamiliar text is itself effortful.

### 3.4 Section 3 — Timed assessment: time pressure and working memory

**Task.** Six reasoning items (arithmetic, a memory probe for the code shown earlier, a syllogism, a series completion), answered in order, with a countdown displayed at the top of the page and a four-minute ceiling.
**Why.** Time pressure is the manipulation most directly relevant to Aura UI's actual use case: the system exists because people search differently when they are rushing. Crescenzi et al. show that time pressure changes query behaviour, reading depth and perceived difficulty, so this section is the closest laboratory analogue of the real scenario. The memory probe forces working-memory load rather than pure arithmetic speed, and taking the questions in a fixed order stops participants from cherry-picking the easy ones.
**Targeted signals.** Pointer kinematics under speeded decision-making — the section is answered by clicking, so there are no keystrokes at all. This is the reason the detector must read the mouse.
**Expected signature.** Pointer speed falls, direction reversals rise, clicks get quicker and more numerous, accuracy drops relative to the untimed reading section.
**What it cannot prove.** That the effect is *stress* rather than *engagement*: a speeded task raises arousal in a way that is not identical to distress, and behavioural telemetry cannot tell the two apart on its own.

### 3.5 Section 4 — Performance pressure: social-evaluative threat

**Task.** Six questions, each presented with the participant's running score and a displayed "cohort average of 84%", with their own score shown lower (61%), under a red countdown with "Question n of 30" framing.
**Why.** Time pressure alone produces arousal; *evaluation* produces threat. The comparative framing is the standard social-evaluative manipulation: it makes the participant's performance observable, comparable and apparently deficient. Showing "Question 4 of 30" when only six exist inflates the perceived remaining load, which is the mechanism Aura UI is designed to notice — the moment a person believes the task is bigger than their capacity.
**Ethics, stated plainly.** The 84% figure is not a real cohort average and the 61% is not a real score. Nothing is being measured against other participants. Every participant is told in the consent text and again in the debrief that the comparison is display framing for the study, and the numbers are generated for that purpose alone. No result from this study is interpreted as evidence about anyone's actual ability. This disclosure is deliberate: deception that is not undone at debrief would compromise both the participant and the data.
**Targeted signals.** Pointer kinematics, click cadence, answer latency, and accuracy relative to the untimed section.
**Expected signature.** The strongest pointer agitation of the session, fastest clicking, and a measurable accuracy cost.
**What it cannot prove.** That the participant felt evaluated rather than merely hurried, and — as the pilot shows — it produced no accuracy cost at all (91.7% versus 71.4% in the timed section), so the framing did not degrade performance in this sample. Reporting that null result honestly matters more than the story it spoils.

### 3.6 Section 5 — Session verification: blocked goal and uncontrollability

**Task.** Copy a displayed code exactly. The first submission fails with "Validation failed. Please re-enter your response." regardless of what was typed; a random "System Verification Required" modal interrupts; each button acts after a deliberate 800–1200 ms delay; a second, different code must then be copied.
**Why.** This is the frustration induction, and it is the one section that targets the *frustration* part of the construct rather than the *load* part. Its mechanism is not difficulty but **uncontrollability**: the participant does the right thing and it still fails, with no explanation and no way to improve. That is the pattern behind the real phenomenon Aura UI addresses — a person fighting an interface, not a person solving a hard problem. It is also the only high-strain section that requires **sustained typing**, which makes it the only place where typing dynamics can be observed under strain at all.
**Deliberate design choices.** The section is labelled "Session Verification" in the interface so the intent is not advertised; the failure message is fixed so every participant meets the identical obstacle; delays are bounded so nobody is stuck for minutes; and the code must be copied exactly, which forces careful, error-prone keyboard work under time cost.
**Targeted signals.** Inter-key interval (slowest of the session: median 0.41 s against 0.15 s at baseline), pause rate, backspace density, dwell time, and pointer agitation between attempts.
**Expected signature.** Typing slows sharply, pauses multiply, backspacing rises, clicking increases as attempts repeat.
**What it cannot prove.** That the resulting state is frustration rather than annoyance or boredom; the manipulation is strong but the affect label is inferred, not measured.

### 3.7 Section 6 — Recovery and feedback

**Task.** The debrief explains the study, discloses that the comparative scores were framing, and asks for three ratings: perceived stress, difficulty and focus, plus free-text feedback.
**Why.** Aura UI's intervention loop is justified by *recovery*, not only by detection: the system claims it helps people come back down. Without a recovery section there is no measurement of the slope the product exists to improve. The self-report is placed here, after the manipulations, so that rating does not itself prime the earlier behaviour; and the debrief-before-rating order means participants rate with the framing already disclosed.
**Targeted signals.** Time to return toward baseline typing/pointer patterns, and the three ratings used as an external check on the behavioural read.
**Expected signature.** Pointer agitation falling back toward baseline and self-reported stress below the peak sections.
**What it cannot prove.** That any change is recovery rather than simple task completion — the section is short (12–22 s in this pilot) and always last, so order and recovery are confounded.

---

## 4. Why the baseline is a cadence reference, not an ability test

Participants used unfamiliar keyboards. Three consequences follow, and they are the reason the model is built the way it is:

1. **Absolute thresholds are meaningless here.** A "slow typist" on this keyboard may be a fast typist on their own. The intent is to z-score every feature against the participant's own baseline, with the baseline section establishing that reference. **As built, the pilot model standardises against the pooled baseline across all participants, and the live path does not yet receive a personal baseline** (see `docs/PILOT_AUDIT.md` §4.4).
2. **Baseline is a *rate* measurement, not a maximum.** The instruction is to copy at a comfortable pace, not to type as fast as possible. A maximum-effort baseline would set the reference too high and make every later section look degraded.
3. **The baseline is contaminated by first-exposure effects** — settling in, reading the passage, finding the home row. This inflates baseline variability, which matters because flight-time variability (CoV) is one of the placeholder formula's main inputs. In this dataset CoV is *highest* during baseline copy-typing and lower during constrained short answers, which is the opposite of what the placeholder assumes. The lesson is not that CoV is useless, but that it is task-dependent and cannot be compared across task types without a matched reference.

---

## 5. Fixed order, and what it costs

Sections always run baseline → reading → timed → pressure → verification → recovery. This is deliberate for a pilot: it makes every session directly comparable, keeps the induction sequence coherent (calm first, threat later), and means a participant who leaves early still leaves usable data.

The cost is real and must be stated in any writeup: **section effects cannot be separated from time-on-task, fatigue, practice or accumulated arousal.** Verification is both the most frustrating section and the last stress section, so its extreme values are partly an ordering artefact. The 36-participant study counterbalances instead, which is the correct fix.

---

## 6. Task mode versus stress — the confound the analysis must handle

The protocol changes two things at once between sections: how strained the participant is, and what they are doing with their hands. Timed and pressure are answered by clicking buttons; baseline and verification require typing. A naive model can therefore achieve high accuracy by recognising "this is a button section" and calling it stress.

The analysis deals with this in three ways, and all three are reported:

- **Separate branches.** Mouse features are computed in every section, so a click-only section is still scored. Typing features join only when keystrokes exist, and their weight is dropped rather than filled with zeros.
- **Task-matched validation.** Besides the overall leave-one-participant-out AUC, two contrasts hold the input modality constant: pointer features comparing reading (low strain) with timed and pressure (high strain), and typing features comparing baseline with verification. The first gives AUC 0.65 — honest but modest; the second gives 0.99, which is high enough that it should be read as "verification typing is unmistakably different", not as "stress is solved".
- **An abstain rule.** When a window has no evidence at all, the scorer returns no reading with low confidence instead of 0/Calm. All seven pressure sections in this dataset recorded a placeholder score of exactly 0.0 while the participant was under a red countdown — a silent window is not a calm user.

---

## 7. The two arms

Four participants ran with the adaptive UI active (Mode B, intervention) and three with ambient adaptation suppressed (Mode A, control). The point is to separate "the interface responded to state" from "the task was stressful". With seven participants the between-arm comparison is descriptive only — no test is run and none should be — but it is included because the final study depends on the two arms behaving comparably in the neutral sections.

---

## 8. What each recorded signal means

| Signal | Unit | What it is | What it is taken to indicate |
|---|---|---|---|
| `keys_per_minute` | keys/min | Output rate | Effort and fluency; falls under load |
| `iki_med`, `iki_p90` | s | Gap between key presses | Rhythm; longer and more variable under strain |
| `pause_rate` | 0–1 | Share of gaps > 2 s | Hesitation, re-reading, disengagement |
| `dwell_mean` | s | Key hold duration | Motor uncertainty; rises with caution |
| `flight_cov` | ratio | Variability of inter-key gaps | Instability — but task-dependent, see §4 |
| `backspace_pct` | % | Corrections per keystroke | Error detection and self-monitoring |
| `v_med`, `v_p90`, `v_peak` | px/s | Pointer speed | Motor urgency; falls when decisions slow |
| `accel_mean`, `jerk_mean` | px/s², px/s³ | Change in speed; jitter | Agitation and corrective micro-movements |
| `reversals_s` | count/s | Direction changes > 90° | Search thrash, uncertainty, re-targeting |
| `path_eff` | 0–1 | Net displacement ÷ path length | Directness; low values mean back-and-forth |
| `click_rate`, `ici_med` | /min, s | Click frequency and spacing | Repeated attempts, impatience |
| `idle_frac` | 0–1 | Share of seconds with no pointer motion | Disengagement or frozen decision-making |
| Section duration | s | Time actually spent | Self-paced effort; below schedule means early advance |
| Accuracy | % of 6 | Correct answers | Performance cost of the manipulation |
| Self-report | 0–10 | Stress, difficulty, focus | External check on the behavioural read |

---

## 9. What this design cannot establish

- **That the behavioural changes are stress** rather than arousal, engagement, task difficulty or simple task switching. The induction is strong but the construct label is inferred.
- **Any between-participant or between-arm inference.** n = 7, four versus three.
- **Causality from section order.** Sections are fixed, so time and treatment move together.
- **That the placeholder score measures stress.** It does not, and this study shows it tracking typing volume instead: it peaks at 10.7 during calm copy-typing and reads 0.0 in every pressure section.
- **Generalisability beyond one machine, one room, one day, one keyboard layout.**

---

## 10. Changes recommended before the 36-participant study

1. **Add typed answers to the timed and pressure sections.** They are currently button-only, which leaves the detector blind in the two most important sections. Even one short typed answer per question would populate both branches.
2. **Record the arm inside the session payload.** Mode A/B is currently not in the browser data; it had to be supplied separately for this analysis.
3. **Ask for the self-report after each section, not only at the end.** One rating per section turns the behavioural read into something that can be validated section by section.
4. **Counterbalance the section order** across participants, or run an equivalent control block, so order can be separated from treatment.
5. **Add a task-matched neutral control for each stress section** — the same tasks without the timer and without the comparative framing. This is the only clean way to separate task mode from strain.
6. **Use the full Raw NASA-TLX plus SUS and SAM** as the paper already specifies, so the behavioural model can be validated against standard instruments rather than a three-item rating.
7. **Keep the abstain rule.** Reporting "insufficient evidence" is more honest, and more useful to the interface, than reporting calm.
