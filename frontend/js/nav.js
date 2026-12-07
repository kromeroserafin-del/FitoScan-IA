// Cabecera y navegación compartidas. Los enlaces mantienen la navegación nativa.
if (window.FITOSCAN_AUTHORIZED === true) {
  let pageGeneration = 0;

  window.addEventListener("pagehide", () => {
    pageGeneration += 1;
  });
  window.addEventListener("pageshow", (event) => {
    if (!localStorage.getItem("fitoscan_token")) {
      window.location.replace("index.html");
      return;
    }
    if (event.persisted) pageGeneration += 1;
  });

  document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("sidebar");
    if (!sidebar || sidebar.dataset.navigationInitialized === "true") return;
    sidebar.dataset.navigationInitialized = "true";

    const icono = (nombre) => `<svg class="ui-icon" aria-hidden="true" focusable="false"><use href="assets/fitoscan-icons.svg#${nombre}"></use></svg>`;
    const marca = `${icono("brand")}<span>FitoScan IA</span>`;
    const destinos = [
      ["dashboard", "dashboard", "Panel principal"],
      ["diagnostico", "scan", "Diagnóstico inteligente"],
      ["chatbot", "assistant", "Flora asistente"],
      ["seguimiento", "sprout", "Mis cultivos"],
      ["clima", "weather", "Clima"],
      ["historial", "history", "Historial"],
    ];
    sidebar.innerHTML = `
      <button class="sidebar__close" type="button" aria-label="Cerrar menú">${icono("close")}</button>
      <a class="fitoscan-brand" href="dashboard.html">${marca}</a>
      <nav aria-label="Navegación principal">
        ${destinos.map(([pagina, icon, etiqueta]) =>
          `<a class="nav-link" href="${pagina}.html">${icono(icon)}<span>${etiqueta}</span></a>`).join("")}
      </nav>
      <button class="sidebar__exit" id="logout-btn" type="button">${icono("logout")}<span>Salir</span></button>`;
    const topbar = document.querySelector(".topbar");
    const heading = topbar.querySelector("h1");
    topbar.innerHTML = `
      <div class="topbar__heading">
        <button class="menu-toggle" id="menu-toggle" type="button" aria-label="Abrir menú">${icono("menu")}</button>
        <a class="fitoscan-brand topbar__brand" href="dashboard.html">${marca}</a>
      </div>
      <div class="topbar__account">${icono("user")}<strong id="current-user-name">Usuario</strong></div>`;
    topbar.querySelector(".topbar__heading").append(heading);

    const menu = sidebar.querySelector("nav");
    const user = fitoscanCurrentUser();
    const userNameEl = document.getElementById("current-user-name");
    if (userNameEl) userNameEl.textContent = user.nombre;

    function updateActiveLink() {
      if (!menu) return;
      const current = new URL(window.location.href);
      const links = Array.from(menu.querySelectorAll("a.nav-link[href]"));
      const activeLink =
        links.find((link) => {
          const target = new URL(link.href, current);
          return target.pathname === current.pathname && target.hash && target.hash === current.hash;
        }) ||
        links.find((link) => {
          const target = new URL(link.href, current);
          return target.pathname === current.pathname && !target.hash;
        });

      links.forEach((link) => {
        const active = link === activeLink;
        link.classList.toggle("active", active);
        if (active) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
      });
    }

    updateActiveLink();

    const profileGeneration = pageGeneration;
    FitoscanAPI.perfil()
      .then((perfil) => {
        if (profileGeneration !== pageGeneration) return;
        localStorage.setItem("fitoscan_user", JSON.stringify(perfil));
        if (userNameEl) userNameEl.textContent = perfil.nombre;
        if (perfil.rol === "administrador" && menu && !menu.querySelector("[data-admin-link]")) {
          const adminLink = document.createElement("a");
          adminLink.className = "nav-link";
          adminLink.href = "dashboard.html#admin-module";
          adminLink.innerHTML = `${icono("settings")}<span>Centro de administración</span>`;
          adminLink.dataset.adminLink = "true";
          menu.appendChild(adminLink);
          updateActiveLink();
        }
      })
      .catch((error) => {
        if (!error.navigationChanged) console.warn("[Navegación] No se pudo actualizar el perfil.", error);
      });

    const toggleBtn = document.getElementById("menu-toggle");
    if (toggleBtn) {
      const main = document.querySelector(".main-content");
      const mobile = matchMedia("(max-width: 768px)");
      const close = sidebar.querySelector(".sidebar__close");
      const backdrop = document.createElement("div");
      backdrop.className = "sidebar-backdrop";
      backdrop.setAttribute("aria-hidden", "true");
      document.body.appendChild(backdrop);
      function setOpen(open, devolverFoco = false) {
        sidebar.classList.toggle("open", open);
        backdrop.classList.toggle("show", open);
        document.body.classList.toggle("menu-open", open);
        sidebar.inert = mobile.matches && !open;
        main.inert = open;
        toggleBtn.setAttribute("aria-expanded", String(open));
        if (open) close.focus();
        else if (devolverFoco && mobile.matches) toggleBtn.focus();
      }

      toggleBtn.setAttribute("aria-controls", "sidebar");
      toggleBtn.addEventListener("click", () => setOpen(!sidebar.classList.contains("open")));
      close.addEventListener("click", () => setOpen(false, true));
      backdrop.addEventListener("click", () => setOpen(false, true));
      sidebar.addEventListener("click", (event) => {
        if (event.target instanceof Element && event.target.closest("a.nav-link")) setOpen(false);
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && sidebar.classList.contains("open")) setOpen(false, true);
      });
      mobile.addEventListener("change", () => setOpen(false));
      window.addEventListener("pagehide", () => setOpen(false));
      setOpen(false);
    }
    window.addEventListener("hashchange", updateActiveLink);

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn) logoutBtn.addEventListener("click", fitoscanLogout);
  });
}
