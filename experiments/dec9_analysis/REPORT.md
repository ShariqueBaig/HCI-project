# Exploratory Data Analysis & Conclusions — 9 December 2026 Aura UI Study

**Dataset:** `experiments/9 december experiments/` (22 lab station folders `AuraUI_P01`–`AuraUI_P22`, 20 active participants, 84 `.jsonl` sessions, 73 valid task-bearing blocks, 219 task trials, 242 searches, 67 SUS surveys, 101,006 valid-block daemon ticks)  
**Analysis Pipeline:** [analyze_dec9_study.py](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/analyze_dec9_study.py)  
**Cleaned Data:** [experiments/dec9_analysis/data/](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data)  
**Machine-Readable Results:** [results.json](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/results.json)

---

## 1. Executive Summary & Headline Conclusions

This exploratory data analysis (EDA) evaluates the 9 December 2026 lab study of **Aura UI** across 20 active participants (`219` completed search-and-answer tasks). Before interpreting outcomes, our forensic audit uncovered **several critical protocol and instrumentation facts** that separate **robust findings** from **order-confounded or null findings**:

1. **What worked (Robust Findings):**
   - **Time-pressure manipulation changed pacing:** The 2-minute timer (`pressure`) significantly reduced task duration compared to `Calm` (`37.28 s` vs `49.24 s`, paired Δ = `-11.95 s`, *p* = `0.0181`, *d*_z = `-0.64`) and produced a directional increase in TLX Temporal Demand (`44.44` vs `36.96`, *p* = `0.1196`, *d*_z = `0.40`), though overall Raw NASA-TLX did not rise (`35.80` vs `38.23`, *p* = `0.2622`).
   - **Perceived Control, Trust, Personalization, and Usability (SUS) strongly favored `C2 · State-aware` over `C1 · Prompt-only` — and survived order adjustment:**
     - **SUS Usability:** `C2 = 72.66` vs `C1 = 55.51` (paired Δ = `+17.15` pts, *N* = 13, *p* = `0.0119`, *d*_z = `0.82`).
     - **Perceived Control (1–7):** Order-adjusted FE β = `+1.208` (*p* < `0.0001`).
     - **Perceived Personalization (1–7):** Order-adjusted FE β = `+1.249` (*p* < `0.0001`).
     - **Perceived Trust (1–7):** Order-adjusted FE β = `+0.574` (*p* = `0.0008`).
     - **Raw NASA-TLX (0–100):** Order-adjusted FE β = `-4.82` pts (*p* = `0.0108`).
   - **Pipeline Speed & Factual Grounding:** Across all `242` searches, median pipeline latency was **`18.0 ms`** (mean `148.2 ms`, mostly retrieval `137.1 ms`), and **`99.59%`** of searches (`241/242`) had `ungrounded_removed == 0` with `0.0` evaluative cells.
   - **Data Integrity:** All `84/84` raw `.jsonl` logs passed SHA-256 hash-chain verification (`chain_ok = True`), with `0` mood-simulator contamination events.

2. **What did NOT work or is confounded (Critical Caveats):**
   - **Severe Block-Order Skew:** Instead of the pre-registered 6-block Latin square, 17 participants ran 4 blocks and **17/20 started in `C2 · State-aware` (Block 1)** while **`C1 · Prompt-only` ran mostly in Blocks 3–4**. Practice across blocks significantly shortened task duration (Order β = `-6.10 s/block`, *p* = `0.0017`), biasing unadjusted comparisons. Once order-adjusted, `C2` vs `C1` showed **no significant difference in task duration** (`-4.56 s`, *p* = `0.3333`) or **answer quality** (exploratory rubric proxy `+0.045 / 3`, *p* = `0.7446`).
   - **100% Stage B Template Fallback & `ambient_enabled = True`:** Every search (`242/242`) used `layout_source = 'template'` (no live LLM layout generation), and `77/84` sessions had `ambient_enabled = True` (OS ambient adaptation was not isolated off).
   - **StressEngine Floor Effect & State Collapse:** Across `101,006` valid-block daemon ticks (`model_mode = 'formula'`), **`67.87%` of ticks scored `0.0`** and **`95.55%` remained in `Calm` (`tier == 0`)**. Consequently, live search state collapsed to **`focused` (`84.7%`)** with **`0%` `overwhelmed`**, and `tick_score_mean` correlated **negatively** with Raw TLX (*r* = `-0.169`, *p* = `0.0122`).
   - **Mixed-Initiative Proposals Were Almost Never Accepted:** Only **`2 / 64` (`3.1%`)** layout proposals were accepted (`44` expired, `13` superseded). Most participants (`N = 4` for `C3`) also rated `C3 · Yoked` very favorably (`SUS = 78.44`), suggesting the perceived benefit in `C2` may stem from **having structured/template layouts vs plain `C1`** rather than **state-contingent timing**.

