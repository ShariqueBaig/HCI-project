# Aura UI — Experiment Execution Playbook (Study 0 & Study 1)

**Status:** Software instrumentation complete (`161/161` tests passing · `TSC=0`, `BUILD=0` · `12/12` calibrated study fixtures frozen · WCAG `30/30` verified).  
**Mandatory Gate:** Do **not** recruit or record human participants until **institutional ethics (IRB) approval** from IBA Karachi and **public OSF pre-registration** are finalized.

---

## 1. Study Overview & Arm Definitions

| Parameter | Study 0 — Feasibility Pilot (Target: Jan 2027) | Study 1 — Controlled $3 \times 2$ Evaluation |
|---|---|---|
| **Sample Size & Design** | $N = 8\text{--}12$, within-subjects ($2$ blocks/participant) | $N = 36$, within-subjects $3 \times 2$ ($6$ blocks/participant) |
| **Session Duration** | **~18–20 minutes** | **~30–35 minutes** (including breaks & 5-min debrief) |
| **Interface Conditions** | **C1** (Prompt-only) vs. **C2** (State-aware) | **C1** (Prompt-only), **C2** (State-aware), **C3** (Yoked replay) |
| **Pressure Levels** | **2-min Timed** (`120 s`) on both blocks | **Calm** (untimed) vs. **2-min Timed** (`120 s`) crossed with C1/C2/C3 |
| **Tasks per Participant** | $4$ tasks ($2$ per block from `S1` & `S2`) | $6$ tasks ($1$ per cell; $216$ trials total across $N = 36$, $36$/cell) |
| **SUS Administration** | $2\times$ (once per block) | **$3\times$** (once per interface arm: after `B2`, `B4`, and `B6`) |
| **Primary Outputs** | Manipulation check, adaptation dosage, power calibration | Accuracy/min, Raw NASA-TLX, SUS, TOST non-inferiority, SAM, control/trust |

### Minute-by-Minute Time Budget
- **Study 0 (~18–20 min):** Onboarding, Consent v4, 30 s calibration & 1 warm-up (`5 min`) → Block 1 (`2 tasks × ~2.5 min = 5 min`, incl. surveys + SUS) → Washout break (`1 min`) → Block 2 (`5 min`) → Brief wrap-up (`2–3 min`).
- **Study 1 (~30–35 min):** Onboarding, Consent v4, 30 s calibration & 1 warm-up (`5 min`) → 3 interface arms × (`Calm task ~3 min` + `2m Timed task ~2.5 min` + `1× SUS ~1 min` + `60 s break` = `~7.5 min/arm`, `22.5 min` total) → Focused debrief (`5 min`).

### Arm Definitions in Aura UI
- **C1 · Prompt-only (`control`):** Renders every query using the deterministic `neutral` (`Standard`) policy; Stage~B receives zero user-state signals; ambient OS interventions stay off; state fusion and `Anticipator` execute silently to log `counterfactual` events.
- **C2 · State-aware (`intervention`):** Adapts presentation tokens, widget topology, and silent-by-default mixed-initiative offers according to committed `StateHub` state (`overwhelmed`, `disoriented`, `fatigued`, `energized`, `focused`), while Stage~A facts remain invariant.
- **C3 · Yoked replay (`yoked`):** Replays a prior participant's **C2** search policy sequence via `/api/app/study/yoked` with matched adaptation cadence and zero coupling to the current participant's interaction state.

Across **all** arms (`C1`, `C2`, `C3`), **Isolate Search Study (Ambient OS Off)** (`ambient_enabled = false`) **must be active** so desktop brightness dimming, color warmth, Do-Not-Disturb, and corner breathing popups never confound search-interface effects.

---

## 2. Pre-Flight Lab Station Setup & Daily Verification

Run this checklist once before the first participant each day and verify item 5 before every participant arrives:

1. **Software & Fixture Integrity Check:**
   ```powershell
   cd "d:\OneDrive - Institute of Business Administration\Sharique\sem7\HCI\HCI project"
   python -m unittest discover -s tests -q
   ```
   - Confirm **`Ran 161 tests ... OK`**.
   - Confirm all `12` JSON files exist in `search_fixtures/` with frozen `stageA` (`used_llm: true`) and `3`-item `answer_key`.
   - Confirm `search_ui/dist/index.html` is up to date (run `npm run build` in `search_ui/` if frontend files changed).
