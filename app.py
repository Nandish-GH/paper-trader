import csv
import io
import json
import math
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
if (ROOT / '.env').exists():
    for line in (ROOT / '.env').read_text().splitlines():
        key, sep, value = line.strip().partition('=')
        if sep and key and not key.startswith('#'):
            os.environ.setdefault(key, value.strip())

ORIGINAL_STOCKS = ('SPY', 'QQQ', 'NVDA', 'AAPL')
STOCKS = ('SPY', 'QQQ', 'IWM', 'DIA', 'VTI', 'NVDA', 'AAPL', 'MSFT', 'AMZN',
          'GOOGL', 'META', 'AVGO', 'JPM', 'BAC', 'V', 'MA', 'UNH', 'JNJ', 'LLY',
          'XOM', 'CVX', 'CAT', 'GE', 'WMT', 'COST', 'HD', 'PG', 'KO', 'XLU', 'XLRE')
CRYPTO = ('BTC/USD', 'ETH/USD')
NY = ZoneInfo('America/New_York')
STATE = ROOT / 'state.json'
LOCK = threading.Lock()
TOKEN = secrets.token_urlsafe(32)
SLIPPAGE = 0.001
CRYPTO_FEE = 0.0025

def now():
    return datetime.now(timezone.utc)

def time_of(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))

def history(symbol, timeframe, start):
    return histories((symbol,), timeframe, start).get(symbol, [])

def histories(symbols, timeframe, start):
    crypto = symbols[0] in CRYPTO
    endpoint = 'v1beta3/crypto/us/bars' if crypto else 'v2/stocks/bars'
    query = dict(symbols=','.join(symbols), timeframe=timeframe, start=start.isoformat(), limit=10000)
    headers = {}
    if not crypto:
        key, secret = os.getenv('ALPACA_API_KEY'), os.getenv('ALPACA_SECRET_KEY')
        if not key or not secret:
            raise ValueError('Alpaca paper data keys required for stocks')
        headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
        query.update(feed='iex', adjustment='split')
    result = {symbol: [] for symbol in symbols}
    while True:
        request = Request(f'https://data.alpaca.markets/{endpoint}?{urlencode(query)}',
                          headers=headers)
        with urlopen(request, timeout=8) as response:
            page = json.load(response)
        for symbol, bars in (page.get('bars') or {}).items():
            result[symbol].extend(bars)
        token = page.get('next_page_token')
        if not token:
            return result
        query['page_token'] = token

def ema(values, period):
    result = values[0]
    for price in values[1:]:
        result += 2 / (period + 1) * (price - result)
    return result

def rsi(values):
    changes = [right - left for left, right in zip(values, values[1:])]
    gain = sum(max(change, 0) for change in changes[:14]) / 14
    loss = sum(max(-change, 0) for change in changes[:14]) / 14
    for change in changes[14:]:
        gain = (13 * gain + max(change, 0)) / 14
        loss = (13 * loss + max(-change, 0)) / 14
    return 100 * gain / (gain + loss) if gain + loss else 50

def load():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return dict(cash=100., positions={}, fills=[], market={}, points=[], enabled=False,
                started=None, end=None, benchmark=None, scan=None, email='Awaiting first alert', errors={})

def save(state):
    temporary = STATE.with_suffix('.tmp')
    temporary.write_text(json.dumps(state, allow_nan=False))
    temporary.replace(STATE)

def equity(state):
    return state['cash'] + sum(p['qty'] * state['market'][s]['price']
                               for s, p in state['positions'].items())

