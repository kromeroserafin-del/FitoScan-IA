// Estado temporal por pestaña y credencial. Los registros guardados siguen en la API.
const FitoscanSesion = (() => {
  const PREFIX = "fitoscan:trabajo:";
  const TTL = 7 * 86400 * 1000;
  const token = () => localStorage.getItem("fitoscan_token");
  const vinculo = (jwt) => jwt?.split(".").at(-1);
  const uuid = () => {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    return [...bytes].map((byte, i) => ([4, 6, 8, 10].includes(i) ? "-" : "") + byte.toString(16).padStart(2, "0")).join("");
  };
  let conexion;

  function leer(clave) {
    try { return JSON.parse(sessionStorage.getItem(PREFIX + clave)); }
    catch { return null; }
  }

  function guardar(clave, valor) {
    try { sessionStorage.setItem(PREFIX + clave, JSON.stringify(valor)); }
    catch { /* El almacenamiento puede estar deshabilitado. */ }
  }

  function abrir() {
    if (!conexion) conexion = new Promise((resolve, reject) => {
      const solicitud = indexedDB.open("fitoscan-archivos-temporales", 1);
      solicitud.onupgradeneeded = () => {
        const archivos = solicitud.result.createObjectStore("archivos", { keyPath: "clave" });
        archivos.createIndex("sesion", "sesion");
        archivos.createIndex("vence", "vence");
      };
      solicitud.onsuccess = () => resolve(solicitud.result);
      solicitud.onerror = () => reject(solicitud.error);
    });
    return conexion;
  }

  async function transaccion(modo, operar) {
    const db = await abrir();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("archivos", modo);
      const solicitud = operar(tx.objectStore("archivos"));
      tx.oncomplete = () => resolve(solicitud?.result);
      tx.onabort = () => reject(tx.error);
    });
  }

  function borrarPorIndice(indice, rango) {
    return transaccion("readwrite", (archivos) => {
      const cursor = archivos.index(indice).openKeyCursor(rango);
      cursor.onsuccess = () => {
        if (!cursor.result) return;
        archivos.delete(cursor.result.primaryKey);
        cursor.result.continue();
      };
    }).catch(() => {});
  }

  function limpiar(borrarArchivos = true) {
    const anterior = leer("id");
    try {
      Object.keys(sessionStorage).filter((clave) => clave.startsWith(PREFIX))
        .forEach((clave) => sessionStorage.removeItem(clave));
    } catch {}
    return anterior && borrarArchivos ? borrarPorIndice("sesion", anterior.id) : Promise.resolve();
  }

  function sesion() {
    const cuenta = vinculo(token());
    if (!cuenta) return null;
    const anterior = leer("id");
    if (anterior?.cuenta === cuenta && window.name === PREFIX + anterior.id) return anterior.id;
    // Una pestaña abierta por otra puede heredar una copia de sessionStorage.
    limpiar(anterior && anterior.cuenta !== cuenta && window.name === PREFIX + anterior.id);
    const id = uuid();
    window.name = PREFIX + id;
    guardar("id", { cuenta, id });
    if (typeof IDBKeyRange !== "undefined") borrarPorIndice("vence", IDBKeyRange.upperBound(Date.now()));
    return id;
  }

  function modulo(nombre) {
    const id = sesion();
    const vigente = () => {
      const actual = leer("id");
      return id && actual?.id === id && actual.cuenta === vinculo(token()) && window.name === PREFIX + id;
    };
    const clave = (archivo) => [id, nombre, archivo].join(":");
    return {
      leer: () => vigente() ? leer(nombre) || {} : {},
      actualizar(datos) {
        if (vigente()) guardar(nombre, { ...leer(nombre), ...datos });
      },
      limpiar() {
        if (vigente()) guardar(nombre, {});
      },
      async archivo(nombreArchivo) {
        if (!vigente()) return null;
        try {
          const fila = await transaccion("readonly", (archivos) => archivos.get(clave(nombreArchivo)));
          if (!vigente() || !fila || fila.vence <= Date.now()) return null;
          return fila.blob;
        } catch { return null; }
      },
      async guardarArchivo(nombreArchivo, blob) {
        if (!vigente()) return false;
        try {
          await transaccion("readwrite", (archivos) => {
            if (!vigente()) return;
            return archivos.put({ clave: clave(nombreArchivo), sesion: id, vence: Date.now() + TTL, blob });
          });
          return Boolean(vigente());
        } catch { return false; }
      },
      async borrarArchivo(nombreArchivo) {
        if (!vigente()) return;
        await transaccion("readwrite", (archivos) => archivos.delete(clave(nombreArchivo))).catch(() => {});
      },
    };
  }

  window.addEventListener("storage", async (evento) => {
    if (evento.key === "fitoscan_token" && evento.oldValue !== evento.newValue) {
      await limpiar();
      location.replace(token() ? "dashboard.html" : "index.html");
    }
  });
  return { modulo, limpiar, uuid };
})();
