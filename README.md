# ErgoAI — Posture Intelligence Platform

A multi-user web app that watches your sitting posture through your webcam,
**entirely inside your browser**, and shows how each of your workstation
setups is working for you.

- Several workstation setups per user, each with its own calibration.
- Recalibrating adds a new version; old versions are kept and can be restored.
- Live monitoring with the original rules: head tilt, uneven shoulders and
  forward neck, compared with your baseline, alerting after 10 seconds.
- Analytics across all setups or per setup, plus side-by-side comparison, all
  as **alerts per monitored hour** in your own time zone.
- Gemini writes short weekly tips and answers questions about your history.
- **Privacy:** video frames never leave the browser. The server receives only
  averaged angles, alert deviations and monitored seconds. Gemini receives
  only aggregate counts and your typed questions.

```
browser: camera → MediaPipe (WASM) → posture rules (JS)  ──JSON──►  FastAPI ──► MySQL
                                                                         └──► Gemini (aggregates only)
```

## Repository layout

| Path | What it is |
| --- | --- |
| `dashboard/` | React + Vite web app (`src/posture/` holds the JavaScript posture logic) |
| `backend/` | FastAPI API (`app/`), SQL migrations, tests |
| `reference/` | The original Python OpenCV detector, unchanged; it is the oracle for the JavaScript port |
| `shared/fixtures/posture.json` | Expected outputs generated from the Python code |
| `models/pose_landmarker_lite.task` | MediaPipe pose model (copied into the web app on install) |
| `docs/learning/` | One explanation per feature: architecture, code, SQL, security, interview questions |

## Prerequisites

- Python 3.12+
- Node.js 20+
- MySQL 8.0.16+ (8.4 LTS recommended)
- A webcam and a current Chrome, Edge or Firefox
- Optional: a Gemini API key from <https://aistudio.google.com/apikey>

## 1. Database

In the MySQL shell, as an admin user:

```sql
CREATE DATABASE ergoai CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'ergoai'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON ergoai.* TO 'ergoai'@'localhost';
-- only needed to run the API tests (they drop and recreate this database):
CREATE DATABASE ergoai_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON ergoai_test.* TO 'ergoai'@'localhost';
```

## 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env  — then fill in the values
python -m scripts.migrate         # creates the tables
uvicorn app.main:app --reload     # http://127.0.0.1:8000/api/v1/health
```

In development, interactive API docs are at <http://127.0.0.1:8000/api/v1/docs>.
Leave `GEMINI_API_KEY` empty to run without AI: tips fall back to general
advice and the assistant says it isn't configured.

## 3. Web app

```bash
cd dashboard
npm install          # also copies MediaPipe's runtime and the model into public/mediapipe/
npm run dev          # http://localhost:5173
```

Optional font: download **Atkinson Hyperlegible Next** (variable `.woff2`,
free from the Braille Institute or Google Fonts) and save it as
`dashboard/public/fonts/AtkinsonHyperlegibleNext-Variable.woff2`. Without it,
the app uses your system font.

## 4. Try it

1. Create an account, then add a setup (e.g. "Home office").
2. Open **Monitor**, choose the setup, select **Calibrate** and sit normally for 5 seconds.
3. Select **Start monitoring**. Lean forward for more than 10 seconds to see an alert.
4. Use **Pop out** (Chrome/Edge) to keep monitoring while you work in other tabs.
5. Check **Overview**, **Setups → your setup**, **Compare** and **Assistant**.

## Tests

```bash
cd dashboard && npm test                     # JS posture logic vs Python fixtures (112 tests)
cd backend && python -m pytest               # static + analytics tests; API tests need MySQL
python -m pytest reference                   # (from the repo root) fixtures are up to date
python reference/make_fixtures.py            # regenerate fixtures after changing the Python rules
```

The API tests use `TEST_DB_NAME` (default `ergoai_test`), refuse to run
against a database whose name doesn't end in `_test`, and are skipped with a
message if MySQL isn't reachable.

## Production notes

- Set `APP_ENV=production`. Cookies become `Secure`, so serve over HTTPS.
- Build the web app (`npm run build`) and serve `dashboard/dist` and the API
  from **one origin**, for example with Caddy:

  ```
  ergoai.example.com {
    handle /api/* {
      reverse_proxy 127.0.0.1:8000
    }
    handle {
      root * /srv/ergoai/dist
      try_files {path} /index.html
      file_server
      header Content-Security-Policy "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self'; img-src 'self' blob: data:; media-src 'self' blob: mediastream:; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
      header Permissions-Policy "camera=(self), microphone=(), geolocation=()"
    }
  }
  ```

- Run uvicorn with `--proxy-headers --forwarded-allow-ips 127.0.0.1` so rate
  limits see real client IPs. Rate limits are in memory, so with more than one
  API process, move them to Redis.
- `npm run preview` serves the production build with the same CSP locally, a
  good way to check for CSP errors in the browser console.

## The original detector

`pip install -r reference/requirements.txt`, then `python reference/main.py`
(run from the repo root) still opens the original OpenCV window. It is kept as the reference implementation for tests; the web
app replaces it for normal use.
