import { FloraAvatarBehavior } from "./flora-avatar-behavior.js?v=10";
import { FloraAvatarAutonomy } from "./flora-avatar-autonomy.js?v=2";
import { FloraAvatarCamera } from "./flora-avatar-camera.js?v=10";
import { FloraAvatarExpressions } from "./flora-avatar-expressions.js?v=6";
import { FloraAvatarInactivity } from "./flora-avatar-inactivity.js?v=3";
import { FloraAvatarMotion } from "./flora-avatar-motion.js?v=14";
import { FloraAvatarVoice } from "./flora-avatar-voice.js?v=5";

const VRM_SOURCE = "../assets/flora/Flora_FitoScan.vrm";

function createVrmAvatar(container, THREE, GLTFLoader, VRMLoaderPlugin) {
  const renderer = new THREE.WebGLRenderer({
    alpha: true,
    antialias: true,
    powerPreference: "low-power",
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.domElement.className = "flora-avatar__webgl";
  renderer.domElement.setAttribute("role", "img");
  renderer.domElement.setAttribute("aria-label", "Avatar 3D de Flora");
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 30);
  scene.add(new THREE.HemisphereLight(0xeafff8, 0x637568, 1.1));
  const keyLight = new THREE.DirectionalLight(0xfff4e7, 1.25);
  keyLight.position.set(-2.5, 4, 5);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(512, 512);
  keyLight.shadow.camera.near = 0.1;
  keyLight.shadow.camera.far = 15;
  keyLight.shadow.camera.left = -3;
  keyLight.shadow.camera.right = 3;
  keyLight.shadow.camera.top = 4;
  keyLight.shadow.camera.bottom = -1;
  keyLight.shadow.bias = -0.0003;
  keyLight.shadow.radius = 3;
  keyLight.shadow.camera.updateProjectionMatrix();
  scene.add(keyLight);
  const fillLight = new THREE.DirectionalLight(0xc3fff0, 0.45);
  fillLight.position.set(3, 1.8, 2);
  scene.add(fillLight);

  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));

  const controller = {
    container,
    renderer,
    scene,
    camera,
    vrm: null,
    avatarCenter: null,
    avatarSize: null,
    behavior: null,
    motion: null,
    expressions: null,
    voice: null,
    cameraBehavior: null,
    autonomy: null,
    inactivity: null,
    contactShadow: null,
    activeBehaviorState: null,
    groundingMeshes: [],
    vrma: null,
    state: container.dataset.behaviorState || container.dataset.state || "idle",
    stateDetail: {},
    pendingGestureAt: window.floraAvatarGreetingAt || 0,
    destroyed: false,
    reducedMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    lastFrameAt: 0,
    resizeObserver: null,
  };

  function resize() {
    const width = container.clientWidth;
    const height = container.clientHeight;
    if (!width || !height || controller.destroyed) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    if (controller.cameraBehavior && controller.avatarSize) {
      const verticalFov = THREE.MathUtils.degToRad(camera.fov);
      const horizontalFov = 2 * Math.atan(Math.tan(verticalFov / 2) * camera.aspect);
      const fitDistance = (heightFraction, widthFraction) => Math.max(
        (controller.avatarSize.y * heightFraction * 0.5) / Math.tan(verticalFov / 2),
        (controller.avatarSize.x * widthFraction * 0.5) / Math.tan(horizontalFov / 2),
      ) * 1.08;
      controller.cameraBehavior.setFramingDistances(
        fitDistance(0.58, 0.58),
        fitDistance(1.04, 0.98),
      );
    }
  }

  function stopAutonomy() {
    if (!controller.autonomy || !controller.autonomy.stop()) return;
    const state = controller.behavior ? controller.behavior.state : "idle_dynamic";
    controller.container.dataset.behaviorState = state;
    if (controller.motion) controller.motion.setState(state);
    if (controller.cameraBehavior) {
      controller.cameraBehavior.setAutonomous(false);
      controller.cameraBehavior.setState(state);
    }
    if (controller.expressions) controller.expressions.setSmile(0);
    controller.activeBehaviorState = state;
  }

  function startAutonomy() {
    if (controller.reducedMotion || !controller.autonomy || !controller.motion) return false;
    controller.autonomy.start();
    controller.activeBehaviorState = "autonomous";
    controller.container.dataset.behaviorState = "autonomous";
    controller.motion.setState("autonomous");
    controller.cameraBehavior.setAutonomous(true);
    controller.expressions.setState("idle_dynamic", "neutral");
    return true;
  }

  function onStateChange(event) {
    const detail = event.detail || {};
    if (!detail.state) return;
    stopAutonomy();
    controller.state = detail.state;
    controller.stateDetail = detail;
    container.dataset.behaviorState = detail.state;
    if (!controller.behavior) return;
    controller.behavior.setState(detail.state, detail);
    controller.activeBehaviorState = controller.behavior.state;
    controller.motion.setState(controller.behavior.state);
    controller.cameraBehavior.setState(controller.behavior.state);
    controller.expressions.setState(controller.behavior.state, controller.behavior.context);
    controller.voice.setState(controller.behavior.state, detail);
  }

  function onGesture(event) {
    const name = event.detail && event.detail.name;
    if (!name) return;
    if (controller.behavior) controller.behavior.playGesture(name);
    else controller.pendingGestureAt = Date.now();
  }

  function onMotionChange(event) {
    controller.reducedMotion = event.matches;
    if (controller.reducedMotion && controller.inactivity) controller.inactivity.handleActivity();
  }

  function onVisibilityChange() {
    if (document.hidden) renderer.setAnimationLoop(null);
    else if (!controller.destroyed) renderer.setAnimationLoop(renderFrame);
  }

  function onContextLost(event) {
    event.preventDefault();
    container.dataset.avatar3dError = "webgl-context-lost";
    container.dataset.avatarMode = "2d";
    releaseRenderer();
    console.error("[FloraAvatar3D] Se perdió el contexto WebGL; se conserva el avatar 2D.");
  }

  function releaseRenderer() {
    controller.destroyed = true;
    renderer.setAnimationLoop(null);
    if (controller.resizeObserver) controller.resizeObserver.disconnect();
    if (controller.inactivity) controller.inactivity.dispose();
    if (controller.autonomy) controller.autonomy.stop();
    window.removeEventListener("flora-avatar:statechange", onStateChange);
    window.removeEventListener("flora-avatar:gesture", onGesture);
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerleave", onPointerLeave);
    document.removeEventListener("visibilitychange", onVisibilityChange);
    if (motionPreference.removeEventListener) motionPreference.removeEventListener("change", onMotionChange);
    else motionPreference.removeListener(onMotionChange);
    window.removeEventListener("resize", resize);
    controller.groundingMeshes.forEach((mesh) => {
      if (mesh.parent) mesh.parent.remove(mesh);
      mesh.geometry.dispose();
      if (Array.isArray(mesh.material)) mesh.material.forEach((material) => material.dispose());
      else mesh.material.dispose();
    });
    controller.groundingMeshes.length = 0;
    if (controller.vrma) controller.vrma.dispose();
    if (controller.cameraBehavior) controller.cameraBehavior.dispose();
    scene.clear();
    controller.vrm = null;
    controller.behavior = null;
    controller.motion = null;
    controller.expressions = null;
    controller.voice = null;
    controller.cameraBehavior = null;
    controller.inactivity = null;
    controller.autonomy = null;
    controller.contactShadow = null;
    controller.vrma = null;
    renderer.dispose();
    renderer.domElement.remove();
  }

  function onPointerMove(event) {
    if (controller.cameraBehavior) controller.cameraBehavior.setPointer(event);
  }

  function onPointerLeave() {
    if (controller.cameraBehavior) controller.cameraBehavior.resetPointer();
  }

  function renderFrame(now) {
    if (controller.destroyed || !controller.vrm) return;
    if (controller.lastFrameAt && now - controller.lastFrameAt < 1000 / 30) return;
    const delta = controller.lastFrameAt ? Math.min((now - controller.lastFrameAt) / 1000, 0.05) : 0;
    controller.lastFrameAt = now;

    const behavior = controller.autonomy && controller.autonomy.active
      ? controller.autonomy.update(delta)
      : controller.behavior.update(now, controller.reducedMotion);
    if (behavior.state !== controller.activeBehaviorState) {
      controller.activeBehaviorState = behavior.state;
      controller.container.dataset.behaviorState = behavior.state;
      controller.motion.setState(behavior.state);
      controller.cameraBehavior.setState(behavior.state);
      controller.expressions.setState(behavior.state, behavior.context);
      controller.voice.setState(behavior.state, controller.stateDetail);
    }
    controller.expressions.setSmile(behavior.smile);
    controller.expressions.update(delta, now, controller.voice.getWeights(now), controller.reducedMotion);
    if (controller.vrma) controller.vrma.mixer.update(delta);
    else controller.motion.update(delta, behavior, controller.reducedMotion);
    controller.cameraBehavior.update(delta, behavior, controller.reducedMotion);
    controller.vrm.update(delta);
    if (controller.contactShadow) {
      controller.contactShadow.position.x = controller.vrm.scene.position.x + controller.avatarCenter.x;
      controller.contactShadow.position.z = controller.vrm.scene.position.z + controller.avatarCenter.z;
    }
    renderer.render(scene, camera);
  }

  const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (motionPreference.addEventListener) motionPreference.addEventListener("change", onMotionChange);
  else motionPreference.addListener(onMotionChange);
  document.addEventListener("visibilitychange", onVisibilityChange);
  window.addEventListener("flora-avatar:statechange", onStateChange);
  window.addEventListener("flora-avatar:gesture", onGesture);
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("pointerleave", onPointerLeave);
  renderer.domElement.addEventListener("webglcontextlost", onContextLost, { once: true });
  if (typeof ResizeObserver === "function") {
    controller.resizeObserver = new ResizeObserver(resize);
    controller.resizeObserver.observe(container);
  } else {
    window.addEventListener("resize", resize);
  }
  resize();

  function handleLoadError(error) {
    if (controller.destroyed) return;
    container.dataset.avatar3dError = "load-failed";
    container.dataset.avatarMode = "2d";
    releaseRenderer();
    console.error("[FloraAvatar3D] No se pudo cargar Flora_FitoScan.vrm; se conserva el avatar 2D.", error);
    if (container.id === "flora-avatar-chat") {
      const status = document.getElementById("avatar-status");
      if (status) status.textContent = "Avatar 2D activo; el modelo 3D no se pudo cargar.";
    }
  }

  loader.loadAsync(VRM_SOURCE).then((gltf) => {
    if (controller.destroyed) return;
    const vrm = gltf.userData.vrm;
    if (!vrm || !vrm.humanoid || !vrm.expressionManager) {
      throw new Error("El archivo cargado no expone el humanoide y las expresiones VRM esperados.");
    }
    controller.vrm = vrm;
    scene.add(vrm.scene);

    let bounds = new THREE.Box3().setFromObject(vrm.scene);
    if (!Number.isFinite(bounds.min.y)) {
      throw new Error("No se pudo determinar el punto de apoyo del modelo VRM.");
    }
    vrm.scene.position.y -= bounds.min.y;
    vrm.scene.updateMatrixWorld(true);
    bounds = new THREE.Box3().setFromObject(vrm.scene);
    const size = bounds.getSize(new THREE.Vector3());
    const center = bounds.getCenter(new THREE.Vector3());
    if (!Number.isFinite(size.y) || size.y <= 0) {
      throw new Error("No se pudo calcular el encuadre del modelo VRM.");
    }
    controller.avatarCenter = center.clone();
    controller.avatarSize = size.clone();
    const verticalFov = THREE.MathUtils.degToRad(camera.fov);
    const distance = (size.y * 0.56) / Math.tan(verticalFov / 2);
    const interactionFocus = center.clone();
    interactionFocus.y += size.y * 0.31;
    camera.position.set(interactionFocus.x, interactionFocus.y, center.z + distance);
    camera.lookAt(interactionFocus);
    camera.near = size.y * 0.004;
    camera.far = distance * 10;
    camera.updateProjectionMatrix();

    vrm.scene.traverse((object) => {
      if (object.isMesh) {
        object.castShadow = true;
        // El sombreado propio produce artefactos sobre las capas faciales y el cabello MToon.
        object.receiveShadow = false;
        // El volumen de reposo no cubre todas las poses ni los morph targets del avatar.
        if (object.isSkinnedMesh) object.frustumCulled = false;
      }
    });
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(Math.max(size.x * 4, 4), Math.max(size.x * 4, 4)),
      new THREE.ShadowMaterial({ color: 0x263b35, opacity: 0.22 }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(center.x, 0, center.z);
    floor.receiveShadow = true;
    scene.add(floor);
    controller.groundingMeshes.push(floor);

    const contactShadow = new THREE.Mesh(
      new THREE.CircleGeometry(Math.max(size.x * 0.16, 0.16), 40),
      new THREE.MeshBasicMaterial({
        color: 0x263b35,
        transparent: true,
        opacity: 0.13,
        depthWrite: false,
      }),
    );
    contactShadow.rotation.x = -Math.PI / 2;
    contactShadow.position.set(center.x, 0.002, center.z);
    scene.add(contactShadow);
    controller.groundingMeshes.push(contactShadow);
    controller.contactShadow = contactShadow;

    vrm.scene.updateMatrixWorld(true);
    const headNode = vrm.humanoid.getNormalizedBoneNode("head");
    const headPosition = headNode ? headNode.getWorldPosition(new THREE.Vector3()) : null;
    controller.behavior = new FloraAvatarBehavior();
    controller.motion = new FloraAvatarMotion(THREE, vrm);
    controller.expressions = new FloraAvatarExpressions(vrm);
    controller.voice = new FloraAvatarVoice();
    controller.cameraBehavior = new FloraAvatarCamera(THREE, camera, center, size, headPosition, headNode, vrm.scene);
    controller.cameraBehavior.attachLookAt(vrm, scene);
    controller.behavior.setState(controller.state, controller.stateDetail);
    controller.activeBehaviorState = controller.behavior.state;
    controller.motion.setState(controller.behavior.state);
    controller.cameraBehavior.setState(controller.behavior.state);
    controller.expressions.setState(controller.behavior.state, controller.behavior.context);
    controller.voice.setState(controller.behavior.state, controller.stateDetail);
    controller.autonomy = new FloraAvatarAutonomy();
    controller.inactivity = new FloraAvatarInactivity({
      initialState: controller.behavior.state,
      onTimeout: startAutonomy,
      onInterrupt: stopAutonomy,
    });

    container.dataset.avatarMode = "3d";
    container.dataset.avatar3dVersion = "1.2";
    resize();
    renderer.setAnimationLoop(renderFrame);

    if (
      controller.pendingGestureAt
      && Date.now() - controller.pendingGestureAt < 8000
      && ["idle", "error"].includes(controller.state)
    ) {
      controller.pendingGestureAt = 0;
      controller.behavior.playGesture("greeting");
    }
    if (typeof window.floraAvatar3dReady === "function") window.floraAvatar3dReady(controller);
  }).catch(handleLoadError);

  controller.playVRMA = async (source) => {
    if (!controller.vrm) throw new Error("Flora aún no terminó de cargar.");
    const { playVrmAnimation } = await import("./flora-avatar-vrma.js");
    const animation = await playVrmAnimation(THREE, GLTFLoader, controller.vrm, source);
    if (controller.vrma) controller.vrma.dispose();
    controller.vrma = animation;
    if (controller.motion) controller.motion.setExternalAnimation(true);
  };
  controller.stopVRMA = () => {
    if (!controller.vrma) return;
    controller.vrma.dispose();
    controller.vrma = null;
    if (controller.motion) controller.motion.setExternalAnimation(false);
  };
  return controller;
}

