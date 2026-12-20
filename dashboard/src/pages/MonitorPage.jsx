/**
 * Monitor: choose a setup, calibrate it, then watch posture live.
 *
 * Everything visual stays on this device: the camera stream goes to a
 * <video> element and into MediaPipe in this tab. The API receives only the
 * averaged baseline (calibration), the three deviations when an alert fires,
 * and a count of active seconds every minute.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useSearchParams } from "react-router";
import { monitoringApi, setupsApi } from "../api/client.js";
import { Icon } from "../components/Icon.jsx";
import { LevelVial } from "../components/LevelVial.jsx";
import { PlumbOverlay } from "../components/PlumbOverlay.jsx";
import { EmptyState, ErrorNote, SkeletonBlock } from "../components/ui.jsx";
import { CALIBRATION_SECONDS, CalibrationCollector } from "../posture/calibration.js";
import { closeCamera, openCamera } from "../posture/camera.js";
import { PostureEngine, deviationsFrom, eventPayload } from "../posture/engine.js";
import { DEFAULT_PERSISTENCE_SECONDS, PostureMonitor } from "../posture/postureMonitor.js";
import { THRESHOLDS, checkViolations, hasViolations } from "../posture/postureRules.js";
import { useApi } from "../lib/useApi.js";

const BACKGROUND_LIMIT_MS = 5 * 60 * 1000;
const MEASUREMENTS = [
  { key: "shoulder_tilt", label: "Shoulders" },
  { key: "head_tilt", label: "Head tilt" },
  { key: "neck_inclination", label: "Neck lean" },
];
const EMPTY_LIVE = { landmarks: null, deviations: null, violations: {}, progress: 0, alertActive: false, inView: false };
const pipSupported = typeof window !== "undefined" && "documentPictureInPicture" in window;

function statusFor(phase, live, paused, countdown) {
  if (paused) return { tone: "paused", text: "Paused while this tab is in the background" };
  if (phase === "calibrating") {
    return live.inView
      ? { tone: "calibrating", text: `Sit as you normally do. Calibrating, ${countdown} s left` }
      : { tone: "idle", text: "Face the camera so your head and both shoulders are in view" };
  }
  if (phase !== "monitoring") return null;
  if (!live.inView) return { tone: "idle", text: "Move so your head and both shoulders are in view" };
  if (live.alertActive) return { tone: "alert", text: "Fix your posture or take a short break" };
  if (hasViolations(live.violations)) return { tone: "drifting", text: "Drifting out of alignment" };
  return { tone: "aligned", text: "Aligned" };
}

export function MonitorStage({ attachVideo, live, phase, paused, countdown, compact }) {
  const status = statusFor(phase, live, paused, countdown);
  const secondsBad = Math.floor(live.progress * DEFAULT_PERSISTENCE_SECONDS);
  return (
    <div className={`stage${compact ? " stage-compact" : ""}`}>
      <div className={`viewport${status ? ` viewport-${status.tone}` : ""}`}>
        <video ref={attachVideo} className="camera" autoPlay muted playsInline aria-label="Your camera preview" />
        <PlumbOverlay landmarks={live.landmarks} alert={live.alertActive} />
        {status && (
          <p className={`status status-${status.tone}`}>
            {status.tone === "alert" && <Icon name="alert" size={18} />}
            <span>{status.text}</span>
            {status.tone === "drifting" && <span className="num status-count">{secondsBad} of 10 s</span>}
          </p>
        )}
      </div>
      {(phase === "monitoring" || phase === "calibrating") && (
        <div className="instruments" aria-label="Alignment">
          {MEASUREMENTS.map((m) => {
            const violated = m.key in live.violations;
            const state = !live.inView || phase === "calibrating"
              ? (live.inView ? "aligned" : "idle")
              : violated ? (live.alertActive ? "alert" : "drifting") : "aligned";
            return (
              <LevelVial
                key={m.key}
                label={m.label}
                threshold={THRESHOLDS[m.key]}
                deviation={live.deviations?.[m.key] ?? null}
                state={state}
                progress={violated ? live.progress : 0}
                compact={compact}
              />
            );
          })}
        </div>
      )}
      {/* Announce state changes only - not every frame. */}
      <p className="visually-hidden" aria-live="polite">{status?.tone === "drifting" ? "" : status?.text}</p>
    </div>
  );
}

