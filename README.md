# Market Trial

A Python 3.11+ dashboard and paper execution engine with a $100 starting balance. It reads current Alpaca market data for SPY, QQQ, NVDA, AAPL, BTC/USD and ETH/USD. All fills and balances are simulated locally. No broker orders or deposits are required.

## Setup

1. Create Alpaca **paper** API keys in the paper dashboard at https://app.alpaca.markets/. Copy `.env.example` to `.env` and set `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` there. Use private environment settings or a private file, and keep keys out of chat and Git. Stocks use Alpaca's IEX feed, which covers one exchange. Crypto bars use Alpaca's public crypto endpoint.
2. For email, create a Resend sending key and verify a sender domain. Set `RESEND_API_KEY`, `EMAIL_FROM`, and `EMAIL_TO`. For the Resend sandbox sender, use your verified account address as the recipient. Alerts are sent for simulated buys and sells.
3. Run `python3 app.py` for local use. On private authenticated cloud hosting run `python3 app.py --host 0.0.0.0 --port 3000`. Keep outbound HTTPS enabled and mount persistent storage for the project and `state.json`. Run one instance with one worker. Restart after changing credentials. The dashboard relies on hosting access controls and should not be exposed on the public internet.
4. Select **Scan now** to inspect the feed and **Start 30-day trial** to enable one-minute scans. Close the website whenever you like. Pausing suspends simulated execution while the calendar continues. At day 30 the bot stops opening or closing positions and retains the last marks and trade history.

## Trial design

The baseline is a fixed, rules-based strategy. A bullish signal requires the most recent completed hourly candle to close above its 20-period EMA with Wilder RSI(14) between 50 and 65. It predicts upward momentum without assigning a probability. Buys require a recent hourly signal and a fresh completed one-minute price. The model allocates up to the smaller of $10, 10% of equity, and remaining cash per trade, with four positions maximum. It checks +6% and −3% exits at each scan, with no same-session stock exits. Orders are simulated at observed bar prices plus 10 basis points per side and an illustrative crypto fee of 25 basis points per side. Gaps can produce larger losses than the trigger implies.

The SPY benchmark starts at the first fresh SPY price during the trial and uses price return before dividends and costs. Portfolio value uses the latest available marks, which can be stale overnight or during a feed outage. Stock scans use regular US session hours with a freshness check. Crypto scans run around the clock. The model does not ingest news and does not estimate a 1.5% crypto move. The CSV contains every simulated fill.

## Month-long cloud hosting

The Codex Cloud preview is for setup and testing. If the Cloud environment sleeps, scans pause until wake. For continuous operation, run the same command on an always-on private VPS or container host with a persistent volume and a process supervisor. The browser can be offline. The bot needs outbound internet for current market prices and email.