2. **API Key & Model Check:**
   - Ensure `secrets.json` sits in the workspace root with a valid `openrouter_api_key`.
   - Because all `12` fixtures contain recorded sources and frozen Stage~A claims, Tavily calls are unnecessary during sessions.
   - Stage~B must remain pinned to **`openai/gpt-4.1-nano`** (`temperature = 0.0`) in **Lab Console → Study → Pinned Stage B Model**.
3. **Standardized Lab Workstation State:**
   - Windows 10/11 desktop, external wired mouse and full-size keyboard on fixed desk position, display scaling fixed (`100%` or `125%`, documented once).
   - Enable Windows **Focus Assist / Do Not Disturb** (`Alarms only`) and pause Windows Updates/cloud sync popups.
   - Keep webcam **disconnected or covered** unless running the explicit webcam-validation sub-protocol; behavioral telemetry (`TelemetryDaemon` + search-box typing + interaction events) runs without camera permission.
   - Confirm Aura UI theme is set to **Warm Paper** (`light`, default positive polarity).
4. **Launch in Lab Mode:**
   ```powershell
   python run.py --lab
   ```
   - Opens PyWebView + embedded FastAPI server (`127.0.0.1`) with the Lab Console drawer accessible via header button or **`Ctrl+Shift+L`**.
5. **Crosswalk Hygiene:**
   - Maintain a **locked, offline spreadsheet** (on paper or encrypted admin-only file outside the repository) mapping `Participant ID (P01..P36)` ↔ assigned `order_row` ↔ participant code entered into Aura UI. Never store participant names inside Aura UI or the repo.

---

## 3. Counterbalancing & Assignment Schedules

### 3.1 Study 0 — Pilot Schedule ($N = 8\text{--}12$, Cycle Rows 1–4)
Every pilot block runs under **2-min Timer (`pressure`)** using **2 tasks per block** drawn from **`S1`** (`how-does-caffeine-affect-sleep`, `solid-state-drive-vs-hard-disk-drive`) and **`S2`** (`how-does-mri-imaging-work`, `how-to-perform-cpr-adult`), for $4$ tasks total (~18–20 min/participant).

