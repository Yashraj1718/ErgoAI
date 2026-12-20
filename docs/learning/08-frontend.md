# Feature 8 — The web app (React + Vite)

## 1. Why

The single dashboard page becomes the whole product: sign-in, setups,
calibration and live monitoring in the browser, analytics, comparison and the
assistant. It has to keep video on the device, feel calm while you work, and
stay readable at a glance from across a desk.

## 2. Architecture and data flow

```
main.jsx ─ BrowserRouter ─ AuthProvider (who am I? GET /auth/me)
   └─ App.jsx routes
        /login, /register            (RedirectIfSignedIn)
        RequireAuth ─ AppShell (rail nav / bottom tabs on phones)
           /            OverviewPage  ─ AnalyticsPanel + TipCard
           /monitor     MonitorPage   ─ camera → PostureEngine → posture/*.js → LevelVial ×3
           /setups      SetupsPage, /setups/:id SetupDetailPage (history, restore)
           /compare     ComparePage   ─ SetupRateChart, TrendChart, tables
           /assistant   AssistantPage ─ conversations + chat
           /settings    SettingsPage

All HTTP goes through api/client.js → /api/v1 (same origin; Vite proxies to FastAPI).
```

**Monitoring loop.**

```
<video> (camera stream, local) ──► PostureEngine.tick() ~15 fps
   MediaPipe detectForVideo → landmarks → extractPostureFeatures (feature 1)
   → checkViolations(features, baseline) → PostureMonitor.update(…, seconds)
   → React state → LevelVial ×3 + PlumbOverlay
   alert fired → POST /sessions/{id}/events {three deviations}
   every 60 s  → POST /sessions/{id}/heartbeat {active_seconds}
```

## 3. Files

| File | Purpose |
| --- | --- |
| `src/api/client.js` | `api()` wrapper: same-origin fetch, JSON, uniform `ApiError`, 401 → sign-in; endpoint functions per feature |
| `src/auth/AuthProvider.jsx`, `RequireAuth.jsx` | Session state via React context; route guards |
| `src/lib/useApi.js` | Load data with loading/error/reload; ignores stale responses |
| `src/lib/format.js` | Numbers, degrees, dates, bucket labels, issue names, series colours |
| `src/posture/landmarker.js` | Loads MediaPipe from `/mediapipe/` (self-hosted), GPU with CPU fallback |
| `src/posture/camera.js` | `getUserMedia` with plain-language errors |
| `src/posture/engine.js` | Frame loop (`requestVideoFrameCallback`), ~15 fps cap, event payload helper |
| `src/pages/MonitorPage.jsx` | Calibrate, monitor, heartbeats, background-tab handling, pop-out window |
| `src/components/LevelVial.jsx` | The spirit-level instrument (SVG) |
| `src/components/PlumbOverlay.jsx` | Shoulder, ear and neck lines plus a plumb line over the preview |
| `src/components/charts.jsx` | Recharts views, each with "View as table" |
| `src/styles/*.css` | Tokens (palette, type, spacing), base, components, pages |
| `scripts/copy-mediapipe.mjs` | `postinstall`: copies the WASM runtime and the model into `public/mediapipe/` |
| `vite.config.js` | `/api` proxy; CSP and security headers for `npm run preview` |

## 4. Key ideas

**One origin.** The browser only talks to `localhost:5173`; Vite forwards
`/api` to FastAPI. The cookie stays first-party, there is no CORS to configure,
and the CSP can say `connect-src 'self'`.

**The privacy boundary in code.** Frames go from `<video>` into MediaPipe in
the same tab. The overlay canvas is never read back (no `toDataURL`). The
model and WASM come from the app's own origin. The production CSP stops any
script from sending data to another origin.

**Refs vs state in the monitor.** Things that change every frame or must not
cause re-renders (the stream, the engine, the session, the monitor) live in
`useRef`. Only what the user sees (the vial values) goes into `useState`.
`onResultRef.current` is replaced on every render, so the engine's callback
always sees fresh props without restarting the engine.

