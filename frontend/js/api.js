// Cliente HTTP central para consumir la API REST de FastAPI.
// Adjunta automáticamente el token JWT; si el servidor lo rechaza, cierra la sesión local.
const FitoscanAPI = (() => {
  let pageGeneration = 0;
  let sessionRedirectStarted = false;
  const cropUpdates = typeof BroadcastChannel === "function" ? new BroadcastChannel("fitoscan-cultivos") : null;

  async function notifyCropUpdate(pending) {
    const result = await pending;
    cropUpdates?.postMessage("updated");
    return result;
  }

  window.addEventListener("pagehide", () => {
    pageGeneration += 1;
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) pageGeneration += 1;
  });

  function getToken() {
    return localStorage.getItem("fitoscan_token");
  }

  function isStaleRequest(generation) {
    return generation !== pageGeneration;
  }

  function navigationChangedError() {
    const error = new Error("La solicitud terminó después de cambiar de página.");
    error.navigationChanged = true;
    return error;
  }

  function ensureCurrentPage(generation) {
    if (isStaleRequest(generation)) throw navigationChangedError();
  }

  function expireSession(generation, requestToken) {
    ensureCurrentPage(generation);
    if (!requestToken || getToken() !== requestToken) throw navigationChangedError();
    if (!sessionRedirectStarted) {
      sessionRedirectStarted = true;
      fitoscanClearSession().finally(() => window.location.replace("index.html"));
    }
    const error = new Error("Sesión expirada");
    error.sessionExpired = true;
    throw error;
  }

  function mensajeDeError(data, status) {
    const detalle = data && data.detail;
    if (Array.isArray(detalle)) return detalle.map((d) => d.msg).join(". ");
    return detalle || `Error HTTP ${status}`;
  }

  async function request(path, { method = "GET", body, isForm = false, auth = true, signal, keepalive = false } = {}) {
    const requestGeneration = pageGeneration;
    const requestToken = auth ? getToken() : null;
    const headers = {};
    if (!isForm) headers["Content-Type"] = "application/json";
    if (auth) {
      if (requestToken) headers["Authorization"] = `Bearer ${requestToken}`;
    }

    let response;
    try {
      response = await fetch(`${FITOSCAN_CONFIG.API_BASE_URL}${path}`, {
        method,
        headers,
        signal,
        keepalive,
        body: isForm ? body : body ? JSON.stringify(body) : undefined,
      });
    } catch (netErr) {
      if (isStaleRequest(requestGeneration)) throw navigationChangedError();
      if (signal?.aborted) throw netErr;
      console.error(`[FitoscanAPI] No se pudo conectar con el servidor en ${path}:`, netErr);
      const err = new Error("No se pudo conectar con el servidor de FitoScan. Verifica que esté encendido.");
      err.sinServidor = true;
      throw err;
    }

    ensureCurrentPage(requestGeneration);
    const data = await response.json().catch(() => ({}));
    ensureCurrentPage(requestGeneration);

    if (response.status === 401 && auth) {
      expireSession(requestGeneration, requestToken);
    }

    if (!response.ok) {
      console.error(`[FitoscanAPI] Error HTTP ${response.status} en ${path}:`, data.detail || data);
      const error = new Error(response.status === 401 ? "Correo/usuario o contraseña incorrectos." : mensajeDeError(data, response.status));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  async function requestImage(path, raw = false) {
    const requestGeneration = pageGeneration;
    const token = getToken();
    if (!token) throw new Error("La sesión no está disponible");
    let response;
    try {
      response = await fetch(`${FITOSCAN_CONFIG.API_BASE_URL}${path}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
    } catch (netErr) {
      if (isStaleRequest(requestGeneration)) throw navigationChangedError();
      console.error(`[FitoscanAPI] No se pudo cargar la imagen en ${path}:`, netErr);
      throw new Error("No se pudo conectar con el servidor de FitoScan. Verifica que esté encendido.");
    }
    ensureCurrentPage(requestGeneration);
    if (response.status === 401) {
      expireSession(requestGeneration, token);
    }
    if (!response.ok) throw new Error(`No se pudo cargar la imagen (HTTP ${response.status})`);
    const blob = await response.blob();
    ensureCurrentPage(requestGeneration);
    return raw ? blob : URL.createObjectURL(blob);
  }

  return {
    login: (username, password) =>
      request("/auth/login", { method: "POST", body: { username, password }, auth: false }),

    registro: (datos) => request("/auth/registro", { method: "POST", body: datos, auth: false }),

    solicitarRecuperacion: (correo) =>
      request("/auth/recuperar", { method: "POST", body: { correo }, auth: false }),

    restablecerPassword: (datos) =>
      request("/auth/restablecer", { method: "POST", body: datos, auth: false }),

    perfil: () => request("/usuarios/me"),

    estadoChatbot: () => request("/chatbot/estado", { auth: false }),

    estadoDiagnostico: () => request("/diagnostico/estado"),

    diagnosticar: (formData, signal) =>
      request("/diagnostico/analizar", { method: "POST", body: formData, isForm: true, signal }),

    iniciarTrabajoDiagnostico: (id, body, signal) =>
      request(`/diagnostico/trabajos/${encodeURIComponent(id)}`, { method: "PUT", body, isForm: true, signal }),

    consultarTrabajoDiagnostico: (id, signal) =>
      request(`/diagnostico/trabajos/${encodeURIComponent(id)}`, { signal }),

    obtenerDiagnostico: (id, signal) => request(`/diagnostico/${encodeURIComponent(id)}`, { signal }),

    obtenerImagenDiagnostico: (id, tipo = "imagen", raw = false) =>
      requestImage(`/diagnostico/${encodeURIComponent(id)}/${tipo}`, raw),

    obtenerConversacion: (id) => request(`/chatbot/conversaciones/${encodeURIComponent(id)}`),

    guardarConsultaClimatica: (body) => request("/clima/consultas", { method: "POST", body }),

    obtenerConsultaClimatica: (id) => request(`/clima/consultas/${encodeURIComponent(id)}`),

    obtenerDiagnosticos: () => request("/historial/"),

    iniciarSeguimiento: (formData) =>
      notifyCropUpdate(request("/seguimiento/iniciar", { method: "POST", body: formData, isForm: true })),

    agregarRegistroSeguimiento: (id, formData) =>
      notifyCropUpdate(request(`/seguimiento/${encodeURIComponent(id)}/registro`, { method: "POST", body: formData, isForm: true })),

    guardarTratamientoSeguimiento: (id, datos) =>
      request(`/seguimiento/${encodeURIComponent(id)}/tratamiento`, { method: "POST", body: datos }),

    obtenerSeguimientos: (archivados = false) => request(`/seguimiento/?archivados=${archivados}`),

    obtenerSeguimiento: (id) => request(`/seguimiento/${encodeURIComponent(id)}`),

    actualizarSeguimiento: (id, datos) =>
      notifyCropUpdate(request(`/seguimiento/${encodeURIComponent(id)}`, { method: "PATCH", body: datos })),

    restaurarSeguimiento: (id) =>
      notifyCropUpdate(request(`/seguimiento/${encodeURIComponent(id)}/restaurar`, { method: "POST" })),

    eliminarSeguimiento: (id) =>
      notifyCropUpdate(request(`/seguimiento/${encodeURIComponent(id)}`, { method: "DELETE" })),

    obtenerImagenSeguimiento: (id, registro) =>
      requestImage(`/seguimiento/${encodeURIComponent(id)}/imagen/${encodeURIComponent(registro)}`),

    obtenerMascaraSeguimiento: (id, registro) =>
      requestImage(`/seguimiento/${encodeURIComponent(id)}/mascara/${encodeURIComponent(registro)}`),

    obtenerClima: (lat, lon, cultivo = "", dias = 3) =>
      request(`/clima/actual?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}&cultivo=${encodeURIComponent(cultivo)}&dias=${encodeURIComponent(dias)}`),

    obtenerClimaCultivo: (id, dias = 3) =>
      request(`/clima/cultivo/${encodeURIComponent(id)}?dias=${encodeURIComponent(dias)}`),

    obtenerAlertas: (generar = true) => request(`/alertas?generar=${generar ? "true" : "false"}`),

    marcarAlertaLeida: (id) => request(`/alertas/${encodeURIComponent(id)}/leer`, { method: "POST" }),

    marcarAlertasLeidas: () => request(`/alertas/leer-todas`, { method: "POST" }),

    alCambiarCultivos: (listener) => cropUpdates?.addEventListener("message", listener),

    obtenerEstadisticas: () => request("/panel/estadisticas"),

    obtenerActividad: (tipo = "todo") => request(`/historial/actividad?tipo=${encodeURIComponent(tipo)}`),

    enviarMensajeChat: (mensaje, conversationId, diagnosticoId, cultivoId, nuevaId) =>
      request("/chatbot/mensaje", {
        method: "POST",
        body: { mensaje, conversation_id: conversationId, diagnostico_id: diagnosticoId, cultivo_id: cultivoId,
          nueva_conversacion_id: nuevaId },
        keepalive: true,
      }),

    obtenerEstadisticasAdmin: () => request("/admin/estadisticas"),

    obtenerUsuarios: () => request("/admin/usuarios"),
  };
})();
