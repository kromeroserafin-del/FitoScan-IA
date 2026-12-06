export class FloraAvatarCamera {
  constructor(THREE, camera, center, size, headPosition, headNode = null, rootNode = null) {
    this.THREE = THREE;
    this.camera = camera;
    this.center = center.clone();
    this.gazeCenter = headPosition ? headPosition.clone() : center.clone();
    this.headNode = headNode;
    this.rootNode = rootNode;
    this.rootRestPosition = rootNode ? rootNode.position.clone() : new THREE.Vector3();
    this.rootOffset = new THREE.Vector3();
    if (!headPosition) this.gazeCenter.y += size.y * 0.4;
    this.size = size.clone();
    this.basePosition = camera.position.clone();
    this.baseOffset = camera.position.clone().sub(center);
    this.baseDistance = camera.position.distanceTo(center);
    this.interactionDistance = this.baseDistance;
    this.fullBodyDistance = this.baseDistance;
    this.interactionFocus = center.clone();
    this.interactionFocus.y += size.y * 0.31;
    this.autonomous = false;
    this.state = "idle";
    this.pointer = { x: 0, y: 0 };
    this.smoothedPointer = { x: 0, y: 0 };
    this.lookTarget = center.clone();
    this.targetLook = center.clone();
    this.targetPosition = camera.position.clone();
    this.gazePosition = center.clone();
    this.currentHeadPosition = this.gazeCenter.clone();
    this.closeupActive = false;
    this.gazeTarget = new THREE.Object3D();
    this.gazeTarget.name = "FloraLookTarget";
    this.gazeTarget.position.copy(this.gazeCenter);
  }

  attachLookAt(vrm, scene) {
    scene.add(this.gazeTarget);
    if (vrm.lookAt) vrm.lookAt.target = this.gazeTarget;
  }

  setState(state) {
    this.state = state;
  }

  setFramingDistances(interactionDistance, fullBodyDistance) {
    this.interactionDistance = interactionDistance;
    this.fullBodyDistance = fullBodyDistance;
    this.baseDistance = interactionDistance;
    this.baseOffset.set(0, 0, interactionDistance);
  }

  setAutonomous(active) {
    this.autonomous = active;
  }

  setPointer(event) {
    if (!window.innerWidth || !window.innerHeight) return;
    this.pointer.x = Math.max(-1, Math.min(1, (event.clientX / window.innerWidth - 0.5) * 2));
    this.pointer.y = Math.max(-1, Math.min(1, (0.5 - event.clientY / window.innerHeight) * 2));
  }

  resetPointer() {
    this.pointer.x = 0;
    this.pointer.y = 0;
  }

  update(delta, behavior, reducedMotion = false) {
    const typingCloseup = ["typing_closeup", "reading_input"].includes(this.state);
    const listeningCloseup = ["listening_closeup", "kneeling", "listening_close", "listening_kneel", "listening"].includes(this.state);
    if (this.rootNode) this.rootOffset.subVectors(this.rootNode.position, this.rootRestPosition);
    if (this.autonomous) {
      this.targetLook.copy(this.center).add(this.rootOffset);
      this.targetPosition.copy(this.targetLook);
      this.targetPosition.z += this.fullBodyDistance;
    } else if (this.headNode && (typingCloseup || listeningCloseup)) {
      this.headNode.getWorldPosition(this.currentHeadPosition);
      const halfHorizontalFov = Math.atan(Math.tan(this.THREE.MathUtils.degToRad(this.camera.fov) / 2) * this.camera.aspect);
      const faceWidth = this.size.y * (typingCloseup ? 0.20 : 0.27);
      const closeDistance = Math.max(
        this.size.y * (typingCloseup ? 0.43 : 0.55),
        faceWidth / (2 * Math.tan(halfHorizontalFov)),
      );
      this.targetLook.copy(this.currentHeadPosition);
      this.targetLook.y += this.size.y * (typingCloseup ? 0.012 : 0.018);
      this.targetPosition.copy(this.targetLook);
      this.targetPosition.z += closeDistance;
    } else {
      this.targetLook.copy(this.interactionFocus).add(this.rootOffset);
      this.targetPosition.copy(this.targetLook).add(this.baseOffset);
      let focusY = 0;
      if (this.state === "waiting") focusY = -this.size.y * 0.015;
      else if (this.state === "thinking") focusY = -this.size.y * 0.01;
      this.targetLook.y += focusY;
    }
    const cameraSpeed = typingCloseup || listeningCloseup ? 5 : this.autonomous ? 2.8 : 3.2;
    const blend = 1 - Math.exp(-Math.min(delta, 0.05) * cameraSpeed);
    const closeup = Boolean(this.headNode && !this.autonomous && (typingCloseup || listeningCloseup));
    if (closeup || this.closeupActive) this.headNode.getWorldPosition(this.currentHeadPosition);
    this.camera.position.lerp(this.targetPosition, blend);
    if (closeup || this.closeupActive) {
      this.camera.position.z = Math.max(this.camera.position.z, this.currentHeadPosition.z + this.size.y * 0.40);
    }
    this.closeupActive = closeup;
    this.lookTarget.lerp(this.targetLook, blend);
    this.camera.lookAt(this.lookTarget);

    const pointerBlend = 1 - Math.exp(-Math.min(delta, 0.05) * 4);
    this.smoothedPointer.x += (this.pointer.x - this.smoothedPointer.x) * pointerBlend;
    this.smoothedPointer.y += (this.pointer.y - this.smoothedPointer.y) * pointerBlend;
    const gazeX = reducedMotion ? 0 : this.smoothedPointer.x * 0.28 + behavior.gaze.x;
    const gazeY = reducedMotion ? 0 : this.smoothedPointer.y * 0.2 + behavior.gaze.y;
    const gazeCenter = this.headNode
      ? this.headNode.getWorldPosition(this.currentHeadPosition)
      : this.gazeCenter;
    this.gazePosition.set(
      gazeCenter.x + gazeX * this.size.x * 0.55,
      gazeCenter.y + gazeY * this.size.y * 0.24,
      gazeCenter.z + this.interactionDistance * 0.52,
    );
    this.gazeTarget.position.lerp(this.gazePosition, pointerBlend);
  }

  dispose() {
    if (this.gazeTarget.parent) this.gazeTarget.parent.remove(this.gazeTarget);
    this.pointer.x = 0;
    this.pointer.y = 0;
  }
}
