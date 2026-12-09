#!/usr/bin/env python3
"""Write the Study 1 schedule (P01..P36 x B1..B6) to checkable files.

The schedule is read from ``backend/study_design.py``, the same table the app
uses, so the files cannot drift from what the Study tab shows.

    python tools/export_schedule.py                 # dist/study1_schedule.{csv,md}
    python tools/export_schedule.py --out my.csv    # CSV only

CSV has one row per block (216 rows): participant, cycle, order row, form,
block, condition, time pressure, task slot, task id, SUS point.
"""
import argparse
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import study_design as sd  # noqa: E402

SHORT = {'control': 'C1', 'intervention': 'C2', 'yoked': 'C3'}
PRESSURE = {'calm': 'Calm', 'pressure': '2m Timer'}
HEADER = ['participant', 'cycle', 'order_row', 'form', 'block', 'condition',
          'condition_label', 'pressure', 'time_limit_s', 'task_slot',
          'task_id', 'sus_after_block', 'yoked']


def blocks():
    for code in sd.all_codes():
        plan = sd.plan_for(code)
        for b in plan['blocks']:
            yield plan, b


def write_csv(path):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for plan, b in blocks():
            w.writerow([plan['code'], plan['cycle'], plan['order_row'], plan['form'],
                        b['block_id'], SHORT[b['condition']], b['condition_label'],
                        PRESSURE[b['pressure']], b['time_limit_s'] or '',
                        b['task_slot'], b['task_id'],
                        'yes' if b['sus'] else '', 'yes' if b['yoked'] else ''])


def write_md(path):
    lines = ['# Study 1 schedule — P01..P36, B1..B6', '',
             'Source: `backend/study_design.py`. C1 = prompt-only, C2 = state-aware, '
             'C3 = yoked replay. S1..S6 = task slot.', '',
             '| Code | Cycle | Row | Form | B1 | B2 | B3 | B4 | B5 | B6 |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for code in sd.all_codes():
        plan = sd.plan_for(code)
        cells = ['{} · {} · S{}'.format(SHORT[b['condition']], PRESSURE[b['pressure']],
                                        b['task_slot']) for b in plan['blocks']]
        lines.append('| {} | {} | {} | {} | {} |'.format(
            plan['code'], plan['cycle'], plan['order_row'], plan['form'],
            ' | '.join(cells)))
    lines += ['', '## Task ids by slot', '',
              '| Slot | Form A | Form B |', '|---|---|---|']
    for i in range(sd.BLOCK_COUNT):
        lines.append('| S{} | {} | {} |'.format(i + 1, sd.FORM_A_TASKS[i], sd.FORM_B_TASKS[i]))
    lines += ['', 'SUS after: B2, B4, B6. Every block: `--isolate-search`, '
              'pinned model `openai/gpt-4.1-nano`.', '']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def main():
    ap = argparse.ArgumentParser(prog='export_schedule.py')
    ap.add_argument('--out', help='CSV path (default: dist/study1_schedule.csv)')
    args = ap.parse_args()
    csv_path = args.out or os.path.join(ROOT, 'dist', 'study1_schedule.csv')
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)) or '.', exist_ok=True)
    write_csv(csv_path)
    print('wrote {} ({} block rows)'.format(csv_path, sum(1 for _ in blocks())))
    if not args.out:
        md_path = os.path.join(ROOT, 'dist', 'study1_schedule.md')
        write_md(md_path)
        print('wrote {}'.format(md_path))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
