// Estadísticas del panel principal: se consultan al backend con los datos del usuario autenticado.
document.addEventListener("DOMContentLoaded", async () => {
  const user = fitoscanCurrentUser();
  document.getElementById("welcome-name").textContent = user.nombre;

  const idsDeEstadisticas = [
    "stat-diagnosticos", "stat-plantas", "stat-saludables", "stat-alertas",
    "stat-consultas", "stat-seguimientos", "stat-cultivos", "stat-mejora", "stat-observacion",
  ];
  idsDeEstadisticas.forEach((id) => {
    const elemento = document.getElementById(id);
    if (elemento) elemento.textContent = "—";
  });

  function pintar(stats) {
    document.getElementById("stat-diagnosticos").textContent = stats.diagnosticos_realizados ?? 0;
    document.getElementById("stat-plantas").textContent = stats.plantas_registradas ?? 0;
    document.getElementById("stat-saludables").textContent = stats.diagnosticos_saludables ?? 0;
    document.getElementById("stat-alertas").textContent = stats.alertas_enfermedad ?? 0;
    document.getElementById("stat-consultas").textContent = stats.consultas_flora ?? 0;
    document.getElementById("stat-seguimientos").textContent = stats.seguimientos_realizados ?? 0;
    document.getElementById("stat-cultivos").textContent = stats.cultivos_registrados ?? 0;
    document.getElementById("stat-mejora").textContent = stats.cultivos_en_mejora ?? 0;
    document.getElementById("stat-observacion").textContent = stats.plantas_en_observacion ?? 0;
  }

  async function configurarAdministracion() {
    const modulo = document.getElementById("admin-module");
    try {
      const perfil = await FitoscanAPI.perfil();
      localStorage.setItem("fitoscan_user", JSON.stringify(perfil));
      if (perfil.rol !== "administrador") return;
      modulo.classList.remove("hidden");

      const boton = document.getElementById("admin-stats-btn");
      boton.addEventListener("click", async () => {
        const error = document.getElementById("admin-error");
        try {
          const adminStats = await FitoscanAPI.obtenerEstadisticasAdmin();
          error.style.display = "none";
          boton.textContent = `${adminStats.total_diagnosticos ?? 0} diagnósticos · ${adminStats.usuarios_activos ?? 0} usuarios activos`;
        } catch (err) {
          fitoscanShow(error, `No se pudo cargar el centro de administración: ${err.message}`);
        }
      });
    } catch (err) {
      console.warn("No se pudo validar el perfil administrativo", err);
    }
  }

  async function actualizarEstadoDiagnostico() {
    const estadoEl = document.getElementById("diagnosis-status");
    if (!estadoEl) return;
    try {
      const estado = await FitoscanAPI.estadoDiagnostico();
      const cnnLocal = !!(estado.modelo_planta && estado.modelo_enfermedad);
      if (cnnLocal) {
        estadoEl.textContent = "Motor visual CNN local disponible";
        estadoEl.className = "status-line status-line--ready";
      } else if (estado.disponible && estado.fuente_activa === "gemini_vision") {
        estadoEl.textContent = "Análisis visual temporal por Gemini; modelo CNN local pendiente de validación";
        estadoEl.className = "status-line status-line--pending";
      } else if (estado.disponible) {
        estadoEl.textContent = "Motor visual disponible";
        estadoEl.className = "status-line status-line--ready";
      } else {
        estadoEl.textContent = "Diagnóstico automático pendiente: modelos CNN no disponibles";
        estadoEl.className = "status-line status-line--pending";
      }
    } catch (err) {
      estadoEl.textContent = "Estado del modelo no disponible por ahora";
      estadoEl.className = "status-line status-line--error";
    }
  }

  async function actualizarAlertas() {
    try {
      const data = await FitoscanAPI.obtenerAlertas(true);
      const total = data.no_leidas ?? data.total ?? 0;
      const el = document.getElementById("stat-alertas");
      if (el) el.textContent = total;
      const modulo = document.querySelector("#stat-alertas")?.closest(".dashboard-module")?.querySelector(".text-muted strong");
      // no-op: main stat updated
    } catch (err) {
      console.warn("No se pudieron cargar alertas reales", err);
    }
  }

  let versionEstadisticas = 0;
  async function actualizar() {
    const version = ++versionEstadisticas;
    try {
      const stats = await FitoscanAPI.obtenerEstadisticas();
      if (version !== versionEstadisticas) return;
      pintar(stats);
      document.getElementById("stats-error").style.display = "none";
      actualizarAlertas();
    } catch (err) {
      if (version !== versionEstadisticas || err.navigationChanged) return;
      idsDeEstadisticas.forEach((id) => {
        const elemento = document.getElementById(id);
        if (elemento) elemento.textContent = "—";
      });
      fitoscanShow(document.getElementById("stats-error"), `No se pudieron cargar las estadísticas: ${err.message}`);
    }
  }

  FitoscanAPI.alCambiarCultivos(actualizar);
  await actualizar();
  await actualizarEstadoDiagnostico();
  await configurarAdministracion();
  // Se refrescan al volver a la pestaña y cada minuto.
  document.addEventListener("visibilitychange", () => { if (!document.hidden) actualizar(); });
  // Al volver con el botón Atrás el navegador puede mostrar la página en caché: se vuelve a consultar.
  window.addEventListener("pageshow", (e) => { if (e.persisted) actualizar(); });
  setInterval(actualizar, 60000);
});
