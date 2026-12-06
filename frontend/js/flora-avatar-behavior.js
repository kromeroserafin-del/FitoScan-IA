const IDLE_ACTIONS = [
  ["weight_shift", 4],
  ["step_left", 1.2],
  ["step_right", 1.2],
  ["cross_step", 0.35],
  ["stretch", 1.2],
  ["scratch_head", 0.7],
  ["hair_adjust", 0.8],
  ["hand_on_hip", 0.8],
  ["hands_together", 0.9],
  ["smile", 0.7],
  ["shoulder-roll", 1.2],
  ["glance-left", 1],
  ["glance-right", 1],
  ["head-tilt-left", 0.8],
  ["head-tilt-right", 0.8],
  ["look-up", 0.7],
  ["funny_gesture", 0.2],
  ["casual_dance", 0.07],
  ["idle-wave", 0.1],
];
const INPUT_ACTIONS = ["reading_down", "read-nod", "read-pause"];
const THINKING_ACTIONS = ["thinking-chin", "thinking-look-up", "thinking-shift"];
const LISTENING_ACTIONS = ["listen-nod", "hand_to_ear", "listen-lean"];
const SPEAKING_ACTIONS = {
  neutral: ["explain-open", "emphasis", "nod"],
  greeting: ["greeting", "explain-open", "nod"],
  recommendation: ["explain-open", "enumerate", "point", "emphasis"],
  warning: ["caution", "emphasis", "explain-open"],
  severe: ["reassure", "explain-open"],
  positive: ["celebrate", "explain-open", "nod"],
  question: ["question-tilt", "explain-open"],
  list: ["enumerate", "explain-open", "emphasis"],
  farewell: ["farewell", "nod"],
};
const CONTEXT_TERMS = {
  greeting: /\b(hola|buenos dias|buenas tardes|buenas noches|bienvenido|bienvenida)\b/,
  farewell: /\b(adios|hasta luego|nos vemos|hasta pronto|chao|chau)\b/,
  severe: /\b(grave|severa|severo|critica|critico|urgente|letal|mortal|muy avanzada)\b/,
  warning: /\b(alerta|precaucion|cuidado|peligro|evita|no apliques|riesgo|toxico|toxicidad)\b/,
  positive: /\b(excelente|muy bien|saludable|mejorando|recuperacion|correcto|felicidades)\b/,
  list: /\b(primero|segundo|tercero|paso 1|paso 2|paso 3)\b|(?:^|\n)\s*\d+[.)]/,
  recommendation: /\b(recomiendo|conviene|deberias|puedes aplicar|riego|fertiliza|poda|trasplanta)\b/,
};
const STATE_ALIASES = {
  idle: "idle_dynamic",
  attention: "typing_closeup",
  reading_input: "typing_closeup",
  listening: "listening_closeup",
  listening_close: "listening_closeup",
  listening_kneel: "kneeling",
  speaking_explain: "speaking",
  talking: "speaking",
  happy: "success",
  worried: "error",
  surprised: "typing_closeup",
};

const randomBetween = (minimum, maximum) => minimum + Math.random() * (maximum - minimum);
const smoothstep = (value) => value * value * (3 - 2 * value);

export function classifyFloraContext(text) {
  const normalized = String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

  for (const [context, pattern] of Object.entries(CONTEXT_TERMS)) {
    if (pattern.test(normalized)) return context;
  }
  if (normalized.includes("?") || /\b(que|como|cuando|donde|por que|cual)\b/.test(normalized)) {
    return "question";
  }
  return "neutral";
}

export class FloraAvatarBehavior {
  constructor() {
    this.state = "idle";
    this.stateStartedAt = performance.now();
    this.context = "neutral";
    this.action = null;
    this.lastActions = new Map();
    this.nextActionAt = performance.now() + randomBetween(5000, 15000);
    this.speechText = "";
    this.speechCharIndex = -1;
  }

