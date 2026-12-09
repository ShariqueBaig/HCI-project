# Deep-Dive Forensic Report — 9 December 2026 Aura UI Study

**Script:** [deep_dive_dec9.py](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/deep_dive_dec9.py)  
**Machine-Readable Output:** [deep_dive_results.json](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/deep_dive_results.json)  
**New CSV Tables:** [task_substages.csv](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data/task_substages.csv), [answer_audit.csv](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data/answer_audit.csv), [proposal_autopsy.csv](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data/proposal_autopsy.csv), [sus_items_decomposed.csv](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data/sus_items_decomposed.csv), [participant_profiles.csv](file:///d:/OneDrive%20-%20Institute%20of%20Business%20Administration/Sharique/sem7/HCI/HCI%20project/experiments/dec9_analysis/data/participant_profiles.csv)

---

## Module 1: Task Sub-Stages, Typing-Speed Bug & Topic Forensics

![Sub-Stages and Typing Forensics](file:///d:/OneDrive%20-%20Institute of Business Administration/Sharique/sem7/HCI/HCI project/experiments/dec9_analysis/figures/fig7_substages_and_typing_forensics.png)

1. **Where the Time Actually Went (`4` Sub-Stages Across `219` Tasks):**
   - Because answer typing occurs inside the post-task survey modal (`[t_end, t_survey]`), `duration_s` only captured **Query + Reading**. Across the full task lifecycle, mean sub-stage durations were:
     - **Query formulation (`t_first_search - t_start`):** `17.30 s` (median `14.96 s`)
     - **Reading results (`t_end - t_first_search`):** `29.68 s` (median `22.28 s`)
     - **Writing answer (`t_last_typing - t_first_typing`):** `28.14 s` (median `20.98 s`)
     - **Survey sliders (`t_survey - t_last_typing`):** `36.11 s` (median `31.17 s`)
   - **Time-pressure effect by sub-stage (`N = 17` paired):** The `2m Timer` compressed **only `Reading` time** (`34.01 s` Calm → `22.25 s` Pressure, Δ = `-11.76 s`, *p* = `0.0358`, *d*_z = `-0.56`). Query (`-1.87 s`, *p* = `0.197`) and Writing (`+6.31 s`, *p* = `0.167`) did not shorten.
2. **Typing-Speed Instrumentation Bug & Paste Check:**
   - The logged `task_metrics.chars_per_min` reported an impossible median of **`779.5` chars/min** (95th percentile **`4,669.1`**) because it summed cumulative 1 Hz snapshots.
   - Recomputing true typing speed from the 1 Hz `typing` span (`t_last_typing - t_first_typing`) yields a realistic human speed: **median `194.0` chars/min (`31.9` WPM)**, mean `219.8` chars/min (`37.6` WPM), with only **`1` paste (`0.46%`)** across `219` tasks.
3. **Queries & Topic Difficulty:**
   - Mean query length was `6.22` words; `36.4%` of queries were near-copies of the prompt.
   - Longest topic: `how-does-insulin-regulate-blood-sugar` (`61.8 s`, rubric proxy `0.95/3`); fastest topic: `lcd-vs-oled-display` (`27.0 s`, rubric proxy `1.83/3`). `27` of `219` answers (`12.3%`) were minimal (`< 5` words).

---

## Module 2: Proposal Timing, Friction & Accidental Ambient Dimming

![Proposal Timing and Ambient Dimming](file:///d:/OneDrive%20-%20Institute of Business Administration/Sharique/sem7/HCI/HCI project/experiments/dec9_analysis/figures/fig8_proposal_timing_and_friction.png)

1. **Why `96.9%` of Proposals Failed (`64` Proposals → `2` Accepts):**
   - Median firing delay was `16.39 s` after search (mean `61.87 s`).
   - **`31 / 64` (`48.4%`) fired `after_task_end`** — i.e., *after* the user had already clicked **"I'm done"** and was typing inside the survey modal! Another `32 / 64` (`50.0%`) fired `during_reading`, and `1` (`1.6%`) `during_writing`.
   - Top trigger reasons: *"Your state changed to energized and stayed there"* (`19`), *"focused and stayed there"* (`15`), and *"paused a long time before clicking"* (`14`).
   - Only `2` proposals were accepted (`P01` on `lithium-ion-vs-lfp-battery`, `45 s` latency; `P12` on `how-does-caffeine-affect-sleep`, `36.4 s` latency), and `P20` clicked `standard_view` twice.
2. **Friction Concentration:**
   - `P17` alone generated `24 / 41` (`58.5%`) of all `source_open` clicks; `P01` (`15`) and `P03` (`9`) generated `24 / 42` (`57.1%`) of `rage_click` events.
3. **Accidental Ambient Dimming (`77/84` Sessions had `ambient_enabled = True`):**
   - `32` valid sessions experienced screen dimming (`brightness < 80`), averaging **`43.0%` of session time dimmed** (`43.9%` in `C1`, `46.2%` in `C2`, `25.0%` in `C3`).

---

## Module 3: Personalized Telemetry, Offline `fitted` Replay & Webcam

![Personalized Telemetry, Fitted Replay, and Webcam](file:///d:/OneDrive%20-%20Institute of Business Administration/Sharique/sem7/HCI/HCI project/experiments/dec9_analysis/figures/fig9_baseline_telemetry_replay_camera.png)

1. **Offline `fitted` StressEngine Replay (`101,006` Ticks):**
   - Whereas `formula` suffered a **floor effect** (`mean = 4.21`, `67.9%` zero, `95.6%` Calm, `AUC = 0.524` for Pressure vs Calm), replaying the exact same ticks through `model_mode='fitted'` produced a **ceiling effect** (`mean = 52.26`, `median = 59.84`, `53.1%` Elevated, `AUC = 0.441`), with **no** significant correlation with `raw_tlx` (*r* = `-0.10`), `tlx_temporal` (*r* = `+0.05`), or `sam_arousal` (*r* = `+0.04`).
2. **What *Actually* Tracked Subjective Load & Affect (Within-Participant, *N* = 198–219):**
   - **`idle_frac`** (% of 3 Hz ticks with zero typing & zero mouse movement): positively correlated with **`raw_tlx` (*r* = `+0.192`, *p* = `0.0044`)** and **`tlx_frustration` (*r* = `+0.157`, *p* = `0.0201`)**.
   - **`delta_kps`** (typing speed minus personal calibration baseline): positively correlated with **`sam_valence` (*r* = `+0.225`, *p* = `0.0014`)**, and negatively with **`tlx_temporal` (*r* = `-0.154`, *p* = `0.0297`)** and **`tlx_frustration` (*r* = `-0.143`, *p* = `0.0439`)**.
   - **`delta_dwell`** (key hold duration minus personal baseline): negatively correlated with **`sam_valence` (*r* = `-0.207`, *p* = `0.0034`)**.
   - **`click_sum`** (mouse clicks per task): positively correlated with **`raw_tlx` (*r* = `+0.160`, *p* = `0.0177`)**, and significantly lower under `2m Timer` (`42.5` vs `59.2` clicks, *p* = `0.0101`, *d*_z = `-0.71`).
3. **Webcam Sub-Study (`P01` & `P04`, *N* = 9 Tasks):**
   - Task-mean `cam_arousal` correlated strongly with **`raw_tlx` (*r* = `+0.761`, *p* = `0.0171`)** and **`sam_arousal` (*r* = `+0.755`, *p* = `0.0187`)**; `cam_cog_load` did not (*r* = `+0.162`, *p* = `0.678`).

---

## Module 4: SUS 10-Item Decomposition & Per-Participant Profiles

![SUS Item Decomposition and Participant Profiles](file:///d:/OneDrive%20-%20Institute of Business Administration/Sharique/sem7/HCI/HCI project/experiments/dec9_analysis/figures/fig10_sus_items_and_participant_profiles.png)

1. **What Drove the `+17.15` SUS Advantage (`C2` vs `C1`, *N* = 13 Paired):**
   - **Usability Subscale (Items 1–3, 5–9):** `C2 = 70.23` vs `C1 = 52.08` (**Δ = `+18.15`**, *p* = `0.0179`, *d*_z = `0.76`).
   - **Learnability Subscale (Items 4, 10):** `C2 = 82.37` vs `C1 = 69.23` (**Δ = `+13.14`**, *p* = `0.0080`, *d*_z = `0.88`).
   - Significant individual item drivers (*p* < `0.05`, `0–4` contribution scale):
     - **Item 2 ("Unnecessarily complex [-]"):** `+0.99` (*p* = `0.0264`)
     - **Item 8 ("Very cumbersome [-]"):** `+0.85` (*p* = `0.0137`)
     - **Item 10 ("Needed to learn a lot [-]"):** `+0.74` (*p* = `0.0257`)
     - **Item 7 ("Learn very quickly [+]"):** `+0.72` (*p* = `0.0454`)
     - **Item 9 ("Felt very confident [+]"):** `+0.62` (*p* = `0.0106`)
2. **Order-Group Robustness (`C1-first` & `Alternating`):**
   - `9 / 13` paired participants rated `C2` higher than `C1` on SUS (`4` rated `C2` slightly lower: `P06 -1.7`, `P02 -5.0`, `P04 -6.2`, `P10 -14.2`).
   - Crucially, **`C1-first` (`P01, P04`: `ΔSUS = +11.3`, `ΔControl = +0.75`)** and **`Alternating` (`P05, P07`: `ΔSUS = +21.85`, `ΔControl = +2.13`, `ΔTLX = -12.05`)** showed the same positive direction as `C2-first` (`ΔSUS = +13.8`), confirming the usability and agency gains are **not** solely an order artifact.
