// Chatbot agrícola inteligente Flora: texto + voz (Speech-to-Text / Text-to-Speech),
// memoria de conversación y contexto del último diagnóstico realizado.
const MENSAJE_SIN_SERVIDOR =
  "No me puedo comunicar con el servidor de FitoScan. Asegúrate de que el backend esté encendido " +
  "(ejecuta iniciar_fitoscan.bat y deja esa ventana abierta) y vuelve a intentarlo.";

document.addEventListener("DOMContentLoaded", () => {
  if (!window.FITOSCAN_AUTHORIZED) return;
  const messagesEl = document.getElementById("chat-messages");
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("chat-send");
  const micBtn = document.getElementById("mic-btn");
  const ttsAutoToggle = document.getElementById("tts-auto");
  const ttsPlayBtn = document.getElementById("tts-play");
  const ttsPauseBtn = document.getElementById("tts-pause");
  const ttsStopBtn = document.getElementById("tts-stop");
  const ttsStatus = document.getElementById("tts-status");

  let ultimaRespuestaTexto = "";
  let generationVoz = 0;
  const synthesis = window.speechSynthesis;
  const ttsSupported = Boolean(synthesis && typeof window.SpeechSynthesisUtterance === "function");
  ttsPlayBtn.disabled = true;
  ttsPauseBtn.disabled = true;
  ttsStopBtn.disabled = true;

  const currentUserId = fitoscanCurrentUser().id || 0;
  const params = new URLSearchParams(location.search);
  const positiveId = (key) => /^[1-9]\d*$/.test(params.get(key) || "") ? Number(params.get(key)) : null;
  const diagnosticId = positiveId("diagnostico");
  const cropId = positiveId("cultivo");
  let conversationId = params.get("conversacion");
  let conversationReady = !conversationId;
  const conversationTitle = document.getElementById("chat-conversation-title");
  const AUTO_VOICE_KEY = `fitoscan_chat_voice_auto_${currentUserId}`;
  let inputPauseTimer = 0;
  ttsAutoToggle.checked = localStorage.getItem(AUTO_VOICE_KEY) !== "false";
  if (!ttsSupported) {
    ttsAutoToggle.disabled = true;
    ttsPlayBtn.disabled = true;
    ttsPauseBtn.disabled = true;
    ttsStopBtn.disabled = true;
    ttsStatus.textContent = "Este navegador no admite lectura en voz alta.";
  }
  if (conversationId) loadConversation();
  else {
    renderMessage({
      role: "bot",
      texto: "¡Hola! Soy Flora, tu asistente agrícola. ¿En qué puedo ayudarte hoy?",
    });
    if (diagnosticId) conversationTitle.textContent = "Consulta sobre el diagnóstico #" + diagnosticId;
    if (cropId) conversationTitle.textContent = "Consulta sobre el cultivo #" + cropId;
    verificarEstadoAsistente();
  }

  async function loadConversation() {
    sendBtn.disabled = true;
    conversationTitle.textContent = "Cargando conversación…";
    try {
      const saved = await FitoscanAPI.obtenerConversacion(conversationId);
      conversationTitle.textContent = saved.titulo;
      if (saved.diagnostico_id) conversationTitle.textContent += " · Diagnóstico #" + saved.diagnostico_id;
      if (!saved.contexto) conversationTitle.textContent += " · El contexto original no está disponible. Se recuperaron los mensajes guardados.";
      for (const turn of saved.mensajes) {
        agregarMensaje("user", turn.mensaje);
        agregarMensaje("bot", turn.respuesta);
      }
      ultimaRespuestaTexto = textoParaVoz(saved.mensajes.at(-1)?.respuesta || "");
      ttsPlayBtn.disabled = !ultimaRespuestaTexto;
      conversationReady = true;
      sendBtn.disabled = false;
    } catch (error) {
      conversationTitle.textContent = error.message;
    }
  }

  // Comprueba al abrir la página si el servidor está encendido y si la IA está configurada.
  async function verificarEstadoAsistente() {
    try {
      const estado = await FitoscanAPI.estadoChatbot();
      if (estado && !estado.ia_configurada) {
        renderMessage({
          role: "bot-error",
          texto: "⚠️ El servidor está encendido, pero falta la clave de IA. Abre backend/.env, pega tu clave en AI_API_KEY y reinicia el servidor.",
        });
        FitoscanAvatar.error();
      }
    } catch (err) {
      renderMessage({ role: "bot-error", texto: MENSAJE_SIN_SERVIDOR });
      FitoscanAvatar.error();
    }
  }

  sendBtn.addEventListener("click", () => enviarMensaje(input.value));
  input.addEventListener("focus", () => FitoscanAvatar.readingInput());
  input.addEventListener("input", () => {
    window.clearTimeout(inputPauseTimer);
    FitoscanAvatar.readingInput();
    if (input.value.trim()) {
      inputPauseTimer = window.setTimeout(() => {
        if (document.activeElement === input && input.value.trim() && !sendBtn.disabled) {
          FitoscanAvatar.waiting();
        }
      }, 950);
    }
  });
  input.addEventListener("blur", () => {
    window.clearTimeout(inputPauseTimer);
    if (input.value.trim()) FitoscanAvatar.waiting();
    else FitoscanAvatar.idle();
  });
  input.addEventListener("keypress", (e) => {
    if (e.key === "Enter") enviarMensaje(input.value);
  });

  // ---------------- Reconocimiento de voz (Speech To Text) ----------------
  const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
  let reconocimiento = null;
  let escuchando = false;

  if (SpeechRecognitionAPI) {
    reconocimiento = new SpeechRecognitionAPI();
    reconocimiento.lang = "es-ES";
    reconocimiento.continuous = false;
    reconocimiento.interimResults = false;

    reconocimiento.onstart = () => {
      escuchando = true;
      micBtn.classList.add("listening");
      FitoscanAvatar.listening();
    };

    reconocimiento.onresult = (event) => {
      const texto = event.results[0][0].transcript;
      input.value = texto;
      enviarMensaje(texto); // al terminar de hablar, la consulta se envía automáticamente
    };

    reconocimiento.onerror = () => {
      FitoscanAvatar.error();
    };

    reconocimiento.onend = () => {
      escuchando = false;
      micBtn.classList.remove("listening");
      FitoscanAvatar.finishListening();
    };
  } else {
    micBtn.disabled = true;
    micBtn.title = "Tu navegador no soporta reconocimiento de voz";
  }

  micBtn.addEventListener("click", () => {
    if (!reconocimiento || escuchando) return;
    reconocimiento.start();
  });

  // ---------------- Síntesis de voz (Text To Speech) ----------------
  function seleccionarVozEspanola() {
    if (!ttsSupported) return null;
    const voces = synthesis.getVoices().filter((voz) => /^es(?:-|$)/i.test(voz.lang || ""));
    const nombresFemeninos = /\b(?:female|woman|mujer|helena|laura|sabina|paulina|monica|dalia|lucia|elvira|maria|carmen|irene|sofia|valentina|angelica)\b/i;
    return voces
      .map((voz) => {
        const idioma = (voz.lang || "").toLowerCase().replace("_", "-");
        const nombre = String(voz.name || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
        const femenina = String(voz.gender || "").toLowerCase() === "female" || nombresFemeninos.test(nombre);
        const prioridadIdioma = idioma === "es-es" ? 20 : idioma === "es-mx" ? 19 : 10;
        return { voz, puntuacion: (femenina ? 100 : 0) + prioridadIdioma + (voz.default ? 1 : 0) };
      })
      .sort((a, b) => b.puntuacion - a.puntuacion)[0]?.voz || null;
  }

  function actualizarControlesVoz(estado) {
    const hablando = estado === "hablando" || estado === "pausado";
    ttsPauseBtn.disabled = !hablando;
    ttsStopBtn.disabled = !hablando;
    ttsPauseBtn.textContent = estado === "pausado" ? "▶ Continuar voz" : "⏸ Pausar voz";
  }

  function leerEnVoz(texto) {
    if (!ttsSupported || !texto) return;
    const generation = ++generationVoz;
    synthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(texto);
    const voz = seleccionarVozEspanola();
    utterance.lang = voz ? voz.lang : "es-ES";
    if (voz) utterance.voice = voz;
    utterance.rate = 1;
    ttsStatus.textContent = voz
      ? `Voz: ${voz.name}`
      : "No hay voces españolas instaladas; se usará la voz predeterminada del navegador.";
    ttsStopBtn.disabled = false;
    ttsPauseBtn.disabled = true;
    utterance.onstart = () => {
      if (generation !== generationVoz) return;
      actualizarControlesVoz("hablando");
      ttsStatus.textContent = voz ? `Hablando con ${voz.name}.` : "Hablando con la voz predeterminada.";
      FitoscanAvatar.talking(texto, 0);
    };
    utterance.onboundary = (event) => {
      if (generation !== generationVoz || !Number.isInteger(event.charIndex)) return;
      FitoscanAvatar.talking(texto, event.charIndex);
    };
    utterance.onend = () => {
      if (generation !== generationVoz) return;
      actualizarControlesVoz("lista");
      ttsStatus.textContent = "Lectura finalizada.";
      FitoscanAvatar.idle();
    };
    utterance.onerror = (event) => {
      if (generation !== generationVoz) return;
      actualizarControlesVoz("lista");
      ttsStatus.textContent = `No se pudo reproducir la voz (${event.error || "error de síntesis"}).`;
      console.error("[Chatbot] Falló la síntesis de voz:", event.error || event);
      FitoscanAvatar.error();
    };
    try {
      synthesis.speak(utterance);
    } catch (error) {
      if (generation !== generationVoz) return;
      actualizarControlesVoz("lista");
      ttsStatus.textContent = "No se pudo iniciar la reproducción de voz.";
      console.error("[Chatbot] No se pudo iniciar la síntesis de voz:", error);
      FitoscanAvatar.error();
    }
  }

  function pausarOReanudarVoz() {
    if (!ttsSupported) return;
    if (synthesis.paused) {
      synthesis.resume();
      actualizarControlesVoz("hablando");
      ttsStatus.textContent = "Hablando...";
      FitoscanAvatar.talking();
    } else if (synthesis.speaking) {
      synthesis.pause();
      actualizarControlesVoz("pausado");
      ttsStatus.textContent = "Voz en pausa.";
      FitoscanAvatar.paused();
    }
  }

  function detenerVoz() {
    if (!ttsSupported) return;
    generationVoz += 1;
    synthesis.cancel();
    actualizarControlesVoz("lista");
    ttsStatus.textContent = "Voz detenida.";
    FitoscanAvatar.idle();
  }

  if (ttsSupported) {
    ttsPlayBtn.addEventListener("click", () => leerEnVoz(ultimaRespuestaTexto));
    ttsPauseBtn.addEventListener("click", pausarOReanudarVoz);
    ttsStopBtn.addEventListener("click", detenerVoz);
    ttsAutoToggle.addEventListener("change", () => {
      localStorage.setItem(AUTO_VOICE_KEY, String(ttsAutoToggle.checked));
      ttsStatus.textContent = ttsAutoToggle.checked
        ? "Lectura automática activada para las respuestas reales."
        : "Lectura automática desactivada.";
    });
  }

  async function enviarMensaje(textoIngresado) {
    const texto = (textoIngresado || "").trim();
    if (!texto || sendBtn.disabled || !conversationReady) return;

    window.clearTimeout(inputPauseTimer);
    agregarMensaje("user", texto);
    detenerVoz();
    ultimaRespuestaTexto = "";
    ttsPlayBtn.disabled = true;
    input.value = "";
    if (ttsSupported) ttsStatus.textContent = "Esperando la respuesta...";
    FitoscanAvatar.think();

    let respuestaTexto;
    let esError = false;
    sendBtn.disabled = true;
    const escribiendo = mostrarEscribiendo();

    try {
      const respuesta = await FitoscanAPI.enviarMensajeChat(texto, conversationId, diagnosticId, cropId);
      if (!respuesta || !respuesta.respuesta) throw new Error("Respuesta vacía del servidor");
      respuestaTexto = respuesta.respuesta;
      if (!respuesta.error && !conversationId) {
        conversationId = respuesta.conversation_id;
        window.history.replaceState(null, "", "chatbot.html?conversacion=" + encodeURIComponent(conversationId));
        if (!conversationTitle.textContent) conversationTitle.textContent = texto.slice(0, 90);
      }
      esError = !!respuesta.error; // aviso del servidor (IA sin clave, sin internet, límite, etc.)
    } catch (err) {
      // El error técnico ya se registró en consola dentro de FitoscanAPI (fetch/HTTP/JSON/auth).
      console.error("[Chatbot] No se pudo obtener respuesta de la IA:", err);
      respuestaTexto = err?.sinServidor ? MENSAJE_SIN_SERVIDOR
        : err?.message || "Ocurrió un error al consultar a Flora. Inténtalo nuevamente.";
      input.value = texto;
      esError = true;
    } finally {
      escribiendo.remove();
      sendBtn.disabled = false;
      input.focus();
    }

    agregarMensaje(esError ? "bot-error" : "bot", respuestaTexto);

    if (esError) {
      ultimaRespuestaTexto = "";
      ttsPlayBtn.disabled = true;
      if (ttsSupported) ttsStatus.textContent = "No hay una respuesta disponible para leer.";
      FitoscanAvatar.error();
      return;
    }

    ultimaRespuestaTexto = textoParaVoz(respuestaTexto);
    ttsPlayBtn.disabled = false;
    FitoscanAvatar.success(respuestaTexto);
    if (ttsAutoToggle.checked && ttsSupported) leerEnVoz(ultimaRespuestaTexto);
    else {
      if (ttsSupported) ttsStatus.textContent = "Respuesta lista para escuchar.";
    }
  }

  function agregarMensaje(role, texto) {
    const mensaje = { role, texto };
    renderMessage(mensaje);
  }

  function renderMessage(mensaje) {
    const bubble = document.createElement("div");
    bubble.className = `chat-bubble ${mensaje.role}`;
    if (mensaje.role === "bot") {
      bubble.innerHTML = formatearRespuesta(mensaje.texto);
    } else {
      bubble.textContent = mensaje.texto;
    }
    messagesEl.appendChild(bubble);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function mostrarEscribiendo() {
    const bubble = document.createElement("div");
    bubble.className = "chat-bubble bot typing";
    bubble.innerHTML = "<span></span><span></span><span></span>";
    messagesEl.appendChild(bubble);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return bubble;
  }

  // Convierte el Markdown básico que devuelve la IA (**negrita**, listas) en HTML seguro.
  function formatearRespuesta(texto) {
    const escapado = String(texto)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    return escapado
      .replace(/^#{1,6}\s*(.+)$/gm, "<strong>$1</strong>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/^\s*[*-]\s+/gm, "• ")
      .replace(/\n/g, "<br>");
  }

  // Texto limpio (sin símbolos de Markdown) para la lectura en voz alta.
  function textoParaVoz(texto) {
    return String(texto).replace(/[*#_`]/g, "").replace(/^\s*[-•]\s+/gm, "");
  }
});

