"""Study 1 (N = 36) design: the pre-registered 3 x 2 within-subjects schedule.

Pure data + helpers, no I/O, so the app, the tests and the packaging tools all
read the *same* table.  Source of truth:
``docs/EXPERIMENT_EXECUTION_PLAYBOOK.md`` section 4.2.

* 36 participant codes ``P01``..``P36``.
* Six cycles of six participants (cycles 1..6), each cycle uses one Latin-square
  order row ``R1``..``R6``.
* Forms: cycles 1, 3, 5 (``P01-P06, P13-P18, P25-P30``) use **Form A** task ids;
  cycles 2, 4, 6 (``P07-P12, P19-P24, P31-P36``) use **Form B**.
* Each participant runs six blocks (``B1``..``B6``): every interface arm
  (C1 prompt-only, C2 state-aware, C3 yoked replay) once under Calm and once
  under the 2-minute Timer, each block with exactly one task slot (``#1..#6``).
* SUS once per arm: after ``B2``, ``B4`` and ``B6``.
"""

CONDITIONS = ('control', 'intervention', 'yoked')
CONDITION_LABELS = {'control': 'C1 · Prompt-only',
                    'intervention': 'C2 · State-aware',
                    'yoked': 'C3 · Yoked replay'}
PRESSURE_TIME_LIMIT_S = 60
PRESSURE_LABELS = {'calm': 'Calm', 'pressure': '1m Timer'}
SUS_AFTER_BLOCKS = (2, 4, 6)
BLOCK_COUNT = 6
TASKS_PER_BLOCK = 1
N_PARTICIPANTS = 36

FORM_A_TASKS = (
    'how-does-caffeine-affect-sleep',
    'solid-state-drive-vs-hard-disk-drive',
    'how-to-start-composting-at-home',
    'how-does-mri-imaging-work',
    'heat-pump-vs-gas-furnace',
    'how-to-perform-cpr-adult',
)
FORM_B_TASKS = (
    'how-does-insulin-regulate-blood-sugar',
    'lithium-ion-vs-lfp-battery',
    'how-to-purify-water-emergency',
    'how-does-gps-determine-location',
    'lcd-vs-oled-display',
    'how-to-treat-minor-burn',
)

# One tuple of (condition, pressure) per block, in B1..B6 order. C1 and C2
# swap first position across rows; C3 is always last so its replay can use this
# participant's already-recorded C2 data. Calm-first / timer-first is balanced
# within each arm. Task slots are assigned below as a 6-row Latin rotation.
ORDER_ROWS = {
    'R1': (('control', 'calm'), ('control', 'pressure'),
           ('intervention', 'calm'), ('intervention', 'pressure'),
           ('yoked', 'calm'), ('yoked', 'pressure')),
    'R2': (('control', 'pressure'), ('control', 'calm'),
           ('intervention', 'pressure'), ('intervention', 'calm'),
           ('yoked', 'pressure'), ('yoked', 'calm')),
    'R3': (('intervention', 'calm'), ('intervention', 'pressure'),
           ('control', 'pressure'), ('control', 'calm'),
           ('yoked', 'pressure'), ('yoked', 'calm')),
    'R4': (('intervention', 'pressure'), ('intervention', 'calm'),
           ('control', 'calm'), ('control', 'pressure'),
           ('yoked', 'calm'), ('yoked', 'pressure')),
    'R5': (('control', 'calm'), ('control', 'pressure'),
           ('intervention', 'pressure'), ('intervention', 'calm'),
           ('yoked', 'pressure'), ('yoked', 'calm')),
    'R6': (('intervention', 'calm'), ('intervention', 'pressure'),
           ('control', 'pressure'), ('control', 'calm'),
           ('yoked', 'calm'), ('yoked', 'pressure')),
}

FORM_A_CYCLES = (1, 3, 5)


def parse_code(code):
    """'p7' -> 7, 'P07' -> 7.  Raises ValueError outside P01..P36."""
    raw = (code or '').strip().upper()
    if raw.startswith('P'):
        raw = raw[1:]
    if not raw.isdigit():
        raise ValueError('participant code must look like P01')
    n = int(raw)
    if not 1 <= n <= N_PARTICIPANTS:
        raise ValueError('participant code must be P01..P36')
    return n


def normalise_code(code):
    return 'P{:02d}'.format(parse_code(code))


def cycle_for(code):
    """1..6: six participants per cycle."""
    return (parse_code(code) - 1) // 6 + 1


def row_for(code):
    """R1..R6: the order row inside the cycle."""
    return 'R{}'.format((parse_code(code) - 1) % 6 + 1)


def form_for(code):
    return 'A' if cycle_for(code) in FORM_A_CYCLES else 'B'


def task_id_for(form, slot):
    """Form A/B, 1-based task slot -> the calibrated fixture id."""
    tasks = FORM_A_TASKS if str(form).upper() == 'A' else FORM_B_TASKS
    if not 1 <= int(slot) <= len(tasks):
        raise ValueError('task slot must be 1..6')
    return tasks[int(slot) - 1]


def blocks_for(code):
    """The six blocks in run order, fully resolved."""
    form = form_for(code)
    out = []
    row_index = int(row_for(code)[1:]) - 1
    condition_index = {'control': 0, 'intervention': 1, 'yoked': 2}
    pressure_index = {'calm': 0, 'pressure': 1}
    for i, (condition, pressure) in enumerate(ORDER_ROWS[row_for(code)]):
        index = i + 1
        slot = ((row_index + 2 * condition_index[condition] +
                 pressure_index[pressure]) % BLOCK_COUNT) + 1
        out.append({
            'index': index,
            'block_id': 'B{}'.format(index),
            'condition': condition,
            'condition_label': CONDITION_LABELS[condition],
            'pressure': pressure,
            'pressure_label': PRESSURE_LABELS[pressure],
            'task_slot': slot,
            'task_id': task_id_for(form, slot),
            'sus': index in SUS_AFTER_BLOCKS,
            'yoked': condition == 'yoked',
            'time_limit_s': PRESSURE_TIME_LIMIT_S if pressure == 'pressure' else None,
        })
    return out


def plan_for(code):
    """Full per-participant plan: code, cycle, row, form and the six blocks."""
    return {
        'code': normalise_code(code),
        'cycle': cycle_for(code),
        'order_row': row_for(code),
        'form': form_for(code),
        'blocks': blocks_for(code),
        'sus_after': list(SUS_AFTER_BLOCKS),
    }


def block_for(code, block_id):
    """One block by 'B1'..'B6' (or by index)."""
    want = str(block_id).strip().upper()
    for b in blocks_for(code):
        if b['block_id'] == want or str(b['index']) == want.lstrip('B'):
            return b
    raise ValueError('unknown block {!r}'.format(block_id))


def next_block(plan, done_block_ids=()):
    """First block not yet completed, or None when the participant is done."""
    done = {str(b).strip().upper() for b in done_block_ids or ()}
    for b in plan.get('blocks') or []:
        if b['block_id'] not in done:
            return b
    return None


def all_codes():
    return ['P{:02d}'.format(n) for n in range(1, N_PARTICIPANTS + 1)]
