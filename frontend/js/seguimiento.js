// Flujo de seguimiento independiente: diagnóstico inicial, tratamientos e imágenes sucesivas.
document.addEventListener("DOMContentLoaded", async () => {
  if (!window.FITOSCAN_AUTHORIZED) return;
  const memoria = FitoscanSesion.modulo("cultivos");
  const anterior = memoria.leer();
  const errorBox = document.getElementById("followup-error");
  const initialSection = document.getElementById("initial-section");
  const initialResult = document.getElementById("initial-result");
  const treatmentSection = document.getElementById("treatment-section");
  const newImageSection = document.getElementById("new-image-section");
  const comparisonSection = document.getElementById("comparison-section");
  const timelineSection = document.getElementById("timeline-section");
  const initialUpload = document.getElementById("initial-upload-zone");
  const initialFileInput = document.getElementById("initial-file");
  const initialPreview = document.getElementById("initial-preview");
  const initialChangeButton = document.getElementById("change-initial-image");
  const initialAnalyzeButton = document.getElementById("analyze-initial");
  const followupUpload = document.getElementById("followup-upload-zone");
  const followupFileInput = document.getElementById("followup-file");
  const followupPreview = document.getElementById("followup-preview");
  const followupChangeButton = document.getElementById("change-followup-image");
  const followupAnalyzeButton = document.getElementById("analyze-followup");
  const existingSelect = document.getElementById("existing-followups");
  const loadFollowupButton = document.getElementById("load-followup");
  const treatmentForm = document.getElementById("treatment-form");
  const treatmentSaved = document.getElementById("treatment-saved");
  const timeline = document.getElementById("followup-timeline");
  let initialFile = null;
  let followupFile = null;
  let activeTracking = null;
  let closeCropCamera = () => {};
  window.addEventListener("pagehide", () => closeCropCamera());
  const crops = new Map();
  const cropSearch = document.getElementById("crop-search");
  const cropListStatus = document.getElementById("crop-list-status");
  const cropHealth = document.getElementById("crop-health");
  let openingCrop = false;
  const defaultCropOption = existingSelect.options[0].cloneNode(true);
  let currentImageUrls = [];
  const reveal = document.getElementById("comparison-reveal");
  const overlay = document.getElementById("comparison-overlay");
  reveal.addEventListener("input", () => overlay.style.setProperty("--reveal", reveal.value + "%"));
  window.addEventListener("pagehide", (event) => {
    if (!event.persisted) currentImageUrls.forEach((url) => URL.revokeObjectURL(url));
  });

  const profile = document.getElementById("crop-profile");
  const profileForm = document.getElementById("crop-profile-form");
  const profileStatus = document.getElementById("crop-status");
  const cropLat = document.getElementById("crop-lat");
  const cropLon = document.getElementById("crop-lon");
  const actions = document.getElementById("crop-record-actions");
  const saveCrop = document.getElementById("crop-save");
  const deleteCrop = document.getElementById("crop-delete");
  const confirmDelete = document.getElementById("crop-delete-dialog");
  const archive = document.getElementById("crop-archive");
  const archiveList = document.getElementById("crop-archive-list");
  let deleting = null;
  const cropWeather = document.getElementById("crop-weather");
  const updateMap = window.vincularMapaUbicacion(document.getElementById("location-picker"), cropLat, cropLon, guardarPerfil);
  const profileInputs = {
    nombre_ficha: document.getElementById("crop-name"),
    variedad: document.getElementById("crop-variety"),
    proxima_revision: document.getElementById("crop-review"),
    notas_cultivo: document.getElementById("crop-notes"),
    fecha_siembra: document.getElementById("crop-sown"),
    ubicacion: document.getElementById("crop-location"),
    latitud: cropLat,
    longitud: cropLon,
  };
  const byId = (id) => document.getElementById(id);
  const tratamientoIds = [...treatmentForm.querySelectorAll("input, textarea")].map((campo) => campo.id);
  const borrador = (id = activeTracking?.id_seguimiento) => FitoscanSesion.modulo("cultivo-" + (id ?? "nuevo"));
  const campos = (ids) => Object.fromEntries(ids.map((id) => [id, byId(id).value]));
  function aplicar(valores) {
    for (const [id, value] of Object.entries(valores || {})) {
      const campo = byId(id);
      if (campo) campo.value = value;
    }
  }
  function guardarPerfil() {
    if (activeTracking) borrador().actualizar({ perfil: campos(Object.values(profileInputs).map((input) => input.id)) });
  }
  profileForm.addEventListener("input", guardarPerfil);
  profileForm.addEventListener("change", guardarPerfil);
  treatmentForm.addEventListener("input", () => borrador().actualizar({ tratamiento: campos(tratamientoIds) }));
  byId("initial-observations").addEventListener("input", () => borrador(null).actualizar({ observaciones: byId("initial-observations").value }));
  for (const id of ["followup-observations", "followup-equivalent"]) {
    byId(id).addEventListener("input", () => borrador().actualizar({
      observaciones: byId("followup-observations").value, equivalente: byId("followup-equivalent").checked,
    }));
  }
  reveal.addEventListener("input", () => borrador().actualizar({ comparacion: reveal.value }));
  window.addEventListener("pagehide", () => memoria.actualizar({ scroll: window.scrollY, archivo: archive.open }));
  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
  cropSearch.value = anterior.busqueda || "";
  cropSearch.addEventListener("input", () => memoria.actualizar({ busqueda: cropSearch.value }));
  existingSelect.addEventListener("change", () => memoria.actualizar({ seleccionado: existingSelect.value }));

  function assessCrop(crop) {
    const latest = crop.registros?.at(-1);
    const estado = crop.estado_actual || latest?.estado_actual || crop.estado_inicial;
    const gravedad = crop.gravedad_actual || latest?.gravedad_actual || crop.gravedad_inicial;
    const empeorando = crop.evolucion === "Empeorando" || latest?.evolucion === "Empeorando";
    if (estado === "Planta sana") return { label: "Planta sana", priority: 3, badge: "badge-low" };
    if (estado === "Enfermedad detectada") {
      return { label: estado, priority: empeorando || gravedad?.toLowerCase() === "alta" ? 0 : 1, badge: "badge-high" };
    }
    return { label: estado || "Sin evaluación", priority: empeorando ? 0 : 2, badge: "badge-medium" };
  }

  function updateOpenButton() {
    loadFollowupButton.disabled = openingCrop || !existingSelect.value;
  }

  function renderCropOptions(selected = existingSelect.value) {
    const query = cropSearch.value.trim().toLocaleLowerCase("es-PE");
    const cropName = (crop) => crop.nombre_ficha || crop.planta;
    const matches = [...crops.values()]
      .filter((crop) => [cropName(crop), crop.planta, crop.variedad, crop.ubicacion]
        .join(" ").toLocaleLowerCase("es-PE").includes(query))
      .map((crop) => ({
        crop,
        health: assessCrop(crop),
        recent: crop.registros?.reduce((latest, item) => Math.max(latest, dateValue(item.fecha)), dateValue(crop.fecha_inicio))
          ?? dateValue(crop.fecha_inicio),
      }))
      .sort((left, right) => left.health.priority - right.health.priority
        || right.recent - left.recent || right.crop.id_seguimiento - left.crop.id_seguimiento);
    existingSelect.replaceChildren(defaultCropOption.cloneNode(true), ...matches.map(({ crop, health }) => new Option(
      `${cropName(crop)} · ${health.label}`, crop.id_seguimiento,
    )));
    existingSelect.value = matches.some(({ crop }) => String(crop.id_seguimiento) === selected) ? selected : "";
    cropListStatus.textContent = matches.length ? "" : query ? "No hay cultivos que coincidan." : "Aún no tienes cultivos registrados.";
    updateOpenButton();
  }

  cropSearch.addEventListener("input", () => renderCropOptions());
  existingSelect.addEventListener("change", updateOpenButton);

  function showProfile(data) {
    for (const [key, input] of Object.entries(profileInputs)) input.value = data[key] ?? "";
    aplicar(borrador(data.id_seguimiento).leer().perfil);
    const health = assessCrop(data);
    cropHealth.textContent = health.label;
    cropHealth.className = `badge ${health.badge}`;
    cropWeather.href = `clima.html?cultivo=${data.id_seguimiento}`;
    cropWeather.classList.toggle("hidden", data.latitud == null || data.longitud == null);
    const species = document.getElementById("crop-species");
    species.textContent = data.nombre_cientifico ? data.planta + " · " + data.nombre_cientifico : data.planta;
    const diagnosticLink = document.getElementById("crop-diagnosis-link");
    diagnosticLink.classList.toggle("hidden", !data.id_diagnostico_inicial);
    diagnosticLink.href = "diagnostico.html?id=" + data.id_diagnostico_inicial;
    document.getElementById("crop-flora").href = "chatbot.html?cultivo=" + data.id_seguimiento;
    const snapshot = data.consulta_climatica;
    const weatherLink = document.getElementById("crop-weather-saved");
    weatherLink.classList.toggle("hidden", !snapshot);
    if (snapshot) weatherLink.href = "clima.html?consulta=" + snapshot.id;
    document.getElementById("crop-weather-summary").textContent = snapshot
      ? [formatDate(snapshot.fecha), snapshot.ubicacion, snapshot.resultado.actual.tiempo_descripcion, snapshot.evaluacion.titulo].filter(Boolean).join(" · ")
      : "";
    profile.classList.remove("hidden");
    actions.classList.remove("hidden");
    updateMap();
  }

  profileForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const id = activeTracking?.id_seguimiento;
    if (id == null) return;
    if (Boolean(cropLat.value) !== Boolean(cropLon.value)) {
      profileStatus.textContent = "Completa ambas coordenadas o deja las dos vacías.";
      return;
    }
    const payload = Object.fromEntries(Object.entries(profileInputs).map(([key, input]) => [
      key, input.value ? (input.type === "number" ? input.valueAsNumber : input.value.trim()) : null,
    ]));
    const submit = saveCrop;
    submit.disabled = true;
    profileStatus.textContent = "Guardando ficha…";
    try {
      const saved = await FitoscanAPI.actualizarSeguimiento(id, payload);
      if (activeTracking?.id_seguimiento !== id) return;
      activeTracking = saved;
      borrador(id).actualizar({ perfil: null });
      crops.set(id, saved);
      renderCropOptions(String(id));
      showProfile(saved);
      profileStatus.textContent = "Cambios guardados.";
    } catch (error) {
      if (activeTracking?.id_seguimiento === id) profileStatus.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });

  document.getElementById("crop-gps").addEventListener("click", () => {
    const id = activeTracking?.id_seguimiento;
    if (!navigator.geolocation || id == null) {
      profileStatus.textContent = "Geolocalización no disponible. Usa el mapa o las coordenadas.";
      return;
    }
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (activeTracking?.id_seguimiento !== id) return;
      cropLat.value = coords.latitude.toFixed(6);
      cropLon.value = coords.longitude.toFixed(6);
      updateMap();
      guardarPerfil();
      profileStatus.textContent = "Ubicación seleccionada. Guarda la ficha para conservarla.";
    }, () => {
      if (activeTracking?.id_seguimiento === id) profileStatus.textContent = "No se pudo obtener la ubicación.";
    }, { timeout: 10000 });
  });

  function setError(message) {
    fitoscanShow(errorBox, message);
  }

  function clearError() {
    errorBox.style.display = "none";
  }

  function dateValue(value) {
    if (!value) return NaN;
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return Date.parse(value + "T00:00:00");
    return Date.parse(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z");
  }

  function formatDate(value) {
    const time = dateValue(value);
    if (!Number.isFinite(time)) return value || "—";
    const date = new Date(time);
    return value.length === 10 ? date.toLocaleDateString("es-PE") : date.toLocaleString("es-PE");
  }

  function appendText(parent, tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = text ?? "";
    parent.appendChild(node);
    return node;
  }

  function fillList(id, items) {
    const list = document.getElementById(id);
    list.replaceChildren();
    (items || []).forEach((item) => appendText(list, "li", "", item));
    if (!items || !items.length) appendText(list, "li", "text-muted", "No hay recomendaciones disponibles.");
  }

  function showDiagnosis(data) {
    document.getElementById("initial-plant").textContent = data.planta || "Planta no reconocida";
    document.getElementById("initial-state").textContent = data.estado_inicial;
    document.getElementById("initial-disease").textContent = data.diagnostico_inicial;
    document.getElementById("initial-severity").textContent = data.gravedad_inicial;
    document.getElementById("initial-confidence").textContent = `${(Number(data.confianza_inicial) * 100).toFixed(1)}%`;
    document.getElementById("initial-explanation").textContent = data.explicacion_inicial || "";
    fillList("initial-recommendations", data.recomendaciones_iniciales);
    initialResult.classList.remove("hidden");
    treatmentSection.classList.remove("hidden");
    newImageSection.classList.remove("hidden");
  }

  const EVOLUTION_CLASS = {
    "Mejorando": "badge-low",
    "Saludable": "badge-low",
    "Empeorando": "badge-high",
  };
  const evolutionClass = (value) => EVOLUTION_CLASS[value] || "badge-medium";
  const formatArea = (area) => (area == null ? "No disponible" : `${Number(area).toFixed(1)}%`);

  function renderEvolution(data) {
    const badge = document.getElementById("evolution-badge");
    const overall = data.evolucion_total || data.evolucion;
    badge.textContent = data.registros.length > 2 ? `${data.evolucion} (último) · ${overall} (t0 → actual)` : data.evolucion;
    badge.className = `badge ${evolutionClass(data.registros.length > 2 ? overall : data.evolucion)}`;
    renderAreaSummary(data);

    document.getElementById("comparison-initial-state").textContent = data.estado_inicial;
    document.getElementById("comparison-initial-diagnosis").textContent = data.diagnostico_inicial;
    document.getElementById("comparison-initial-severity").textContent = data.gravedad_inicial;
    document.getElementById("comparison-current-state").textContent = data.estado_actual;
    document.getElementById("comparison-current-diagnosis").textContent = data.diagnostico_actual;
    document.getElementById("comparison-current-severity").textContent = data.gravedad_actual;
    document.getElementById("comparison-current-confidence").textContent =
      `${(Number(data.confianza_actual) * 100).toFixed(1)}%`;
    document.getElementById("current-explanation").textContent = data.explicacion_actual || "";
    fillList("current-recommendations", data.recomendaciones_actuales);

    const nextAction = data.evolucion === "Empeorando"
      ? "Revisa las recomendaciones actuales y considera consultar a un agrónomo. Registra otra imagen para vigilar el cultivo."
      : data.evolucion === "Sin cambios significativos"
        ? "Mantén el cultivo en observación, sigue las recomendaciones actuales y registra otra imagen para comprobar su evolución."
        : data.evolucion === "No concluyente"
          ? "No hay una comparación de área concluyente. Registra la misma hoja con un encuadre e iluminación similares."
          : data.evolucion === "Saludable"
            ? "La planta se ve saludable. Continúa con el manejo preventivo."
            : "Continúa las acciones recomendadas y registra otra imagen para confirmar que la mejoría se mantiene.";
    document.getElementById("next-action").textContent = nextAction;
    comparisonSection.classList.remove("hidden");
  }

  function renderAreaSummary(data) {
    let box = document.getElementById("area-summary");
    if (!box) {
      box = document.createElement("div");
      box.id = "area-summary";
      document.getElementById("evolution-badge").insertAdjacentElement("afterend", box);
    }
    box.replaceChildren();
    const series = data.registros.map((r, i) => `t${i}: ${formatArea(r.area_afectada)}`).join(" → ");
    appendText(box, "p", "", `Área afectada: ${series}`);
    if (data.variacion_area_total != null) {
      const sign = data.variacion_area_total > 0 ? "+" : "";
      appendText(box, "p", "text-muted", `Variación t0 → actual: ${sign}${data.variacion_area_total.toFixed(1)} puntos porcentuales`);
    }
    if (data.metodo_area_actual === "heuristica_color") {
      appendText(box, "p", "text-muted", "Área estimada por color (aproximada): el modelo U-Net aún no está entrenado.");
    }
  }

  async function showImages(data) {
    const latest = data.registros.at(-1);
    const photos = await Promise.allSettled([
      FitoscanAPI.obtenerImagenSeguimiento(data.id_seguimiento, "inicial"),
      latest ? FitoscanAPI.obtenerImagenSeguimiento(data.id_seguimiento, latest.id_registro) : Promise.resolve(null),
    ]);
    const [initialUrl, latestUrl] = photos.map((result) => result.status === "fulfilled" ? result.value : null);
    const urls = [initialUrl, latestUrl].filter(Boolean);
    if (activeTracking !== data) {
      urls.forEach((url) => URL.revokeObjectURL(url));
      return;
    }
    currentImageUrls.push(...urls);
    for (const [id, url] of [
      ["comparison-initial-image", initialUrl],
      ["comparison-current-image", latestUrl],
      ["comparison-overlay-initial", initialUrl],
      ["comparison-overlay-current", latestUrl],
    ]) {
      const img = document.getElementById(id);
      if (url) img.src = url;
      else img.removeAttribute("src");
      img.classList.toggle("hidden", !url);
    }
    const comparable = Boolean(initialUrl && latestUrl);
    for (const control of [overlay, reveal, document.querySelector('label[for="comparison-reveal"]')]) {
      control.classList.toggle("hidden", !comparable);
    }
    const imageStatus = document.getElementById("comparison-image-status");
    imageStatus.classList.toggle("hidden", comparable);
    imageStatus.textContent = [
      initialUrl ? "" : "La fotografía inicial no está disponible.",
      latestUrl ? "" : "La fotografía más reciente no está disponible.",
    ].filter(Boolean).join(" ");
  }

  async function showSegmentedPhotos(data) {
    const box = document.getElementById("comparison-segmented");
    box.replaceChildren();
    const latest = data.registros.at(-1);
    const photos = [
      [data.mascara_inicial, "inicial", "Segmentación inicial"],
      [latest?.mascara, latest?.id_registro, "Segmentación más reciente"],
    ];
    for (const [saved, key, label] of photos) {
      if (!saved) continue;
      try {
        const url = await FitoscanAPI.obtenerMascaraSeguimiento(data.id_seguimiento, key);
        if (activeTracking !== data) {
          URL.revokeObjectURL(url);
          return;
        }
        currentImageUrls.push(url);
        const figure = document.createElement("figure");
        appendText(figure, "figcaption", "", label);
        const image = document.createElement("img");
        image.className = "comparison-image";
        image.alt = label;
        image.src = url;
        figure.append(image);
        box.append(figure);
      } catch {
        if (activeTracking === data) appendText(box, "p", "text-muted", label + " no disponible.");
      }
    }
  }

  async function renderTimeline(data) {
    timeline.replaceChildren();
    const events = [
      ...data.registros.map((record, index) => ({ kind: "registro", record, index, date: record.fecha })),
      ...data.tratamientos.map((treatment) => ({ kind: "tratamiento", treatment, date: treatment.fecha })),
    ].sort((left, right) => dateValue(left.date) - dateValue(right.date));
    for (const event of events) {
      if (event.kind === "registro") {
        const { record, index } = event;
        const item = appendText(timeline, "article", "followup-timeline__item", "");
        appendText(item, "h3", "", index === 0 ? "🌱 Registro 1 · Imagen inicial" : `📷 Registro ${index + 1} · Seguimiento`);
        appendText(item, "p", "activity-item__date", formatDate(record.fecha));
        appendText(item, "p", "", `${record.diagnostico_actual} · ${record.estado_actual} · Gravedad ${record.gravedad_actual}`);
        const evolutionCls = evolutionClass(record.evolucion);
        appendText(item, "span", `badge ${evolutionCls}`, record.evolucion);
        if (record.area_afectada != null) appendText(item, "p", "", `Área afectada: ${formatArea(record.area_afectada)}`);
        if (record.observaciones) appendText(item, "p", "text-muted", `Observaciones: ${record.observaciones}`);
        if (index > 0) {
          appendText(item, "p", "text-muted", record.explicacion);
          const recommendations = document.createElement("ul");
          record.recomendaciones.forEach((recommendation) => appendText(recommendations, "li", "", recommendation));
          item.appendChild(recommendations);
        }
        const image = document.createElement("img");
        image.className = "timeline-image";
        image.alt = `Foto del registro ${index + 1}`;
        try {
          image.src = await FitoscanAPI.obtenerImagenSeguimiento(data.id_seguimiento, record.id_registro);
          currentImageUrls.push(image.src);
          item.appendChild(image);
        } catch {
          appendText(item, "p", "text-muted", "Fotografía no disponible.");
        }
        if (record.mascara) {
          const maskImage = document.createElement("img");
          maskImage.className = "timeline-image";
          maskImage.alt = `Zona afectada del registro ${index + 1}`;
          try {
            maskImage.src = await FitoscanAPI.obtenerMascaraSeguimiento(data.id_seguimiento, record.id_registro);
            currentImageUrls.push(maskImage.src);
            item.appendChild(maskImage);
          } catch (_) { /* la segmentación es complementaria */ }
        }
      } else {
        const { treatment } = event;
        const item = appendText(timeline, "article", "followup-timeline__item followup-timeline__item--treatment", "");
        appendText(item, "h3", "", `🧪 Tratamiento · ${treatment.producto}`);
        appendText(item, "p", "activity-item__date", formatDate(treatment.fecha));
        appendText(item, "p", "", `${treatment.tratamiento} · Dosis: ${treatment.dosis} · Costo: ${Number(treatment.costo).toFixed(2)}`);
        if (treatment.observaciones) appendText(item, "p", "text-muted", treatment.observaciones);
      }
    }
    timelineSection.classList.toggle("hidden", timeline.childElementCount === 0);
  }

  async function renderTracking(data) {
    closeCropCamera();
    crops.set(data.id_seguimiento, data);
    renderCropOptions(String(data.id_seguimiento));
    activeTracking = data;
    memoria.actualizar({ id: data.id_seguimiento, seleccionado: String(data.id_seguimiento), archivado: null });
    const draft = borrador();
    const saved = draft.leer();
    treatmentForm.reset();
    byId("application-date").value = localDate;
    aplicar(saved.tratamiento);
    byId("followup-observations").value = saved.observaciones || "";
    byId("followup-equivalent").checked = Boolean(saved.equivalente);
    reveal.value = saved.comparacion || "50";
    overlay.style.setProperty("--reveal", reveal.value + "%");
    followupFile = null;
    clearSelectedImage(followupFileInput, followupPreview, followupUpload, followupChangeButton, followupAnalyzeButton);
    profileStatus.textContent = "";
    showProfile(data);
    showDiagnosis(data);
    initialSection.classList.add("hidden");
    renderEvolution(data);
    currentImageUrls.forEach((url) => URL.revokeObjectURL(url));
    currentImageUrls = [];
    const foto = await draft.archivo("foto");
    if (activeTracking !== data) return;
    if (foto && !followupFile) elegirSeguimiento(foto, false);
    await renderTimeline(data);
    await Promise.all([showImages(data), showSegmentedPhotos(data)]);
  }

  function clearSelectedImage(input, preview, upload, changeButton, analyzeButton) {
    input.value = "";
    if (preview.src.startsWith("blob:")) URL.revokeObjectURL(preview.src);
    preview.removeAttribute("src");
    preview.classList.add("hidden");
    upload.classList.remove("hidden");
    changeButton.classList.add("hidden");
    analyzeButton.disabled = true;
  }

  function bindImagePicker(upload, input, preview, changeButton, analyzeButton, setFile) {
    upload.addEventListener("click", (event) => {
      if (event.target !== input) {
        closeCropCamera();
        input.click();
      }
    });
    ["dragover", "dragenter"].forEach((eventName) => upload.addEventListener(eventName, (event) => {
      event.preventDefault();
      upload.classList.add("dragover");
    }));
    upload.addEventListener("dragleave", (event) => {
      event.preventDefault();
      upload.classList.remove("dragover");
    });
    upload.addEventListener("drop", (event) => {
      event.preventDefault();
      upload.classList.remove("dragover");
      if (event.dataTransfer.files[0]) selectFile(event.dataTransfer.files[0]);
    });
    changeButton.addEventListener("click", () => input.click());

    let selectionVersion = 0;
    async function selectFile(file, guardar = true) {
      closeCropCamera();
      if (!["image/jpeg", "image/png"].includes(file.type)) {
        setError("Formato no soportado. Usa una imagen JPG o PNG.");
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        setError("La imagen supera los 10 MB.");
        return;
      }
      const version = ++selectionVersion;
      const cultivo = activeTracking?.id_seguimiento;
      analyzeButton.disabled = true;
      const persisted = await setFile(file, guardar);
      if (version !== selectionVersion || cultivo !== activeTracking?.id_seguimiento) return;
      if (preview.src.startsWith("blob:")) URL.revokeObjectURL(preview.src);
      preview.src = URL.createObjectURL(file);
      preview.classList.remove("hidden");
      changeButton.classList.remove("hidden");
      analyzeButton.disabled = false;
      clearError();
      if (persisted === false) setError("La foto está disponible en esta página, pero no se pudo guardar para después.");
    }

    const key = input.id.replace(/-file$/, "");
    const camera = document.getElementById(key + "-camera");
    const openCamera = document.getElementById("open-" + key + "-camera");
    const panel = document.getElementById("crop-camera-template").content.firstElementChild.cloneNode(true);
    openCamera.after(panel);
    const video = panel.querySelector("video");
    const capture = panel.querySelector("[data-crop-capture]");
    let operation = 0;

    function stopCamera() {
      operation++;
      video.srcObject?.getTracks().forEach((track) => track.stop());
      video.srcObject = null;
      panel.classList.add("hidden");
      openCamera.disabled = false;
      capture.disabled = true;
    }

    panel.querySelector("[data-crop-close]").addEventListener("click", stopCamera);
    openCamera.addEventListener("click", async () => {
      closeCropCamera();
      clearError();
      if (!navigator.mediaDevices?.getUserMedia) {
        camera.click();
        return;
      }
      closeCropCamera = stopCamera;
      const version = ++operation;
      openCamera.disabled = true;
      panel.classList.remove("hidden");
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
        if (version !== operation) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        video.srcObject = stream;
        await video.play();
        if (version === operation) capture.disabled = false;
      } catch {
        if (version !== operation) return;
        stopCamera();
        setError("No se pudo abrir la cámara. Revisa el permiso o usa Subir imagen.");
      }
    });
    capture.addEventListener("click", () => {
      if (!video.videoWidth || !video.videoHeight) return;
      const canvas = document.createElement("canvas");
      const scale = Math.min(1, 2048 / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      stopCamera();
      const version = operation;
      canvas.toBlob((blob) => {
        if (version !== operation) return;
        if (blob) selectFile(new File([blob], "captura.jpg", { type: "image/jpeg" }));
        else setError("No se pudo guardar la captura. Inténtalo de nuevo.");
      }, "image/jpeg", 0.9);
    });
    camera.addEventListener("change", () => {
      if (camera.files[0]) selectFile(camera.files[0]);
      camera.value = "";
    });

    input.addEventListener("change", () => {
      if (input.files[0]) selectFile(input.files[0]);
    });
    return selectFile;
  }

  const elegirInicial = bindImagePicker(initialUpload, initialFileInput, initialPreview, initialChangeButton, initialAnalyzeButton, (file, guardar) => {
    initialFile = file;
    if (guardar) return borrador(null).guardarArchivo("foto", file);
  });
  const elegirSeguimiento = bindImagePicker(followupUpload, followupFileInput, followupPreview, followupChangeButton, followupAnalyzeButton, (file, guardar) => {
    followupFile = file;
    if (guardar) return borrador().guardarArchivo("foto", file);
  });

  const today = new Date();
  const localDate = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  today.setMinutes(today.getMinutes() - today.getTimezoneOffset());
  document.getElementById("application-date").value = localDate;

  function nuevoSeguimiento() {
    closeCropCamera();
    activeTracking = null;
    memoria.actualizar({ id: null, seleccionado: null, archivado: null, scroll: 0 });
    borrador(null).limpiar();
    borrador(null).borrarArchivo("foto");
    profile.classList.add("hidden");
    actions.classList.add("hidden");
    existingSelect.value = "";
    updateOpenButton();
    history.replaceState(null, "", "seguimiento.html");
    currentImageUrls.forEach((url) => URL.revokeObjectURL(url));
    currentImageUrls = [];
    initialSection.classList.remove("hidden");
    initialResult.classList.add("hidden");
    treatmentSection.classList.add("hidden");
    newImageSection.classList.add("hidden");
    comparisonSection.classList.add("hidden");
    timelineSection.classList.add("hidden");
    initialFile = null;
    followupFile = null;
    treatmentForm.reset();
    treatmentSaved.classList.add("hidden");
    document.getElementById("initial-observations").value = "";
    document.getElementById("followup-observations").value = "";
    document.getElementById("followup-equivalent").checked = false;
    document.getElementById("application-date").value = localDate;
    clearSelectedImage(initialFileInput, initialPreview, initialUpload, initialChangeButton, initialAnalyzeButton);
    clearSelectedImage(followupFileInput, followupPreview, followupUpload, followupChangeButton, followupAnalyzeButton);
    clearError();
  }

  document.getElementById("new-followup").addEventListener("click", () => {
    const actual = borrador().leer();
    if ((initialFile || followupFile || actual.perfil || actual.tratamiento || actual.observaciones)
        && !window.confirm("¿Iniciar un seguimiento nuevo? Los cambios del cultivo actual se conservarán como borrador.")) return;
    nuevoSeguimiento();
  });

  async function refreshArchive() {
    archiveList.textContent = "Cargando…";
    try {
      const saved = await FitoscanAPI.obtenerSeguimientos(true);
      archiveList.replaceChildren();
      if (!saved.length) archiveList.textContent = "No hay cultivos archivados.";
      for (const crop of saved) {
        const row = document.createElement("div");
        row.className = "page-actions archive-row";
        const button = document.createElement("button");
        button.className = "btn btn-secondary";
        button.textContent = "Restaurar";
        button.setAttribute("aria-label", "Restaurar " + (crop.nombre_ficha || crop.planta));
        button.addEventListener("click", async () => {
          button.disabled = true;
          try {
            const restored = await FitoscanAPI.restaurarSeguimiento(crop.id_seguimiento);
            await renderTracking(restored);
            history.replaceState(null, "", "seguimiento.html?id=" + restored.id_seguimiento);
            profileStatus.textContent = "Cultivo restaurado.";
            refreshArchive();
          } catch (error) {
            setError(error.message);
            button.disabled = false;
          }
        });
        row.append(crop.nombre_ficha || crop.planta, button);
        archiveList.append(row);
        if (String(crop.id_seguimiento) === archivedId) row.scrollIntoView({ block: "center" });
      }
    } catch (error) {
      archiveList.textContent = error.message;
    }
  }

  archive.addEventListener("toggle", () => { if (archive.open) refreshArchive(); });
  const archivedId = new URLSearchParams(location.search).get("archivado") || anterior.archivado;
  if (archivedId || anterior.archivo) archive.open = true;
  if (new URLSearchParams(location.search).has("archivado")) memoria.actualizar({ id: null, archivado: archivedId });
  deleteCrop.addEventListener("click", () => {
    if (!activeTracking || deleting) return;
    deleting = activeTracking;
    confirmDelete.returnValue = "cancel";
    document.getElementById("crop-delete-description").textContent =
      "¿Archivar «" + (deleting.nombre_ficha || deleting.planta) + "»?";
    confirmDelete.showModal();
  });

  confirmDelete.addEventListener("close", async () => {
    const crop = deleting;
    if (confirmDelete.returnValue !== "confirm" || !crop) {
      deleting = null;
      return;
    }
    deleteCrop.disabled = true;
    try {
      await FitoscanAPI.eliminarSeguimiento(crop.id_seguimiento);
      crops.delete(crop.id_seguimiento);
      if (activeTracking?.id_seguimiento === crop.id_seguimiento) nuevoSeguimiento();
      renderCropOptions();
      cropListStatus.textContent = `«${crop.nombre_ficha || crop.planta}» se archivó. Puedes recuperarlo en Cultivos archivados.`;
      if (archive.open) refreshArchive();
    } catch (error) {
      setError(error.message);
    } finally {
      deleting = null;
      deleteCrop.disabled = false;
    }
  });

  async function abrirSeguimiento(restaurando = false) {
    if (!existingSelect.value) {
      setError("Elige uno de tus seguimientos guardados o inicia uno nuevo.");
      return;
    }
    openingCrop = true;
    updateOpenButton();
    try {
      treatmentForm.reset();
      document.getElementById("application-date").value = localDate;
      treatmentSaved.classList.add("hidden");
      const data = await FitoscanAPI.obtenerSeguimiento(existingSelect.value);
      await renderTracking(data);
      history.replaceState(null, "", `seguimiento.html?id=${encodeURIComponent(data.id_seguimiento)}`);
      clearError();
      window.scrollTo({ top: restaurando ? anterior.scroll || 0 : 0, behavior: restaurando ? "instant" : "smooth" });
    } catch (error) {
      setError(error.message);
    } finally {
      openingCrop = false;
      updateOpenButton();
    }
  }
  loadFollowupButton.addEventListener("click", () => abrirSeguimiento());

  initialAnalyzeButton.addEventListener("click", async () => {
    if (!initialFile) {
      setError("Sube primero una imagen inicial.");
      return;
    }
    const form = new FormData();
    form.append("imagen", initialFile);
    form.append("observaciones", document.getElementById("initial-observations").value.trim());
    initialAnalyzeButton.disabled = true;
    initialAnalyzeButton.innerHTML = '<span class="spinner"></span> Analizando imagen inicial…';
    try {
      const data = await FitoscanAPI.iniciarSeguimiento(form);
      borrador(null).limpiar();
      borrador(null).borrarArchivo("foto");
      initialFile = null;
      await renderTracking(data);
      history.replaceState(null, "", `seguimiento.html?id=${encodeURIComponent(data.id_seguimiento)}`);
      clearError();
    } catch (error) {
      setError(error.message);
    } finally {
      initialAnalyzeButton.disabled = !initialFile;
      initialAnalyzeButton.textContent = "🔍 Analizar imagen inicial";
    }
  });

  treatmentForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!activeTracking) {
      setError("Inicia o abre un seguimiento antes de registrar un tratamiento.");
      return;
    }
    const id = activeTracking.id_seguimiento;
    const button = document.getElementById("save-treatment");
    button.disabled = true;
    try {
      await FitoscanAPI.guardarTratamientoSeguimiento(id, {
        tratamiento: document.getElementById("treatment-description").value.trim(),
        producto: document.getElementById("product").value.trim(),
        dosis: document.getElementById("dose").value.trim(),
        fecha: document.getElementById("application-date").value,
        costo: Number(document.getElementById("treatment-cost").value),
        observaciones: document.getElementById("treatment-observations").value.trim() || null,
      });
      borrador(id).actualizar({ tratamiento: null });
      if (activeTracking?.id_seguimiento !== id) return;
      treatmentForm.reset();
      document.getElementById("application-date").value = localDate;
      treatmentSaved.textContent = "Tratamiento guardado. Quedará asociado al siguiente análisis de imagen.";
      treatmentSaved.classList.remove("hidden");
      const refreshed = await FitoscanAPI.obtenerSeguimiento(id);
      if (activeTracking?.id_seguimiento === id) await renderTracking(refreshed);
      clearError();
    } catch (error) {
      setError(error.message);
    } finally {
      button.disabled = false;
    }
  });

  followupAnalyzeButton.addEventListener("click", async () => {
    if (!activeTracking) {
      setError("Inicia un seguimiento con una imagen inicial antes de agregar otra.");
      return;
    }
    if (!followupFile) {
      setError("Sube una nueva imagen de seguimiento.");
      return;
    }
    const id = activeTracking.id_seguimiento;
    const form = new FormData();
    form.append("imagen", followupFile);
    form.append("observaciones", document.getElementById("followup-observations").value.trim());
    form.append("foto_equivalente", document.getElementById("followup-equivalent").checked);
    followupAnalyzeButton.disabled = true;
    followupAnalyzeButton.innerHTML = '<span class="spinner"></span> Analizando seguimiento…';
    try {
      const data = await FitoscanAPI.agregarRegistroSeguimiento(id, form);
      await borrador(data.id_seguimiento).borrarArchivo("foto");
      borrador(data.id_seguimiento).actualizar({ observaciones: "", equivalente: false });
      if (activeTracking?.id_seguimiento !== id) return;
      followupFile = null;
      clearSelectedImage(followupFileInput, followupPreview, followupUpload, followupChangeButton, followupAnalyzeButton);
      document.getElementById("followup-observations").value = "";
      document.getElementById("followup-equivalent").checked = false;
      await renderTracking(data);
      clearError();
      comparisonSection.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      setError(error.message);
    } finally {
      followupAnalyzeButton.textContent = "🔍 Analizar seguimiento";
      followupAnalyzeButton.disabled = !followupFile;
    }
  });

  try {
    const saved = await FitoscanAPI.obtenerSeguimientos();
    saved.forEach((data) => crops.set(data.id_seguimiento, data));
    const params = new URLSearchParams(location.search);
    const requestedId = params.get("id") || (!params.has("archivado") && anterior.id ? String(anterior.id) : null);
    renderCropOptions(anterior.seleccionado || "");
    if (requestedId && saved.some((item) => String(item.id_seguimiento) === requestedId)) {
      if (![...existingSelect.options].some((opcion) => opcion.value === requestedId)) {
        cropSearch.value = "";
        renderCropOptions(requestedId);
      }
      existingSelect.value = requestedId;
      updateOpenButton();
      await abrirSeguimiento(!params.has("id") || String(anterior.id) === requestedId);
    } else {
      byId("initial-observations").value = borrador(null).leer().observaciones || "";
      const foto = await borrador(null).archivo("foto");
      if (foto && !initialFile && !activeTracking) elegirInicial(foto, false);
    }
  } catch (error) {
    setError(error.message);
  }
});