---

## 2. Cleanup & Data Retention Audit

Cleanup was performed inside `experiments/9 december experiments/` only, retaining 100% of participant data:

| Action / Item | Count | Size Impact | Status |
|---|---|---|---|
| Duplicate nested folder `AuraUI_P05/AuraUI_P15` (verified 100% SHA-256 identical to `AuraUI_P15`, 27 files) | 27 files | Removed | Deleted |
| `AuraUI.exe` binaries | 22 files | ~2.41 GB | Deleted |
| Identical config/credential/sync files (`aura_defaults.json`, `firebase_config.json`, `secrets.json`, `lab_salt.txt`, `.salt`, `firebase_identity.json`, `*.jsonl.synced`) | 209 files | ~0.01 GB | Deleted |
| **Total Removed** | **258 files** | **2.524 GB freed** | Verified 0 `.exe`/`.synced`/`secrets.json` left |
| **Retained Data Files** (`.jsonl`, `exports/`, `consent.json`, `settings.json`, `journal.json`) | **318 files** | **56.42 MB** | **84/84 `.jsonl` SHA-256 `chain_ok = True`** |

---

## 3. Dataset & Protocol Forensic Audit

![Study Design and Block Order Skew](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig1_study_design_and_order.png)

- **Station Utilization:** `22` station folders (`P01`–`P22`). `P09` and `P11` had `0` sessions (unused stations). `17` participants completed 4 task-bearing blocks (`3 tasks/block`), while `3` were partial (`P14`: 1 block / 3 tasks; `P21`: 2 blocks / 6 tasks; `P22`: 1 block / 3 tasks).
- **Short Restarts Excluded from Task Aggregates:** `11` of `84` `.jsonl` sessions had `0` task surveys (aborted/restarted runs, e.g., `P01` 31.5 s, `P03` 4.7–54.2 s, `P04` 82.8 s, `P14` 63.8 s), leaving **`73` valid task-bearing sessions** and **`219` task trials**.
- **Stale Export Recovery (`P01`):** `AuraUI_P01/exports/` contained only `1` of `P01`'s `6` `.jsonl` sessions (missing `5` sessions and `1,069` camera rows). Direct `.jsonl` ingestion recovered 100% of `P01`'s data.
- **Pseudonym Collision (`P12` vs `P17`):** Both `AuraUI_P12` and `AuraUI_P17` had `participant_code = "P12"` and pseudonym `ce4ac11a6a2b0783`, but ran concurrently on separate stations (`13:02–13:40` vs `12:52–13:13`) with distinct `settings.json` and `journal.json`. All analyses key participants by folder (`P01`–`P22`).
- **Cell Sizes (`219` tasks / `73` blocks):**
  - `C1 Control`: `42` Calm (`14` blocks), `36` Pressure (`12` blocks)
  - `C2 State-aware`: `60` Calm (`20` blocks), `57` Pressure (`19` blocks)
  - `C3 Yoked`: `9` Calm (`3` blocks), `15` Pressure (`5` blocks) — only 4 participants (`P03, P18, P19, P20`)

---

## 4. Manipulation Check (`2m Timer` vs `Calm`)

![Manipulation Check](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig2_manipulation_check.png)

Within-subject paired comparisons across the `N = 17` participants who completed both `Calm` and `2m Timer` blocks:

