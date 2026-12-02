"""Generate crisp publication figures for paper/main.tex."""
import json
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG_DIR = os.path.join(ROOT, 'paper', 'figures')
os.makedirs(FIG_DIR, exist_ok=True)


def box(ax, x, y, w, h, title, sub='', fc='#f4f6f9', ec='#3b4a62', title_c='#111827', sub_c='#4b5563', lw=1.2, fs=8.5):
    p = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.12',
                       facecolor=fc, edgecolor=ec, linewidth=lw)
    ax.add_patch(p)
    if sub:
        ax.text(x + w / 2, y + h * 0.64, title, ha='center', va='center',
                fontsize=fs, fontweight='bold', color=title_c, family='DejaVu Sans')
        ax.text(x + w / 2, y + h * 0.30, sub, ha='center', va='center',
                fontsize=fs - 1.5, color=sub_c, family='DejaVu Sans')
    else:
        ax.text(x + w / 2, y + h / 2, title, ha='center', va='center',
                fontsize=fs, fontweight='bold', color=title_c, family='DejaVu Sans')


def arrow(ax, x1, y1, x2, y2, label='', color='#374151', rad=0.0, ls='-', ldx=0.0, ldy=0.0):
    a = FancyArrowPatch((x1, y1), (x2, y2),
                        connectionstyle=f'arc3,rad={rad}',
                        arrowstyle='-|>,head_length=5,head_width=3',
                        color=color, linewidth=1.15, linestyle=ls)
    ax.add_patch(a)
    if label:
        mx, my = (x1 + x2) / 2 + ldx, (y1 + y2) / 2 + ldy
        ax.text(mx, my, label, ha='center', va='center',
                fontsize=6.8, color=color, family='DejaVu Sans',
                bbox=dict(boxstyle='round,pad=0.12', facecolor='white', edgecolor='none', alpha=0.92))


def make_architecture():
    fig, ax = plt.subplots(figsize=(10.5, 4.9), dpi=300)
    ax.set_xlim(0, 14.4)
    ax.set_ylim(-0.1, 6.2)
    ax.axis('off')

    # Band labels
    ax.text(0.2, 5.75, 'STAGE A: STATE-BLIND FACTS (CACHED)', fontsize=7.6,
            fontweight='bold', color='#1e40af', family='DejaVu Sans')
    ax.text(0.2, 3.45, 'STAGE B: STATE-CONDITIONED FORM + MIXED-INITIATIVE LOOP', fontsize=7.6,
            fontweight='bold', color='#065f46', family='DejaVu Sans')

    # Divider line between Stage A and Stage B
    ax.plot([0.1, 14.2], [3.85, 3.85], color='#cbd5e1', linestyle='--', linewidth=0.9)

    # Top row: Stage A
    box(ax, 0.2, 4.35, 2.0, 1.05, 'User Query', 'Search box input', fc='#eff6ff', ec='#2563eb')
    box(ax, 2.8, 4.35, 2.6, 1.05, 'Retrieval Chain', 'Fixtures / Tavily / Wiki', fc='#eff6ff', ec='#2563eb')
    box(ax, 6.0, 4.35, 3.3, 1.05, 'Stage A Synthesis', 'State-blind LLM / extractive\nTL;DR, claims[], sources[]', fc='#dbeafe', ec='#1d4ed8', lw=1.5)
    box(ax, 9.9, 4.35, 2.2, 1.05, 'Stage A Cache', 'Keyed by\n(query, source URLs)', fc='#f8fafc', ec='#64748b')

    arrow(ax, 2.24, 4.87, 2.76, 4.87)
    arrow(ax, 5.44, 4.87, 5.96, 4.87)
    arrow(ax, 9.34, 4.87, 9.86, 4.87)

    # Middle row: Sensing -> Fusion -> Policy -> Stage B -> Validator
    box(ax, 0.2, 1.75, 2.5, 1.25, 'Peripheral Signals', 'Desktop 3 Hz + query typing\n+ behaviour (+ opt. camera)', fc='#ecfdf5', ec='#059669')
    box(ax, 3.2, 1.75, 2.4, 1.25, 'State Fusion + XAI', '5 states · 3 s dwell,\n5 s cooldown · rule trace', fc='#ecfdf5', ec='#059669')
    box(ax, 6.1, 1.75, 2.2, 1.25, 'Policy Guardrails', 'Word budget, max options,\nallowed widgets, tokens', fc='#d1fae5', ec='#047857')
    box(ax, 8.8, 1.75, 2.45, 1.25, 'Stage B Composer', 'Selects, orders, condenses\n(LLM or deterministic)', fc='#d1fae5', ec='#047857', lw=1.5)
    box(ax, 11.75, 1.75, 2.45, 1.25, 'Grounding Validator', 'IDs <= Stage A · <=25% novel\n+ sandboxed custom HTML', fc='#fef3c7', ec='#d97706', lw=1.5)

    arrow(ax, 2.74, 2.37, 3.16, 2.37)
    arrow(ax, 5.64, 2.37, 6.06, 2.37)
    arrow(ax, 8.34, 2.37, 8.76, 2.37)
    arrow(ax, 11.29, 2.37, 11.71, 2.37)

    # Stage A -> Stage B and Validator arrows
    arrow(ax, 7.65, 4.31, 9.85, 3.04, 'claims[] (read-only)', color='#1d4ed8', ldx=-0.1, ldy=0.12)
    arrow(ax, 11.15, 4.31, 12.85, 3.04, 'vocab + IDs', color='#b45309', ls=':', ldx=0.15, ldy=0.12)

    # Bottom row: Research Collector | Anticipation Loop | React GenUI Shell
    box(ax, 0.2, 0.1, 2.5, 0.9, 'Research Collector', 'Consent v4 · SHA-256 chain', fc='#f5f3ff', ec='#6d28d9')
    box(ax, 3.85, 0.1, 4.95, 0.9, 'Anticipation Loop (Silent by Default)', 'Deferred / Continuous: ack or copilot re-layout (accept / dismiss / undo)', fc='#fdf2f8', ec='#be185d')
    box(ax, 10.1, 0.1, 2.65, 0.9, 'React GenUI Shell', '5 WCAG themes · Standard escape', fc='#f3f4f6', ec='#4b5563')

    arrow(ax, 12.95, 1.71, 12.1, 1.04, '', color='#374151')
    arrow(ax, 10.06, 0.55, 8.84, 0.55, 'friction / dwell', color='#be185d', ldy=0.22)
    arrow(ax, 4.4, 1.71, 4.4, 1.04, '2 Hz state', color='#059669', ldx=-0.45)
    arrow(ax, 7.2, 1.04, 9.8, 1.71, 'accept -> Stage B only', color='#be185d', rad=-0.06, ldx=0.05, ldy=0.02)
    arrow(ax, 3.81, 0.55, 2.74, 0.55, 'events + CF', color='#6d28d9', ldy=0.22)

    plt.tight_layout(pad=0.2)
    out_pdf = os.path.join(FIG_DIR, 'fig_architecture.pdf')
    out_png = os.path.join(FIG_DIR, 'fig_architecture.png')
    fig.savefig(out_pdf, bbox_inches='tight')
    fig.savefig(out_png, bbox_inches='tight', dpi=300)
    plt.close(fig)
    print('Saved', out_pdf)