async function initialize() {
  const containers = [...document.querySelectorAll("[data-flora-avatar]")];
  if (!containers.length) return;

  try {
    const [THREE, { GLTFLoader }, { VRMLoaderPlugin }] = await Promise.all([
      import("three"),
      import("three/addons/loaders/GLTFLoader.js"),
      import("@pixiv/three-vrm"),
    ]);
    containers.forEach((container) => {
      try {
        const controller = createVrmAvatar(container, THREE, GLTFLoader, VRMLoaderPlugin);
        container.floraAvatar3d = controller;
        if (!window.floraAvatar3d) window.floraAvatar3d = controller;
      } catch (error) {
        container.dataset.avatar3dError = "initialization-failed";
        container.dataset.avatarMode = "2d";
        console.error("[FloraAvatar3D] No se pudo iniciar el renderizador; se conserva el avatar 2D.", error);
      }
    });
  } catch (error) {
    containers.forEach((container) => {
      container.dataset.avatar3dError = "dependency-load-failed";
      container.dataset.avatarMode = "2d";
      if (container.id === "flora-avatar-chat") {
        const status = document.getElementById("avatar-status");
        if (status) status.textContent = "Avatar 2D activo; Three.js no está disponible.";
      }
    });
    console.error("[FloraAvatar3D] No se pudieron cargar Three.js o three-vrm; se conserva el avatar 2D.", error);
  }
}

initialize();
