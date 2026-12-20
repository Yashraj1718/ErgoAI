/**
 * Persistence timer - port of reference/posture_monitor.py.
 *
 * Tracks HOW LONG bad posture has lasted and decides when to fire an
 * alert, so brief normal movements (reaching for a coffee) don't alert.
 *
 * One change from the Python version: update() accepts the current time
 * as an argument (dependency injection). Tests pass a fake time; the app
 * passes nothing and the real clock is used. Behaviour is identical.
 */
import { hasViolations } from "./postureRules.js";

export const DEFAULT_PERSISTENCE_SECONDS = 10;

/** Seconds from a monotonic clock (unaffected by system clock changes). */
export const nowSeconds = () => performance.now() / 1000;

export class PostureMonitor {
  constructor(persistenceSeconds = DEFAULT_PERSISTENCE_SECONDS) {
    this.persistenceSeconds = persistenceSeconds;
    this.badPostureSince = null; // null = currently fine
    this.alertActive = false;
  }

  /**
   * Call once per frame with the current violations object.
   * Returns true exactly on the frame a NEW alert should fire.
   */
  update(violations, now = nowSeconds()) {
    if (!hasViolations(violations)) {
      this.badPostureSince = null;
      this.alertActive = false;
      return false;
    }

    if (this.badPostureSince === null) {
      this.badPostureSince = now;
      return false;
    }

    const duration = now - this.badPostureSince;

    if (duration >= this.persistenceSeconds && !this.alertActive) {
      this.alertActive = true;
      return true;
    }

    return false;
  }

  /** Seconds of continuous bad posture so far (0 when posture is fine). */
  secondsInBadPosture(now = nowSeconds()) {
    return this.badPostureSince === null ? 0 : now - this.badPostureSince;
  }
}
