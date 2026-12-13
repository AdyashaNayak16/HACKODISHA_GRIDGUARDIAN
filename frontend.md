# GridGuardian dashboard

Start FastAPI using the [backend instructions](backend/README.md). Open [My buildings](http://127.0.0.1:8000/account) on the same host as the dashboard. The app uses plain HTML, CSS and JavaScript with no frontend build step.

## Personal workspace

1. Create an account with a username and a password of at least 12 characters. Save the recovery code privately. Users who already have accounts can sign in directly.
2. Add a building and specify the meter time zone, for example `Asia/Kolkata`. Rename changes only the display name.
3. Enter a 15-minute reading in kW or upload a CSV. Preview the first and last intervals before saving. Readings must be consecutive. Enter timestamps in the meter time zone, or include a UTC offset in the CSV for clock changes.
4. Use Recent to review the last 96 readings. Use Forecast to view the next 24 hours after 1,344 readings. Predictions are withheld when validation fails. Export CSV downloads the selected page of up to 10,000 readings in UTC.
5. After 1,345 readings, choose Analyze building and press Run analysis. The default interval is the latest reading. A building uses a baseline fitted to its own data. The MT_156 model applies to its historical dataset.
6. Review Alerts and Investigation. On Actions, choose one recommendation or reject all. A saved decision is final. The dashboard records a decision only. It never controls equipment.
7. Verify shows the outcome, the comparison rule and the readings used. For a pending decision, append the missing readings, reopen the saved analysis and click Check again. Verification requires 16 later quarter-hours for a building.
8. Filter or page through saved analyses in My buildings. Use Account to change the password or sign out everywhere. Password changes revoke old sessions and replace the recovery code.

### CSV example

```csv
timestamp,kw
2026-01-01T00:00:00,42
2026-01-01T00:15:00,44
```

Use `timestamp,kwh` for energy used during each 15-minute interval. Convert cumulative counters to interval energy before upload.

## Demo modes

- Sign in and choose MT_156 for a historical forecast. Try interval 672 for a normal reading or 105782 for a spike. The chart displays 96 points and marks the one scored reading.
- Choose Campus at interval 3 to see a synthetic alert. Its verification uses simulated readings.
- Open the dashboard signed out to explore the offline sample. Inject anomaly adds a simulated event. Decisions in that mode stay in the tab. Use My buildings to sign in before accessing live datasets or saved analyses.
- VS Code Live Server on port 5500 supports the offline sample. Sign in through the FastAPI origin to use live datasets and account actions.

## Browser regression test

Run `.\\.venv\\Scripts\\python frontend-tests/run_browser.py` from the repository root with the backend dependencies, Chrome and the Node `playwright` package available. The runner uses a temporary SQLite database and a loopback port, disables remote reasoning and shuts down its test server on exit. Screenshots are saved in the ignored .venv folder.

## Files

| File | Responsibility |
| --- | --- |
| account.html, js/account.js | Personal workspace, account settings, readings and history |
| index.html, js/live.js | Dashboard, saved reports, decisions and verification |
| js/app.js, js/data.js | Charts, navigation and the offline example |
| js/config.js, js/main.js, js/hero.js | API base, startup and welcome screen |
| css/style.css, css/workspace.css | Shared visual theme and responsive layouts |
