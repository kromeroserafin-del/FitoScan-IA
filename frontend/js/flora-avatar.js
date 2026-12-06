const REFERENCE_IMAGE = "assets/flora/flora-referencia.png";
const FACE_ASSETS = {
  eyes: "assets/flora/flora-ojos.png",
  mouth: "assets/flora/flora-boca.png",
};
const REFERENCE_SIZE = { width: 1086, height: 1448 };
const EYE_ROW_STARTS = [0, 341, 682];
const EYE_DESTINATIONS = [
  [479, 116, 51, 37],
  [546, 117, 44, 34],
];
const EYE_FRAMES = {
  open: [
    [0, 0, 79, 89, 361, 297],
    [0, 1, 32, 88, 304, 298],
  ],
  half: [
    [0, 2, 72, 89, 351, 296],
    [0, 3, 25, 89, 297, 298],
  ],
  closed: [
    [1, 0, 83, 65, 361, 272],
    [1, 1, 33, 64, 303, 272],
  ],
  gaze: [
    [1, 2, 73, 64, 349, 274],
    [1, 3, 24, 63, 298, 274],
  ],
  concern: [
    [2, 2, 73, 37, 352, 230],
    [2, 3, 26, 37, 300, 229],
  ],
};
const EXPRESSION_SHEET_CELLS = {
  idle: { label: "normal", row: 0, column: 0, eyes: "open", mouth: null },
  attention: { label: "sorpresa", row: 0, column: 4, eyes: "half", mouth: null },
  listening: { label: "escuchando", row: 1, column: 2, eyes: "half", mouth: null },
  thinking: { label: "pensando", row: 1, column: 1, eyes: "gaze", mouth: null },
  speaking: { label: "hablando", row: 0, column: 3, eyes: "open", mouth: null },
  success: { label: "sonrisa", row: 0, column: 1, eyes: "closed", mouth: 1 },
  error: { label: "preocupacion", row: 1, column: 3, eyes: "concern", mouth: null },
  paused: { label: "normal", row: 0, column: 0, eyes: "open", mouth: null },
};
const BLINKABLE_STATES = new Set([
  "idle", "attention", "listening", "thinking", "speaking", "paused",
]);
const AVATAR_STATES = new Set(Object.keys(EXPRESSION_SHEET_CELLS));
const STATE_ALIASES = {
  idle_dynamic: "idle",
  typing_closeup: "attention",
  listening_closeup: "listening",
  kneeling: "listening",
  standing_up: "listening",
  talking: "speaking",
  happy: "success",
  worried: "error",
  surprised: "attention",
  reading_input: "attention",
  listening_close: "listening",
  listening_kneel: "listening",
  speaking_explain: "speaking",
  waiting: "attention",
  greeting: "idle",
};

function normalizeState(state) {
  const visualState = STATE_ALIASES[state] || state;
  if (!AVATAR_STATES.has(visualState)) {
    throw new RangeError(`Estado de Flora no reconocido: ${state}`);
  }
  return state;
}

function randomBetween(minimum, maximum) {
  return minimum + Math.random() * (maximum - minimum);
}