def email(fills):
    key, sender, recipient = (os.getenv(name) for name in ('RESEND_API_KEY', 'EMAIL_FROM', 'EMAIL_TO'))
    if not all((key, sender, recipient)):
        return 'Email setup required'
    lines = ['Paper trading only. All fills are simulated.', '']
    for fill in fills:
        lines.append(f"{fill['side']} {fill['symbol']} • ${fill['amount']:.2f} • "
                     f"Fill ${fill['price']:.2f} • {fill['reason']}")
        if fill['side'] == 'BUY':
            lines.append(f"Target ${fill['price'] * 1.06:.2f} • Stop trigger ${fill['price'] * .97:.2f}")
        lines.append(fill['time'])
    payload = {"from": sender, "to": [recipient], "subject": "Paper trading activity",
               "text": "\n".join(lines)}
    req = Request('https://api.resend.com/emails', json.dumps(payload).encode(),
                  {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
    try:
        with urlopen(req, timeout=8):
            return 'Accepted by email provider'
    except OSError:
        return 'Delivery request failed'

def analyze(hourly, minute, moment):
    closed = [bar for bar in hourly if time_of(bar['t']) + timedelta(hours=1) <= moment]
    prices = [float(bar['c']) for bar in closed]
    if len(prices) < 30 or any(not math.isfinite(p) or p <= 0 for p in prices):
        raise ValueError('Insufficient valid history')
    minute = [b for b in minute if time_of(b['t']) + timedelta(minutes=1) <= moment]
    if not minute:
        raise ValueError('No recent completed minute bar')
    current = minute[-1]
    price = float(current['c'])
    if not math.isfinite(price) or price <= 0:
        raise ValueError('Invalid price')
    trend, momentum = ema(prices, 20), rsi(prices)
    bullish = prices[-1] > trend and 50 <= momentum <= 65
    fresh_signal = moment - time_of(closed[-1]['t']) <= timedelta(hours=2, minutes=15)
    returns = [right / left - 1 for left, right in zip(prices[-21:-1], prices[-20:])]
    volatility = math.sqrt(sum(value ** 2 for value in returns) / len(returns))
    score = (prices[-1] / trend - 1) / max(volatility, .002)
    score += (momentum - 50) / 30
    return dict(score=score, price=price, timestamp=current['t'], bar=closed[-1]['t'],
                ema=trend, rsi=momentum, signal='Bullish' if bullish else 'Neutral',
                actionable=bullish and fresh_signal)

def record(state, symbol, side, price, amount, reason, moment):
    fill = dict(symbol=symbol, side=side, price=price, amount=amount,
                reason=reason, time=moment.isoformat())
    state['fills'].append(fill)
    return fill

def scan(state):
    moment = now()
    if state['end'] and moment >= time_of(state['end']):
        state['enabled'] = False
        return
    hourly, minute, errors = {}, {}, {}
    for group in ([STOCKS, CRYPTO] if stock_session(moment) else [CRYPTO]):
        try:
            hourly.update(histories(group, '1Hour', moment - timedelta(days=16)))
            minute.update(histories(group, '1Min', moment - timedelta(minutes=12)))
        except (OSError, ValueError, KeyError) as error:
            errors.update(dict.fromkeys(group, str(error)[:160]))
    new = evaluate_scan(state, moment, hourly, minute, errors)
    save(state)
    if new:
        state['email'] = email(new)

def stock_session(moment):
    local = moment.astimezone(NY)
    return local.weekday() < 5 and (9, 31) <= (local.hour, local.minute) < (16, 0)

def evaluate_scan(state, moment, hourly, minute, errors=None, *, stocks=STOCKS, ranked=True):
    """Apply one paper scan to the supplied state and bars without network or file I/O."""
    if state['end'] and moment >= time_of(state['end']):
        state['enabled'] = False
        return []
    state['scan'] = moment.isoformat()
    state['errors'] = dict(errors or {})
    local = moment.astimezone(NY)
    regular_hours = stock_session(moment)
    new, candidates = [], []
    fresh = 0
    state['ranked_candidates'] = []
    if state['enabled'] and ranked:
        state.setdefault('ranked_entries_since', moment.isoformat())
    for symbol in (*stocks, *CRYPTO):
        crypto = symbol in CRYPTO
        if not crypto and not regular_hours:
            state['errors'][symbol] = 'Outside regular US market hours'
            continue
        if symbol in state['errors']:
            continue
        try:
            quote = analyze(hourly[symbol], minute[symbol], moment)
        except (OSError, ValueError, KeyError) as err:
            state['errors'][symbol] = str(err)[:160]
            continue
        if not crypto:
            bar_local = time_of(quote['timestamp']).astimezone(NY)
            if (bar_local.hour, bar_local.minute) < (9, 30):
                state['errors'][symbol] = 'Waiting for first regular-session bar'
                continue
        if moment - time_of(quote['timestamp']) > timedelta(minutes=6):
            state['errors'][symbol] = 'Waiting for fresh market data'
            continue
        state['market'][symbol] = quote
        fresh += 1
        if not state['enabled']:
            continue
        price = quote['price']
        if symbol == 'SPY' and state['benchmark'] is None:
            state['benchmark'] = price
        position = state['positions'].get(symbol)
        fee = CRYPTO_FEE if crypto else 0
        if position:
            target, stop = position['entry'] * 1.06, position['entry'] * .97
            if not crypto and position['date'] == local.date().isoformat():
                continue
            if price >= target or price <= stop:
                fill_price = price * (1 - SLIPPAGE)
                proceeds = fill_price * position['qty'] * (1 - fee)
                state['cash'] += proceeds
                del state['positions'][symbol]
                new.append(record(state, symbol, 'SELL', fill_price, proceeds,
                                  'Take-profit trigger' if price >= target else 'Stop-loss trigger', moment))
            continue
        last_fill = next((row for row in reversed(state['fills']) if row['symbol'] == symbol), None)
        if last_fill and time_of(last_fill['time']) >= time_of(quote['bar']):
            continue
        if quote['actionable']:
            score = quote['score'] - (CRYPTO_FEE * 2 * 100 if crypto else 0)
            candidates.append((score, symbol, quote))
    if ranked:
        candidates.sort(key=lambda item: (-item[0], item[1]))
    for score, symbol, quote in candidates:
        candidate = dict(symbol=symbol, score=round(score, 3), decision='Position limit')
        state['ranked_candidates'].append(candidate)
        price = quote['price']
        fee = CRYPTO_FEE if symbol in CRYPTO else 0
        if len(state['positions']) < 4:
            candidate['decision'] = 'Insufficient budget'
            budget = math.floor(min(10, equity(state) * .1, state['cash']) * 100) / 100
            if budget >= 1:
                candidate['decision'] = 'Bought'
                fill_price = price * (1 + SLIPPAGE)
                state['cash'] -= budget
                state['positions'][symbol] = dict(qty=budget / (fill_price * (1 + fee)),
                                                  entry=fill_price, date=local.date().isoformat())
                new.append(record(state, symbol, 'BUY', fill_price, budget,
                                  f"Hourly close above EMA20. RSI14 {quote['rsi']:.1f}.", moment))
    if fresh:
        state['last_data_refresh'] = moment.isoformat()
    expected = len(CRYPTO) + (len(stocks) if regular_hours else 0)
    state['feed_health'] = 'healthy' if fresh == expected else 'degraded' if fresh else 'unavailable'
    if state['enabled'] and fresh:
        benchmark = state['benchmark']
        state['points'].append(dict(time=moment.isoformat(), equity=round(equity(state), 4),
                                    spy=round(100 * state['market']['SPY']['price'] / benchmark, 4)
                                    if benchmark else None))
    return new

def worker():
    while not threading.Event().wait(60):
        if LOCK.acquire(blocking=False):
            try:
                state = load()
                if state['enabled']:
                    scan(state)
                    save(state)
            except Exception:
                import traceback
                traceback.print_exc()
            finally:
                LOCK.release()

class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self.reply(200, (ROOT / 'index.html').read_bytes(), 'text/html; charset=utf-8')
            return
        if self.path == '/api/state':
            state = load()
            state.update(equity=equity(state), token=TOKEN,
                         stock_setup=bool(os.getenv('ALPACA_API_KEY') and os.getenv('ALPACA_SECRET_KEY')),
                         email_setup=all(os.getenv(k) for k in ('RESEND_API_KEY','EMAIL_FROM','EMAIL_TO')))
            self.reply(200, json.dumps(state).encode())
            return
        if self.path == '/journal.csv':
            out = io.StringIO()
            writer = csv.DictWriter(out, fieldnames=['time','side','symbol','price','amount','reason'])
            writer.writeheader()
            writer.writerows(load()['fills'])
            self.reply(200, out.getvalue().encode(), 'text/csv; charset=utf-8')
            return
        self.reply(404, b'{}')

    def do_POST(self):
        if self.headers.get('X-Dashboard-Token') != TOKEN:
            self.reply(403, b'{}')
            return
        if not LOCK.acquire(blocking=False):
            self.reply(409, b'{"error":"A scan is already running. Try again shortly."}')
            return
        try:
            state = load()
            moment = now()
            if self.path == '/api/start':
                if not (os.getenv('ALPACA_API_KEY') and os.getenv('ALPACA_SECRET_KEY')):
                    self.reply(400, b'{"error":"Add Alpaca paper API keys before starting the trial."}')
                    return
                if state['end'] and moment >= time_of(state['end']):
                    self.reply(400, b'{"error":"The 30-day trial is complete."}')
                    return
                state['started'] = state['started'] or moment.isoformat()
                state['end'] = state['end'] or (moment + timedelta(days=30)).isoformat()
                state['enabled'] = True
            elif self.path == '/api/pause':
                state['enabled'] = False
            elif self.path == '/api/scan':
                scan(state)
            else:
                self.reply(404, b'{}')
                return
            save(state)
            self.reply(200, b'{}')
        finally:
            LOCK.release()

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=3000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    threading.Thread(target=worker, daemon=True).start()
    server.serve_forever()
