window.vincularMapaUbicacion = function vincularMapaUbicacion(panel, lat, lon, onSelect = () => {}) {
  let map;
  let marker;
  const status = panel.querySelector("[data-map-status]");
  const visible = () => panel.tagName !== "DETAILS" || panel.open;

  function seleccionarPunto(latlng) {
    const point = latlng.wrap();
    lat.value = point.lat.toFixed(6);
    lon.value = point.lng.toFixed(6);
    actualizarMarcador(false);
    onSelect();
  }

  function actualizarMarcador(recenter = true) {
    if (!map || !visible()) return;
    map.invalidateSize();
    const point = [lat.valueAsNumber, lon.valueAsNumber];
    if (!point.every(Number.isFinite) || !lat.validity.valid || !lon.validity.valid) {
      marker?.remove();
      marker = null;
      return;
    }
    if (marker) marker.setLatLng(point);
    else {
      marker = L.marker(point, { draggable: true, title: "Ubicación seleccionada" }).addTo(map);
      marker.on("dragend", () => seleccionarPunto(marker.getLatLng()));
    }
    if (recenter) map.setView(point, Math.max(map.getZoom(), 12));
  }

  function iniciarMapa() {
    if (!visible()) return;
    if (!window.L) {
      status.textContent = "Mapa no disponible. Puedes ingresar las coordenadas manualmente.";
      return;
    }
    if (!map) {
      map = L.map(panel.querySelector("[data-map]"), { scrollWheelZoom: false }).setView([-9.2, -75], 5);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      }).on("tileerror", () => {
        status.textContent = "Algunas teselas no se cargaron. Puedes ingresar las coordenadas manualmente.";
      }).addTo(map);
      map.on("click", ({ latlng }) => seleccionarPunto(latlng));
    }
    actualizarMarcador();
  }

  if (panel.tagName === "DETAILS") panel.addEventListener("toggle", iniciarMapa);
  else iniciarMapa();
  lat.addEventListener("change", () => actualizarMarcador());
  lon.addEventListener("change", () => actualizarMarcador());
  actualizarMarcador.vista = () => map ? { centro: map.getCenter().wrap(), zoom: map.getZoom() } : null;
  actualizarMarcador.restaurarVista = (vista) => {
    if (map && vista) map.setView([vista.centro.lat, vista.centro.lng], vista.zoom);
  };
  return actualizarMarcador;
};