| Row (P# mod 4) | Block 1 (`P-B1`) | Block 2 (`P-B2`) |
|---|---|---|
| **1** | `C1 · Prompt-only` · `S1` (2 tasks) · `2m Timer` | `C2 · State-aware` · `S2` (2 tasks) · `2m Timer` |
| **2** | `C2 · State-aware` · `S1` (2 tasks) · `2m Timer` | `C1 · Prompt-only` · `S2` (2 tasks) · `2m Timer` |
| **3** | `C1 · Prompt-only` · `S2` (2 tasks) · `2m Timer` | `C2 · State-aware` · `S1` (2 tasks) · `2m Timer` |
| **4** | `C2 · State-aware` · `S2` (2 tasks) · `2m Timer` | `C1 · Prompt-only` · `S1` (2 tasks) · `2m Timer` |

### 3.2 Study 1 — Controlled $3 \times 2$ Latin-Square Schedule ($N = 36$, Cycle Rows `R1`–`R6`)
To respect participant time (~30–35 min) while preserving full within-subjects power across all $6$ cells, each participant completes **1 task per cell = 6 tasks total** ($216$ trials across $N = 36$; $36$ observations per cell). All $12$ calibrated fixtures (`S1`–`S4`) remain equally represented via two balanced 6-task forms:
- **Form A** (Cycles 1, 3, 5: `P01–P06`, `P13–P18`, `P25–P30`): Sets **`S1` + `S2`** (`A1`–`A6`, 2 explain + 2 compare + 2 how-to).
- **Form B** (Cycles 2, 4, 6: `P07–P12`, `P19–P24`, `P31–P36`): Sets **`S3` + `S4`** (`B1`–`B6`, 2 explain + 2 compare + 2 how-to).

Leave **Task Set (`S1–S4`)** **blank** in the Lab Console during Study 1 so all 12 tasks list, and click **Start** on the single assigned task ID for that block:

| Slot | Form A Task ID (`S1`+`S2`, `type`) | Form B Task ID (`S3`+`S4`, `type`) |
|---|---|---|
| **1** | `how-does-caffeine-affect-sleep` (`explain`) | `how-does-insulin-regulate-blood-sugar` (`explain`) |
| **2** | `solid-state-drive-vs-hard-disk-drive` (`compare`) | `lithium-ion-vs-lfp-battery` (`compare`) |
| **3** | `how-to-start-composting-at-home` (`how-to`) | `how-to-purify-water-emergency` (`how-to`) |
| **4** | `how-does-mri-imaging-work` (`explain`) | `how-does-gps-determine-location` (`explain`) |
| **5** | `heat-pump-vs-gas-furnace` (`compare`) | `lcd-vs-oled-display` (`compare`) |
| **6** | `how-to-perform-cpr-adult` (`how-to`) | `how-to-treat-minor-burn` (`how-to`) |

Every cycle of 6 participants completes one full balanced Latin square across interface arms (`C1`, `C2`, `C3`), pressure order (`Calm` vs. `2m Timer`), and task slots (`1`–`6`). Each participant runs the two pressure blocks of one interface arm consecutively and completes **SUS once at the end of each arm** (after `B2`, `B4`, and `B6` — $3\times$ total):

| `order_row` | Arm 1 (`B1`, `B2` + SUS) | Arm 2 (`B3`, `B4` + SUS) | Arm 3 (`B5`, `B6` + SUS) |
|---|---|---|---|
| **R1** | `C1` Calm (`#1`), `C1` 2m (`#2`) | `C2` Calm (`#3`), `C2` 2m (`#4`) | `C3` Calm (`#5`), `C3` 2m (`#6`) |
| **R2** | `C2` 2m (`#2`), `C2` Calm (`#3`) | `C3` 2m (`#4`), `C3` Calm (`#5`) | `C1` 2m (`#6`), `C1` Calm (`#1`) |
| **R3** | `C3` Calm (`#3`), `C3` 2m (`#4`) | `C1` Calm (`#5`), `C1` 2m (`#6`) | `C2` Calm (`#1`), `C2` 2m (`#2`) |
| **R4** | `C1` 2m (`#4`), `C1` Calm (`#5`) | `C3` 2m (`#6`), `C3` Calm (`#1`) | `C2` 2m (`#2`), `C2` Calm (`#3`) |
| **R5** | `C2` Calm (`#5`), `C2` 2m (`#6`) | `C1` Calm (`#1`), `C1` 2m (`#2`) | `C3` Calm (`#3`), `C3` 2m (`#4`) |
| **R6** | `C3` 2m (`#6`), `C3` Calm (`#1`) | `C2` 2m (`#2`), `C2` Calm (`#3`) | `C1` 2m (`#4`), `C1` Calm (`#5`) |

> **C3 Yoked Pairing Rule:** Click **Sync from latest C2** in Lab Console before starting any `C3` block. Notice that in **`R3`** and **`R6`**, Arm 1 is `C3` before that participant's own `C2` blocks — by design, **Sync from latest C2** pulls from the *preceding participant's* recorded `C2` session (yoked cross-participant control). For **`P01`** (if assigned `R1`), their own `B3`/`B4` `C2` blocks already precede `B5`/`B6` `C3`; if any `C3` runs first, seed 1 pilot `C2` session beforehand.

---

## 4. Minute-by-Minute Facilitator Protocol

### Phase A — Onboarding, Consent & Calibration (~5 min)
1. **Welcome & Confidentiality Briefing (verbatim):**
   > *"Thank you for participating. Today you will complete short information-search tasks using Aura Search. For each task you will search in your own words, read the summarized results and sources, and write a brief answer. Sometimes the search page may keep a standard format and sometimes it may offer a simpler or more detailed layout. You are always free to accept, dismiss, undo, or click **Standard view** at the top of results at any time. Your keystrokes and mouse movements are recorded only as anonymous timing rates—never the actual letters or passwords you type. Do you have any questions before we review the consent screen?"*
2. **Consent v4:** In Aura UI (**Setup wizard** or **Wellness → Setup & Privacy**), enter the assigned participant code (e.g., `P01`). Let the participant choose whether raw query text may be stored (unchecking stores salted hashes only) and click **I Consent · Continue**.
3. **30-Second Rhythm Calibration:** Guide the participant through the interactive typing calibration prompt in Aura UI so `StressEngine` records personal baseline keystroke speed, dwell time, flight CoV, and error rate.
4. **Unrecorded Warm-up Search (1 min):** Have the participant run one quick practice query (e.g., `"why is the sky blue"`) while recording is **OFF**, pointing out source citation chips, the **Standard view** escape button, and the layout proposal bar.

### Phase B — Pre-Block Facilitator Configuration (~30 s per block)
Before each block (`B1`–`B6`), ask the participant to look away briefly while you open **Lab Console (`Ctrl+Shift+L`) → Study** and verify **all 7 controls**:
1. **Experimental Condition:** Select `C1 · Prompt-only`, `C2 · State-aware`, or `C3 · Yoked replay`.
   - If `C3`: click **Sync from latest C2** and verify no red error banner appears.
2. **Isolate Search Study (Ambient OS Off):** Confirm pill reads **`Isolated ✓`** (`ambient_enabled = false`).
3. **Time Pressure:** Click **`Calm`** (for Calm blocks) or **`2m Timer`** (for Pressure blocks).
4. **Task Set (S1–S4):**
   - For **Study 0**: enter `S1` or `S2` matching the counterbalancing row (run the 2 assigned tasks).
   - For **Study 1**: leave **blank** (so all 12 tasks list) and start the single task ID assigned to that block in Section 3.2.
5. **Block ID:** Enter exact code (`P-B1`/`P-B2` for Study 0; `B1`..`B6` for Study 1).
6. **Pinned Stage B Model:** Confirm **`openai/gpt-4.1-nano`**.
7. **Start Recording:** Click **Start Recording**. Recording starts immediately and activates **Participant Blinded Mode** (locks Study settings, hides `XAI` / `Sim & Demo` / `Engine` tabs, and replaces mood hints with neutral `"Tailored view"` labels while keeping **Standard view** accessible). Close the drawer.

### Phase C — Running Tasks Within a Block
- **Do not coach** search terms or give hints on task answers.
- For each assigned task in `Study Tasks`:
  - **Calm Block Verbatim Script:**
    > *"Click **Start** on [Task Name]. Take your time, search in your own words, read carefully, write a concise answer covering the main points, click **I'm done**, and submit the short post-task rating."*
  - **2m Timer Pressure Block Verbatim Script:**
    > *"Click **Start** on [Task Name]. You have **2 minutes** for this task—the countdown bar at the top shows remaining time and will chime if time expires. Work as quickly and accurately as you can, then submit your written answer and ratings."*
- Verify the participant enters their written response (`>= 5` characters required when marked completed) and submits all **6 NASA-TLX sliders (0–100)**, **SAM Valence/Arousal/Dominance**, and **Control / Trust / Personalization** items before proceeding.

### Phase D — Arm/Block Closure & Washout (~2 min)
1. **SUS Timing:**
   - In **Study 0**, ask the participant to click **Usability questionnaire (SUS)** after each block (`P-B1`, `P-B2`).
   - In **Study 1**, ask the participant to click **Usability questionnaire (SUS)** once at the end of each **interface arm** (i.e., after `B2`, `B4`, and `B6` — $3\times$ total).
2. Open **Lab Console (`Ctrl+Shift+L`)** (enter facilitator unlock if prompted) → click **Stop Recording**.
3. Complete the **Finish Recorded Session** wrap-up modal (participant sets end-of-block Stress & Mood `0–10` and optional note → **Save & Finalize**). *Critical: Skipping this modal leaves the session unfinalized.*
4. Give a **60-second quiet break** between arms (add 30 s if the participant requests a breather after a timed block).

### Phase E — Focused Post-Study Debrief Interview (~5 min)
Once all blocks are saved and closed, unlock Lab Mode if showing XAI visualizations during debrief, obtain audio-recording permission (optional), and ask these 5 focused questions:
1. *"Did you notice the layout or amount of detail changing across blocks? What helped or got in the way?"*
2. *"How did you feel about the timing of layout suggestions—did any appear when you were already mid-read?"*
3. *"Did you feel in control of the interface, especially with the Standard view and dismiss/undo options?"*
4. *"Did you ever feel the underlying facts changed when the layout changed, or did factual content stay consistent?"*
5. *"Were there blocks where layout changes felt out of sync with how you actually felt?"* *(Checks C3 Yoked vs. C2 detection!)*
6. Disclose the conditions (`C1`, `C2`, `C3` yoked replay) and remind the participant of their right to withdraw (`Wellness → Setup & Privacy → Withdraw & delete data…`).

---

## 5. Troubleshooting & Incident Recovery

| Incident | Expected Behavior / Fix | Facilitator Action |
|---|---|---|
| **Stage B LLM timeout or API error** | `composer.py` falls back deterministically in `< 1 ms` and sets `layout_source = 'template'` in `searches.csv`. | Do not abort unless widespread; note timestamp + `block_id` in session log for sensitivity check. |
| **Participant clicks *Standard view*** | Logs `standard_view` event and stops proactive offers for the active search; UI switches to `neutral`. | **Normal participant agency—do NOT intervene.** |
| **2-minute timer hits `00:00`** | Plays soft chime (`528 Hz`), shows *"Time up — please finish"*, logs `task_timeout` + `timed_out=True`. | Prompt participant calmly: *"Time is up—please wrap up your answer and click I'm done."* |
| **App crash or accidental close mid-block** | `.jsonl` file exists on disk without a closing `summary` record (automatically skipped by `export_dataset()`). | Note failed `block_id`, restart `python run.py --lab`, re-apply settings with `block_id` suffix `_retry` (e.g., `B3_retry`). |
| **Browser/app shows unblinded Lab tab accidentally** | Blinding flag may have been manually unlocked. | Re-lock immediately; log blinding break on admin sheet; exclude subjective ratings if condition identity was exposed. |
| **Participant requests withdrawal** | Two-step confirmation in `Wellness → Setup & Privacy` deletes local `.jsonl` files and queues cloud erasure. | Destroy participant's paper/offline crosswalk entry immediately. |

---

## 6. Blind Dual-Rater Answer-Key Grading Rubric (All 12 Tasks)

Export `surveys.csv` and create a **blinded grading sheet** containing only `survey_row_id`, `task_id`, and `answer_text` (strip `condition`, `pressure`, `block_id`, and `pseudonym`). Two independent raters score each answer on a **`0–3` ordinal rubric** (`1` point per accurately stated criterion below; `0.5` allowed for partial/imprecise coverage if pre-agreed, or integer `0–3` strict):
- Compute inter-rater reliability (**weighted Cohen's $\kappa$** or **two-way random $\text{ICC}(2,1)$**; target $\ge 0.80$).
- Resolve discrepancies by consensus discussion **before** joining scores back to `condition` and `pressure`.

| Set | Type | `task_id` | Prompt Shown to Participant | 3-Point Answer Key (from `tools/build_study_fixtures.py`) |
|---|---|---|---|---|
| **S1** | `explain` | `how-does-caffeine-affect-sleep` | *Explain: find out how caffeine changes sleep* | 1. Blocks adenosine receptors in the brain, promoting wakefulness.<br>2. Delays sleep onset and reduces total sleep time.<br>3. Reduces slow-wave (deep) sleep and can reduce REM sleep. |
| **S1** | `compare` | `solid-state-drive-vs-hard-disk-drive` | *Compare: decide which storage type suits a student laptop* | 1. SSDs use flash memory with no moving parts, giving much faster access and shock resistance.<br>2. HDDs use spinning platters, cost less per gigabyte, and offer larger capacities.<br>3. SSDs suit student laptops better for speed, durability, and portability. |
| **S1** | `how-to` | `how-to-start-composting-at-home` | *How-to: list the steps to begin composting* | 1. Combine nitrogen-rich green materials (kitchen scraps) and carbon-rich brown materials (dry leaves/cardboard).<br>2. Keep the pile moist like a damp sponge and aerate/turn it periodically.<br>3. Allow decomposition into dark crumbly humus before garden use. |
| **S2** | `explain` | `how-does-mri-imaging-work` | *Explain: how does MRI produce images of the body?* | 1. Strong magnetic fields align hydrogen protons in body tissues.<br>2. Radiofrequency pulses tip the protons out of alignment; as they relax they emit radio signals.<br>3. Gradient coils and computers reconstruct cross-sectional soft-tissue images without ionizing radiation. |
| **S2** | `compare` | `heat-pump-vs-gas-furnace` | *Compare: decide between a heat pump and a gas furnace for home heating* | 1. Heat pumps move existing heat using electricity and also provide cooling; very efficient in mild/moderate climates.<br>2. Gas furnaces burn fuel to generate heat and maintain strong output in extreme sub-zero cold.<br>3. Compare climate, energy costs, upfront installation, and emissions. |
| **S2** | `how-to` | `how-to-perform-cpr-adult` | *How-to: list the key steps to perform CPR on an adult* | 1. Check responsiveness/breathing and call emergency services.<br>2. Place hands on the center of the chest and push hard and fast (100–120 compressions/min, ~5 cm depth).<br>3. Allow full chest recoil and continue until help or an AED arrives. |
| **S3** | `explain` | `how-does-insulin-regulate-blood-sugar` | *Explain: how does insulin regulate blood sugar in the body?* | 1. Secreted by pancreatic beta cells when blood glucose rises after eating.<br>2. Signals muscle, fat, and liver cells to absorb glucose from the bloodstream.<br>3. Promotes glycogen storage in the liver/muscles and inhibits liver glucose release. |
| **S3** | `compare` | `lithium-ion-vs-lfp-battery` | *Compare: compare NMC and LFP lithium-ion batteries for electric vehicles* | 1. NMC offers higher energy density (longer range per weight) but uses cobalt/nickel and costs more.<br>2. LFP offers longer cycle life, stronger thermal safety, and lower cost without cobalt/nickel.<br>3. NMC fits long-range/weight-sensitive vehicles; LFP suits standard-range and durability-focused use. |
| **S3** | `how-to` | `how-to-purify-water-emergency` | *How-to: list the steps to purify drinking water in an emergency* | 1. Filter or let cloudy water settle through a clean cloth or coffee filter first.<br>2. Bring clear water to a rolling boil for at least 1 minute (3 minutes at high altitude).<br>3. If boiling is impossible, disinfect with unscented household bleach/chlorine tablets and wait ~30 minutes. |
| **S4** | `explain` | `how-does-gps-determine-location` | *Explain: how do GPS satellites determine a receiver position?* | 1. Satellites broadcast timestamped radio signals and orbital position data.<br>2. The receiver measures signal travel time to compute distance to each satellite.<br>3. Trilateration from at least four satellites solves 3D position plus receiver clock offset. |
| **S4** | `compare` | `lcd-vs-oled-display` | *Compare: decide between an LCD and an OLED display for a laptop* | 1. OLED emits light per pixel, giving true blacks, very high contrast, and fast response, with burn-in risk.<br>2. LCD uses a backlight, avoids burn-in, often costs less, and handles static bright office UIs well.<br>3. OLED favors media/dark rooms; LCD favors bright environments, static spreadsheets, and budget. |
| **S4** | `how-to` | `how-to-treat-minor-burn` | *How-to: list the first-aid steps to treat a minor burn* | 1. Cool the burn under cool (not ice-cold) running water for 10–20 minutes.<br>2. Remove tight rings/clothing gently before swelling if not stuck to skin; do not pop blisters.<br>3. Cover loosely with a sterile non-stick dressing and avoid butter/oils. |

---

## 7. Data Integrity Audit, Export Schema & Statistical Analysis Plan

### 7.1 End-of-Day Integrity Verification & 1-Click Export
At the close of every lab day:
1. Verify hash-chain integrity on every recorded `.jsonl` file:
   ```powershell
   python -c "from backend import research; print(research.audit())"
   ```
   Confirm `chain_ok: True` and `bad: []`.
2. Export de-identified CSVs via **Lab Console → Study → Data Integrity & Export** (**Export CSVs to Folder** or **Download .zip**) or `POST /api/app/study/export`. Never export `secrets.json` or the pseudonym salt.

### 7.2 Exported CSV Tables (`backend/research.py`)
- **`sessions.csv`** (one row per finalized block): `session_id`, `pseudonym`, `condition`, `ambient_enabled`, `pressure`, `block_id`, `task_set`, `order_row`, `pinned_model`, `protocol`, `tick_hz`, `started`, `duration_s`, `ticks`, `score_mean`, `score_peak`, `peak_at_s`, `calm_s`, `mild_s`, `elevated_s`, `episodes`, `breathing`, `notif_held`, `sr_stress`, `sr_valence`, `device`, `journal_note`, `journal_reflection`.
- **`ticks.csv`** (3 Hz telemetry samples): `session_id`, `t`, `score`, `tier`, `label`, `brightness`, `breathing`, `simulated`, plus 9 numeric keyboard/mouse features.
- **`searches.csv`** (one row per search execution): `session_id`, `pseudonym`, `condition`, `ambient_enabled`, `pressure`, `block_id`, `t`, `search_id`, `task_id`, `query` (or `query_hash` / `query_words`), `adaptive`, `policy`, `state`, `confidence`, `stress`, `camera`, `camera_valence`, `camera_arousal`, `reformulation`, `query_uncertain`, `provider`, `n_sources`, `n_claims`, `n_claims_shown`, `widgets`, `topology`, `layout_source`, `model_facts`, `model_layout`, `ungrounded_removed`, `evaluative_cells`, `ms_retrieval`, `ms_stageA`, `ms_stageB`, `ms_total`, `typing_kps`, `typing_error_rate`.
- **`search_events.csv`** (proposals, agency & friction events): `session_id`, `pseudonym`, `condition`, `pressure`, `block_id`, `t`, `kind` (`proposal`, `accept`, `dismiss`, `undo`, `expired`, `counterfactual`, `superseded`, `standard_view`, `adapted_view`, `source_open`, `backtrack`, `followup`, `clarifier`, `facet`, `rage_click`, `hesitation`, `camera_on`, `camera_off`, `task_timeout`, `mood_sim_start`, `mood_sim_stop`), `search_id`, `target`, `from`, `latency_s`, `reason`.
- **`tasks.csv`** (task lifecycle): `session_id`, `pseudonym`, `condition`, `pressure`, `block_id`, `task_set`, `t`, `event` (`start`, `end`, `abandon`), `task_id`, `task`, `duration_s`, `searches`, `timed_out`.
- **`surveys.csv`** (post-task & block-end SUS): `session_id`, `pseudonym`, `condition`, `pressure`, `block_id`, `t`, `kind` (`task` or `sus`), `task_id`, `completed`, `sam_valence`, `sam_arousal`, `sam_dominance`, `tlx_mental`, `tlx_physical`, `tlx_temporal`, `tlx_performance`, `tlx_effort`, `tlx_frustration`, `personalization`, `control`, `trust`, `success`, `raw_tlx`, `sus_items`, `sus`, `efficiency`, `effectiveness`, `answer_text`.

### 7.3 Pre-Specified Exclusions & Analysis Pipeline
- **Data Cleaning Exclusions:** Drop any block missing `summary`, any search overlapping a `mood_sim_start`–`mood_sim_stop` window (`search_events.csv`), and any block with `> 20 s` unrecovered API/hardware outage logged by the facilitator. Check manipulation integrity via `pressure` vs. `calm` differences on `ticks.csv` stress, SAM arousal, and `tlx_temporal`.
- **Primary Confirmatory Models (`lme4` in R / `statsmodels`):**
  ```r
  lmer(outcome ~ condition * pressure + task_type + order_row + (1 | pseudonym) + (1 | task_id), data = df)
  ```
  Run on (a) blind-graded **accuracy-per-minute**, (b) **Raw NASA-TLX**, (c) **SUS**, and (d) perceived **control / trust**, reporting fixed-effect estimates, $95\%$ CIs, and planned `C2 vs. C1` and `C2 vs. C3` contrasts under `pressure`.
- **Calm Non-Inferiority (RQ2):** Two One-Sided Tests (TOST) within `Calm` blocks (`C2` vs. `C1`) using pre-specified equivalence margins of **$-5$ SUS points** and **$+15\%$ task duration**.
- **Construct & Signal Validity (RQ3):** Repeated-measures correlation (`rmcorr`) between task-mean `StressEngine` score and self-reported SAM arousal / Raw TLX; offline signal ablation replaying logged `searches.csv` rows through `backend/search/state_fusion.fuse()` (full fusion vs. desktop-stress-only vs. query-typing-only vs. friction-only).
- **Mixed-Initiative & Truth Invariance (RQ4):** Compare offer acceptance (`accept / proposal`), reversal (`undo / accept`), *Standard view* escape rate, counterfactual missed-help rate in `C1`, and share of searches with `ungrounded_removed == 0`.
- **Qualitative Synthesis:** Reflexive thematic analysis (Braun & Clarke, 2006) of post-study interview transcripts alongside open-ended `journal_note` reflections.