export function MonitorPage() {
  const [params, setParams] = useSearchParams();
  const setups = useApi(() => setupsApi.list(), []);
  const [setupId, setSetupId] = useState(() => Number(params.get("setup")) || null);
  const [phase, setPhase] = useState("idle"); // idle | loading | calibrating | calibrated | monitoring
  const [message, setMessage] = useState(null); // { tone: "error" | "ok", text }
  const [live, setLive] = useState(EMPTY_LIVE);
  const [countdown, setCountdown] = useState(CALIBRATION_SECONDS);
  const [paused, setPaused] = useState(false);
  const [alerts, setAlerts] = useState(0);
  const [pipWindow, setPipWindow] = useState(null);
  const [notifications, setNotifications] = useState(
    () => (typeof Notification === "undefined" ? "unsupported" : Notification.permission),
  );

  const streamRef = useRef(null);
  const videoRef = useRef(null);
  const engineRef = useRef(null);
  const modeRef = useRef("idle"); // what each video frame is used for
  const collectorRef = useRef(null);
  const calibrationEndRef = useRef(0);
  const sessionRef = useRef(null);
  const monitorRef = useRef(null);
  const heartbeatRef = useRef(null);
  const hiddenTimerRef = useRef(null);
  const pipRef = useRef(null);
  const onResultRef = useRef(() => {});
  const stopRef = useRef(() => {});
  const calibrateWanted = params.get("calibrate") === "1";

  const active = setups.data?.filter((s) => !s.archived) ?? [];
  const selected = active.find((s) => s.id === setupId) ?? null;

  // Default to the most recently monitored setup.
  useEffect(() => {
    if (!setups.data || selected) return;
    const sorted = [...active].sort((a, b) => (b.last_monitored_at ?? "").localeCompare(a.last_monitored_at ?? ""));
    if (sorted[0]) setSetupId(sorted[0].id);
  }, [setups.data]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- camera + engine --------------------------------------------------------

  const attachVideo = useCallback((element) => {
    videoRef.current = element;
    if (element && streamRef.current) {
      element.srcObject = streamRef.current;
      element.play().catch(() => {});
    }
    engineRef.current?.setVideo(element);
  }, []);

  const ensureCamera = async () => {
    if (!streamRef.current) {
      streamRef.current = await openCamera();
      attachVideo(videoRef.current);
    }
    if (!engineRef.current) {
      const engine = new PostureEngine((result) => onResultRef.current(result));
      await engine.load();
      engine.setVideo(videoRef.current);
      engine.start();
      engineRef.current = engine;
    }
  };

  const releaseCamera = () => {
    engineRef.current?.stop();
    engineRef.current = null;
    closeCamera(streamRef.current);
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    pipRef.current?.close();
    setLive(EMPTY_LIVE);
  };

  // --- per-frame handling ----------------------------------------------------

  onResultRef.current = ({ landmarks, features, now }) => {
    const mode = modeRef.current;
    if (mode === "calibrate") {
      collectorRef.current.add(features);
      const remaining = Math.max(0, Math.ceil((calibrationEndRef.current - now) / 1000));
      setCountdown(remaining);
      setLive({ ...EMPTY_LIVE, landmarks, inView: Boolean(features) });
      if (now >= calibrationEndRef.current) {
        modeRef.current = "idle";
        finishCalibration();
      }
      return;
    }

    if (mode === "monitor") {
      const session = sessionRef.current;
      const monitor = monitorRef.current;
      const seconds = now / 1000;
      let deviations = null;
      let violations = {};
      if (features) {
        if (session.lastSeenAt != null) session.activeSeconds += Math.min(1, seconds - session.lastSeenAt);
        session.lastSeenAt = seconds;
        deviations = deviationsFrom(features, session.baseline);
        violations = checkViolations(features, session.baseline);
        if (monitor.update(violations, seconds)) recordAlert(violations);
      } else {
        session.lastSeenAt = null; // gaps (out of frame, paused tab) don't count as monitored time
      }
      const since = monitor.badPostureSince;
      const progress = since == null ? 0 : Math.min(1, (seconds - since) / DEFAULT_PERSISTENCE_SECONDS);
      setLive({ landmarks, deviations, violations, progress, alertActive: monitor.alertActive, inView: Boolean(features) });
      return;
    }

    setLive({ ...EMPTY_LIVE, landmarks, inView: Boolean(features) });
  };

  // --- calibration -------------------------------------------------------------

  const startCalibration = async () => {
    if (!selected) return;
    setMessage(null);
    setPhase("loading");
    try {
      await ensureCamera();
    } catch (error) {
      setPhase("idle");
      setMessage({ tone: "error", text: error.message });
      return;
    }
    collectorRef.current = new CalibrationCollector();
    calibrationEndRef.current = performance.now() + CALIBRATION_SECONDS * 1000;
    setCountdown(CALIBRATION_SECONDS);
    modeRef.current = "calibrate";
    setPhase("calibrating");
  };

  const cancelCalibration = () => {
    modeRef.current = "idle";
    setPhase("calibrated");
    setMessage(null);
  };

  async function finishCalibration() {
    const collector = collectorRef.current;
    const baseline = collector.result();
    if (!baseline) {
      setPhase("calibrated");
      setMessage({
        tone: "error",
        text: `Only ${collector.validFrames} clear frames were captured; at least 10 are needed. Sit facing the camera with your head and both shoulders in view, then calibrate again.`,
      });
      return;
    }
    try {
      const saved = await setupsApi.calibrate(selected.id, { ...baseline, sample_count: collector.validFrames });
      setMessage({ tone: "ok", text: `Calibration version ${saved.version} saved for ${selected.name}.` });
      setups.reload();
      if (calibrateWanted) setParams({ setup: String(selected.id) }, { replace: true });
    } catch (error) {
      setMessage({ tone: "error", text: error.message });
    }
    setPhase("calibrated");
  }

  // --- monitoring --------------------------------------------------------------

  const handleSessionError = (error) => {
    if (error.code === "session_ended") {
      stopRef.current("Monitoring stopped because the server stopped hearing from this tab. Start again when you're ready.");
    } else if (error.code !== "event_too_soon") {
      setMessage({ tone: "error", text: `An update couldn't be saved: ${error.message}` });
    }
  };

  function recordAlert(violations) {
    const session = sessionRef.current;
    setAlerts((n) => n + 1);
    monitoringApi.event(session.id, eventPayload(violations)).catch(handleSessionError);
    if (notifications === "granted" && (document.hidden || pipRef.current)) {
      try {
        new Notification("ErgoAI posture check", {
          body: "You've been out of alignment for 10 seconds. Sit back or take a short break.",
          tag: "ergoai-alert",
        });
      } catch {
        // Some platforms (e.g. Android Chrome) only allow notifications from a service worker.
      }
    }
  }

  const startMonitoring = async () => {
    if (!selected) return;
    setMessage(null);
    setPhase("loading");
    try {
      await ensureCamera();
      const started = await monitoringApi.start(selected.id);
      sessionRef.current = {
        id: started.session_id,
        baseline: started.calibration,
        version: started.calibration.version,
        activeSeconds: 0,
        lastSeenAt: null,
      };
      monitorRef.current = new PostureMonitor();
      setAlerts(0);
      heartbeatRef.current = setInterval(() => {
        const s = sessionRef.current;
        if (s) monitoringApi.heartbeat(s.id, Math.floor(s.activeSeconds)).catch(handleSessionError);
      }, started.heartbeat_interval_seconds * 1000);
      modeRef.current = "monitor";
      setPhase("monitoring");
    } catch (error) {
      setPhase(streamRef.current ? "calibrated" : "idle");
      setMessage({ tone: "error", text: error.message });
    }
  };

  const stopMonitoring = (reason) => {
    modeRef.current = "idle";
    clearInterval(heartbeatRef.current);
    clearTimeout(hiddenTimerRef.current);
    const session = sessionRef.current;
    sessionRef.current = null;
    if (session) {
      monitoringApi.end(session.id, Math.floor(session.activeSeconds)).catch(() => {});
      const minutes = Math.round(session.activeSeconds / 60);
      setMessage({
        tone: reason ? "error" : "ok",
        text: reason ?? `Session saved: ${minutes} min monitored.`,
      });
    }
    releaseCamera();
    setPaused(false);
    setPhase("idle");
  };
  stopRef.current = stopMonitoring;

  // Pause in background tabs (unless popped out); stop after 5 minutes hidden.
  useEffect(() => {
    const onVisibility = () => {
      if (modeRef.current !== "monitor") return;
      if (document.hidden && !pipRef.current) {
        setPaused(true);
        hiddenTimerRef.current = setTimeout(
          () => stopRef.current("Monitoring stopped after 5 minutes in a background tab. Use Pop out to keep it running."),
          BACKGROUND_LIMIT_MS,
        );
      } else {
        setPaused(false);
        clearTimeout(hiddenTimerRef.current);
      }
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  // Closing the tab or leaving the page ends the session and frees the camera.
  useEffect(() => {
    const onPageHide = () => {
      const s = sessionRef.current;
      if (s) monitoringApi.end(s.id, Math.floor(s.activeSeconds), { keepalive: true }).catch(() => {});
    };
    window.addEventListener("pagehide", onPageHide);
    return () => {
      window.removeEventListener("pagehide", onPageHide);
      onPageHide();
      sessionRef.current = null;
      clearInterval(heartbeatRef.current);
      clearTimeout(hiddenTimerRef.current);
      engineRef.current?.stop();
      closeCamera(streamRef.current);
      pipRef.current?.close();
    };
  }, []);

  // --- pop-out window (Document Picture-in-Picture) ------------------------------

  const openPopOut = async () => {
    const pip = await window.documentPictureInPicture.requestWindow({ width: 380, height: 520 });
    for (const sheet of document.styleSheets) {
      try {
        const style = pip.document.createElement("style");
        style.textContent = [...sheet.cssRules].map((rule) => rule.cssText).join("\n");
        pip.document.head.appendChild(style);
      } catch {
        if (sheet.href) {
          const link = pip.document.createElement("link");
          link.rel = "stylesheet";
          link.href = sheet.href;
          pip.document.head.appendChild(link);
        }
      }
    }
    pip.document.title = "ErgoAI";
    pip.document.body.className = "pip-body";
    pip.addEventListener("pagehide", () => {
      pipRef.current = null;
      setPipWindow(null);
    });
    pipRef.current = pip;
    setPipWindow(pip);
  };

  const askForNotifications = async () => {
    setNotifications(await Notification.requestPermission());
  };

  // --- render -------------------------------------------------------------------

  if (setups.loading && !setups.data) return <div className="page"><SkeletonBlock height={420} /></div>;
  if (setups.error && !setups.data) return <div className="page"><ErrorNote error={setups.error} onRetry={setups.reload} /></div>;
  if (!active.length) {
    return (
      <div className="page">
        <header className="page-head"><h1>Monitor</h1></header>
        <EmptyState title="Add a setup to monitor" action={<Link to="/setups" className="button button-primary">Add a setup</Link>}>
          Monitoring compares your posture with a calibration made at a specific desk.
        </EmptyState>
      </div>
    );
  }

  const busy = phase === "loading" || phase === "calibrating" || phase === "monitoring";
  const calibrated = Boolean(selected?.current_calibration);
  const stage = (
    <MonitorStage attachVideo={attachVideo} live={live} phase={phase} paused={paused}
      countdown={countdown} compact={Boolean(pipWindow)} />
  );

  return (
    <div className="page monitor-page">
      <header className="page-head">
        <div>
          <h1>Monitor</h1>
          <p className="muted">Video is processed on this device and is never uploaded.</p>
        </div>
      </header>

      <div className="monitor-controls panel">
        <div className="field field-inline">
          <label htmlFor="setup-select">Setup</label>
          <select id="setup-select" value={setupId ?? ""} disabled={busy}
            onChange={(e) => { setSetupId(Number(e.target.value)); setMessage(null); }}>
            {active.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}{s.current_calibration ? ` (calibration v${s.current_calibration.version})` : " (not calibrated)"}
              </option>
            ))}
          </select>
        </div>

        <div className="row">
          {phase === "monitoring" && (
            <>
              <button type="button" className="button button-primary" onClick={() => stopMonitoring()}>Stop monitoring</button>
              {pipSupported && !pipWindow && (
                <button type="button" className="button button-secondary" onClick={openPopOut}>
                  <Icon name="popout" size={16} /> Pop out
                </button>
              )}
              {notifications === "default" && (
                <button type="button" className="button button-quiet" onClick={askForNotifications}>
                  <Icon name="bell" size={16} /> Turn on desktop alerts
                </button>
              )}
            </>
          )}
          {phase === "calibrating" && (
            <button type="button" className="button button-secondary" onClick={cancelCalibration}>Cancel calibration</button>
          )}
          {phase === "loading" && <p className="muted" role="status">Starting the camera and pose model…</p>}
          {(phase === "idle" || phase === "calibrated") && selected && (
            calibrated && !calibrateWanted ? (
              <>
                <button type="button" className="button button-primary" onClick={startMonitoring}>Start monitoring</button>
                <button type="button" className="button button-secondary" onClick={startCalibration}>Recalibrate</button>
              </>
            ) : (
              <>
                <button type="button" className="button button-primary" onClick={startCalibration}>
                  {calibrated ? "Recalibrate" : "Calibrate"}
                </button>
                {calibrated && (
                  <button type="button" className="button button-secondary" onClick={startMonitoring}>Start monitoring</button>
                )}
              </>
            )
          )}
          {phase === "calibrated" && streamRef.current && (
            <button type="button" className="button button-quiet" onClick={() => { releaseCamera(); setPhase("idle"); }}>
              Turn off camera
            </button>
          )}
        </div>

        {phase === "monitoring" && (
          <p className="session-line muted">
            Using calibration version {sessionRef.current?.version}. <span className="num">{alerts}</span> alert{alerts === 1 ? "" : "s"} this session.
          </p>
        )}
      </div>

      {message && (
        <p className={`note ${message.tone === "error" ? "note-error" : "note-ok"}`} role={message.tone === "error" ? "alert" : "status"}>
          {message.text}
        </p>
      )}

      {phase === "idle" && !streamRef.current && !message && (
        <div className="monitor-intro panel">
          <h2>{calibrated && !calibrateWanted ? "Ready when you are" : "Calibrate this setup first"}</h2>
          <p className="muted">
            {calibrated && !calibrateWanted
              ? "Sit facing the camera with your head and both shoulders in view. An alert fires after 10 seconds out of alignment."
              : "Sit the way you normally sit when you're comfortable and upright. ErgoAI records 5 seconds as this setup's baseline."}
          </p>
        </div>
      )}

      {pipWindow ? (
        <>
          <div className="panel pip-placeholder">
            <p>Monitoring is showing in the pop-out window and keeps running while you work in other tabs.</p>
            <button type="button" className="button button-secondary" onClick={() => pipWindow.close()}>Bring it back here</button>
          </div>
          {createPortal(stage, pipWindow.document.body)}
        </>
      ) : (
        <div className={phase === "idle" && !streamRef.current ? "stage-hidden" : undefined}>{stage}</div>
      )}
    </div>
  );
}