**Background tabs.** Browsers stop rendering video in hidden tabs, so the loop
stops. The page shows "Paused", stops counting active time, and ends the
session after 5 minutes. **Pop out** opens a Document Picture-in-Picture window
(Chrome/Edge). The stage is rendered into it with `createPortal`, the
`<video>` re-attaches there, and monitoring continues while you work elsewhere.
Verify this on your own machine: it depends on browser behaviour.

**Active time is only time in view.** Seconds are added only between
consecutive frames that found you, capped at 1 s per gap. That is what makes
"alerts per monitored hour" honest.

**Forms.** Validation shows on blur (not while you type), clears as soon as you
edit, and server field errors map onto the same fields. Every input has a
visible label.

**Charts.** One y-axis per chart, no dual axes. Colour follows the entity (an
issue or a setup keeps its colour). The categorical palette was run through
the colour-blindness validator, and every chart has a table view because four
light-mode colours are under 3:1 contrast.

**Design.** The spirit level is the one bold element (three vials whose bubbles
move with your posture). Everything else is quiet: one typeface (Atkinson
Hyperlegible Next, built for legibility), a cool plaster background, and colour
reserved for state (teal aligned, amber drifting, red alert).

## 5. API usage examples

```js
await setupsApi.calibrate(7, { shoulder_tilt: 0.53, head_tilt: -1.97, neck_inclination: -0.35, sample_count: 148 });
const s = await monitoringApi.start(7);         // { session_id, calibration, heartbeat_interval_seconds }
await monitoringApi.event(s.session_id, { shoulder_deviation: 0, head_deviation: 0, neck_deviation: 17.6 });
await monitoringApi.end(s.session_id, 1912, { keepalive: true });  // survives tab close
```

`keepalive: true` lets the "end session" request finish even while the page
is unloading.

## 6. Security

- No tokens in JS: the session cookie is `httpOnly`.
- No `dangerouslySetInnerHTML`; assistant answers render as text, so injected
  HTML can't run.
- CSP: `default-src 'self'; connect-src 'self'; script-src 'self' 'wasm-unsafe-eval'; frame-ancestors 'none'`.
- `Permissions-Policy: camera=(self)`: embedded third-party frames can't use the camera.
- The frontend's checks are for user experience only; the server re-validates everything.

## 7. Alternatives

| Option | Trade-off |
| --- | --- |
| Next.js | Server rendering isn't needed for a signed-in tool; Vite keeps the existing stack |
| Redux / Zustand | Global state here is one user object, so React context is enough |
| TanStack Query | Caching, retries and dedupe; a good upgrade later. The 30-line `useApi` hook teaches the basics first |
| Web Worker + OffscreenCanvas for detection | Keeps the main thread free and may survive background tabs better; more complex. The next step if CPU becomes a problem |
| CSS framework (Tailwind) | Fast to build; plain CSS with tokens keeps the design system visible and small |

## 8. Interview questions

**Q: `useRef` vs `useState`?** State changes re-render; refs hold mutable
values across renders without re-rendering. Use refs for timers, streams,
engines and per-frame counters.

**Q: How do you avoid stale closures in callbacks?** Keep the latest callback
in a ref updated on every render, or list the dependencies correctly in
`useCallback`/`useEffect`.

**Q: How does auth state work in an SPA with httpOnly cookies?** The app can't
read the cookie, so on load it calls `/me`. A 401 anywhere means signed out.

**Q: What does a Content-Security-Policy do?** It tells the browser which
sources may load scripts, styles, images and connections; injected code that
violates it is blocked.

**Q: How did you make charts accessible?** Colour-blind-safe palette checked by
a script, legends or axis labels (never colour alone), tooltips, and a table
view for every chart.

**Q: Why cap detection at 15 fps?** The alert rule is time-based (10 s), so 15
samples a second is plenty. Halving the work cuts CPU and battery use without
changing results.