| Measure | Calm Mean | 2m Timer Mean | Paired Δ | Paired *t* *p* | Wilcoxon *p* | Cohen's *d*_z |
|---|---:|---:|---:|---:|---:|---:|
| **Task Duration (s)** | `49.24` | `37.28` | **`-11.95`** | **`0.0181`** | **`0.0158`** | **`-0.64`** |
| **TLX Temporal Demand (0–100)** | `36.96` | `44.44` | `+7.48` | `0.1196` | `0.1772` | `+0.40` |
| **TLX Physical Demand (0–100)** | `28.97` | `25.02` | `-3.95` | `0.0369` | `0.0534` | `-0.55` |
| **Raw NASA-TLX (0–100)** | `38.23` | `35.80` | `-2.43` | `0.2622` | `0.2842` | `-0.28` |
| **SAM Arousal (1–9)** | `5.50` | `5.60` | `+0.10` | `0.7190` | `0.7982` | `+0.09` |
| **Post-Block Stress (0–10)** | `3.76` | `3.74` | `-0.03` | `0.9446` | `0.4787` | `-0.02` |
| **StressEngine Mean Score (0–100)** | `5.16` | `5.55` | `+0.39` | `0.4038` | `0.3290` | `+0.21` |
| **Chars/min (Answer Box)** | `1060.5` | `1324.4` | `+263.9` | `0.1701` | `0.2069` | `+0.35` |

**Takeaway:** Because tasks were short (`~37–49 s` on average vs a `120 s` timer; only `1` `task_timeout` event occurred across `219` tasks), the 2-minute timer accelerated completion (`-12 s`) and nudged temporal demand (`+7.5` pts), but did **not** induce high physiological/subjective stress (`Raw TLX` and `SAM Arousal` were unchanged).

---

## 5. RQ1 & RQ2 — Interface Condition Effects & Order Confound

![RQ1 Condition Outcomes](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig3_condition_outcomes.png)

![Order Confound Audit](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig4_order_confound.png)

### 5.1 Unadjusted Paired Contrasts (`C2 · State-aware` vs `C1 · Control`, *N* = 14)

| Outcome | `C1` Mean | `C2` Mean | Paired Δ (`C2 − C1`) | *t*-test *p* | Wilcoxon *p* | Cohen's *d*_z |
|---|---:|---:|---:|---:|---:|---:|
| **SUS Usability (0–100)** (*N*=13) | `55.51` | `72.66` | **`+17.15`** | **`0.0119`** | **`0.0215`** | **`+0.82`** |
| **Perceived Control (1–7)** | `4.08` | `5.24` | **`+1.16`** | **`0.0326`** | `0.0735` | `+0.64` |
| **Perceived Trust (1–7)** | `5.04` | `5.67` | **`+0.63`** | **`0.0288`** | **`0.0132`** | `+0.66` |
| **Perceived Personalization (1–7)** | `4.25` | `5.40` | **`+1.15`** | **`0.0438`** | `0.0805` | `+0.60` |
| **SAM Valence (1–9)** | `5.56` | `6.46` | **`+0.90`** | **`0.0292`** | **`0.0185`** | `+0.65` |
| **TLX Temporal Demand (0–100)** | `44.86` | `37.06` | **`-7.80`** | **`0.0212`** | **`0.0277`** | `-0.70` |
| **Raw NASA-TLX (0–100)** | `44.29` | `38.35` | `-5.94` | `0.0794` | `0.0906` | `-0.51` |
| **Task Duration (s)** | `42.98` | `41.77` | `-1.21` | `0.8573` | `0.9515` | `-0.05` |
| **Exploratory Rubric Proxy (0–3)** | `1.32` | `1.29` | `-0.03` | `0.8710` | `0.8998` | `-0.04` |
| **Typing Error Rate** | `0.14` | `0.12` | `-0.02` | `0.5264` | `0.8077` | `-0.17` |

### 5.2 Order-Adjusted Fixed-Effects OLS (`outcome ~ condition + pressure + block_order + task_type + participant_id`, *N* = 219)

