export async function playVrmAnimation(THREE, GLTFLoader, vrm, source) {
  if (typeof source !== "string" || !source.trim()) {
    throw new TypeError("Se necesita una ruta válida para la animación VRMA.");
  }
  const { VRMAnimationLoaderPlugin, createVRMAnimationClip } = await import("@pixiv/three-vrm-animation");
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMAnimationLoaderPlugin(parser));
  const gltf = await loader.loadAsync(source);
  const animation = gltf.userData.vrmAnimations && gltf.userData.vrmAnimations[0];
  if (!animation) {
    throw new Error(`El recurso no contiene una animación VRMA compatible: ${source}`);
  }

  const clip = createVRMAnimationClip(animation, vrm);
  const mixer = new THREE.AnimationMixer(vrm.scene);
  const action = mixer.clipAction(clip);
  action.setLoop(THREE.LoopRepeat, Infinity);
  action.play();

  return {
    mixer,
    dispose() {
      action.stop();
      mixer.stopAllAction();
      mixer.uncacheRoot(vrm.scene);
    },
  };
}