  setState(state, detail = {}) {
    state = STATE_ALIASES[state] || state;
    const previousState = this.state;
    const speechText = typeof detail.speechText === "string" ? detail.speechText : "";
    const contextText = typeof detail.contextText === "string" ? detail.contextText : "";
    const nextText = speechText || contextText;
    const textChanged = nextText && nextText !== this.speechText;

    this.state = state;
    this.stateStartedAt = performance.now();
    if (textChanged) {
      this.speechText = nextText;
      this.context = classifyFloraContext(nextText);
    } else if (state === "thinking" && state !== previousState) {
      this.speechText = "";
      this.context = "neutral";
    }
    if (Number.isInteger(detail.charIndex)) this.speechCharIndex = detail.charIndex;

    if (state !== previousState) {
      this.action = null;
      if (state === "idle_dynamic") {
        this.nextActionAt = performance.now() + randomBetween(5000, 15000);
      } else if (state === "typing_closeup") {
        this.nextActionAt = performance.now() + randomBetween(2600, 4200);
        this.startAction("reading_down", 1300);
      } else if (state === "waiting") {
        this.nextActionAt = performance.now() + randomBetween(2800, 4600);
        this.startAction("read-pause", 1500);
      } else if (state === "listening_closeup") {
        this.nextActionAt = performance.now() + randomBetween(2200, 3600);
        this.startAction("hand_to_ear", 2100);
      } else if (state === "kneeling") {
        this.nextActionAt = performance.now() + randomBetween(2200, 3600);
        this.startAction(this.pickAction(LISTENING_ACTIONS), 1600);
      } else if (state === "thinking") {
        this.nextActionAt = performance.now() + randomBetween(2200, 3600);
        this.startAction("thinking-chin", 1800);
      } else if (state === "speaking") {
        this.nextActionAt = performance.now() + randomBetween(1200, 2400);
      } else if (state === "success") {
        this.nextActionAt = performance.now();
      } else if (state === "greeting") {
        this.startAction("greeting", 1900);
        this.nextActionAt = Number.POSITIVE_INFINITY;
      } else if (state === "attention") {
        this.startAction("question-tilt", 1100);
        this.nextActionAt = Number.POSITIVE_INFINITY;
      } else if (state === "error") {
        this.startAction("concern", 1500);
        this.nextActionAt = Number.POSITIVE_INFINITY;
      } else if (state === "standing_up") {
        this.startAction("standing-up", 750);
        this.nextActionAt = Number.POSITIVE_INFINITY;
      } else {
        this.nextActionAt = Number.POSITIVE_INFINITY;
      }
    } else if (textChanged && state === "speaking") {
      this.nextActionAt = Math.min(this.nextActionAt, performance.now() + 300);
    }
  }

  playGesture(name) {
    if (name !== "greeting" && name !== "farewell") return false;
    this.startAction(name, name === "greeting" ? 1900 : 1700);
    if (this.state === "idle_dynamic") {
      this.nextActionAt = performance.now() + randomBetween(5000, 15000);
    }
    return true;
  }

  startAction(name, duration) {
    const now = performance.now();
    this.action = { name, startedAt: now, duration };
  }

  pickAction(options) {
    const actionGroup = ["listening_closeup", "kneeling"].includes(this.state)
      ? "listening"
      : this.state;
    const previous = this.lastActions.get(actionGroup);
    const candidates = options.filter((action) => action !== previous);
    const action = candidates[Math.floor(Math.random() * candidates.length)] || options[0];
    this.lastActions.set(actionGroup, action);
    return action;
  }

  pickWeightedIdleAction() {
    const previous = this.lastActions.get("idle_dynamic");
    const candidates = IDLE_ACTIONS.filter(([name]) => name !== previous);
    const totalWeight = candidates.reduce((sum, [, weight]) => sum + weight, 0);
    let remainingWeight = Math.random() * totalWeight;
    for (const [name, weight] of candidates) {
      remainingWeight -= weight;
      if (remainingWeight <= 0) {
        this.lastActions.set("idle_dynamic", name);
        return name;
      }
    }
    const fallback = candidates[candidates.length - 1][0];
    this.lastActions.set("idle_dynamic", fallback);
    return fallback;
  }

