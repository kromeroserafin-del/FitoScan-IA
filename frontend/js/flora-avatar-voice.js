const VISEME_FOR_VOWEL = {
  a: "aa",
  e: "ee",
  i: "ih",
  o: "oh",
  u: "ou",
};
const VISEMES = ["aa", "ih", "ou", "ee", "oh"];
const SPEAKING_STATES = new Set(["speaking", "speaking_explain"]);
const VOWEL_PATTERN = /[aeiou]/g;
const normalize = (text) => String(text || "")
  .normalize("NFD")
  .replace(/[\u0300-\u036f]/g, "")
  .toLowerCase();

export class FloraAvatarVoice {
  constructor() {
    this.state = "idle";
    this.text = "";
    this.startedAt = 0;
    this.charIndex = -1;
    this.lastBoundaryAt = 0;
    this.boundaryViseme = null;
  }

  setState(state, detail = {}, now = performance.now()) {
    const text = typeof detail.speechText === "string" ? detail.speechText : "";
    if (SPEAKING_STATES.has(state)) {
      if (text && text !== this.text) {
        this.text = text;
        this.startedAt = now;
        this.charIndex = -1;
        this.boundaryViseme = null;
      } else if (!this.startedAt) {
        this.startedAt = now;
      }
      if (Number.isInteger(detail.charIndex) && detail.charIndex >= 0) {
        this.charIndex = detail.charIndex;
        this.lastBoundaryAt = now;
        this.boundaryViseme = this.findVisemeAt(detail.charIndex);
      }
    } else {
      this.startedAt = 0;
      this.boundaryViseme = null;
      this.charIndex = -1;
    }
    this.state = state;
  }

  findVisemeAt(index) {
    const source = normalize(this.text);
    const following = source.slice(index, index + 16);
    const nextVowel = following.match(VOWEL_PATTERN);
    if (nextVowel) return VISEME_FOR_VOWEL[nextVowel[0]];
    const previous = source.slice(Math.max(0, index - 8), index).match(/[aeiou]/g);
    return previous ? VISEME_FOR_VOWEL[previous[previous.length - 1]] : null;
  }

  getWeights(now = performance.now()) {
    const weights = Object.fromEntries(VISEMES.map((name) => [name, 0]));
    if (!SPEAKING_STATES.has(this.state) || !this.startedAt) return weights;

    let viseme = this.boundaryViseme;
    if (!viseme || now - this.lastBoundaryAt > 850) {
      const vowels = normalize(this.text).match(VOWEL_PATTERN) || [];
      const fallbackSequence = vowels.map((vowel) => VISEME_FOR_VOWEL[vowel]);
      if (fallbackSequence.length) {
        const step = Math.floor((now - this.startedAt) / 165);
        viseme = fallbackSequence[step % fallbackSequence.length];
      } else {
        viseme = VISEMES[Math.floor((now - this.startedAt) / 170) % VISEMES.length];
      }
    }

    const currentCharacter = normalize(this.text)[this.charIndex] || "";
    if (/[,.!?;:]/.test(currentCharacter) && now - this.lastBoundaryAt < 220) return weights;
    const pulse = 0.54 + Math.abs(Math.sin((now - this.startedAt) * 0.018)) * 0.28;
    if (viseme) weights[viseme] = pulse;
    return weights;
  }
}
