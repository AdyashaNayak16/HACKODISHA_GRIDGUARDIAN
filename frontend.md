# GridGuardian frontend

Plain HTML, CSS and JavaScript. No install, no build step.

## Run it on Windows with VS Code
1. Install VS Code from code.visualstudio.com.
2. Open this folder: File > Open Folder > select `gridguardian`.
3. VS Code will suggest the **Live Server** extension. Click Install (or search "Live Server" by Ritwick Dey).
4. Right-click `index.html` > **Open with Live Server**. The page opens at http://127.0.0.1:5500 and reloads every time you save.

No extension? Double-click `index.html` and it still works. Or in the VS Code terminal run `py -m http.server 5500` and open http://localhost:5500.

You need internet once for the Google Fonts. Everything else is local.

## Where things are
| File | What it holds |
| --- | --- |
| `index.html` | The structure: opening page, top bar, five pages |
| `css/style.css` | All colors and layout (colors are the variables at the top) |
| `js/data.js` | The MT_156 sample week (672 readings in kW, 15-minute steps) |
| `js/app.js` | Charts, anomaly rule (44 kW), agent run, approvals, verification, page routing, swipe |
| `js/hero.js` | The expanding-circle background on the opening page |
| `js/main.js` | Starts the app |

## Connected dashboard

Open http://127.0.0.1:8000/ after starting FastAPI (see backend/README.md). Paste the local operator key, then click Connect. Select MT_156 and interval 672 for a 96-point forecast, or Campus and interval 3 for a synthetic recommendation. Actions saves one approval or rejection per run. Agent responses are currently fixtures. Choose Sample week for a browser-only simulation.

js/config.js selects the same origin for the hosted dashboard or port 8000 for local Live Server on port 5500. js/live.js reads /api/v1/datasets, POSTs /api/v1/analyses, fetches /api/v1/analyses/{id} and timestamp-aligned readings, and sends PUT /api/v1/analyses/{id}/decision. All requests use X-Operator-Key. Analysis creation also uses Idempotency-Key.

## Use different data
Replace the numbers in `KW` in `js/data.js` (average kW every 15 minutes, first reading at 2013-03-04 00:00, Portugal local time). The forecast in `js/app.js` (`EXP`) is a placeholder until Member 3's model is connected.