  chooseNextAction(now) {
    let options;
    let duration;
    let action;
    if (this.state === "idle_dynamic") {
      action = this.pickWeightedIdleAction();
      duration = randomBetween(1700, 3400);
      if (action === "casual_dance") duration = randomBetween(2400, 3200);
    } else if (this.state === "typing_closeup" || this.state === "waiting") {
      options = INPUT_ACTIONS;
      duration = randomBetween(1100, 1800);
    } else if (this.state === "thinking") {
      options = THINKING_ACTIONS;
      duration = randomBetween(1900, 2800);
    } else if (this.state === "listening_closeup" || this.state === "kneeling") {
      options = LISTENING_ACTIONS;
      duration = randomBetween(1500, 2300);
    } else if (this.state === "speaking") {
      options = SPEAKING_ACTIONS[this.context] || SPEAKING_ACTIONS.neutral;
      duration = randomBetween(1500, 2400);
    } else if (this.state === "success") {
      options = SPEAKING_ACTIONS[this.context] || ["nod", "explain-open"];
      duration = 1500;
    } else return;

    this.startAction(action || this.pickAction(options), duration);
    if (this.state === "idle_dynamic") {
      this.nextActionAt = now + randomBetween(5000, 15000);
    } else {
      this.nextActionAt = now + duration + randomBetween(1100, 2600);
    }
  }

  update(now = performance.now(), reducedMotion = false) {
    if (this.state === "listening_closeup" && now - this.stateStartedAt >= 3000) {
      this.setState("kneeling");
    }
    if (reducedMotion && this.state === "idle_dynamic") {
      this.action = null;
      this.nextActionAt = Number.POSITIVE_INFINITY;
      return {
        state: this.state,
        context: this.context,
        action: "",
        weight: 0,
        progress: 0,
        gaze: { x: 0, y: 0 },
        smile: 0,
      };
    }
    if (!reducedMotion && this.state === "idle_dynamic" && !Number.isFinite(this.nextActionAt)) {
      this.nextActionAt = now + randomBetween(5000, 15000);
    }
    if (this.action && now >= this.action.startedAt + this.action.duration) this.action = null;
    if (!this.action && now >= this.nextActionAt) this.chooseNextAction(now);

    let weight = 0;
    if (this.action) {
      const progress = (now - this.action.startedAt) / this.action.duration;
      const fadeIn = smoothstep(Math.min(1, progress / 0.2));
      const fadeOut = smoothstep(Math.min(1, (1 - progress) / 0.25));
      weight = Math.min(fadeIn, fadeOut);
    }

    const actionName = this.action ? this.action.name : "";
    const progress = this.action
      ? Math.min(1, Math.max(0, (now - this.action.startedAt) / this.action.duration))
      : 0;
    let gaze = { x: 0, y: 0 };
    if (this.state === "typing_closeup") {
      gaze = { x: Math.sin(now * 0.0012) * 0.035, y: -0.24 + Math.sin(now * 0.0018) * 0.018 };
    }
    else if (this.state === "waiting") gaze = { x: 0.01, y: -0.1 };
    else if (this.state === "thinking" && actionName !== "thinking-look-up") {
      gaze = { x: -0.08, y: 0.08 };
    } else if (actionName.indexOf("left") >= 0) gaze = { x: -0.32, y: 0.02 };
    else if (actionName.indexOf("right") >= 0) gaze = { x: 0.32, y: 0.02 };
    else if (actionName === "look-up" || actionName === "thinking-look-up") {
      gaze = { x: 0.08, y: 0.2 };
    }

    return {
      state: this.state,
      context: this.context,
      action: actionName,
      weight,
      progress,
      gaze,
      smile: actionName === "smile" || actionName === "idle-wave"
        ? 0.48 * weight
        : actionName === "greeting"
          ? 0.62 * weight
          : 0,
    };
  }
}