export class FloraAvatar {
  constructor(container) {
    this.container = container;
    this.image = container.querySelector("img.flora-avatar__image");
    if (!this.image) {
      this.image = document.createElement("img");
      this.image.className = "flora-avatar__image";
      container.appendChild(this.image);
    }

    const imageUrl = container.dataset.imageUrl || this.image.getAttribute("src") || REFERENCE_IMAGE;
    if (this.image.getAttribute("src") !== imageUrl) this.image.src = imageUrl;
    if (!this.image.alt) this.image.alt = "Flora, asistente agrícola de FitoScan";
    this.image.decoding = "async";
    this.image.loading = container.dataset.eager === "true" ? "eager" : "lazy";

    this.status = container.querySelector(".flora-avatar__status");
    if (!this.status) {
      this.status = document.createElement("span");
      this.status.className = "flora-avatar__status";
      this.status.setAttribute("role", "status");
      this.status.hidden = true;
      container.appendChild(this.status);
    }

    this.faceCanvas = container.querySelector("canvas.flora-avatar__face");
    if (!this.faceCanvas) {
      this.faceCanvas = document.createElement("canvas");
      this.faceCanvas.className = "flora-avatar__face";
      this.faceCanvas.setAttribute("aria-hidden", "true");
      container.appendChild(this.faceCanvas);
    }
    this.faceContext = this.faceCanvas.getContext("2d");
    if (!this.faceContext) {
      container.dataset.assetError = "true";
      console.error("[FloraAvatar] El navegador no pudo crear el lienzo facial 2D.");
    }

    this.gestureTimer = 0;
    this.blinkTimer = 0;
    this.blinkPhaseTimer = 0;
    this.blinkOverride = null;
    this.speechTimer = 0;
    this.speechFrameIndex = 0;
    this.mouthFrame = null;
    this.state = null;
    this.destroyed = false;
    this.mouthSprites = new Map();
    this.faceImageBindings = [];
    this.handleImageLoad = () => this.drawFace();
    this.handleImageError = () => {
      container.dataset.assetError = "true";
      this.setStatus("No se pudo cargar frontend/assets/flora/flora-referencia.png.");
      console.error("[FloraAvatar] No se pudo cargar la imagen de referencia de Flora.");
    };
    this.image.addEventListener("load", this.handleImageLoad);
    this.image.addEventListener("error", this.handleImageError);
    if (this.image.complete && this.image.naturalWidth === 0) this.handleImageError();

    this.handleFaceAssetError = (path) => {
      container.dataset.assetError = "true";
      this.setStatus("No se pudieron cargar las capas faciales de Flora.");
      console.error(`[FloraAvatar] No se pudo cargar el recurso facial: ${path}`);
    };
    this.eyesImage = this.loadFaceImage(FACE_ASSETS.eyes);
    this.mouthImage = this.loadFaceImage(FACE_ASSETS.mouth);

    this.motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    this.reducedMotion = this.motionPreference.matches;
    this.handleMotionPreferenceChange = (event) => {
      this.reducedMotion = event.matches;
      const visualState = STATE_ALIASES[this.state] || this.state;
      if (this.reducedMotion) {
        this.stopBlinking();
        this.stopSpeakingAnimation();
        if (visualState === "speaking") this.mouthFrame = null;
      } else {
        this.scheduleBlink();
        if (visualState === "speaking") this.startSpeakingAnimation();
      }
      this.drawFace();
    };
    if (this.motionPreference.addEventListener) {
      this.motionPreference.addEventListener("change", this.handleMotionPreferenceChange);
    } else {
      this.motionPreference.addListener(this.handleMotionPreferenceChange);
    }

    this.handleResize = () => this.drawFace();
    if (typeof ResizeObserver === "function") {
      this.resizeObserver = new ResizeObserver(this.handleResize);
      this.resizeObserver.observe(container);
    } else {
      window.addEventListener("resize", this.handleResize);
    }

    this.container.dataset.avatarMode = "2d";
    this.container.dataset.expressionAtlas = "flora-expresiones.png";
    this.setState("idle");
    this.scheduleBlink();
  }

  loadFaceImage(path) {
    const image = new Image();
    image.decoding = "async";
    const handleLoad = this.handleImageLoad;
    const handleError = () => this.handleFaceAssetError(path);
    image.addEventListener("load", handleLoad);
    image.addEventListener("error", handleError, { once: true });
    this.faceImageBindings.push({ image, handleLoad, handleError });
    image.src = path;
    return image;
  }

  setState(state, eventData = {}) {
    const nextState = normalizeState(state);
    const visualState = STATE_ALIASES[nextState] || nextState;
    const previousVisualState = STATE_ALIASES[this.state] || this.state;
    const profile = EXPRESSION_SHEET_CELLS[visualState];
    this.state = nextState;
    this.container.dataset.state = visualState;
    this.container.dataset.behaviorState = nextState;
    this.container.dataset.expressionReference = profile.label;
    this.container.dataset.expressionCell = `${profile.row}-${profile.column}`;
    this.container.classList.toggle("is-speaking", visualState === "speaking");
    window.dispatchEvent(new CustomEvent("flora-avatar:statechange", {
      detail: { ...eventData, state: nextState },
    }));

    if (visualState === "speaking") {
      if (previousVisualState !== "speaking") this.startSpeakingAnimation();
    } else {
      this.stopSpeakingAnimation();
      this.mouthFrame = profile.mouth;
    }

    if (!BLINKABLE_STATES.has(visualState) && this.blinkOverride) {
      window.clearTimeout(this.blinkPhaseTimer);
      this.blinkPhaseTimer = 0;
      this.blinkOverride = null;
      this.scheduleBlink();
    }
    this.drawFace();
    return nextState;
  }

