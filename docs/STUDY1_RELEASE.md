# Study 1 release - master exe and 36 participant packages

## Build

| Field | Value |
| --- | --- |
| Built at | 2026-12-09T05:04:08 |
| File | `dist/AuraUI.exe` |
| Size | 117.7 MB |
| SHA-256 | `617bd9d396b384617cdb7365c83fc6e4219c1ae37750726e5b745c51fda1aa3b` |
| Models | enet_b0_8_best_vgaf.onnx, face_detection_yunet_2023mar.onnx |
| Camera stack bundled | True |
| Search UI bundled | True |

## Participant packages

> **Schedule update:** C1 and C2 are counterbalanced in the first four blocks; both C3 blocks are always last, after this participant’s C2 data. The task slots rotate across rows. The build metadata above describes the previous executable; rebuild the master and refresh participant package executables before using this revised schedule.

`python tools/stamp_exe.py --range P01-P36 --update` made 36 folders
`dist/AuraUI_P01` ... `dist/AuraUI_P36`. Each folder holds the master exe
(same SHA-256 as above), `settings.json` with `participant_code` set and
`is_calibrated: 0`, `aura_defaults.json`, `lab_salt.txt`, `secrets.json`,
`firebase_config.json` and `data/consent.json` (protocol v5.0, granted).
No condition is baked into a package: the schedule comes from
`backend/study_design.py` at run time.

C1 = prompt-only, C2 = state-aware, C3 = yoked replay. calm = Calm,
pres = 2m Timer. SUS runs after B2, B4 and B6. Every block uses Isolate
Search on and the pinned model `openai/gpt-4.1-nano`.

| Code | Cycle | Row | Form | Blocks (condition/pressure) |
| --- | --- | --- | --- | --- |
| P01 | 1 | R1 | A | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P02 | 1 | R2 | A | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P03 | 1 | R3 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P04 | 1 | R4 | A | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P05 | 1 | R5 | A | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P06 | 1 | R6 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
| P07 | 2 | R1 | B | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P08 | 2 | R2 | B | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P09 | 2 | R3 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P10 | 2 | R4 | B | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P11 | 2 | R5 | B | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P12 | 2 | R6 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
| P13 | 3 | R1 | A | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P14 | 3 | R2 | A | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P15 | 3 | R3 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P16 | 3 | R4 | A | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P17 | 3 | R5 | A | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P18 | 3 | R6 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
| P19 | 4 | R1 | B | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P20 | 4 | R2 | B | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P21 | 4 | R3 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P22 | 4 | R4 | B | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P23 | 4 | R5 | B | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P24 | 4 | R6 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
| P25 | 5 | R1 | A | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P26 | 5 | R2 | A | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P27 | 5 | R3 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P28 | 5 | R4 | A | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P29 | 5 | R5 | A | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P30 | 5 | R6 | A | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
| P31 | 6 | R1 | B | B1C1/calm B2C1/pres B3C2/calm B4C2/pres B5C3/calm B6C3/pres |
| P32 | 6 | R2 | B | B1C1/pres B2C1/calm B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P33 | 6 | R3 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/pres B6C3/calm |
| P34 | 6 | R4 | B | B1C2/pres B2C2/calm B3C1/calm B4C1/pres B5C3/calm B6C3/pres |
| P35 | 6 | R5 | B | B1C1/calm B2C1/pres B3C2/pres B4C2/calm B5C3/pres B6C3/calm |
| P36 | 6 | R6 | B | B1C2/calm B2C2/pres B3C1/pres B4C1/calm B5C3/calm B6C3/pres |
## Schedule files

- `dist/study1_schedule.csv` - 216 block rows, one per participant per block.
- `dist/study1_schedule.md` - per-participant tables and the task-id key.

Both files come from `python tools/export_schedule.py`, which reads
`backend/study_design.py`. Change the table, run the exporter and the stamp
tool, and the packages and lists stay in step.
