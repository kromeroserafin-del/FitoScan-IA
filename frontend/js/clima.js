document.addEventListener("DOMContentLoaded", () => {
  if (!window.FITOSCAN_AUTHORIZED) return;
  const form = document.getElementById("clima-form");
  const lat = document.getElementById("lat");
  const lon = document.getElementById("lon");
  const cultivo = document.getElementById("cultivo");
  const estado = document.getElementById("clima-estado");
  const resultado = document.getElementById("clima-resultado");
  const search = document.getElementById("location-search");
  const searchInput = document.getElementById("location-query");
  const searchResults = document.getElementById("location-results");
  const gps = document.getElementById("btn-ubicacion");
  const refresh = document.getElementById("btn-actualizar-ubicacion");
  const submit = document.getElementById("clima-consultar");
  const params = new URLSearchParams(location.search);
  const memoria = FitoscanSesion.modulo("clima");
  const anterior = memoria.leer();
  const requestedCrop = params.get("cultivo");
  const requestedSnapshot = params.get("consulta");
  let cropId = null;
  let snapshotId = null;
  let daysRequested = 5;
  let busy = false;
  let locationName = "";
  let requestVersion = 0;
  let locationVersion = 0;
  let searchVersion = 0;

  function guardarActividad() {
    memoria.actualizar({ lat: lat.value, lon: lon.value, cultivo: cultivo.value, cropId,
      snapshotId, daysRequested, locationName, texto: searchInput.value,
      vista: updateMap.vista() || memoria.leer().vista });
  }

  function setEstado(message, error = false, busy = false) {
    estado.textContent = message;
    estado.className = error ? "weather-error" : "text-muted";
    estado.classList.toggle("weather-loading", busy);
  }

  function selected(name = "", editando = true) {
    locationVersion++;
    requestVersion++;
    resultado.replaceChildren();
    locationName = name;
    cropId = null;
    snapshotId = null;
    submit.textContent = "Consultar clima";
    setEstado("Ubicación seleccionada. Pulsa Consultar clima.");
    if (editando && new URLSearchParams(location.search).has("consulta")) history.replaceState(null, "", "clima.html");
    guardarActividad();
  }

  const updateMap = window.vincularMapaUbicacion(
    document.getElementById("location-picker"), lat, lon, () => selected(),
  );
  lat.addEventListener("change", () => selected());
  lon.addEventListener("change", () => selected());
  form.addEventListener("input", guardarActividad);
  searchInput.addEventListener("input", guardarActividad);
  window.addEventListener("pagehide", guardarActividad);
  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });

  function setPoint(latitude, longitude, name, editando = true) {
    lat.value = latitude;
    lon.value = longitude;
    selected(name, editando);
    updateMap();
  }

  function requestLocation() {
    if (!navigator.geolocation) return setEstado("GPS no disponible. Usa el mapa o ingresa las coordenadas.", true);
    const version = ++locationVersion;
    setEstado("Obteniendo ubicación del dispositivo…", false, true);
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (version === locationVersion) setPoint(coords.latitude, coords.longitude, "Ubicación del dispositivo");
    }, () => {
      if (version === locationVersion) setEstado("No se pudo obtener el GPS. Elige un punto en el mapa o ingresa las coordenadas.", true);
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 10000 });
  }

  gps.addEventListener("click", requestLocation);
  refresh.addEventListener("click", () => {
    if (lat.value && lon.value && lat.validity.valid && lon.validity.valid) {
      updateMap();
      setEstado("Marcador actualizado con las coordenadas del formulario.");
    } else {
      lat.reportValidity() && lon.reportValidity();
    }
  });

  search.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = searchInput.value.trim();
    if (name.length < 2) return setEstado("Escribe al menos dos caracteres.", true);
    const version = ++searchVersion;
    searchResults.replaceChildren();
    setEstado("Buscando localidad…", false, true);
    try {
      const url = new URL("https://geocoding-api.open-meteo.com/v1/search");
      url.search = new URLSearchParams({ name, count: "6", language: "es" });
      const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (version !== searchVersion) return;
      const places = data.results || [];
      if (!places.length) return setEstado("Sin coincidencias. Prueba con otro nombre o selecciona el punto en el mapa.");
      places.forEach((place) => {
        const label = [...new Set([place.name, place.admin1, place.country].filter(Boolean))].join(", ");
        const li = document.createElement("li");
        const button = document.createElement("button");
        button.className = "btn btn-secondary";
        button.type = "button";
        button.textContent = label;
        button.addEventListener("click", () => {
          setPoint(place.latitude, place.longitude, label);
          searchResults.replaceChildren();
        });
        li.append(button);
        searchResults.append(li);
      });
      setEstado("Elige una localidad de los resultados.");
    } catch {
      if (version === searchVersion) setEstado("La búsqueda no está disponible. Puedes usar el mapa o las coordenadas.", true);
    }
  });

  function escapeText(value) {
    const node = document.createElement("span");
    node.textContent = value ?? "";
    return node.innerHTML;
  }

  function icon(code) {
    if (code == null) return "○";
    if (code >= 95) return "⛈";
    if (code >= 71 && code <= 77 || code === 85 || code === 86) return "❄";
    if (code >= 51) return "☔";
    if (code >= 45) return "≋";
    return code === 0 ? "☀" : code <= 2 ? "⛅" : "☁";
  }

  const number = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 1 });
  const value = (n, unit = "") => n == null ? "—" : number.format(n) + (unit ? " " + unit : "");
  function render(snapshot, historical) {
    const data = snapshot.resultado;
    const label = snapshot.ubicacion;
    const crop = data.cultivo || "";
    const a = data.actual;
    const days = data.pronostico || [];
    const today = days[0] || {};
    const dayLabel = historical ? " del día consultado" : " de hoy";
    const assessment = snapshot.evaluacion;
    const metrics = [
      ["♨", "Temperatura", a.temperatura_c, "°C"], ["≈", "Sensación térmica", a.sensacion_termica_c, "°C"],
      ["◉", "Humedad relativa", a.humedad_relativa_pct, "%"], ["☂", "Precipitación actual", a.precipitacion_mm, "mm"],
      ["☔", "Probabilidad de precipitación" + dayLabel, today.probabilidad_precipitacion_pct, "%"], ["≋", "Viento", a.viento_kmh, "km/h"],
      ["↑", "Máxima" + dayLabel, today.temperatura_max_c, "°C"], ["↓", "Mínima" + dayLabel, today.temperatura_min_c, "°C"],
      ["△", "Altitud estimada", data.altitud_m, "m"], ["☀", "Radiación solar" + dayLabel, today.radiacion_solar_mj_m2, "MJ/m²"],
      ["☼", "Índice UV máximo" + dayLabel, today.indice_uv_max, ""],
    ];
    const cards = metrics.map(([symbol, title, n, unit]) => '<article class="weather-metric"><span class="feature-icon" aria-hidden="true">' + symbol
      + '</span><span>' + title + '</span><div class="weather-value"><strong>' + value(n) + '</strong>'
      + (n == null || !unit ? "" : "<small>" + unit + "</small>") + "</div></article>").join("");
    const rows = days.map((day) => "<tr><td>" + escapeText(day.fecha) + "</td><td>"
      + '<span aria-hidden="true">' + icon(day.codigo_tiempo) + "</span> " + value(day.temperatura_max_c, "°C")
      + "</td><td>" + value(day.temperatura_min_c, "°C") + "</td><td>" + value(day.precipitacion_mm, "mm")
      + "</td><td>" + value(day.probabilidad_precipitacion_pct, "%") + "</td><td>" + value(day.indice_uv_max)
      + "</td><td>" + value(day.radiacion_solar_mj_m2) + "</td></tr>").join("");
    const risks = (data.riesgos || []).map((item) => "<li>" + escapeText(item.mensaje) + "</li>").join("");
    resultado.innerHTML = '<section class="dashboard-module weather-report"><header><span class="feature-icon" aria-hidden="true">'
      + icon(a.codigo_tiempo) + '</span><div><p class="section-kicker">' + (historical ? "Consulta histórica" : "Consulta actual")
      + "</p><h2>" + escapeText(a.tiempo_descripcion || "Estado del cielo no disponible") + "</h2><p>"
      + escapeText(label || "Punto seleccionado") + " · " + data.latitud.toFixed(5) + ", " + data.longitud.toFixed(5)
      + '</p></div></header><p class="text-muted">Fuente: Open-Meteo · ' + escapeText(new Date(/(Z|[+-]\d\d:\d\d)$/.test(snapshot.fecha) ? snapshot.fecha : snapshot.fecha + "Z").toLocaleString("es-PE"))
      + (data.cache ? " · Datos en caché" : "") + "</p>" + (a.observado_en ? '<p class="text-muted">Hora local del dato: ' + escapeText(a.observado_en.replace("T", " ")) + "</p>" : "")
      + '<div class="weather-metrics">' + cards + '</div></section><section class="dashboard-module weather-report"><h2>Evaluación climática' + (crop ? " · " + escapeText(crop) : "")
      + '</h2><h3>' + escapeText(assessment.titulo) + "</h3><p>" + escapeText(assessment.detalle)
      + '</p><p class="text-muted">La aptitud agrícola también requiere evaluar suelo, disponibilidad de agua y condiciones de la parcela.</p>'
      + (assessment.fuente_url ? '<p><a href="' + escapeText(assessment.fuente_url) + '">' + escapeText(assessment.institucion) + "</a></p>" : "")
      + "<h3>Riesgos y cuidados</h3><ul>" + risks + "</ul><p>" + escapeText(data.recomendacion)
      + '</p></section><section class="dashboard-module weather-report"><h2>'
      + (historical ? "Pronóstico guardado" : "Pronóstico de los próximos días") + "</h2>"
      + (days.length ? '<div class="table-wrap" tabindex="0" aria-label="Pronóstico diario"><table class="data-table"><thead><tr><th>Fecha</th><th>Máxima</th><th>Mínima</th><th>Precipitación</th><th>Probabilidad</th><th>UV</th><th>Radiación (MJ/m²)</th></tr></thead><tbody>'
        + rows + "</tbody></table></div>" : "<p>Pronóstico no disponible.</p>") + "</section>";
  }

  function restore(snapshot, historical) {
    setPoint(snapshot.resultado.latitud, snapshot.resultado.longitud, snapshot.ubicacion, false);
    cultivo.value = snapshot.resultado.cultivo || "";
    cropId = snapshot.cultivo_id;
    snapshotId = snapshot.id;
    daysRequested = snapshot.dias_pronostico;
    render(snapshot, historical);
    submit.textContent = "Actualizar clima";
    setEstado(historical ? "Mostrando la consulta guardada." : "Consulta actual guardada.");
    guardarActividad();
  }

  async function consultar() {
    if (busy) return;
    const version = ++requestVersion;
    locationVersion++;
    busy = true;
    submit.disabled = true;
    setEstado("Consultando pronóstico…", false, true);
    try {
      const snapshot = await FitoscanAPI.guardarConsultaClimatica({
        latitud: Number(lat.value), longitud: Number(lon.value), ubicacion: locationName,
        cultivo: cultivo.value.trim() || null, cultivo_id: cropId, consulta_origen_id: snapshotId, dias_pronostico: daysRequested,
      });
      if (version !== requestVersion) return;
      restore(snapshot, false);
      history.replaceState(null, "", "clima.html?consulta=" + snapshot.id);
    } catch (error) {
      if (version === requestVersion) setEstado(error.message, true);
    } finally {
      busy = false;
      submit.disabled = false;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    consultar();
  });

  document.getElementById("clima-nueva").addEventListener("click", () => {
    if (busy || ((lat.value || lon.value) && !snapshotId && !window.confirm("¿Descartar la ubicación sin consultar?"))) return;
    form.reset();
    search.reset();
    searchResults.replaceChildren();
    searchVersion++;
    daysRequested = 5;
    history.replaceState(null, "", "clima.html");
    selected();
    memoria.limpiar();
    updateMap();
    updateMap.restaurarVista({ centro: { lat: -9.2, lng: -75 }, zoom: 5 });
    setEstado("");
  });

  async function load() {
    const consulta = requestedSnapshot || (!requestedCrop && anterior.snapshotId);
    if (!consulta && !requestedCrop) {
      lat.value = anterior.lat ?? "";
      lon.value = anterior.lon ?? "";
      cultivo.value = anterior.cultivo ?? "";
      searchInput.value = anterior.texto ?? "";
      cropId = anterior.cropId ?? null;
      locationName = anterior.locationName || "";
      daysRequested = anterior.daysRequested || 5;
      updateMap();
      updateMap.restaurarVista(anterior.vista);
      return;
    }
    const version = ++requestVersion;
    submit.disabled = true;
    try {
      if (consulta) {
        const snapshot = await FitoscanAPI.obtenerConsultaClimatica(consulta);
        if (version === requestVersion) {
          restore(snapshot, Boolean(requestedSnapshot));
          if (String(consulta) === String(anterior.snapshotId)) {
            updateMap.restaurarVista(anterior.vista);
            searchInput.value = anterior.texto || "";
          }
          guardarActividad();
        }
      } else {
        const crop = await FitoscanAPI.obtenerSeguimiento(requestedCrop);
        if (version !== requestVersion) return;
        if (crop.latitud == null || crop.longitud == null) {
          setEstado("El cultivo no tiene coordenadas guardadas.", true);
          return;
        }
        const saved = crop.consulta_climatica;
        if (saved && saved.resultado.latitud === crop.latitud && saved.resultado.longitud === crop.longitud) {
          restore(saved, true);
        } else {
          setPoint(crop.latitud, crop.longitud, crop.ubicacion || "");
          cultivo.value = crop.planta;
          cropId = crop.id_seguimiento;
          guardarActividad();
        }
      }
    } catch (error) {
      if (version === requestVersion) setEstado(error.message, true);
    } finally {
      submit.disabled = false;
    }
  }

  load();
});