  setStatus(text) {
    this.status.textContent = text;
    this.status.hidden = !text;
  }

  playGesture(name) {
    if (typeof name !== "string" || name.trim().toLowerCase() !== "greeting") return false;
    window.floraAvatarGreetingAt = Date.now();
    window.clearTimeout(this.gestureTimer);
    this.container.classList.remove("is-greeting");
    void this.container.offsetWidth;
    this.container.classList.add("is-greeting");
    window.dispatchEvent(new CustomEvent("flora-avatar:gesture", { detail: { name: "greeting" } }));
    this.gestureTimer = window.setTimeout(() => {
      this.container.classList.remove("is-greeting");
    }, 1400);
    return true;
  }

  setVisemes(weights) {
    if (!weights || typeof weights !== "object" || Array.isArray(weights)) {
      throw new TypeError("Los visemas de Flora deben ser un objeto de pesos.");
    }
    Object.entries(weights).forEach(([name, weight]) => {
      if (!Number.isFinite(weight) || weight < 0 || weight > 1) {
        throw new RangeError(`Peso de visema no válido para ${name}: ${weight}`);
      }
    });
    return false;
  }

  scheduleBlink() {
    if (this.destroyed || this.reducedMotion || this.blinkTimer) return;
    this.blinkTimer = window.setTimeout(() => {
      this.blinkTimer = 0;
      if (!BLINKABLE_STATES.has(this.state)) {
        this.scheduleBlink();
        return;
      }
      this.runBlinkSequence();
    }, randomBetween(3200, 6400));
  }

  runBlinkSequence() {
    const phases = [["half", 65], ["closed", 85], ["half", 70]];
    let phaseIndex = 0;
    const advance = () => {
      if (this.destroyed) return;
      if (this.reducedMotion || !BLINKABLE_STATES.has(this.state)) {
        this.blinkOverride = null;
        this.blinkPhaseTimer = 0;
        this.drawFace();
        this.scheduleBlink();
        return;
      }
      if (phaseIndex >= phases.length) {
        this.blinkOverride = null;
        this.blinkPhaseTimer = 0;
        this.drawFace();
        this.scheduleBlink();
        return;
      }
      const [frame, duration] = phases[phaseIndex];
      this.blinkOverride = frame;
      phaseIndex += 1;
      this.drawFace();
      this.blinkPhaseTimer = window.setTimeout(advance, duration);
    };
    advance();
  }

  stopBlinking() {
    window.clearTimeout(this.blinkTimer);
    window.clearTimeout(this.blinkPhaseTimer);
    this.blinkTimer = 0;
    this.blinkPhaseTimer = 0;
    this.blinkOverride = null;
  }

  startSpeakingAnimation() {
    window.clearTimeout(this.speechTimer);
    this.speechTimer = 0;
    this.mouthFrame = this.reducedMotion ? null : 2;
    this.speechFrameIndex = 0;
    this.drawFace();
    if (this.reducedMotion) return;

    const frames = [2, null, 3, null];
    const advance = () => {
      if (this.destroyed || this.state !== "speaking" || this.reducedMotion) return;
      this.speechFrameIndex = (this.speechFrameIndex + 1) % frames.length;
      this.mouthFrame = frames[this.speechFrameIndex];
      this.drawFace();
      this.speechTimer = window.setTimeout(advance, randomBetween(110, 190));
    };
    this.speechTimer = window.setTimeout(advance, randomBetween(110, 190));
  }

  stopSpeakingAnimation() {
    window.clearTimeout(this.speechTimer);
    this.speechTimer = 0;
  }

