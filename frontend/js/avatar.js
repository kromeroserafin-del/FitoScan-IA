// Conecta los estados de conversación y voz con el componente visual de Flora.
const FitoscanAvatar = (() => {
  const statusEl = document.getElementById("avatar-status");
  let transientStateTimer = 0;
  let currentState = "idle";

  function setState(state, text, returnToIdleAfter = 0, eventData = {}) {
    window.clearTimeout(transientStateTimer);
    currentState = state;
    if (statusEl && text) statusEl.textContent = text;
    if (window.floraAvatar) window.floraAvatar.setState(state, eventData);
    else {
      window.dispatchEvent(new CustomEvent("flora-avatar:statechange", {
        detail: { ...eventData, state },
      }));
    }
    if (returnToIdleAfter) {
      transientStateTimer = window.setTimeout(
        () => setState("idle", "Esperando tu consulta"),
        returnToIdleAfter,
      );
    }
  }

  function attention() { readingInput(); }
  function readingInput() { setState("reading_input", "Leyendo tu consulta..."); }
  function waiting() { setState("waiting", "Esperando que termines de escribir..."); }
  function listening() { setState("listening_close", "Escuchando..."); }
  function finishListening() {
    if (["listening_close", "listening_kneel"].includes(currentState)) {
      setState("standing_up", "Volviendo a una postura relajada", 750);
    }
  }
  function think() {
    setState("thinking", "Pensando...");
  }
  function greet() {
    setState("greeting", "Hola, soy Flora.", 1900);
    if (window.floraAvatar) window.floraAvatar.playGesture("greeting");
    else {
      window.floraAvatarGreetingAt = Date.now();
      window.dispatchEvent(new CustomEvent("flora-avatar:gesture", { detail: { name: "greeting" } }));
    }
  }
  function talking(speechText = "", charIndex = -1) {
    setState("speaking_explain", "Hablando...", 0, { speechText, charIndex });
  }
  function paused() { setState("paused", "Voz en pausa"); }
  function idle() { setState("idle", "Esperando tu consulta"); }
  function success(contextText = "") {
    setState("success", "Respuesta recibida.", 1800, { contextText });
  }
  function error() { setState("error", "No se pudo completar la consulta.", 2400); }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", greet, { once: true });
  } else {
    greet();
  }

  return {
    attention,
    readingInput,
    waiting,
    listening,
    finishListening,
    think,
    talking,
    paused,
    idle,
    success,
    error,
  };
})();
