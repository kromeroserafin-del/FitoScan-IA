// Navegación con enlaces HTML nativos; aquí solo se gestiona estado visual del menú.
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
          adminLink.textContent = "Centro de administración";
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
      const backdrop = document.createElement("div");
      backdrop.className = "sidebar-backdrop";
      document.body.appendChild(backdrop);
      const setOpen = (open) => {
        sidebar.classList.toggle("open", open);
        backdrop.classList.toggle("show", open);
        document.body.classList.toggle("menu-open", open);
        toggleBtn.setAttribute("aria-expanded", String(open));
      };

      toggleBtn.setAttribute("aria-controls", "sidebar");
      toggleBtn.setAttribute("aria-expanded", "false");
      toggleBtn.addEventListener("click", () => setOpen(!sidebar.classList.contains("open")));
      backdrop.addEventListener("click", () => setOpen(false));
      sidebar.addEventListener("click", (event) => {
        if (event.target instanceof Element && event.target.closest("a.nav-link")) setOpen(false);
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") setOpen(false);
      });
      window.addEventListener("resize", () => {
        if (window.innerWidth > 768) setOpen(false);
      });
    }

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn) logoutBtn.addEventListener("click", fitoscanLogout);
  });
}
