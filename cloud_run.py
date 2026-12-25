"""Run one scheduled paper-trading scan and write a private run summary."""
import os
import sys
from datetime import timedelta

import app

mode = sys.argv[1]
state = app.load()
if mode == 'pause':
    state['enabled'] = False
elif mode == 'start':
    for key in ('ALPACA_API_KEY', 'ALPACA_SECRET_KEY'):
        if not os.getenv(key):
            sys.exit(f'Missing repository secret: {key}')
    moment = app.now()
    if state['end'] and app.time_of(state['end']) <= moment:
        sys.exit('The trial has ended.')
    if not state['started']:
        state['started'] = moment.isoformat()
        state['end'] = (moment + timedelta(days=30)).isoformat()
    state['enabled'] = True
    app.scan(state)
elif mode == 'check':
    bars = app.history('SPY', '1Hour', app.now() - timedelta(days=7))
    if not bars:
        sys.exit('Alpaca returned no recent SPY bars.')
    print(f'Alpaca returned {len(bars)} SPY bars. Latest: {bars[-1]["t"]}')
elif mode == 'scan':
    if state['enabled']:
        app.scan(state)
else:
    sys.exit('Unknown operation.')

if mode in ('start', 'pause') or (mode == 'scan' and state['started']):
    app.save(state)
with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as report:
    print(f'## Market Trial\n\nMode: {mode}\n', file=report)
    print(f'- Portfolio: ${app.equity(state):.2f}\n- Cash: ${state["cash"]:.2f}', file=report)
    print(f'- Simulated fills: {len(state["fills"])}\n- Last scan: {state["scan"] or "Pending"}', file=report)
    print(f'- Trial ends: {state["end"] or "Not started"}', file=report)
    if mode == 'check':
        print(f'- SPY feed verified. Latest hourly bar: {bars[-1]["t"]}', file=report)
    if state['points'] and state['points'][-1]['spy'] is not None:
        print(f'- SPY benchmark return: {state["points"][-1]["spy"] - 100:+.2f}%', file=report)
    for symbol, message in state['errors'].items():
        print(f'- {symbol}: {message}', file=report)
    if mode in ('start', 'scan') and state.get('ranked_candidates'):
        print('\n### Ranked entry candidates\n', file=report)
        for candidate in state['ranked_candidates']:
            print(f"- {candidate['symbol']} ({candidate['score']:+.3f}): "
                  f"{candidate['decision']}", file=report)

    if state.get('feed_health'):
        print(f'- Feed status: {state["feed_health"]}', file=report)
        print(f'- Last fresh data: {state.get("last_data_refresh") or "Pending"}', file=report)
