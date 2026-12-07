// Historial recuperable y actividad reciente del panel.
document.addEventListener("DOMContentLoaded", () => {
  if (!window.FITOSCAN_AUTHORIZED) return;
  const historyList = document.getElementById("actividad-lista");
  const list = historyList || document.getElementById("actividad-reciente");
  if (!list) return;
  const memoria = FitoscanSesion.modulo(historyList ? "historial" : "panel");
  const anterior = memoria.leer();
  const search = document.getElementById("actividad-busqueda");
  const buttons = [...document.querySelectorAll("#filter-tabs button")];
  const error = document.getElementById("historial-error");
  const empty = document.getElementById("historial-empty");
  const urls = [];
  let records = [];
  let generation = 0;
  let selected = "todo";
  let loaded = false;
  let restaurarScroll = anterior.scroll || 0;
  if (search) search.value = anterior.busqueda || "";

  const date = (value) => new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z");
  const normalized = (s) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  function node(tag, className, text) {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  }

  function card(activity) {
    const diagnosis = activity.tipo === "diagnostico";
    const flora = activity.tipo === "consulta";
    const [icon, module, action, href] = diagnosis
      ? ["🌿", "Diagnóstico", "Abrir diagnóstico", "diagnostico.html?id=" + activity.id]
      : flora
        ? ["💬", "Flora", "Continuar conversación", "chatbot.html?conversacion=" + encodeURIComponent(activity.referencia)]
        : ["⛅", "Clima", "Recuperar consulta climática", "clima.html?consulta=" + activity.id];
    const link = node("a", "activity-link", "");
    link.href = href;
    const symbol = node("span", "activity-symbol", icon);
    symbol.setAttribute("aria-hidden", "true");
    const body = node("div", "activity-body", "");
    body.append(node("small", "text-muted", module + " · " + date(activity.fecha).toLocaleString("es-PE")),
      node("strong", "", activity.titulo || activity.planta || module),
      node("p", "text-muted", activity.resumen || [activity.enfermedad, activity.estado].filter(Boolean).join(" · ")));
    link.append(symbol, body, node("span", "btn btn-secondary activity-action", action));
    if (activity.imagen_url) {
      FitoscanAPI.obtenerImagenDiagnostico(activity.id).then((url) => {
        if (!link.isConnected) return URL.revokeObjectURL(url);
        urls.push(url);
        const photo = node("img", "activity-thumbnail", "");
        photo.alt = "";
        photo.addEventListener("load", () => {
          if (link.isConnected) symbol.replaceWith(photo);
        }, { once: true });
        photo.src = url;
      }).catch(() => {});
    }
    return link;
  }

  function render() {
    urls.splice(0).forEach((url) => URL.revokeObjectURL(url));
    list.replaceChildren();
    if (!loaded) return;
    const query = normalized(search?.value.trim() || "");
    const visible = records.filter((activity) => normalized([
      activity.titulo, activity.planta, activity.nombre_cientifico, activity.enfermedad,
      activity.estado, activity.resumen, activity.explicacion, date(activity.fecha).toLocaleString("es-PE"),
    ].join(" ")).includes(query));

    if (empty) {
      empty.style.display = visible.length ? "none" : "";
      empty.textContent = query ? "No se encontraron actividades." : "Aún no tienes actividad en esta categoría.";
    } else if (!visible.length) {
      list.append(node("p", "text-muted", "Aún no tienes actividad registrada."));
    }
    let group;
    for (const activity of visible) {
      const label = date(activity.fecha).toLocaleDateString("es-PE", { dateStyle: "long" });
      if (historyList && label !== group) {
        list.append(node("h2", "activity-date", label));
        group = label;
      }
      list.append(card(activity));
    }
  }

  async function load() {
    const version = ++generation;
    try {
      const data = await FitoscanAPI.obtenerActividad(selected);
      if (version !== generation) return;
      records = historyList ? data : data.slice(0, 5);
      loaded = true;
      if (error) error.style.display = "none";
      render();
      if (restaurarScroll) {
        window.scrollTo(0, restaurarScroll);
        restaurarScroll = 0;
      }
    } catch (err) {
      if (version !== generation || err.navigationChanged || err.sessionExpired) return;
      if (error) fitoscanShow(error, err.message);
      else list.replaceChildren(node("p", "text-muted", err.message));
    }
  }

  function select(type) {
    selected = type;
    memoria.actualizar({ tipo: type });
    loaded = false;
    render();
    if (empty) empty.style.display = "none";
    for (const button of buttons) {
      const active = button.dataset.tipo === type;
      button.classList.toggle("btn-primary", active);
      button.classList.toggle("btn-secondary", !active);
      button.setAttribute("aria-pressed", active);
    }
    load();
  }

  buttons.forEach((button) => button.addEventListener("click", () => select(button.dataset.tipo)));
  search?.addEventListener("input", () => {
    memoria.actualizar({ busqueda: search.value });
    render();
  });
  if (!historyList) FitoscanAPI.alCambiarCultivos(load);
  const type = new URLSearchParams(location.search).get("tipo");
  const filtro = type || anterior.tipo;
  select(buttons.some((button) => button.dataset.tipo === filtro) ? filtro : "todo");
  window.addEventListener("pageshow", (event) => { if (event.persisted) load(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
  window.addEventListener("pagehide", () => {
    memoria.actualizar({ scroll: window.scrollY });
    urls.splice(0).forEach((url) => URL.revokeObjectURL(url));
  });
});
