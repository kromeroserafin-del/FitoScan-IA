const ACTIVITIES = [
  { name: "run_back", weight: 0.35, duration: [4.5, 6] },
  { name: "turns", weight: 0.55, duration: [4.5, 6.5] },
  { name: "side_walk", weight: 1.1, duration: [3.8, 5.2] },
  { name: "dance", weight: 1.2, duration: [4.2, 5.8] },
  { name: "sit", weight: 0.35, duration: [3, 4.2] },
  { name: "kneel", weight: 0.45, duration: [3, 4.2] },
  { name: "funny_gesture", weight: 0.9, duration: [2.4, 3.4] },
  { name: "explore", weight: 1, duration: [3, 4.6] },
  { name: "hops", weight: 0.25, duration: [2.4, 3.2] },
];
const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));
const smoothstep = (value) => {
  const amount = clamp(value, 0, 1);
  return amount * amount * (3 - 2 * amount);
};
const randomBetween = (minimum, maximum) => minimum + Math.random() * (maximum - minimum);

export class FloraAvatarAutonomy {
  constructor() {
    this.active = false;
    this.activity = null;
    this.lastChoice = "";
    this.position = { x: 0, z: 0, yaw: 0 };
    this.startPosition = { ...this.position };
    this.targetPosition = { ...this.position };
    this.turnCount = 2;
  }

  start() {
    if (this.active) return false;
    this.active = true;
    this.position = { x: 0, z: 0, yaw: 0 };
    this.lastChoice = "";
    this.beginActivity("run_back");
    return true;
  }

  stop() {
    if (!this.active) return false;
    this.active = false;
    this.activity = null;
    return true;
  }

  pickNextActivity() {
    const choices = ACTIVITIES.filter(({ name }) => name !== this.lastChoice);
    const totalWeight = choices.reduce((sum, item) => sum + item.weight, 0);
    let remaining = Math.random() * totalWeight;
    for (const activity of choices) {
      remaining -= activity.weight;
      if (remaining <= 0) return activity.name;
    }
    return choices[choices.length - 1].name;
  }

  beginActivity(name) {
    const definition = ACTIVITIES.find((item) => item.name === name);
    if (!definition && name !== "stand_up") {
      throw new RangeError(`Actividad autónoma no reconocida: ${name}`);
    }
    const durationRange = definition ? definition.duration : [1.4, 1.9];
    this.activity = {
      name,
      duration: randomBetween(durationRange[0], durationRange[1]),
      elapsed: 0,
    };
    this.startPosition = { ...this.position };
    this.targetPosition = { ...this.position };

    if (name === "run_back") {
      const movingAway = this.position.z > -0.45;
      this.targetPosition.z = movingAway ? -0.95 : 0;
      this.targetPosition.yaw = movingAway ? Math.PI : 0;
    } else if (name === "turns") {
      this.turnCount = Math.random() < 0.5 ? 2 : 3;
      this.targetPosition.yaw += Math.PI * 2 * this.turnCount;
    } else if (name === "side_walk") {
      const direction = this.position.x > 0.3
        ? -1
        : this.position.x < -0.3
          ? 1
          : Math.random() < 0.5 ? -1 : 1;
      this.targetPosition.x = clamp(this.position.x + direction * 0.42, -0.55, 0.55);
    }
    if (definition) this.lastChoice = name;
  }

  update(delta) {
    if (!this.active) return null;
    this.activity.elapsed += delta;
    if (this.activity.elapsed >= this.activity.duration) {
      this.position = { ...this.targetPosition };
      const next = ["sit", "kneel"].includes(this.activity.name)
        ? "stand_up"
        : this.pickNextActivity();
      this.beginActivity(next);
    }

    const activity = this.activity;
    const progress = clamp(activity.elapsed / activity.duration, 0, 1);
    const eased = smoothstep(progress);
    const rootMotion = {
      x: this.startPosition.x + (this.targetPosition.x - this.startPosition.x) * eased,
      z: this.startPosition.z + (this.targetPosition.z - this.startPosition.z) * eased,
      yaw: this.startPosition.yaw + (this.targetPosition.yaw - this.startPosition.yaw) * eased,
      y: 0,
    };
    if (activity.name === "hops") {
      rootMotion.y = Math.max(0, Math.sin(progress * Math.PI * 4)) * 0.075;
    }
    const gaitRate = activity.name === "run_back" ? 1.55 : activity.name === "side_walk" ? 1.05 : 0.55;
    const gaze = activity.name === "explore"
      ? { x: Math.sin(progress * Math.PI * 4) * 0.32, y: Math.sin(progress * Math.PI * 2) * 0.1 }
      : { x: 0, y: 0 };

    return {
      state: "autonomous",
      context: "neutral",
      action: activity.name,
      weight: 1,
      progress,
      gaitPhase: activity.elapsed * Math.PI * 2 * gaitRate,
      rootMotion,
      gaze,
      smile: ["dance", "funny_gesture", "hops"].includes(activity.name) ? 0.42 : 0,
    };
  }
}
