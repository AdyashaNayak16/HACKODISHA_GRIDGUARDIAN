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

## Connect the real backend
1. In `js/app.js`, set `API.base` to your backend, for example `"http://localhost:8000"`.
2. Replace the sample logic in `run()` and `decide()` with `fetch` calls (`POST /datasets/{id}/analyses`, `GET /runs/{id}`, `GET /runs/{id}/result`, `POST /runs/{id}/approvals`).
3. Ask the backend owner to allow these origins in CORS: `http://127.0.0.1:5500` and `http://localhost:5500`.

## Use different data
Replace the numbers in `KW` in `js/data.js` (average kW every 15 minutes, first reading at 2013-03-04 00:00, Portugal local time). The forecast in `js/app.js` (`EXP`) is a placeholder until Member 3's model is connected.
