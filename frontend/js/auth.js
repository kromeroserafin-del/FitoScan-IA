// Sesión de usuario: login, registro, recuperación, cierre de sesión y protección de páginas.
function fitoscanClearSession() {
  const limpieza = FitoscanSesion.limpiar();
  localStorage.removeItem("fitoscan_token");
  localStorage.removeItem("fitoscan_user");
  localStorage.removeItem("fitoscan_historial");
  localStorage.removeItem("fitoscan_ultimo_diagnostico");
  Object.keys(localStorage)
    .filter((k) => k.startsWith("fitoscan_chat_"))
    .forEach((k) => localStorage.removeItem(k));
  return limpieza;
}

async function fitoscanStartSession(result) {
  await fitoscanClearSession();
  localStorage.setItem("fitoscan_token", result.access_token);
  localStorage.setItem("fitoscan_user", JSON.stringify(result.user));
  window.location.replace("dashboard.html");
}

async function fitoscanLogout() {
  await fitoscanClearSession();
  window.location.replace("index.html");
}

function fitoscanRequireAuth() {
  if (!localStorage.getItem("fitoscan_token")) {
    window.location.replace("index.html");
    return false;
  }
  return true;
}

function fitoscanCurrentUser() {
  try {
    return JSON.parse(localStorage.getItem("fitoscan_user")) || { nombre: "Usuario", rol: "usuario" };
  } catch {
    return { nombre: "Usuario", rol: "usuario" };
  }
}

function fitoscanShow(el, texto) {
  el.textContent = texto;
  el.style.display = "block";
}

document.addEventListener("DOMContentLoaded", () => {
  // Páginas públicas: si ya hay sesión se va directo al panel.
  if (document.body.dataset.public !== undefined && localStorage.getItem("fitoscan_token")) {
    window.location.replace("dashboard.html");
    return;
  }

  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    const errorBox = document.getElementById("login-error");
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      const btn = loginForm.querySelector("button[type=submit]");
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span> Ingresando...';
      try {
        const result = await FitoscanAPI.login(
          document.getElementById("username").value.trim(),
          document.getElementById("password").value
        );
        fitoscanStartSession(result);
      } catch (err) {
        fitoscanShow(errorBox, err.message);
        btn.disabled = false;
        btn.innerHTML = "Ingresar";
      }
    });
  }

  const registroForm = document.getElementById("registro-form");
  if (registroForm) {
    const errorBox = document.getElementById("registro-error");
    registroForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      const btn = registroForm.querySelector("button[type=submit]");
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span> Creando cuenta...';
      try {
        const result = await FitoscanAPI.registro({
          nombre: document.getElementById("nombre").value.trim(),
          correo: document.getElementById("correo").value.trim(),
          celular: document.getElementById("celular").value.trim() || null,
          password: document.getElementById("password").value,
          confirmar_password: document.getElementById("confirmar").value,
        });
        fitoscanStartSession(result);
      } catch (err) {
        fitoscanShow(errorBox, err.message);
        btn.disabled = false;
        btn.innerHTML = "Crear cuenta";
      }
    });
  }

  const pedirForm = document.getElementById("recuperar-form");
  const resetForm = document.getElementById("restablecer-form");
  if (pedirForm && resetForm) {
    const errorBox = document.getElementById("recuperar-error");
    const okBox = document.getElementById("recuperar-ok");
    const devBox = document.getElementById("dev-code");
    let correoSolicitado = "";

    pedirForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      correoSolicitado = document.getElementById("correo").value.trim();
      try {
        const r = await FitoscanAPI.solicitarRecuperacion(correoSolicitado);
        fitoscanShow(okBox, r.mensaje);
        if (r.codigo_dev) {
          fitoscanShow(devBox, `Modo desarrollo (correo no configurado): tu código es ${r.codigo_dev}`);
        }
        pedirForm.classList.add("hidden");
        resetForm.classList.remove("hidden");
      } catch (err) {
        fitoscanShow(errorBox, err.message);
      }
    });

    resetForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.style.display = "none";
      try {
        const r = await FitoscanAPI.restablecerPassword({
          correo: correoSolicitado,
          codigo: document.getElementById("codigo").value.trim(),
          password: document.getElementById("nueva-password").value,
          confirmar_password: document.getElementById("confirmar-password").value,
        });
        devBox.style.display = "none";
        fitoscanShow(okBox, r.mensaje);
        resetForm.classList.add("hidden");
        document.getElementById("volver-login").classList.remove("hidden");
      } catch (err) {
        fitoscanShow(errorBox, err.message);
      }
    });
  }
});