  getMouthSprite(column) {
    if (this.mouthSprites.has(column)) return this.mouthSprites.get(column);
    const sprite = document.createElement("canvas");
    sprite.width = 78;
    sprite.height = 30;
    const spriteContext = sprite.getContext("2d");
    if (!spriteContext) return null;
    spriteContext.imageSmoothingEnabled = true;
    spriteContext.imageSmoothingQuality = "high";
    spriteContext.drawImage(
      this.mouthImage,
      column * 362 + 70,
      180 + 110,
      222,
      85,
      0,
      0,
      sprite.width,
      sprite.height,
    );

    const mask = document.createElement("canvas");
    mask.width = sprite.width;
    mask.height = sprite.height;
    const maskContext = mask.getContext("2d");
    if (!maskContext) return null;
    maskContext.filter = "blur(2px)";
    maskContext.fillStyle = "#fff";
    maskContext.beginPath();
    if (typeof maskContext.roundRect === "function") {
      maskContext.roundRect(3, 3, 72, 24, 12);
    } else {
      maskContext.ellipse(39, 15, 37, 14, 0, 0, Math.PI * 2);
    }
    maskContext.fill();
    spriteContext.globalCompositeOperation = "destination-in";
    spriteContext.drawImage(mask, 0, 0);
    spriteContext.globalCompositeOperation = "source-over";
    this.mouthSprites.set(column, sprite);
    return sprite;
  }

  drawFace() {
    if (!this.faceContext) return;
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;
    if (!width || !height) return;
    const pixelRatio = Math.max(1, window.devicePixelRatio || 1);
    const canvasWidth = Math.round(width * pixelRatio);
    const canvasHeight = Math.round(height * pixelRatio);
    if (this.faceCanvas.width !== canvasWidth || this.faceCanvas.height !== canvasHeight) {
      this.faceCanvas.width = canvasWidth;
      this.faceCanvas.height = canvasHeight;
    }

    const context = this.faceContext;
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, width, height);
    if (!this.image.naturalWidth) return;
    const scale = Math.min(width / REFERENCE_SIZE.width, height / REFERENCE_SIZE.height);
    const offsetX = (width - REFERENCE_SIZE.width * scale) / 2;
    const offsetY = (height - REFERENCE_SIZE.height * scale) / 2;
    const profile = EXPRESSION_SHEET_CELLS[this.state] || EXPRESSION_SHEET_CELLS.idle;
    const eyeKey = this.blinkOverride || profile.eyes;
    const eyeFrames = EYE_FRAMES[eyeKey];

    if (this.eyesImage.complete && this.eyesImage.naturalWidth) {
      eyeFrames.forEach((frame, index) => {
        const [row, column, x0, y0, x1, y1] = frame;
        const [x, y, eyeWidth, eyeHeight] = EYE_DESTINATIONS[index];
        context.drawImage(
          this.eyesImage,
          column * 384 + x0,
          EYE_ROW_STARTS[row] + y0,
          x1 - x0,
          y1 - y0,
          offsetX + x * scale,
          offsetY + y * scale,
          eyeWidth * scale,
          eyeHeight * scale,
        );
      });
    }

    if (this.mouthFrame !== null && this.mouthImage.complete && this.mouthImage.naturalWidth) {
      const mouthSprite = this.getMouthSprite(this.mouthFrame);
      if (mouthSprite) {
        context.drawImage(
          mouthSprite,
          offsetX + 496 * scale,
          offsetY + 175 * scale,
          78 * scale,
          30 * scale,
        );
      }
    }
  }

  destroy() {
    this.destroyed = true;
    window.clearTimeout(this.gestureTimer);
    this.stopBlinking();
    this.stopSpeakingAnimation();
    this.image.removeEventListener("load", this.handleImageLoad);
    this.image.removeEventListener("error", this.handleImageError);
    this.faceImageBindings.forEach(({ image, handleLoad, handleError }) => {
      image.removeEventListener("load", handleLoad);
      image.removeEventListener("error", handleError);
    });
    if (this.motionPreference.removeEventListener) {
      this.motionPreference.removeEventListener("change", this.handleMotionPreferenceChange);
    } else {
      this.motionPreference.removeListener(this.handleMotionPreferenceChange);
    }
    if (this.resizeObserver) {
      this.resizeObserver.disconnect();
    } else {
      window.removeEventListener("resize", this.handleResize);
    }
    this.container.classList.remove("is-speaking", "is-greeting");
  }
}

const avatars = [...document.querySelectorAll("[data-flora-avatar]")].map((container) => {
  const avatar = new FloraAvatar(container);
  container.floraAvatar = avatar;
  return avatar;
});

window.floraAvatars = avatars;
if (avatars.length) window.floraAvatar = avatars[0];