| Outcome | `R²` | `C2 − C1` β (*p*) | `C3 − C1` β (*p*) | Pressure β (*p*) | Block Order β/block (*p*) |
|---|---:|---:|---:|---:|---:|
| **Task Duration (s)** | `0.39` | `-4.56` (`0.3333`) | `+7.52` (`0.3747`) | **`-8.36` (`0.0375`)** | **`-6.10` (`0.0017`)** |
| **Raw NASA-TLX (0–100)** | `0.81` | **`-4.82` (`0.0108`)** | **`-17.04` (`<0.0001`)** | `-1.49` (`0.3496`) | `+0.59` (`0.4392`) |
| **Perceived Control (1–7)** | `0.47` | **`+1.21` (`<0.0001`)** | **`+0.95` (`0.0267`)** | `+0.04` (`0.8300`) | `+0.14` (`0.1537`) |
| **Perceived Trust (1–7)** | `0.59` | **`+0.57` (`0.0008`)** | **`+0.99` (`0.0013`)** | `-0.10` (`0.5078`) | `-0.02` (`0.8287`) |
| **Perceived Personalization (1–7)** | `0.54` | **`+1.25` (`<0.0001`)** | **`+1.19` (`0.0026`)** | `+0.18` (`0.3431`) | `+0.13` (`0.1414`) |
| **Exploratory Rubric Proxy (0–3)** | `0.33` | `+0.05` (`0.7446`) | `+0.14` (`0.5764`) | `+0.14` (`0.2442`) | `+0.01` (`0.8725`) |
| **Typing Error Rate** | `0.24` | `-0.04` (`0.2580`) | `-0.09` (`0.1349`) | `+0.02` (`0.4919`) | **`-0.03` (`0.0471`)** |

### 5.3 `C2` vs `C3 · Yoked` (*N* = 4) & RQ2 Calm Non-Inferiority (TOST)
- **`C2` vs `C3` (*N* = 4: `P03, P18, P19, P20`):** No significant differences (`SUS`: `77.50` vs `78.44`, *p* = `0.4860`; `Control`: `5.83` vs `5.33`, *p* = `0.2071`; `Duration`: `48.31 s` vs `60.42 s`, *p* = `0.4312`; `Raw TLX`: `30.51` vs `20.56`, *p* = `0.0607`). Notice `C3` also beat `C1` on Control, Trust, Personalization, and TLX in the FE model, indicating that **structured template layouts themselves** (present in both `C2` and `C3`, absent in `C1`) drove much of the subjective preference.
- **RQ2 Calm TOST:**
  - **SUS (`±5 pt` margin, *N* = 10):** `C2 − C1` mean = `+23.75` (`90% CI [+10.12, +37.38]`). Formal equivalence is rejected (*p*_upper = `0.9837`) **because `C2` was significantly *superior* to `C1`**, exceeding the upper bound by `+18.75` pts.
  - **Duration (`±15%` = `±7.03 s` margin, *N* = 11):** `C2 − C1` mean = `+10.05 s` (`90% CI [-3.36, +23.46]`), failing to establish non-inferiority (*p*_tost = `0.6541`), largely because `C2` ran earlier in the session (Block 1) than `C1` (Blocks 3–4).

---

## 6. RQ3 — Construct & Sensing Validity

![Sensing and State Validity](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig5_sensing_and_state_validity.png)

- **Calibration:** `19/20` active participants completed typing calibration (`P06` did not: `is_calibrated = 0`). Calibrated means: `baseline_kps = 3.87`, `baseline_cov = 0.798`, `baseline_err = 0.0797`, `baseline_dwell = 0.110 s`.
- **StressEngine Floor Effect (`101,006` ticks, `formula` mode):** Mean score = **`4.21`**, Median = **`0.0`**, 90th percentile = `16.12`, Max = `90.92`. **`67.87%` of ticks were `0.0`**, **`95.55%` were `Calm`**, `4.09%` `Mild`, and only **`0.36%` `Elevated`**.
- **State Collapse (`242` searches):** `focused` = `205` (`84.7%`), `energized` = `25` (`10.3%`), `disoriented` = `10` (`4.1%`), `fatigued` = `2` (`0.8%`), **`overwhelmed` = `0` (`0%`)**.
- **Within-Participant Correlations (*N* = 219):**
  - `tick_score_mean` correlated **negatively** with `raw_tlx` (*r* = `-0.169`, *p* = `0.0122`) and `tlx_frustration` (*r* = `-0.188`, *p* = `0.0052`) — replicating the Phase 3 pilot finding that the `formula` detector reads *low* during high-load/frustration periods.
  - `tick_kps_mean` correlated positively with `sam_valence` (*r* = `+0.180`, *p* = `0.0076`) and negatively with `raw_tlx` (*r* = `-0.214`, *p* = `0.0014`) and `tlx_frustration` (*r* = `-0.204`, *p* = `0.0024`).
