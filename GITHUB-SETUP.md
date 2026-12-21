# Run the paper trial with GitHub Actions

1. Create a **private** repository named `paper-trader` at https://github.com/new.
2. Extract the provided ZIP. Upload the extracted files and the `.github` folder to the repository root using **Add file → Upload files**. Confirm the workflow appears at `.github/workflows/paper-trial.yml`. If the folder upload omits it, use **Add file → Create new file**, enter that exact path, and paste the workflow from the ZIP.
3. Open **Settings → Secrets and variables → Actions → New repository secret**. Add `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` one at a time. Use your Alpaca paper credentials. Keep `.env` and the desktop's `state.json` on your PC.
4. Open **Actions → Paper trial → Run workflow**. Select **check** to verify the SPY data feed. Click the completed run to read its summary.
5. Select **start** to begin the new 30-day cloud trial. Select **pause** to stop fills without changing the end date or **start** again to resume. The scheduled runs use the repository's default branch.

GitHub checks the market once per hour at minute 17. Scheduled jobs can be delayed. Fills and stops use available prices at scan time, so this trial differs from the desktop bot's one-minute scans. The repository's private `state.json` holds the trade journal, and each run has a portfolio summary. The browser dashboard is for the desktop copy.

For optional fill emails, add `RESEND_API_KEY`, `EMAIL_FROM`, and `EMAIL_TO` as GitHub Actions secrets.

Use standard GitHub-hosted Linux runners and stay within the account's included Actions allowance. Check usage in **Settings → Billing and licensing**. After the trial, disable the workflow from its Actions page to stop hourly jobs.
