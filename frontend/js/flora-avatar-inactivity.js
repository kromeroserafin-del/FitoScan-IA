export const FLORA_AVATAR_INACTIVITY_MS = 60000;

const PAUSED_STATES = new Set([
  "greeting",
  "listening",
  "listening_close",
  "listening_kneel",
  "listening_closeup",
  "thinking",
  "kneeling",
  "speaking",
  "speaking_explain",
  "talking",
  "paused",
  "success",
  "error",
  "standing_up",
]);
const USER_ACTIVITY_STATES = new Set([
  "reading_input",
  "typing_closeup",
  "listening",
  "listening_close",
  "listening_closeup",
  "thinking",
]);

export class FloraAvatarInactivity {
  constructor({
    onTimeout,
    onInterrupt,
    timeoutMs = FLORA_AVATAR_INACTIVITY_MS,
    initialState = "idle",
  }) {
    if (typeof onTimeout !== "function" || typeof onInterrupt !== "function") {
      throw new TypeError("El gestor de inactividad necesita callbacks de timeout e interrupción.");
    }
    if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) {
      throw new RangeError("El tiempo de inactividad debe ser un número positivo.");
    }

    this.onTimeout = onTimeout;
    this.onInterrupt = onInterrupt;
    this.timeoutMs = timeoutMs;
    this.remainingMs = timeoutMs;
    this.deadlineAt = 0;
    this.timerId = null;
    this.suspendedForState = PAUSED_STATES.has(initialState);
    this.suspended = document.hidden || this.suspendedForState;
    this.autonomous = false;
    this.destroyed = false;
    this.handleActivity = this.handleActivity.bind(this);
    this.handleStateChange = this.handleStateChange.bind(this);
    this.handleVisibilityChange = this.handleVisibilityChange.bind(this);

    document.addEventListener("input", this.handleActivity, true);
    document.addEventListener("keydown", this.handleActivity, true);
    document.addEventListener("pointerdown", this.handleActivity, true);
    document.addEventListener("focusin", this.handleActivity, true);
    document.addEventListener("visibilitychange", this.handleVisibilityChange);
    window.addEventListener("flora-avatar:activity", this.handleActivity);
    window.addEventListener("flora-avatar:statechange", this.handleStateChange);
    this.schedule();
  }

  handleActivity() {
    if (this.destroyed) return;
    if (this.timerId !== null) {
      window.clearTimeout(this.timerId);
      this.timerId = null;
    }
    this.remainingMs = this.timeoutMs;
    if (this.autonomous) {
      this.autonomous = false;
      this.onInterrupt();
    }
    this.schedule();
  }

  handleStateChange(event) {
    const state = event.detail && event.detail.state;
    if (!state) return;
    if (USER_ACTIVITY_STATES.has(state)) this.handleActivity();
    this.setSuspended(PAUSED_STATES.has(state));
  }

  handleVisibilityChange() {
    this.applySuspension();
  }

  setSuspended(suspended) {
    this.suspendedForState = suspended;
    this.applySuspension();
  }

  applySuspension() {
    const nextSuspended = this.suspendedForState || document.hidden;
    if (nextSuspended === this.suspended) return;
    this.suspended = nextSuspended;
    if (this.suspended) {
      if (this.timerId !== null) {
        this.remainingMs = Math.max(0, this.deadlineAt - performance.now());
        window.clearTimeout(this.timerId);
        this.timerId = null;
      }
    } else {
      this.schedule();
    }
  }

  schedule() {
    if (this.destroyed || this.suspended || this.autonomous || this.timerId !== null) return;
    if (this.remainingMs <= 0) {
      this.startAutonomy();
      return;
    }
    this.deadlineAt = performance.now() + this.remainingMs;
    this.timerId = window.setTimeout(() => {
      this.timerId = null;
      this.remainingMs = 0;
      if (!this.suspended && !document.hidden && !this.destroyed) this.startAutonomy();
    }, this.remainingMs);
  }

  startAutonomy() {
    if (this.destroyed || this.suspended || this.autonomous) return;
    this.autonomous = this.onTimeout() !== false;
    if (!this.autonomous) {
      this.remainingMs = this.timeoutMs;
      this.schedule();
    }
  }

  dispose() {
    if (this.destroyed) return;
    this.destroyed = true;
    if (this.timerId !== null) window.clearTimeout(this.timerId);
    document.removeEventListener("input", this.handleActivity, true);
    document.removeEventListener("keydown", this.handleActivity, true);
    document.removeEventListener("pointerdown", this.handleActivity, true);
    document.removeEventListener("focusin", this.handleActivity, true);
    document.removeEventListener("visibilitychange", this.handleVisibilityChange);
    window.removeEventListener("flora-avatar:activity", this.handleActivity);
    window.removeEventListener("flora-avatar:statechange", this.handleStateChange);
  }
}
