"""Compare watchlists on the same saved Alpaca-style bars, without network calls."""
import argparse
from bisect import bisect_right
from datetime import timedelta
import hashlib
import json
from pathlib import Path

from app import ORIGINAL_STOCKS, STOCKS, equity, evaluate_scan, time_of


def index_bars(dataset, key):
    indexed = {}
    for symbol, rows in dataset[key].items():
        ordered = sorted(rows, key=lambda row: time_of(row['t']))
        indexed[symbol] = ([time_of(row['t']) for row in ordered], ordered)
    return indexed


def window(indexed, moment, start, duration):
    return {
        symbol: rows[bisect_right(times, start):bisect_right(times, moment - duration)]
        for symbol, (times, rows) in indexed.items()
    }


def compare(dataset, start, end):
    hourly = index_bars(dataset, 'hourly')
    minute = index_bars(dataset, 'minute')
    variants = [('original_fixed_order', ORIGINAL_STOCKS, False),
                ('expanded_fixed_order', STOCKS, False),
                ('expanded_ranked', STOCKS, True)]
    states = {name: dict(cash=100., positions={}, fills=[], market={}, points=[],
                         end=end.isoformat(), enabled=True, benchmark=None)
              for name, _, _ in variants}
    gaps = dict.fromkeys(states, 0)
    moment = start
    while moment < end:
        history = window(hourly, moment, moment - timedelta(days=16), timedelta(hours=1))
        marks = window(minute, moment, moment - timedelta(minutes=12), timedelta(minutes=1))
        for name, stocks, ranked in variants:
            state = states[name]
            evaluate_scan(state, moment, history, marks, stocks=stocks, ranked=ranked)
            gaps[name] += state['feed_health'] != 'healthy'
        moment += timedelta(minutes=30)
    results = {}
    for name, state in states.items():
        peak, drawdown = 100., 0.
        for point in state['points']:
            peak = max(peak, point['equity'])
            drawdown = max(drawdown, (peak - point['equity']) / peak * 100)
        last = state['points'][-1] if state['points'] else {}
        results[name] = dict(return_pct=round(equity(state) - 100, 4),
                             spy_return_pct=None if last.get('spy') is None else round(last['spy'] - 100, 4),
                             max_observed_drawdown_pct=round(drawdown, 4),
                             fills=len(state['fills']), marked_scans=len(state['points']),
                             scans_with_data_gaps=gaps[name])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bars', type=Path)
    parser.add_argument('--start', required=True, help='ISO timestamp with offset, inclusive')
    parser.add_argument('--end', required=True, help='ISO timestamp with offset, exclusive')
    args = parser.parse_args()
    start, end = time_of(args.start), time_of(args.end)
    if start.utcoffset() is None or end.utcoffset() is None or end <= start:
        parser.error('Use offset-aware timestamps and an end after start.')
    raw = args.bars.read_bytes()
    print(json.dumps(dict(data_sha256=hashlib.sha256(raw).hexdigest(),
                          start=start.isoformat(), end=end.isoformat(),
                          variants=compare(json.loads(raw), start, end)), indent=2))


if __name__ == '__main__':
    main()