def make_eval_plot():
    llm_path = os.path.join(ROOT, 'paper', 'data', 'offline_eval_llm.json')
    tpl_path = os.path.join(ROOT, 'paper', 'data', 'offline_eval_template.json')
    if not os.path.exists(tpl_path):
        return
    tpl = json.load(open(tpl_path, encoding='utf-8'))
    llm = json.load(open(llm_path, encoding='utf-8')) if os.path.exists(llm_path) else None

    policies = ['neutral', 'focused', 'overwhelmed', 'fatigued', 'energized', 'disoriented']
    labels = ['Standard\n(Control)', 'Focused', 'Overwhelmed\n(Simple)', 'Fatigued\n(Easy-Read)', 'Energized\n(Explore)', 'Disoriented\n(Guided)']

    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.15), dpi=300)

    # Panel A: Words & claims shown across policies
    ax = axes[0]
    src = llm['per_policy'] if llm else tpl['per_policy']
    words = [src[p]['words_mean'] for p in policies]
    claims = [src[p]['claims_shown_mean'] for p in policies]
    x = range(len(policies))
    bars = ax.bar(x, words, color=['#64748b', '#2563eb', '#059669', '#d97706', '#7c3aed', '#0284c7'], width=0.58, alpha=0.88)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_ylabel('Mean words rendered', fontsize=8.5)
    ax.set_title('A. Content density by policy', fontsize=9, fontweight='bold')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    for b, c in zip(bars, claims):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 3, f'{c:.1f} claims',
                ha='center', va='bottom', fontsize=6.8, color='#374151')
    ax.set_ylim(0, max(words) * 1.22)

    # Panel B: Structural divergence vs neutral (Jaccard distance)
    ax = axes[1]
    div_tpl = [tpl['per_policy'][p]['divergence_mean'] for p in policies[1:]]
    x2 = range(len(policies[1:]))
    if llm:
        div_llm = [llm['per_policy'][p]['divergence_mean'] for p in policies[1:]]
        w = 0.35
        ax.bar([i - w / 2 for i in x2], div_tpl, width=w, label='Template fallback', color='#94a3b8')
        ax.bar([i + w / 2 for i in x2], div_llm, width=w, label='Pinned LLM (Stage B)', color='#1d4ed8')
        ax.legend(fontsize=7.5, frameon=False, loc='upper right')
    else:
        ax.bar(x2, div_tpl, width=0.5, color='#1d4ed8')
    ax.set_xticks(list(x2))
    ax.set_xticklabels(labels[1:], fontsize=7.5)
    ax.set_ylabel('Widget-set Jaccard distance vs. Standard', fontsize=8.2)
    ax.set_title('B. Structural divergence from Standard View', fontsize=9, fontweight='bold')
    ax.set_ylim(0, 1.0)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    plt.tight_layout()
    out_pdf = os.path.join(FIG_DIR, 'fig_eval.pdf')
    out_png = os.path.join(FIG_DIR, 'fig_eval.png')
    fig.savefig(out_pdf, bbox_inches='tight')
    fig.savefig(out_png, bbox_inches='tight', dpi=300)
    plt.close(fig)
    print('Saved', out_pdf)


if __name__ == '__main__':
    make_architecture()
    make_eval_plot()
