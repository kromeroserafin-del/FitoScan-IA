const EXPRESSION_NAMES = [
  "neutral",
  "happy",
  "surprised",
  "sad",
  "relaxed",
  "blink",
  "aa",
  "ih",
  "ou",
  "ee",
  "oh",
];
const EMOTIONAL_NAMES = ["neutral", "happy", "surprised", "sad", "relaxed"];
const STATE_PROFILES = {
  idle: { neutral: 0.72, relaxed: 0.2 },
  idle_dynamic: { neutral: 0.72, relaxed: 0.2 },
  attention: { surprised: 0.48, neutral: 0.2 },
  reading_input: { relaxed: 0.24, neutral: 0.26 },
  typing_closeup: { relaxed: 0.24, neutral: 0.26 },
  waiting: { relaxed: 0.3, neutral: 0.3 },
  listening: { relaxed: 0.38, neutral: 0.2 },
  listening_close: { relaxed: 0.38, neutral: 0.2 },
  listening_closeup: { relaxed: 0.38, neutral: 0.2 },
  listening_kneel: { relaxed: 0.38, neutral: 0.2 },
  kneeling: { relaxed: 0.38, neutral: 0.2 },
  thinking: { relaxed: 0.32, neutral: 0.26 },
  speaking: { neutral: 0.35, relaxed: 0.12 },
  speaking_explain: { neutral: 0.35, relaxed: 0.12 },
  standing_up: { neutral: 0.55, relaxed: 0.22 },
  greeting: { happy: 0.62, neutral: 0.12 },
  success: { happy: 0.78, neutral: 0.12 },
  error: { sad: 0.52, neutral: 0.28 },
  paused: { neutral: 0.52, relaxed: 0.24 },
};
const CONTEXT_PROFILES = {
  greeting: { happy: 0.48 },
  farewell: { happy: 0.38 },
  recommendation: { relaxed: 0.18, neutral: 0.25 },
  warning: { surprised: 0.14, neutral: 0.44 },
  severe: { sad: 0.46, neutral: 0.34 },
  positive: { happy: 0.62 },
  question: { relaxed: 0.12, surprised: 0.12 },
  list: { neutral: 0.2 },
};
const VISEME_NAMES = ["aa", "ih", "ou", "ee", "oh"];
const randomBetween = (minimum, maximum) => minimum + Math.random() * (maximum - minimum);

export class FloraAvatarExpressions {
  constructor(vrm) {
    this.manager = vrm.expressionManager;
    this.available = new Set(EXPRESSION_NAMES.filter((name) => this.manager.getExpression(name)));
    this.values = new Map(EXPRESSION_NAMES.map((name) => [name, 0]));
    this.targets = new Map(EXPRESSION_NAMES.map((name) => [name, 0]));
    this.state = "idle";
    this.context = "neutral";
    this.smile = 0;
    this.blinkStartedAt = 0;
    this.blinkDuration = 220;
    this.nextBlinkAt = performance.now() + randomBetween(2600, 5200);
    this.composeTargets();

    ["blinkLeft", "blinkRight"].forEach((name) => {
      if (!this.manager.getExpression(name)) {
        console.info(`[FloraAvatar3D] Expresión facial opcional no disponible: ${name}.`);
      }
    });
  }

  setState(state, context = this.context) {
    this.state = state;
    this.context = context;
    this.composeTargets();
  }

  setSmile(weight) {
    this.smile = Math.max(0, Math.min(1, weight));
    this.composeTargets();
  }

  composeTargets() {
    EXPRESSION_NAMES.forEach((name) => this.targets.set(name, 0));
    const base = STATE_PROFILES[this.state] || STATE_PROFILES.idle;
    Object.entries(base).forEach(([name, weight]) => this.targets.set(name, weight));
    const overlay = CONTEXT_PROFILES[this.context];
    if (overlay) {
      Object.entries(overlay).forEach(([name, weight]) => {
        this.targets.set(name, Math.max(this.targets.get(name) || 0, weight));
      });
    }
    this.targets.set("happy", Math.max(this.targets.get("happy") || 0, this.smile));
  }

  update(delta, now, visemes = {}, reducedMotion = false) {
    let blinkWeight = 0;
    if (!reducedMotion) {
      if (!this.blinkStartedAt && now >= this.nextBlinkAt) {
        this.blinkStartedAt = now;
        this.blinkDuration = randomBetween(170, 260);
        this.nextBlinkAt = now + randomBetween(3400, 7200);
      }
      if (this.blinkStartedAt) {
        const progress = (now - this.blinkStartedAt) / this.blinkDuration;
        if (progress >= 1) this.blinkStartedAt = 0;
        else blinkWeight = Math.sin(progress * Math.PI);
      }
    }
    this.targets.set("blink", blinkWeight);

    VISEME_NAMES.forEach((name) => {
      this.targets.set(name, reducedMotion ? 0 : (visemes[name] || 0));
    });

    const blend = 1 - Math.exp(-Math.min(delta, 0.05) * 13);
    for (const name of this.available) {
      const current = this.values.get(name) || 0;
      const target = this.targets.get(name) || 0;
      const next = current + (target - current) * blend;
      if (Math.abs(next - current) > 0.002) {
        this.manager.setValue(name, next);
        this.values.set(name, next);
      }
    }
  }
}
