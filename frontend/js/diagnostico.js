// Módulo de diagnóstico por imagen: sube la foto, llama al backend (CNN) y renderiza el resultado.
document.addEventListener("DOMContentLoaded", () => {
  if (!window.FITOSCAN_AUTHORIZED) return;
  const uploadZone = document.getElementById("upload-zone");
  const fileInput = document.getElementById("file-input");
  const previewImage = document.getElementById("preview-image");
  const imageActions = document.getElementById("image-actions");
  const changeImageBtn = document.getElementById("change-image-btn");
  const cancelImageBtn = document.getElementById("cancel-image-btn");
  const analyzeBtn = document.getElementById("analyze-btn");
  const resetBtn = document.getElementById("reset-btn");
  const resultPanel = document.getElementById("result-panel");
  const startFollowupBtn = document.getElementById("start-followup-btn");
  const errorBox = document.getElementById("diag-error");

  const TIPOS_VALIDOS = ["image/jpeg", "image/png"];

  let selectedFile = null;
  let previewUrl = null;
  let imageVersion = 0;
  let analyzing = false;
  let diagnosed = null;
  let pendingPhoto = null;
  let pendingUrl = null;
  let stream = null;
  let cameraVersion = 0;
  const facing = document.getElementById("diagnosis-camera-facing");
  const cameraPanel = document.getElementById("camera-panel");
  const video = document.getElementById("camera-video");
  const openCamera = document.getElementById("open-camera-btn");
  const capture = document.getElementById("capture-camera-btn");
  const review = document.getElementById("capture-review");
  const capturePreview = document.getElementById("capture-preview");
  const status = document.getElementById("diagnosis-status");

  function discardCapture() {
    pendingPhoto = null;
    capturePreview.removeAttribute("src");
    if (pendingUrl) URL.revokeObjectURL(pendingUrl);
    pendingUrl = null;
    review.classList.add("hidden");
    analyzeBtn.disabled = analyzing || !selectedFile;
  }
  function stopCamera() {
    cameraVersion++;
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.srcObject = null;
    cameraPanel.classList.add("hidden");
    capture.disabled = true;
    openCamera.disabled = false;
  }

  openCamera.addEventListener("click", async () => {
    if (analyzing) return;
    stopCamera();
    discardCapture();
    errorBox.style.display = "none";
    if (!navigator.mediaDevices?.getUserMedia) {
      fitoscanShow(errorBox, "La cámara requiere HTTPS o localhost. También puedes subir una fotografía.");
      return;
    }
    const version = ++cameraVersion;
    openCamera.disabled = true;
    cameraPanel.classList.remove("hidden");
    analyzeBtn.disabled = true;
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
      stopCamera();
      analyzeBtn.disabled = analyzing || !selectedFile;
      fitoscanShow(errorBox, "No se pudo abrir la cámara. Revisa los permisos o sube una imagen.");
    }
  });
  facing.addEventListener("change", () => {
    if (!cameraPanel.classList.contains("hidden")) {
      stopCamera();
      openCamera.click();
    }
  });
  document.getElementById("retake-camera-btn").addEventListener("click", () => openCamera.click());
  document.getElementById("discard-camera-btn").addEventListener("click", discardCapture);
  document.getElementById("confirm-camera-btn").addEventListener("click", () => {
    if (pendingPhoto) handleFile(pendingPhoto);
  });

  document.getElementById("close-camera-btn").addEventListener("click", () => {
    stopCamera();
    analyzeBtn.disabled = analyzing || !selectedFile;
  });
  window.addEventListener("pagehide", () => {
    stopCamera();
    discardCapture();
  });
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
      stopCamera();
      if (blob) {
        pendingPhoto = new File([blob], "captura.jpg", { type: "image/jpeg" });
        pendingUrl = URL.createObjectURL(blob);
        capturePreview.src = pendingUrl;
        review.classList.remove("hidden");
      }
      else {
        analyzeBtn.disabled = analyzing || !selectedFile;
        fitoscanShow(errorBox, "No se pudo guardar la captura. Inténtalo de nuevo.");
      }
    }, "image/jpeg", 0.9);
  });

  // Si no hay ningún modelo disponible se avisa de forma amable; el detalle técnico queda en el log del backend.
  // Muestra el estado real del diagnóstico: CNN local, fallback Gemini o no disponible.
  const avisoBox = document.getElementById("diag-aviso");
  FitoscanAPI.estadoDiagnostico()
    .then((estado) => {
      modelStatus = estado.segmentacion;
      const cnnLocal = !!(estado.modelo_planta && estado.modelo_enfermedad);
      if (cnnLocal) {
        avisoBox.classList.add("hidden");
        return;
      }
      if (estado.disponible && estado.fuente_activa === "gemini_vision") {
        avisoBox.textContent = "El modelo CNN local está pendiente de validación. Mientras tanto, el análisis visual usa un fallback temporal por Gemini con resultados orientativos.";
        avisoBox.classList.remove("hidden");
        return;
      }
      if (!estado.disponible) {
        avisoBox.textContent = "No hay un motor de diagnóstico disponible en este momento. El diagnóstico automático está pendiente hasta contar con modelos validados.";
        avisoBox.classList.remove("hidden");
      }
    })
    .catch(() => {});

  uploadZone.addEventListener("click", (event) => {
    if (event.target !== fileInput) fileInput.click();
  });

  ["dragover", "dragenter"].forEach((evt) =>
    uploadZone.addEventListener(evt, (e) => {
      e.preventDefault();
      uploadZone.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    uploadZone.addEventListener(evt, (e) => {
      e.preventDefault();
      uploadZone.classList.remove("dragover");
    })
  );
  uploadZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (file) handleFile(file);
  });

  changeImageBtn.addEventListener("click", () => fileInput.click());
  cancelImageBtn.addEventListener("click", limpiarImagenSeleccionada);
  resetBtn.addEventListener("click", reiniciarDiagnostico);

  async function handleFile(file) {
    resetSegmentAssets();
    if (analyzing) return;
    discardCapture();
    stopCamera();
    analyzeBtn.disabled = !selectedFile;
    errorBox.style.display = "none";
    if (!TIPOS_VALIDOS.includes(file.type)) {
      fitoscanShow(errorBox, "Formato no soportado. Usa una imagen JPG o PNG.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      fitoscanShow(errorBox, "La imagen supera los 10 MB.");
      return;
    }
    limpiarImagenSeleccionada();
    const version = imageVersion;
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
      if (version !== imageVersion) return;
      if (Math.min(image.naturalWidth, image.naturalHeight) < 150) {
        throw new Error("Usa una imagen de al menos 150 píxeles por lado.");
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
      previewUrl = url;
      selectedFile = file;
      previewImage.src = url;
      previewImage.classList.remove("hidden");
      imageActions.classList.remove("hidden");
      analyzeBtn.disabled = !cameraPanel.classList.contains("hidden");
    } catch (error) {
      if (version === imageVersion) fitoscanShow(errorBox, image.naturalWidth ? error.message : "No se pudo leer la imagen.");
    } finally {
      if (previewUrl !== url) URL.revokeObjectURL(url);
    }
  }

  // Permite corregir una imagen equivocada antes de enviarla al análisis.
  function limpiarImagenSeleccionada() {
    if (analyzing) return;
    diagnosed = null;
    resultPanel.classList.remove("show");
    startFollowupBtn.classList.add("hidden");
    resetBtn.classList.add("hidden");
    imageVersion++;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    selectedFile = null;
    fileInput.value = "";
    previewImage.src = "";
    previewImage.classList.add("hidden");
    imageActions.classList.add("hidden");
    uploadZone.classList.remove("hidden");
    analyzeBtn.disabled = true;
  }

  function reiniciarDiagnostico() {
    if (analyzing) return;
    stopCamera();
    discardCapture();
    limpiarImagenSeleccionada();
    resultPanel.classList.remove("show");
    startFollowupBtn.classList.add("hidden");
    resetBtn.classList.add("hidden");
  }

  analyzeBtn.addEventListener("click", async () => {
    if (!selectedFile || pendingPhoto || analyzing || !cameraPanel.classList.contains("hidden")) return;
    analyzing = true;
    openCamera.disabled = true;
    analyzeBtn.disabled = true;
    analyzeBtn.innerHTML = '<span class="spinner" aria-hidden="true"></span> Analizando planta…';
    status.textContent = "Análisis en curso.";

    const formData = new FormData();
    formData.append("imagen", selectedFile);

    let resultado;
    try {
      // El backend guarda el resultado en la base de datos asociado al usuario autenticado.
      resultado = await FitoscanAPI.diagnosticar(formData);
    } catch (err) {
      fitoscanShow(errorBox, err.message || "No se pudo analizar la imagen. Inténtalo de nuevo.");
      return;
    } finally {
      analyzing = false;
      openCamera.disabled = false;
      analyzeBtn.disabled = false;
      analyzeBtn.textContent = "Analizar planta con IA";
      status.textContent = "";
    }

    errorBox.style.display = "none";
    diagnosed = resultado;
    if (resultado.id) history.replaceState(null, "", "diagnostico.html?id=" + encodeURIComponent(resultado.id));
    renderResultado(resultado);
    resetBtn.classList.remove("hidden");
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
  const segmentTint = document.getElementById("segment-tint");
  const opacity = document.getElementById("segment-opacity");
  const opacityControl = document.getElementById("segment-opacity-control");
  const viewButtons = [...segmentControls.querySelectorAll("button")];
  let segmentUrls = {};
  let assetVersion = 0;
  let modelStatus;

  function resetSegmentAssets() {
    assetVersion++;
    Object.values(segmentUrls).forEach((url) => URL.revokeObjectURL(url));
    segmentUrls = {};
  }

  function showSegmentView(view) {
    const interactive = Boolean(segmentUrls.original && segmentUrls.mask && view === "overlay");
    const source = interactive ? segmentUrls.original : segmentUrls[view];
    viewButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    });
    opacityControl.classList.toggle("hidden", !interactive);
    segmentTint.hidden = !interactive;
    segmentTint.style.maskImage = interactive ? `url("${segmentUrls.mask}")` : "";
    segmentFigure.classList.toggle("hidden", !source);
    if (source) segmentImage.src = source;
    else segmentImage.removeAttribute("src");
    segmentImage.alt = {
      original: "Imagen original del diagnóstico", overlay: "Zonas afectadas destacadas en rojo",
      mask: "Máscara binaria de la lesión, en blanco",
    }[view];
  }

  opacity.addEventListener("input", () => {
    segmentTint.style.opacity = Number(opacity.value) / 100;
  });
  viewButtons.forEach((button) => button.addEventListener("click", () => showSegmentView(button.dataset.view)));

  async function renderSegmentacion(record) {
    resetSegmentAssets();
    const version = assetVersion;
    const seg = record.segmentacion;
    const valida = seg?.metodo === "unet" && !seg.aproximada && record.tiene_mascara_binaria;
    const historica = seg?.metodo === "unet" && !valida;
    const area = valida && Number.isFinite(seg.area_afectada) ? seg.area_afectada : null;
    segmentValues.classList.toggle("hidden", area == null);
    segmentProgress.classList.toggle("hidden", area == null);
    if (area != null) {
      segmentValues.textContent = `Afectada: ${area.toFixed(2)} % · Sin afectación: ${(100 - area).toFixed(2)} %`;
      segmentProgress.value = area;
    }
    segmentStatus.textContent = valida ? `Modelo U-Net · ${seg.version_modelo}`
      : historica ? `Registro U-Net anterior · ${seg.version_modelo || "versión sin registrar"}. ${seg.area_afectada == null ? "" : `Afectación registrada con el método anterior: ${seg.area_afectada} %. `}La máscara binaria validada no está disponible.`
      : seg?.aproximada ? "Registro anterior por color. La segmentación U-Net no está disponible para esta imagen."
      : modelStatus?.modelo_disponible ? `Sin segmentación válida para esta imagen. ${modelStatus.alcance || "U-Net disponible para los cultivos validados."}`
      : "Segmentación U-Net no disponible. Se necesitan pesos entrenados y validados con máscaras de tejido y lesión.";
    segmentControls.classList.add("hidden");
    showSegmentView("original");
    const assets = [];
    if (record.tiene_imagen) assets.push(["original", "imagen"]);
    if ((valida || historica) && record.tiene_mascara) assets.push(["overlay", "mascara"]);
    if (valida) assets.push(["mask", "mascara-binaria"]);
    await Promise.all(assets.map(async ([name, type]) => {
      try {
        const url = await FitoscanAPI.obtenerImagenDiagnostico(record.id, type);
        if (version === assetVersion) segmentUrls[name] = url;
        else URL.revokeObjectURL(url);
      } catch {
        // Se conserva el resultado aunque no se pueda abrir uno de sus archivos.
      }
    }));
    if (version !== assetVersion) return;
    if (assets.some(([name]) => !segmentUrls[name])) segmentStatus.textContent += " Hay archivos guardados que no pudieron abrirse.";
    const overlayAvailable = Boolean(segmentUrls.overlay || (segmentUrls.original && segmentUrls.mask));
    for (const button of viewButtons) {
      button.disabled = button.dataset.view === "overlay" ? !overlayAvailable : !segmentUrls[button.dataset.view];
    }
    segmentControls.classList.toggle("hidden", !Object.keys(segmentUrls).length);
    showSegmentView(overlayAvailable ? "overlay" : segmentUrls.original ? "original" : "mask");
  }

  function renderResultado(r) {
    const date = document.getElementById("result-date");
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

    const avisos = document.getElementById("result-advertencias");
    avisos.innerHTML = "";
    (r.advertencias || []).forEach((t) => {
      const li = document.createElement("li");
      li.textContent = `⚠️ ${t}`;
      avisos.appendChild(li);
    });
    const list = document.getElementById("result-recomendaciones");
    list.innerHTML = "";
    r.recomendaciones.forEach((rec) => {
      const li = document.createElement("li");
      li.textContent = rec;
      list.appendChild(li);
    });

    resultPanel.classList.add("show");
    renderSegmentacion(r);
    startFollowupBtn.classList.toggle("hidden", !(r.referencia_seguimiento || r.seguimiento_id || r.tiene_imagen));
    startFollowupBtn.textContent = r.seguimiento_archivado ? "Ver cultivo archivado"
      : r.seguimiento_id ? "Continuar seguimiento" : "Iniciar seguimiento";
    const fuente = document.getElementById("result-fuente");
    fuente.classList.toggle("hidden", !r.fuente_diagnostico);
    fuente.textContent = r.fuente_diagnostico === "gemini_vision"
      ? "Gemini Vision · confianza orientativa"
      : "CNN local" + (r.version_modelo ? " · " + r.version_modelo : "");
  }

  startFollowupBtn.addEventListener("click", async () => {
    if (!diagnosed || pendingPhoto || analyzing) return;
    if (diagnosed.seguimiento_id) {
      location.href = diagnosed.seguimiento_archivado
        ? "seguimiento.html?archivado=" + encodeURIComponent(diagnosed.seguimiento_id)
        : "seguimiento.html?id=" + encodeURIComponent(diagnosed.seguimiento_id);
      return;
    }
    const form = new FormData();
    form.append("diagnostico_id", diagnosed.id);
    analyzing = true;
    analyzeBtn.disabled = true;
    startFollowupBtn.disabled = true;
    status.textContent = "Creando seguimiento…";
    try {
      const data = await FitoscanAPI.iniciarSeguimiento(form);
      location.href = "seguimiento.html?id=" + encodeURIComponent(data.id_seguimiento);
    } catch (error) {
      fitoscanShow(errorBox, error.message);
    } finally {
      analyzing = false;
      analyzeBtn.disabled = false;
      startFollowupBtn.disabled = false;
      status.textContent = "";
    }
  });

  const requestedId = new URLSearchParams(location.search).get("id");
  resetBtn.addEventListener("click", () => {
    resetSegmentAssets();
    if (new URLSearchParams(location.search).has("id")) history.replaceState(null, "", "diagnostico.html");
  });
  window.addEventListener("pagehide", (event) => { if (!event.persisted) resetSegmentAssets(); });

  async function recoverDiagnosis(id) {
    try {
      const record = await FitoscanAPI.obtenerDiagnostico(id);
      if (selectedFile || diagnosed || !location.search) return;
      diagnosed = record;
      renderResultado(record);
      resetBtn.classList.remove("hidden");
      const notice = (message) => {
        const item = document.createElement("li");
        item.textContent = message;
        document.getElementById("result-advertencias").append(item);
      };
      if (!record.tiene_imagen) notice("La fotografía original no está disponible en este registro.");
      if (!record.explicacion) notice("El registro no incluye hallazgos visuales guardados.");
      if (!record.recomendaciones.length) notice("El registro no incluye recomendaciones guardadas.");
      if (diagnosed === record) resultPanel.scrollIntoView({ block: "start" });
    } catch (error) {
      if (!error.navigationChanged) fitoscanShow(errorBox, error.message);
    }
  }
  if (requestedId) recoverDiagnosis(requestedId);
});
