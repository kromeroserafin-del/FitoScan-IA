// Flujo de diagnóstico por imagen.
document.addEventListener("DOMContentLoaded", () => {
  if (!window.FITOSCAN_AUTHORIZED) return;

  const byId = (id) => document.getElementById(id);
  const cambiarEtiqueta = (button, text) => { button.querySelector(".action-label").textContent = text; };
  const memoria = FitoscanSesion.modulo("diagnostico");
  const inicial = memoria.leer();
  const workspace = byId("diagnosis-workspace");
  const source = byId("diagnosis-source");
  const selection = byId("selected-image");
  const processing = byId("diagnosis-processing");
  const processingTitle = byId("processing-title");
  const processingMessage = processing.querySelector('[role="status"]');
  const uploadZone = byId("upload-zone");
  const fileInput = byId("file-input");
  const previewImage = byId("preview-image");
  const analyzeBtn = byId("analyze-btn");
  const resultPanel = byId("result-panel");
  const startFollowupBtn = byId("start-followup-btn");
  const errorBox = byId("diag-error");
  const facing = byId("diagnosis-camera-facing");
  const cameraPanel = byId("camera-panel");
  const video = byId("camera-video");
  const openCamera = byId("open-camera-btn");
  const capture = byId("capture-camera-btn");

  let stage = "initial";
  let selectedFile = null;
  let previewUrl = null;
  let imageVersion = 0;
  let diagnosed = null;
  let request = null;
  let stream = null;
  let cameraVersion = 0;
  let solicitud = inicial.solicitud || null;

  function showStage(next) {
    stage = next;
    const busy = next === "processing";
    workspace.classList.toggle("hidden", busy || next === "result");
    source.classList.toggle("hidden", !["initial", "change"].includes(next));
    selection.classList.toggle("hidden", next !== "selected");
    cameraPanel.classList.toggle("hidden", next !== "camera");
    processing.classList.toggle("hidden", !busy);
    resultPanel.classList.toggle("show", next === "result");
    byId("keep-image-btn").classList.toggle("hidden", next !== "change");
  }

  function clearError() {
    errorBox.style.display = "none";
  }

  function stopCamera() {
    cameraVersion++;
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.srcObject = null;
    capture.disabled = true;
  }

  function returnToSelection() {
    imageVersion++;
    stopCamera();
    showStage(selectedFile ? "selected" : "initial");
  }

  async function startCamera() {
    imageVersion++;
    stopCamera();
    clearError();
    if (!navigator.mediaDevices?.getUserMedia) {
      returnToSelection();
      fitoscanShow(errorBox, "La cámara requiere HTTPS o localhost. También puedes subir una fotografía.");
      return;
    }
    const version = cameraVersion;
    showStage("camera");
    try {
      const incoming = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facing.value } },
        audio: false,
      });
      if (version !== cameraVersion) {
        incoming.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = incoming;
      video.srcObject = stream;
      await video.play();
      if (version === cameraVersion) capture.disabled = false;
    } catch {
      if (version !== cameraVersion) return;
      returnToSelection();
      fitoscanShow(errorBox, "No se pudo abrir la cámara. Revisa los permisos o sube una imagen.");
    }
  }

  openCamera.addEventListener("click", startCamera);
  facing.addEventListener("change", startCamera);
  byId("close-camera-btn").addEventListener("click", returnToSelection);

  capture.addEventListener("click", () => {
    if (!stream || !video.videoWidth || !video.videoHeight) return;
    const version = cameraVersion;
    capture.disabled = true;
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 2048 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (version !== cameraVersion) return;
      capture.disabled = false;
      if (!blob) {
        fitoscanShow(errorBox, "No se pudo guardar la captura. Inténtalo de nuevo.");
        return;
      }
      handleFile(new File([blob], "captura.jpg", { type: "image/jpeg" }));
    }, "image/jpeg", 0.9);
  });

  FitoscanAPI.estadoDiagnostico()
    .then((estado) => { modelStatus = estado.segmentacion; })
    .catch(() => {});

  uploadZone.addEventListener("click", () => fileInput.click());
  for (const event of ["dragover", "dragenter"]) {
    uploadZone.addEventListener(event, (e) => {
      e.preventDefault();
      uploadZone.classList.add("dragover");
    });
  }
  for (const event of ["dragleave", "drop"]) {
    uploadZone.addEventListener(event, (e) => {
      e.preventDefault();
      uploadZone.classList.remove("dragover");
    });
  }
  uploadZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  });
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    fileInput.value = "";
    if (file) handleFile(file);
  });

  byId("change-image-btn").addEventListener("click", () => {
    clearError();
    showStage("change");
    uploadZone.focus();
  });
  byId("keep-image-btn").addEventListener("click", () => {
    imageVersion++;
    clearError();
    showStage("selected");
    byId("change-image-btn").focus();
  });
  for (const id of ["cancel-image-btn", "reset-selection-btn", "reset-btn"]) {
    byId(id).addEventListener("click", resetDiagnosis);
  }

  async function handleFile(file) {
    if (stage === "processing" || stage === "result") return;
    const version = ++imageVersion;
    clearError();
    if (!["image/jpeg", "image/png"].includes(file.type)) {
      fitoscanShow(errorBox, "Formato no soportado. Usa una imagen JPG o PNG.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      fitoscanShow(errorBox, "La imagen supera los 10 MB.");
      return;
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
      if (version !== imageVersion) return;
      if (Math.min(image.naturalWidth, image.naturalHeight) < 150) {
        fitoscanShow(errorBox, "Usa una imagen de al menos 150 píxeles por lado.");
        return;
      }
      const sample = document.createElement("canvas");
      sample.width = sample.height = 96;
      const ctx = sample.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(image, 0, 0, 96, 96);
      const pixels = ctx.getImageData(0, 0, 96, 96).data;
      const luminance = new Float32Array(96 * 96);
      let brightness = 0;
      let edgeEnergy = 0;
      for (let i = 0; i < luminance.length; i++) {
        const j = i * 4;
        luminance[i] = pixels[j] * 0.299 + pixels[j + 1] * 0.587 + pixels[j + 2] * 0.114;
        brightness += luminance[i];
        if (i >= 96 && i % 96) {
          edgeEnergy += (luminance[i] - luminance[i - 1]) ** 2;
          edgeEnergy += (luminance[i] - luminance[i - 96]) ** 2;
        }
      }
      brightness /= luminance.length;
      if (brightness < 40 || brightness > 220 || edgeEnergy / luminance.length < 20) {
        fitoscanShow(errorBox, "La foto puede tener poca nitidez o iluminación inadecuada. Puedes cambiarla antes de analizar.");
      }
      stopCamera();
      guardarSeleccion = memoria.guardarArchivo("seleccion", file);
      const persisted = await guardarSeleccion;
      if (version !== imageVersion) return;
      clearSelection();
      previewUrl = url;
      selectedFile = file;
      previewImage.src = url;
      solicitud = null;
      memoria.actualizar({ id: null, solicitud: null, seleccion: true, vista: null, scroll: 0 });
      showStage("selected");
      analyzeBtn.focus();
      if (!persisted) fitoscanShow(errorBox, "La foto se puede analizar aquí, pero no se pudo guardar para después.");
    } catch {
      if (version === imageVersion) fitoscanShow(errorBox, "No se pudo leer la imagen.");
    } finally {
      if (previewUrl !== url) URL.revokeObjectURL(url);
    }
  }

  function clearSelection() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    selectedFile = null;
    previewImage.removeAttribute("src");
    fileInput.value = "";
  }

  function resetDiagnosis() {
    if (selectedFile && !window.confirm("¿Descartar la fotografía de este diagnóstico?")) return;
    request?.abort();
    request = null;
    solicitud = null;
    const id = memoria.leer().id;
    memoria.limpiar();
    memoria.borrarArchivo("seleccion");
    for (const key of ["original", "overlay", "mask"]) memoria.borrarArchivo(key + "-" + id);
    byId("reconnect-diagnosis-btn").classList.add("hidden");
    imageVersion++;
    diagnosed = null;
    stopCamera();
    clearSelection();
    resetSegmentAssets();
    clearError();
    history.replaceState(null, "", "diagnostico.html");
    showStage("initial");
    uploadZone.focus();
  }

  function beginRequest(title, message) {
    const controller = new AbortController();
    request = controller;
    processingTitle.textContent = title;
    processingMessage.textContent = message;
    showStage("processing");
    processingTitle.focus();
    return controller;
  }

  byId("abort-diagnosis-btn").addEventListener("click", () => {
    if (!request) return;
    if (solicitud) {
      location.href = "dashboard.html";
      return;
    }
    request.abort();
    request = null;
    history.replaceState(null, "", "diagnostico.html");
    showStage("initial");
  });

  let guardarSeleccion = Promise.resolve(true);
  const esperar = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  async function procesar(trabajo, archivo, reanudar) {
    const controller = beginRequest("Procesando fotografía", "El análisis puede continuar mientras visitas otros módulos.");
    byId("abort-diagnosis-btn").textContent = "Volver al panel";
    function comenzar() {
      if (!archivo) {
        const error = new Error("La foto temporal ya no está disponible. Selecciona una imagen para reintentar.");
        error.finalizado = true;
        throw error;
      }
      const form = new FormData();
      form.append("imagen", archivo);
      return FitoscanAPI.iniciarTrabajoDiagnostico(trabajo, form, controller.signal);
    }
    try {
      let estado;
      if (reanudar) {
        try {
          estado = await FitoscanAPI.consultarTrabajoDiagnostico(trabajo, controller.signal);
        } catch (error) {
          if (error.status !== 404 || controller.signal.aborted) throw error;
          estado = await comenzar();
        }
      } else {
        await guardarSeleccion;
        if (request !== controller) return;
        estado = await comenzar();
      }
      while (estado.estado === "procesando") {
        await esperar(document.hidden ? 5000 : 1600);
        if (request !== controller) return;
        estado = await FitoscanAPI.consultarTrabajoDiagnostico(trabajo, controller.signal);
      }
      if (request !== controller) return;
      if (estado.estado !== "completado" || !estado.diagnostico_id) {
        const error = new Error(estado.error || "El análisis se interrumpió. Puedes reintentarlo.");
        error.finalizado = true;
        throw error;
      }
      const result = await FitoscanAPI.obtenerDiagnostico(estado.diagnostico_id, controller.signal);
      if (request !== controller) return;
      result.motivo_segmentacion = estado.motivo_segmentacion;
      request = null;
      solicitud = null;
      clearSelection();
      history.replaceState(null, "", "diagnostico.html?id=" + encodeURIComponent(result.id));
      renderResultado(result, true);
    } catch (error) {
      if (request !== controller) return;
      request = null;
      if (error.finalizado || [400, 413, 422].includes(error.status)) {
        solicitud = null;
        memoria.actualizar({ solicitud: null });
      }
      showStage(selectedFile ? "selected" : "initial");
      if (!error.navigationChanged && !controller.signal.aborted) {
        fitoscanShow(errorBox, error.message || "No se pudo consultar el estado del análisis.");
        byId("reconnect-diagnosis-btn").textContent = "Recuperar análisis en curso";
        byId("reconnect-diagnosis-btn").classList.toggle("hidden", !solicitud || Boolean(selectedFile));
      }
    }
  }

  byId("reconnect-diagnosis-btn").addEventListener("click", () => {
    if (solicitud && !request) procesar(solicitud, selectedFile, true);
    else if (memoria.leer().id && !request) recoverDiagnosis(memoria.leer().id);
  });
  analyzeBtn.addEventListener("click", () => {
    if (!selectedFile || stage !== "selected" || request) return;
    clearError();
    const reanudar = Boolean(solicitud);
    solicitud ||= FitoscanSesion.uuid();
    memoria.actualizar({ solicitud });
    procesar(solicitud, selectedFile, reanudar);
  });

  function pct(v) {
    return Math.round(Math.max(0, Math.min(1, Number(v) || 0)) * 1000) / 10;
  }

  const segmentStatus = document.getElementById("segment-status");
  const segmentValues = document.getElementById("segment-values");
  const segmentProgress = document.getElementById("segment-progress");
  const segmentControls = document.getElementById("segment-controls");
  const segmentFigure = document.getElementById("segment-figure");
  const segmentImage = document.getElementById("segment-image");
  const segmentViewport = byId("segment-viewport");
  const zoom = byId("segment-zoom");
  const segmentTint = document.getElementById("segment-tint");
  const opacity = document.getElementById("segment-opacity");
  const opacityControl = document.getElementById("segment-opacity-control");
  const viewButtons = [...segmentControls.querySelectorAll("[data-view]")];
  let segmentUrls = {};
  let assetVersion = 0;
  let modelStatus;

  function resetSegmentAssets() {
    assetVersion++;
    Object.values(segmentUrls).forEach((url) => URL.revokeObjectURL(url));
    segmentUrls = {};
    segmentImage.removeAttribute("src");
    segmentTint.style.maskImage = "";
    segmentFigure.style.removeProperty("--zoom-width");
  }

  function setZoom(expanded) {
    if (expanded) {
      segmentFigure.style.setProperty("--zoom-width", `${segmentImage.clientWidth * 2}px`);
    } else {
      segmentFigure.style.removeProperty("--zoom-width");
      segmentViewport.scrollTo(0, 0);
    }
    segmentFigure.classList.toggle("is-zoomed", expanded);
    segmentViewport.tabIndex = expanded ? 0 : -1;
    zoom.setAttribute("aria-pressed", String(expanded));
    cambiarEtiqueta(zoom, expanded ? "Restaurar tamaño" : "Ampliar");
  }
  zoom.addEventListener("click", () => setZoom(zoom.getAttribute("aria-pressed") !== "true"));

  function showSegmentView(view, conservarZoom = false) {
    if (!conservarZoom) setZoom(false);
    const interactive = Boolean(segmentUrls.original && segmentUrls.mask && view === "overlay");
    const source = interactive ? segmentUrls.original : segmentUrls[view];
    if (source) memoria.actualizar({ vista: view });
    viewButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    });
    opacityControl.classList.toggle("hidden", !interactive);
    segmentTint.hidden = !interactive;
    segmentTint.style.maskImage = interactive ? `url("${segmentUrls.mask}")` : "";
    segmentFigure.classList.toggle("hidden", !source);
    segmentViewport.classList.toggle("hidden", !source);
    zoom.disabled = true;
    if (source) {
      if (segmentImage.getAttribute("src") !== source) segmentImage.src = source;
      zoom.disabled = !(segmentImage.complete && segmentImage.naturalWidth);
    } else segmentImage.removeAttribute("src");
    segmentImage.alt = {
      original: "Imagen original del diagnóstico", overlay: "Zonas afectadas destacadas en rojo",
      mask: "Máscara binaria de la lesión, en blanco",
    }[view];
  }
  segmentImage.addEventListener("load", () => { zoom.disabled = !segmentImage.naturalWidth; });

  opacity.addEventListener("input", () => {
    segmentTint.parentElement.style.opacity = Number(opacity.value) / 100;
    memoria.actualizar({ opacidad: opacity.value });
  });
  viewButtons.forEach((button) => button.addEventListener("click", () => showSegmentView(button.dataset.view)));

  async function renderSegmentacion(record, preferencias) {
    resetSegmentAssets();
    const version = assetVersion;
    const seg = record.segmentacion;
    const valida = seg?.metodo === "unet" && !seg.aproximada && record.tiene_mascara_binaria;
    const historica = seg?.metodo === "unet" && !valida;
    const motivos = {
      planta_no_identificada: "La identificación de la planta quedó sin confirmar. Esta versión de U-Net requiere un manzano identificado.",
      diagnostico_no_concluyente: "El diagnóstico quedó sin confirmar. Esta versión de U-Net está validada para manzano sano o con roya del cedro.",
      fuera_de_dominio: `Este cultivo o diagnóstico está fuera del dominio validado. ${modelStatus?.alcance || ""}`,
      sin_tejido: "U-Net no detectó tejido vegetal medible en esta fotografía.",
      modelo_no_disponible: "El modelo de segmentación U-Net no está disponible.",
      error_de_inferencia: "U-Net no pudo procesar la segmentación de esta fotografía.",
    };
    const area = valida && Number.isFinite(seg.area_afectada) ? seg.area_afectada : null;
    segmentValues.classList.toggle("hidden", area == null);
    segmentProgress.classList.toggle("hidden", area == null);
    if (area != null) {
      segmentValues.textContent = `Afectada: ${area.toFixed(2)} % · Sin afectación: ${(100 - area).toFixed(2)} %`;
      segmentProgress.value = area;
    }
    const descripcionModelo = valida ? `Modelo U-Net · ${seg.version_modelo}` : "";
    segmentStatus.textContent = valida ? descripcionModelo
      : historica ? `Registro U-Net anterior · ${seg.version_modelo || "versión sin registrar"}. La máscara binaria no está disponible.`
      : seg?.aproximada ? "Realce orientativo por color: marca manchas amarillas o marrones cercanas a tejido verde."
      : motivos[record.motivo_segmentacion] ? motivos[record.motivo_segmentacion]
      : record.estado === "Resultado no concluyente" || record.planta === "Planta no reconocida"
      ? "La segmentación requiere identificar la planta y obtener un diagnóstico concluyente."
      : modelStatus?.modelo_disponible ? `El diagnóstico quedó fuera del dominio validado o U-Net no pudo medir tejido en la foto. ${modelStatus.alcance || ""}`
      : "Segmentación U-Net no disponible. Se necesitan pesos entrenados y validados con máscaras de tejido y lesión.";
    segmentControls.classList.add("hidden");
    viewButtons.forEach((button) => { button.disabled = true; });
    showSegmentView("original");
    async function cargar(name, type) {
      const key = name + "-" + record.id;
      let url;
      async function verificar(blob) {
        if (!blob || !["image/png", "image/jpeg"].includes(blob.type)) throw new Error("Formato inválido");
        url = URL.createObjectURL(blob);
        const test = new Image();
        test.src = url;
        try {
          await test.decode();
        } catch (error) {
          URL.revokeObjectURL(url);
          url = null;
          throw error;
        }
      }
      try {
        const cached = await memoria.archivo(key);
        if (cached) {
          try {
            await verificar(cached);
          } catch {
            await memoria.borrarArchivo(key);
          }
        }
        if (!url) {
          try {
            const blob = await FitoscanAPI.obtenerImagenDiagnostico(record.id, type, true);
            if (version !== assetVersion) return;
            await verificar(blob);
            if (version !== assetVersion) { URL.revokeObjectURL(url); return; }
            const saved = await memoria.guardarArchivo(key, blob);
            if (name === "original" && saved && version === assetVersion && preferencias.seleccion) {
              memoria.actualizar({ seleccion: false });
              memoria.borrarArchivo("seleccion");
            }
          } catch (error) {
            const draft = name === "original" && preferencias.seleccion ? await memoria.archivo("seleccion") : null;
            if (!draft) throw error;
            await verificar(draft);
          }
        }
        if (version === assetVersion) segmentUrls[name] = url;
        else URL.revokeObjectURL(url);
      } catch {
        if (url) URL.revokeObjectURL(url);
      }
    }
    await Promise.all([
      record.tiene_imagen && cargar("original", "imagen"),
      Boolean(seg && record.tiene_mascara) && cargar("overlay", "mascara"),
    ]);
    if (version !== assetVersion) return;
    if (valida && area === 0) segmentStatus.textContent = descripcionModelo + " · Sin lesión detectada.";
    if (record.tiene_imagen && !segmentUrls.original) segmentStatus.textContent += " La fotografía original no está disponible.";
    const overlayAvailable = Boolean(segmentUrls.overlay);
    for (const button of viewButtons) {
      button.disabled = button.dataset.view === "overlay" ? !overlayAvailable : !segmentUrls[button.dataset.view];
    }
    segmentControls.classList.toggle("hidden", !Object.keys(segmentUrls).length);
    const previa = viewButtons.find((button) => button.dataset.view === preferencias.vista && !button.disabled);
    let vista = previa?.dataset.view || (overlayAvailable ? "overlay" : "original");
    showSegmentView(vista);
    if (valida) {
      await cargar("mask", "mascara-binaria");
      if (version !== assetVersion) return;
      for (const button of viewButtons) {
        if (button.dataset.view === "mask") button.disabled = !segmentUrls.mask;
        if (button.dataset.view === "overlay") button.disabled = !(segmentUrls.overlay || (segmentUrls.original && segmentUrls.mask));
      }
      if (segmentUrls.mask) segmentControls.classList.remove("hidden");
      const activa = viewButtons.find((button) => button.getAttribute("aria-pressed") === "true")?.dataset.view;
      if (activa === vista && preferencias.vista === "mask" && segmentUrls.mask) vista = "mask";
      else vista = activa || vista;
      if (!segmentUrls[vista] && vista === "original" && segmentUrls.mask) vista = "mask";
      showSegmentView(vista, vista === activa);
    }
    if (record.tiene_mascara && !(segmentUrls.overlay || (segmentUrls.original && segmentUrls.mask))) {
      segmentStatus.textContent += " El archivo de realce no está disponible.";
    }
    if (preferencias.scroll) {
      if (!segmentImage.complete) await segmentImage.decode().catch(() => {});
      if (version === assetVersion) window.scrollTo(0, preferencias.scroll);
    }
  }

  function renderRecomendaciones(recomendaciones, noConcluyente) {
    const container = byId("result-recomendaciones");
    container.replaceChildren();
    const groups = [
      { nombre: "Tratamiento", icon: "treatment", criterio: /^(tratamiento|aplica|trata|pulveriza|control quimico|retira)\b/ },
      { nombre: "Prevención", icon: "shield", criterio: /^(prevencion|previene|desinfecta|evita|reduce el riesgo|rota|separa)\b/ },
      { nombre: "Cuidados del cultivo", icon: "sprout", criterio: /^(cuidados?|riega|mant[eé]n|ajusta el riego|nivel de humedad|mejora la ventilacion)\b/ },
      { nombre: "Próximas acciones", icon: "actions", criterio: /^/ },
    ];
    const items = new Map();
    for (const text of recomendaciones || []) {
      const contenido = text.trim().replace(/^(?:[•*-]|\d+\.)\s+/, "");
      const normalized = contenido.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
      if (!normalized) continue;
      // En diagnósticos no concluyentes solo se muestran instrucciones de observación,
      // registro, mejor captura o consulta profesional que ya vienen del diagnóstico.
      if (noConcluyente && (!/^(observa|revisa|registra|toma|enfoca|consulta|procura|fotografia)\b/.test(normalized)
          || /\b(aplica|aplicar|pulveriza|mezcla|producto|dosis|fungicida|pesticida|insecticida|herbicida|bactericida|quimico)\b/.test(normalized))) continue;
      const group = groups.find(({ criterio }) => criterio.test(normalized));
      const entrada = contenido.replace(/^(?:Tratamiento|Prevenci[oó]n|Cuidados(?: del cultivo)?|Pr[oó]ximas acciones)\s*:\s*/i, "");
      if (!entrada) continue;
      if (!items.has(group)) items.set(group, []);
      items.get(group).push(entrada);
    }
    for (const group of groups) {
      if (!items.has(group)) continue;
      const card = document.createElement("section");
      card.className = "recommendation-card";
      const title = document.createElement("h4");
      title.innerHTML = `<svg class="ui-icon" aria-hidden="true" focusable="false"><use href="assets/fitoscan-icons.svg#${group.icon}"></use></svg>`;
      title.append(group.nombre);
      const list = document.createElement("ul");
      for (const text of items.get(group)) {
        const item = document.createElement("li");
        item.textContent = text;
        list.append(item);
      }
      card.append(title, list);
      container.append(card);
    }
    if (!items.size) {
      const empty = document.createElement("p");
      empty.className = "text-muted";
      empty.textContent = noConcluyente ? "No hay indicaciones específicas para este resultado no concluyente."
        : "Este diagnóstico no incluye recomendaciones guardadas.";
      container.append(empty);
    }
  }

  function renderResultado(r, desdeTrabajo = false) {
    const previo = memoria.leer();
    const preferencias = previo.id === r.id ? previo : { seleccion: desdeTrabajo && previo.seleccion };
    if (previo.id && previo.id !== r.id) {
      for (const key of ["original", "overlay", "mask"]) memoria.borrarArchivo(key + "-" + previo.id);
      memoria.borrarArchivo("seleccion");
    }
    if (!desdeTrabajo && previo.id !== r.id && previo.seleccion) memoria.borrarArchivo("seleccion");
    memoria.actualizar({ id: r.id, solicitud: null, vista: preferencias.vista || null,
      scroll: preferencias.scroll || 0, opacidad: preferencias.opacidad || null, seleccion: Boolean(preferencias.seleccion),
      motivo: r.motivo_segmentacion || preferencias.motivo || null });
    r.motivo_segmentacion ||= preferencias.motivo;
    const date = document.getElementById("result-date");
    diagnosed = r;
    byId("result-error").style.display = "none";
    startFollowupBtn.disabled = false;
    opacity.value = preferencias.opacidad ?? opacity.defaultValue;
    segmentTint.parentElement.style.opacity = Number(opacity.value) / 100;
    const utcDate = r.fecha && (/(Z|[+-]\d\d:\d\d)$/.test(r.fecha) ? r.fecha : r.fecha + "Z");
    date.textContent = utcDate ? new Date(utcDate).toLocaleString("es-PE") : "";
    document.getElementById("ask-flora-btn").href = r.id
      ? `chatbot.html?diagnostico=${encodeURIComponent(r.id)}`
      : "chatbot.html";
    const noConcluyente = r.estado === "Resultado no concluyente";
    document.getElementById("result-planta").textContent = r.planta;
    document.getElementById("result-cientifico").textContent = r.nombre_cientifico || "—";
    document.getElementById("result-enfermedad").textContent = r.enfermedad;
    document.getElementById("result-findings-title").textContent = r.fuente_diagnostico === "gemini_vision"
      ? "Hallazgos visuales"
      : "Interpretación del resultado";
    document.getElementById("result-explicacion").textContent = r.explicacion;

    const cp = pct(r.confianza_planta);
    const ce = pct(r.confianza_enfermedad);
    document.getElementById("plant-confidence-value").textContent = r.confianza_planta == null ? "Sin estimación" : cp.toFixed(1) + "%";
    document.getElementById("plant-confidence-fill").style.width = `${cp}%`;
    document.getElementById("disease-confidence-value").textContent = r.confianza_enfermedad == null ? "Sin estimación" : ce.toFixed(1) + "%";
    document.getElementById("disease-confidence-fill").style.width = `${ce}%`;

    const estadoEl = document.getElementById("result-estado");
    estadoEl.textContent = r.estado;
    estadoEl.className = `badge ${r.estado === "Planta sana" ? "badge-low" : noConcluyente ? "badge-medium" : "badge-high"}`;

    const gravedadEl = document.getElementById("result-gravedad");
    const gravedadMap = {
      ninguna: ["Ninguna", "badge-low"], baja: ["Baja", "badge-low"], media: ["Media", "badge-medium"],
      alta: ["Alta", "badge-high"], "no determinada": ["No determinada", "badge-medium"],
    };
    const [label, cls] = gravedadMap[String(r.gravedad).toLowerCase()] || ["No determinada", "badge-medium"];
    gravedadEl.textContent = label;
    gravedadEl.className = `badge ${cls}`;
    byId("result-severity").classList.toggle("hidden", noConcluyente || label === "No determinada" || label === "Ninguna");

    const avisos = document.getElementById("result-advertencias");
    avisos.innerHTML = "";
    (r.advertencias || []).forEach((t) => {
      const li = document.createElement("li");
      li.textContent = `⚠️ ${t}`;
      avisos.appendChild(li);
    });
    renderRecomendaciones(r.recomendaciones, noConcluyente);

    showStage("result");
    byId("result-title").focus();
    renderSegmentacion(r, preferencias);
    startFollowupBtn.classList.toggle("hidden", !(r.referencia_seguimiento || r.seguimiento_id || r.tiene_imagen));
    cambiarEtiqueta(startFollowupBtn, r.seguimiento_archivado ? "Ver cultivo archivado"
      : r.seguimiento_id ? "Continuar seguimiento" : "Iniciar seguimiento");
    const fuente = document.getElementById("result-fuente");
    fuente.classList.toggle("hidden", !r.fuente_diagnostico);
    fuente.textContent = r.fuente_diagnostico === "gemini_vision"
      ? "Gemini Vision · confianza orientativa"
      : "CNN local" + (r.version_modelo ? " · " + r.version_modelo : "");
  }

  startFollowupBtn.addEventListener("click", async () => {
    if (!diagnosed || startFollowupBtn.disabled) return;
    const record = diagnosed;
    if (record.seguimiento_id) {
      location.href = record.seguimiento_archivado
        ? "seguimiento.html?archivado=" + encodeURIComponent(record.seguimiento_id)
        : "seguimiento.html?id=" + encodeURIComponent(record.seguimiento_id);
      return;
    }
    const form = new FormData();
    form.append("diagnostico_id", record.id);
    startFollowupBtn.disabled = true;
    cambiarEtiqueta(startFollowupBtn, "Creando seguimiento…");
    try {
      const data = await FitoscanAPI.iniciarSeguimiento(form);
      if (diagnosed === record) location.href = "seguimiento.html?id=" + encodeURIComponent(data.id_seguimiento);
    } catch (error) {
      if (diagnosed === record && !error.navigationChanged) fitoscanShow(byId("result-error"), error.message);
    } finally {
      if (diagnosed === record) {
        startFollowupBtn.disabled = false;
        cambiarEtiqueta(startFollowupBtn, "Iniciar seguimiento");
      }
    }
  });

  async function recoverDiagnosis(id) {
    const controller = beginRequest("Abriendo diagnóstico", "Recuperando el resultado guardado.");
    byId("abort-diagnosis-btn").textContent = "Cerrar resultado guardado";
    try {
      const record = await FitoscanAPI.obtenerDiagnostico(id, controller.signal);
      if (request !== controller) return;
      request = null;
      renderResultado(record);
    } catch (error) {
      if (request !== controller) return;
      request = null;
      if (error.status === 404) resetDiagnosis();
      else {
        showStage("initial");
        byId("reconnect-diagnosis-btn").textContent = "Volver a cargar el diagnóstico";
        byId("reconnect-diagnosis-btn").classList.remove("hidden");
      }
      if (!error.navigationChanged) fitoscanShow(errorBox, error.message);
    }
  }

  window.addEventListener("pagehide", (event) => {
    if (stage === "result") memoria.actualizar({ scroll: window.scrollY });
    request?.abort();
    stopCamera();
    imageVersion++;
    if (!event.persisted) {
      clearSelection();
      resetSegmentAssets();
    } else if (["camera", "processing"].includes(stage)) {
      request = null;
      showStage(selectedFile ? "selected" : "initial");
    }
  });

  async function restaurar() {
    const id = new URLSearchParams(location.search).get("id") || memoria.leer().id;
    if (id) return recoverDiagnosis(id);
    const temporal = memoria.leer();
    if (!temporal.seleccion && !temporal.solicitud) return;
    const foto = await memoria.archivo("seleccion");
    if (request || stage !== "initial" || selectedFile) return;
    if (foto) {
      selectedFile = foto instanceof File ? foto : new File([foto], "foto.jpg", { type: foto.type });
      previewUrl = URL.createObjectURL(foto);
      previewImage.src = previewUrl;
      showStage("selected");
    }
    if (temporal.solicitud) {
      solicitud = temporal.solicitud;
      procesar(solicitud, selectedFile, true);
    }
  }

  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
  restaurar();
});
