"""Build and freeze all 12 study fixtures (4 sets x 3 task types) with frozen Stage A claims.

Usage:
    python -u tools/build_study_fixtures.py
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import backend.llm_controller as lc  # noqa: E402
lc.MODELS[:] = ['openai/gpt-4.1-nano']

from backend.search.providers import TavilyProvider, WikipediaProvider, _renumber  # noqa: E402
from backend.search.synthesis import StageA  # noqa: E402

FIX_DIR = os.path.join(ROOT, 'search_fixtures')

TASKS = [
    # Set S1 (existing 3)
    {
        'id': 'how-does-caffeine-affect-sleep',
        'task_set': 'S1',
        'type': 'explain',
        'query': 'how does caffeine affect sleep',
        'task': 'Explain: find out how caffeine changes sleep',
        'answer_key': [
            'Blocks adenosine receptors in the brain, promoting wakefulness.',
            'Delays sleep onset and reduces total sleep time.',
            'Reduces slow-wave (deep) sleep and can reduce REM sleep.',
        ],
    },
    {
        'id': 'solid-state-drive-vs-hard-disk-drive',
        'task_set': 'S1',
        'type': 'compare',
        'query': 'solid state drive vs hard disk drive',
        'task': 'Compare: decide which storage type suits a student laptop',
        'answer_key': [
            'SSDs use flash memory with no moving parts, giving much faster access and shock resistance.',
            'HDDs use spinning platters, cost less per gigabyte, and offer larger capacities.',
            'SSDs suit student laptops better for speed, durability, and portability.',
        ],
    },
    {
        'id': 'how-to-start-composting-at-home',
        'task_set': 'S1',
        'type': 'how-to',
        'query': 'how to start composting at home',
        'task': 'How-to: list the steps to begin composting',
        'answer_key': [
            'Combine nitrogen-rich green materials (kitchen scraps) and carbon-rich brown materials (dry leaves/cardboard).',
            'Keep the pile moist like a damp sponge and aerate/turn it periodically.',
            'Allow decomposition into dark crumbly humus before garden use.',
        ],
    },
    # Set S2
    {
        'id': 'how-does-mri-imaging-work',
        'task_set': 'S2',
        'type': 'explain',
        'query': 'how does magnetic resonance imaging MRI work',
        'task': 'Explain: how does MRI produce images of the body?',
        'answer_key': [
            'Strong magnetic fields align hydrogen protons in body tissues.',
            'Radiofrequency pulses tip the protons out of alignment; as they relax they emit radio signals.',
            'Gradient coils and computers reconstruct cross-sectional soft-tissue images without ionizing radiation.',
        ],
    },
    {
        'id': 'heat-pump-vs-gas-furnace',
        'task_set': 'S2',
        'type': 'compare',
        'query': 'heat pump vs gas furnace home heating',
        'task': 'Compare: decide between a heat pump and a gas furnace for home heating',
        'answer_key': [
            'Heat pumps move existing heat using electricity and also provide cooling; very efficient in mild/moderate climates.',
            'Gas furnaces burn fuel to generate heat and maintain strong output in extreme sub-zero cold.',
            'Compare climate, energy costs, upfront installation, and emissions.',
        ],
    },
    {
        'id': 'how-to-perform-cpr-adult',
        'task_set': 'S2',
        'type': 'how-to',
        'query': 'how to perform hands only CPR adult',
        'task': 'How-to: list the key steps to perform CPR on an adult',
        'answer_key': [
            'Check responsiveness/breathing and call emergency services.',
            'Place hands on the center of the chest and push hard and fast (100–120 compressions/min, ~5 cm depth).',
            'Allow full chest recoil and continue until help or an AED arrives.',
        ],
    },
    # Set S3
    {
        'id': 'how-does-insulin-regulate-blood-sugar',
        'task_set': 'S3',
        'type': 'explain',
        'query': 'how does insulin regulate blood glucose',
        'task': 'Explain: how does insulin regulate blood sugar in the body?',
        'answer_key': [
            'Secreted by pancreatic beta cells when blood glucose rises after eating.',
            'Signals muscle, fat, and liver cells to absorb glucose from the bloodstream.',
            'Promotes glycogen storage in the liver/muscles and inhibits liver glucose release.',
        ],
    },
    {
        'id': 'lithium-ion-vs-lfp-battery',
        'task_set': 'S3',
        'type': 'compare',
        'query': 'LFP vs NMC lithium ion battery electric vehicles',
        'task': 'Compare: compare NMC and LFP lithium-ion batteries for electric vehicles',
        'answer_key': [
            'NMC offers higher energy density (longer range per weight) but uses cobalt/nickel and costs more.',
            'LFP offers longer cycle life, stronger thermal safety, and lower cost without cobalt/nickel.',
            'NMC fits long-range/weight-sensitive vehicles; LFP suits standard-range and durability-focused use.',
        ],
    },
    {
        'id': 'how-to-purify-water-emergency',
        'task_set': 'S3',
        'type': 'how-to',
        'query': 'how to purify drinking water boiling filtration chlorine emergency',
        'task': 'How-to: list the steps to purify drinking water in an emergency',
        'answer_key': [
            'Filter or let cloudy water settle through a clean cloth or coffee filter first.',
            'Bring clear water to a rolling boil for at least 1 minute (3 minutes at high altitude).',
            'If boiling is impossible, disinfect with unscented household bleach/chlorine tablets and wait ~30 minutes.',
        ],
    },
    # Set S4
    {
        'id': 'how-does-gps-determine-location',
        'task_set': 'S4',
        'type': 'explain',
        'query': 'how does GPS trilateration satellites determine position',
        'task': 'Explain: how do GPS satellites determine a receiver position?',
        'answer_key': [
            'Satellites broadcast timestamped radio signals and orbital position data.',
            'The receiver measures signal travel time to compute distance to each satellite.',
            'Trilateration from at least four satellites solves 3D position plus receiver clock offset.',
        ],
    },
    {
        'id': 'lcd-vs-oled-display',
        'task_set': 'S4',
        'type': 'compare',
        'query': 'OLED vs LCD display laptop screen pros cons',
        'task': 'Compare: decide between an LCD and an OLED display for a laptop',
        'answer_key': [
            'OLED emits light per pixel, giving true blacks, very high contrast, and fast response, with burn-in risk.',
            'LCD uses a backlight, avoids burn-in, often costs less, and handles static bright office UIs well.',
            'OLED favors media/dark rooms; LCD favors bright environments, static spreadsheets, and budget.',
        ],
    },
    {
        'id': 'how-to-treat-minor-burn',
        'task_set': 'S4',
        'type': 'how-to',
        'query': 'first aid how to treat a minor burn',
        'task': 'How-to: list the first-aid steps to treat a minor burn',
        'answer_key': [
            'Cool the burn under cool (not ice-cold) running water for 10–20 minutes.',
            'Remove tight rings/clothing gently before swelling if not stuck to skin; do not pop blisters.',
            'Cover loosely with a sterile non-stick dressing and avoid butter/oils.',
        ],
    },
]


def main():
    os.makedirs(FIX_DIR, exist_ok=True)
    tav = TavilyProvider()
    wiki = WikipediaProvider()
    stage_a = StageA(lc.LLMController())

    for item in TASKS:
        path = os.path.join(FIX_DIR, item['id'] + '.json')
        existing = {}
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                existing = json.load(f)

        sources = existing.get('sources') or []
        provider = existing.get('recorded_provider') or ''
        recorded_at = existing.get('recorded_at') or datetime.date.today().isoformat()

        if not sources:
            res = None
            if tav.available:
                try:
                    res = tav.search(item['query'], k=5)
                except Exception as e:
                    print(f"[tavily fallback for {item['id']}]: {e}")
            if not res or not res.sources:
                res = wiki.search(item['query'], k=5)
            sources = [s.to_dict() for s in _renumber(res.sources)]
            provider = res.provider
            recorded_at = datetime.date.today().isoformat()

        frozen_a = existing.get('stageA')
        if not frozen_a or not frozen_a.get('used_llm'):
            frozen_a = stage_a.run(item['query'], sources)
            # Clean volatile cache flags before persisting
            frozen_a = {k: v for k, v in frozen_a.items() if k != 'cached'}

        data = {
            'id': item['id'],
            'task_set': item['task_set'],
            'type': item['type'],
            'query': item['query'],
            'task': item['task'],
            'answer_key': item['answer_key'],
            'recorded_at': recorded_at,
            'recorded_provider': provider,
            'sources': sources,
            'stageA': frozen_a,
        }
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"OK {item['task_set']} {item['type']:7s} {item['id']} "
              f"(sources={len(sources)}, claims={len(frozen_a.get('claims', []))}, llm={frozen_a.get('used_llm')})",
              flush=True)


if __name__ == '__main__':
    main()
