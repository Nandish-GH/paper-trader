# Run the paper trial with GitHub Actions

1. Create a **private** repository named `paper-trader` at https://github.com/new.
2. Extract the provided ZIP. Upload the extracted files and the `.github` folder to the repository root using **Add file → Upload files**. Confirm the workflow appears at `.github/workflows/paper-trial.yml`. If the folder upload omits it, use **Add file → Create new file**, enter that exact path, and paste the workflow from the ZIP.
3. Open **Settings → Secrets and variables → Actions → New repository secret**. Add `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` one at a time. Use your Alpaca paper credentials. Keep `.env` and the desktop's `state.json` on your PC.
4. Open **Actions → Paper trial → Run workflow**. Select **check** to verify the SPY data feed. Click the completed run to read its summary.
5. Select **start** to begin the new 30-day cloud trial. Select **pause** to stop fills without changing the end date or **start** again to resume. The scheduled runs use the repository's default branch.

GitHub checks the market once per hour at minute 17. Scheduled jobs can be delayed. Fills and stops use available prices at scan time, so this trial differs from the desktop bot's one-minute scans. The repository's private `state.json` holds the trade journal, and each run has a portfolio summary. The browser dashboard is for the desktop copy.

For optional fill emails, add `RESEND_API_KEY`, `EMAIL_FROM`, and `EMAIL_TO` as GitHub Actions secrets.

Use standard GitHub-hosted Linux runners and stay within the account's included Actions allowance. Check usage in **Settings → Billing and licensing**. After the trial, disable the workflow from its Actions page to stop hourly jobs.

## Optional public performance dashboard

Create a separate public repository initialized with a README. Set its **Settings → Pages** source to **Deploy from a branch**, using the default branch and root folder. In the private bot repository, add an Actions variable named `PAGES_REPOSITORY` with the public repository's `owner/name`. Add an Actions secret named `PAGES_PUBLISH_TOKEN` using a fine-grained GitHub token scoped to that public repository with **Contents: Read and write**. Keep the scheduler token separate.

After the next successful scan, check its **Publish public dashboard snapshot** step and the public repository's Pages deployment. Only the static page and an allowlisted aggregate summary are published. The private trading state is saved first. Drawdown uses the observed scan marks, and the benchmark may retain its last mark outside US market hours.

## Historical replay

Supply an offline JSON file with two objects, `hourly` and `minute`, each mapping symbols to arrays of Alpaca-style bars with `t` (ISO timestamp with offset) and `c` (close). Include 16 days of hourly warm-up history and minute bars over the replay window. The replay uses completed bars, the same simulated fills and costs as the cloud bot, and the regular-session time gate.

```sh
python3 replay.py bars.json --start 2026-10-01T14:00:00Z --end 2026-11-01T00:00:00Z
```

Choose the opening timeslot to match your real scan cadence. The three variants compare watchlist size and ranking with shared execution rules. Their results include data gap counts and a checksum of the exact input. Run the same command on a later, untouched period before drawing conclusions. Replay reads only the file you give it and never writes the running trial state.