- **Webcam Sub-Study (`P01` 1,069 samples, `P04` 1,197 samples, `P03` 5 samples):** Face detection rate was `97.2%–100%` for `P01` and `P04`, with mean `attention = 0.71–0.82` and `cognitive_load = 0.10–0.16`.

---

## 7. RQ4 — Mixed-Initiative Agency, Friction & Pipeline

![Agency, Friction and Pipeline](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/figures/fig6_agency_friction_pipeline.png)

- **Proposal Funnel:** `64` proposals were shown in `C2`, of which **`44` (`68.8%`) expired**, **`13` (`20.3%`) were superseded**, and only **`2` (`3.1%`) were accepted**. `Standard view` escape was used `2` times. In `C1`, `45` `counterfactual` events were logged.
- **Behavioral Friction per Task:**
  - `hover_abandon`: highest in `C2` (`0.761/task`) vs `C1` (`0.487/task`) and `C3` (`0.500/task`).
  - `rage_click`: highest in `C1` (`0.321/task`) vs `C2` (`0.137/task`) and `C3` (`0.042/task`).
  - `source_open`: concentrated in `C1` (`0.513/task`, `40` opens) vs `C2` (`0.009/task`, `1` open) — participants in `C1` clicked out to sources far more often, whereas `C2` participants stayed in the structured summary.
- **Pipeline Latency & Grounding:** `232` fixture + `10` Wikipedia searches; `100%` (`242/242`) used `layout_source = 'template'`; median total latency = `18.0 ms` (mean `148.2 ms`); `99.59%` had `ungrounded_removed == 0`.

---

## 8. RQ5 — Qualitative Journal Themes

Across `8` participants who left non-empty `journal.json` / session notes (`P03, P04, P08, P10, P13, P14, P15, P19, P20`; excluding `"none"`), four themes emerged:
1. **Structured/Pointer Presentation vs Link Hunting:** *"the relevant information could be retrieved with ease. presented in pointers which felt easier to grasp"* (`P03`); *"it was very irritating. navigating to different links. too many links to choosefrom"* (`P03`).
2. **Desire to Verify Sources Despite Direct Answers:** *"the information was directly presented I would like to explore different sites to confirm the information i see and explore different facts"* (`P20`).
3. **Timer Pressure & Task Ease:** *"Addition of the timer caused me to hurry"* (`P19`); *"Overall the varying displays are great but it felt a bit overwhelming with the time keeping"* (`P14`).
4. **UI Onboarding / Query-Matching Friction:** *"The frontend was a bit unintuitive, but liked the rest of it"* (`P08`); *"sometimes I ask it something else but it answers exactly the question I am given"* (`P08`).

---

## 9. Concrete Recommendations for Next Steps

1. **Enforce Strict Counterbalancing (`backend/study_design.py`):** Use the built-in 6-row Latin square (`R1`–`R6`) via the Run Console rather than manual block selection so `C2` is not concentrated in Block 1.
2. **Switch Default Stress Detector & Fix `StateHub` Thresholds:** Replace `model_mode = 'formula'` (67.9% zero ticks, negative correlation with TLX) with a calibrated/fitted detector or recalibrated thresholds so `overwhelmed` and `Mild/Elevated` states actually trigger during high load.
3. **Verify Stage B LLM Key & `Isolate Search` Flag Before Running:** Ensure `openrouter_api_key` is active if testing LLM-generated layouts (avoiding 100% `template` fallback) and verify `ambient_enabled = false` in `Isolate Search` mode.
4. **Make Layout Proposals Non-Expiring or Inline:** With a `3.1%` acceptance rate (`68.8%` expired), floating proposals are missed while reading/typing; test inline or persistent layout chips.
5. **Increase Task Difficulty / Shorter Timer:** `~40 s` tasks rarely challenge a `120 s` timer (`1` timeout in `219` tasks). Multi-part synthesis tasks or a `60–75 s` timer will produce a stronger cognitive-load manipulation.
