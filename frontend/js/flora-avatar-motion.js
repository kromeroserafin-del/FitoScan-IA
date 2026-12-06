const BONE_NAMES = [
  "hips",
  "spine",
  "chest",
  "upperChest",
  "neck",
  "head",
  "leftShoulder",
  "leftUpperArm",
  "leftLowerArm",
  "leftHand",
  "leftUpperLeg",
  "leftLowerLeg",
  "leftFoot",
  "rightShoulder",
  "rightUpperArm",
  "rightLowerArm",
  "rightHand",
  "rightUpperLeg",
  "rightLowerLeg",
  "rightFoot",
  "leftIndexProximal",
  "leftMiddleProximal",
  "leftThumbProximal",
  "rightIndexProximal",
  "rightMiddleProximal",
  "rightThumbProximal",
];
const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));
const smoothstep = (value) => {
  const amount = clamp(value, 0, 1);
  return amount * amount * (3 - 2 * amount);
};

function createPose(THREE) {
  const pose = new Map();
  BONE_NAMES.forEach((name) => pose.set(name, new THREE.Vector3()));
  return pose;
}

function add(pose, bone, x = 0, y = 0, z = 0) {
  const rotation = pose.get(bone);
  if (!rotation) return;
  rotation.x += x;
  rotation.y += y;
  rotation.z += z;
}

export class FloraAvatarMotion {
  constructor(THREE, vrm) {
    this.THREE = THREE;
    this.vrm = vrm;
    this.bones = new Map();
    this.state = "idle_dynamic";
    this.stateElapsed = 0;
    this.externalAnimation = false;
    this.elapsed = 0;
    this.rootRestPosition = vrm.scene.position.clone();
    this.rootRestYaw = vrm.scene.rotation.y;
    this.pose = createPose(THREE);
    this.euler = new THREE.Euler(0, 0, 0, "XYZ");
    this.offset = new THREE.Quaternion();
    this.temporaryQuaternion = new THREE.Quaternion();
    this.hipDrop = 0;
    this.hipForward = 0;
    this.hipRestPosition = null;
    this.hipOffset = new THREE.Vector3();
    this.worldPosition = new THREE.Vector3();
    this.worldQuaternion = new THREE.Quaternion();
    this.parentQuaternion = new THREE.Quaternion();
    this.rootYawOffset = new THREE.Quaternion();
    this.upDirection = new THREE.Vector3(0, 1, 0);
    this.rotationDelta = new THREE.Quaternion();
    this.targetQuaternion = new THREE.Quaternion();
    this.direction = new THREE.Vector3();
    this.kneeDirection = new THREE.Vector3();
    this.bendDirection = new THREE.Vector3();
    this.targetKnee = new THREE.Vector3();
    this.targetFoot = new THREE.Vector3();
    this.leftFootDesired = new THREE.Vector3();
    this.rightFootTarget = new THREE.Vector3();
    this.rightFootDesired = new THREE.Vector3();
    this.leftGait = { action: "", wasSwing: false, lock: new THREE.Vector3(), lastTarget: new THREE.Vector3() };
    this.rightGait = { action: "", wasSwing: false, lock: new THREE.Vector3(), lastTarget: new THREE.Vector3() };
    this.leftFootLock = null;
    this.rightFootLock = null;
    this.solverTarget = new THREE.Vector3();
    this.temporaryPosition = new THREE.Vector3();
    this.temporaryPosition2 = new THREE.Vector3();
    this.chains = { legs: {}, arms: {} };

    BONE_NAMES.forEach((name) => {
      const node = vrm.humanoid.getNormalizedBoneNode(name);
      if (node) {
        this.bones.set(name, {
          node,
          rest: node.quaternion.clone(),
          animated: node.quaternion.clone(),
        });
      }
    });
    const hips = this.bones.get("hips");
    if (hips) this.hipRestPosition = hips.node.position.clone();

    vrm.scene.updateMatrixWorld(true);
    ["left", "right"].forEach((side) => {
      this.chains.legs[side] = this.createChain(
        `${side}UpperLeg`,
        `${side}LowerLeg`,
        `${side}Foot`,
      );
      this.chains.arms[side] = this.createChain(
        `${side}UpperArm`,
        `${side}LowerArm`,
        `${side}Hand`,
      );
    });
    if (this.chains.legs.left && this.chains.legs.right) {
      this.leftFootLock = this.chains.legs.left.restEndPosition.clone();
      this.rightFootLock = this.chains.legs.right.restEndPosition.clone();
    }
  }

  createChain(rootName, middleName, endName) {
    const root = this.bones.get(rootName);
    const middle = this.bones.get(middleName);
    const end = this.bones.get(endName);
    if (!root || !middle || !end) return null;
    const rootPosition = root.node.getWorldPosition(new this.THREE.Vector3());
    const middlePosition = middle.node.getWorldPosition(new this.THREE.Vector3());
    const endPosition = end.node.getWorldPosition(new this.THREE.Vector3());
    return {
      root,
      middle,
      end,
      upperLength: rootPosition.distanceTo(middlePosition),
      lowerLength: middlePosition.distanceTo(endPosition),
      restEndPosition: endPosition.clone(),
      restEndLocalPosition: this.vrm.scene.worldToLocal(endPosition.clone()),
      restEndQuaternion: end.node.getWorldQuaternion(new this.THREE.Quaternion()),
    };
  }

  setState(state) {
    if (state !== this.state) this.stateElapsed = 0;
    this.state = state;
  }

  setExternalAnimation(active) {
    this.externalAnimation = active;
  }

  update(delta, directive, reducedMotion = false) {
    if (this.externalAnimation) return;
    this.elapsed += delta;
    this.stateElapsed += delta;
    this.updateRootMotion(delta, directive, reducedMotion);
    const pose = this.pose;
    pose.forEach((rotation) => rotation.set(0, 0, 0));
    const action = directive.action || "";
    const actionWeight = reducedMotion ? 0 : directive.weight || 0;
    const progress = directive.progress || 0;
    const breath = reducedMotion ? 0 : Math.sin(this.elapsed * 1.65) * 0.014;
    add(pose, "spine", breath * 0.4, 0, 0);
    add(pose, "chest", breath, 0, 0);

    add(pose, "leftShoulder", 0, 0, 0.035);
    add(pose, "rightShoulder", 0, 0, -0.035);
    add(pose, "leftUpperArm", 0, 0, -0.85);
    add(pose, "leftLowerArm", 0, 0, -0.24);
    add(pose, "rightUpperArm", 0, 0, 0.85);
    add(pose, "rightLowerArm", 0, 0, 0.24);

    let targetHipDrop = 0;
    let targetForward = 0;
    if (this.state === "typing_closeup") {
      add(pose, "spine", 0.09, 0, 0);
      add(pose, "chest", 0.16, 0, 0);
      add(pose, "upperChest", 0.075, 0, 0);
      add(pose, "neck", 0.055, 0, 0);
      add(pose, "head", 0.13, 0, 0);
      targetHipDrop = 0.045;
      targetForward = 0.055;
    } else if (this.state === "waiting") {
      add(pose, "spine", 0.018, 0, 0);
      add(pose, "chest", 0.03, 0, 0);
      add(pose, "head", 0.035, 0, 0);
    } else if (this.state === "listening_closeup") {
      add(pose, "spine", 0.12, 0, 0);
      add(pose, "chest", 0.17, 0, 0);
      add(pose, "head", 0.05 + Math.sin(this.elapsed * 1.8) * 0.014, 0, 0);
      targetHipDrop = 0.04;
      targetForward = 0.09;
    } else if (this.state === "kneeling") {
      add(pose, "spine", 0.11, 0, 0);
      add(pose, "chest", 0.16, 0, 0);
      add(pose, "head", 0.055 + Math.sin(this.elapsed * 1.8) * 0.016, 0, 0);
      targetHipDrop = 0.5;
      targetForward = 0.055;
    } else if (this.state === "autonomous") {
      if (action === "sit") {
        targetHipDrop = 0.48;
        targetForward = 0.035;
      } else if (action === "kneel") {
        targetHipDrop = 0.46;
        targetForward = 0.045;
      } else if (action === "run_back" || action === "side_walk") {
        add(pose, "spine", 0.025, 0, 0);
      } else if (action === "explore") {
        add(pose, "head", Math.sin(progress * Math.PI * 4) * 0.045, 0, 0);
      }
    }

    if (!reducedMotion) {
      add(pose, "head", Math.sin(this.elapsed * 0.58) * 0.012, Math.sin(this.elapsed * 0.34) * 0.02, 0);
      add(pose, "leftHand", 0, Math.sin(this.elapsed * 0.8) * 0.018, 0);
      add(pose, "rightHand", 0, Math.sin(this.elapsed * 0.8 + 1) * 0.018, 0);
    }

    if (this.state === "thinking") {
      add(pose, "head", -0.11, 0.12, 0);
    } else if (this.state === "typing_closeup") {
      add(pose, "head", 0.018, 0, 0);
    } else if (this.state === "error") {
      add(pose, "head", 0.06, 0, -0.045);
      add(pose, "neck", 0, 0, -0.025);
    } else if (this.state === "success") {
      add(pose, "head", 0, 0, 0.035);
    } else if (this.state === "speaking") {
      add(pose, "spine", Math.sin(this.elapsed * 1.9) * 0.012, 0, 0);
    }

    this.applyAction(pose, action, actionWeight, reducedMotion, progress, directive.gaitPhase || 0);
    const blend = 1 - Math.exp(-Math.min(delta, 0.05) * 6.5);
    if (this.hipRestPosition) {
      const hips = this.bones.get("hips");
      this.hipDrop += (targetHipDrop - this.hipDrop) * blend;
      this.hipForward += (targetForward - this.hipForward) * blend;
      let sway = 0;
      if (!reducedMotion && action === "weight_shift") {
        sway = Math.sin(progress * Math.PI * 2) * 0.028 * actionWeight;
      } else if (!reducedMotion && action === "casual_dance") {
        sway = Math.sin(this.elapsed * 3.2) * 0.032 * actionWeight;
      } else if (!reducedMotion && action === "dance") {
        sway = Math.sin(this.elapsed * 3.2) * 0.038 * actionWeight;
      } else if (!reducedMotion && action === "side_walk") {
        sway = Math.sin(directive.gaitPhase || 0) * 0.028 * actionWeight;
      } else if (!reducedMotion && ["step_left", "step_right", "cross_step"].includes(action)) {
        const side = action === "step_left" ? -1 : 1;
        sway = side * Math.sin(progress * Math.PI) * 0.026 * actionWeight;
      }
      this.hipOffset.set(sway, -this.hipDrop, this.hipForward);
      hips.node.position.set(
        this.hipRestPosition.x + this.hipOffset.x,
        this.hipRestPosition.y + this.hipOffset.y,
        this.hipRestPosition.z + this.hipOffset.z,
      );
    }
    for (const [name, rotation] of pose) {
      const bone = this.bones.get(name);
      if (!bone) continue;
      this.euler.set(
        clamp(rotation.x, -1.35, 1.35),
        clamp(rotation.y, -0.55, 0.55),
        clamp(rotation.z, -1.5, 1.5),
        "XYZ",
      );
      this.offset.setFromEuler(this.euler);
      this.temporaryQuaternion.copy(bone.rest).multiply(this.offset);
      bone.animated.slerp(this.temporaryQuaternion, blend);
      bone.node.quaternion.copy(bone.animated);
    }

    this.vrm.scene.updateMatrixWorld(true);
    this.updateFootTargets(action, progress, actionWeight, reducedMotion, delta, directive);
    this.solveLeg("left", this.targetFoot, this.bones.get("leftFoot"));
    this.solveLeg("right", this.rightFootTarget, this.bones.get("rightFoot"));
    const ikProgress = ["sit", "kneel"].includes(action) ? smoothstep(progress / 0.18) : 1;
    this.applyHandIK(action, actionWeight * ikProgress);
  }

  updateRootMotion(delta, directive, reducedMotion) {
    const moving = this.state === "autonomous" && !reducedMotion && directive.rootMotion;
    const target = moving ? directive.rootMotion : null;
    const speed = moving ? 2.8 : 8;
    const blend = 1 - Math.exp(-Math.min(delta, 0.05) * speed);
    const targetX = this.rootRestPosition.x + (target ? clamp(target.x, -0.55, 0.55) : 0);
    const targetZ = this.rootRestPosition.z + (target ? clamp(target.z, -0.95, 0.08) : 0);
    const targetY = this.rootRestPosition.y + (target ? clamp(target.y, 0, 0.09) : 0);
    this.vrm.scene.position.x += (targetX - this.vrm.scene.position.x) * blend;
    this.vrm.scene.position.y += (targetY - this.vrm.scene.position.y) * blend;
    this.vrm.scene.position.z += (targetZ - this.vrm.scene.position.z) * blend;
    const targetYaw = this.rootRestYaw + (target ? target.yaw : 0);
    let yawDelta = targetYaw - this.vrm.scene.rotation.y;
    if (!target) yawDelta = Math.atan2(Math.sin(yawDelta), Math.cos(yawDelta));
    this.vrm.scene.rotation.y += yawDelta * blend;
  }

  updateFootTargets(action, progress, weight, reducedMotion, delta, directive) {
    const left = this.chains.legs.left;
    const right = this.chains.legs.right;
    if (!left || !right || !this.leftFootLock || !this.rightFootLock) return;
    this.leftFootDesired.copy(left.restEndLocalPosition);
    this.rightFootDesired.copy(right.restEndLocalPosition);
    this.vrm.scene.localToWorld(this.leftFootDesired);
    this.vrm.scene.localToWorld(this.rightFootDesired);

    if (this.state === "kneeling" || (this.state === "autonomous" && action === "kneel")) {
      this.leftFootDesired.x -= Math.sin(this.vrm.scene.rotation.y) * 0.19;
      this.leftFootDesired.z -= Math.cos(this.vrm.scene.rotation.y) * 0.19;
      this.rightFootDesired.x += Math.sin(this.vrm.scene.rotation.y) * 0.045;
      this.rightFootDesired.z += Math.cos(this.vrm.scene.rotation.y) * 0.045;
      const stepProgress = this.state === "autonomous" ? progress : clamp(this.stateElapsed / 0.8, 0, 1);
      this.leftFootDesired.y += Math.sin(stepProgress * Math.PI) * 0.045;
      this.rightFootDesired.y += Math.sin(stepProgress * Math.PI) * 0.02;
    } else if (this.state === "autonomous" && action === "sit") {
      const forwardX = Math.sin(this.vrm.scene.rotation.y) * 0.16;
      const forwardZ = Math.cos(this.vrm.scene.rotation.y) * 0.16;
      this.leftFootDesired.x += forwardX;
      this.rightFootDesired.x += forwardX;
      this.leftFootDesired.z += forwardZ;
      this.rightFootDesired.z += forwardZ;
    } else if (this.state === "standing_up" || (this.state === "autonomous" && action === "stand_up")) {
      const stepProgress = clamp(this.stateElapsed / 0.8, 0, 1);
      this.leftFootDesired.y += Math.sin(stepProgress * Math.PI) * 0.035;
      this.rightFootDesired.y += Math.sin(stepProgress * Math.PI) * 0.02;
    }
    if (!reducedMotion && this.state === "autonomous" && ["run_back", "side_walk", "turns", "dance"].includes(action)) {
      const phase = (directive.gaitPhase || 0) / (Math.PI * 2);
      this.updateGaitFoot("left", left, this.leftFootDesired, this.leftGait, phase, action);
      this.updateGaitFoot("right", right, this.rightFootDesired, this.rightGait, phase + 0.5, action);
    } else {
      this.leftGait.action = "";
      this.rightGait.action = "";
    }
    if (!reducedMotion && weight > 0) {
      let side = 0;
      let strideX = 0;
      let strideZ = 0;
      if (action === "step_left") {
        side = -1;
        strideX = 0.065;
        strideZ = 0.045;
      } else if (action === "step_right") {
        side = 1;
        strideX = -0.065;
        strideZ = 0.045;
      } else if (action === "cross_step") {
        side = 1;
        strideX = -0.055;
        strideZ = 0.04;
      }
      if (side) {
        const travel = Math.sin(Math.PI * progress) * weight;
        const lift = Math.sin(Math.PI * progress) * 0.035 * weight;
        const movingFoot = side < 0 ? this.leftFootDesired : this.rightFootDesired;
        movingFoot.x += strideX * travel;
        movingFoot.z += strideZ * travel;
        movingFoot.y += lift;
      }
    }
    const blend = 1 - Math.exp(-Math.min(delta, 0.05) * 9);
    this.leftFootLock.lerp(this.leftFootDesired, blend);
    this.rightFootLock.lerp(this.rightFootDesired, blend);
    this.targetFoot.copy(this.leftFootLock);
    this.rightFootTarget.copy(this.rightFootLock);
  }

  updateGaitFoot(side, chain, desired, gait, phase, action) {
    const cycle = ((phase % 1) + 1) % 1;
    const swing = cycle >= 0.58;
    if (gait.action !== action) {
      gait.action = action;
      gait.wasSwing = false;
      gait.lock.copy(chain.end.node.getWorldPosition(this.temporaryPosition));
      gait.lastTarget.copy(gait.lock);
    }
    if (swing) {
      const amount = (cycle - 0.58) / 0.42;
      desired.copy(chain.restEndLocalPosition);
      desired.x += (side === "left" ? 1 : -1) * Math.sin(amount * Math.PI) * (action === "dance" ? 0.055 : 0.035);
      desired.z += (amount - 0.5) * (action === "side_walk" ? 0.12 : action === "dance" ? 0.1 : 0.2);
      desired.y += Math.sin(amount * Math.PI) * (action === "run_back" ? 0.085 : action === "dance" ? 0.045 : 0.055);
      this.vrm.scene.localToWorld(desired);
      gait.lastTarget.copy(desired);
    } else {
      if (gait.wasSwing) gait.lock.copy(gait.lastTarget);
      desired.copy(gait.lock);
    }
    gait.wasSwing = swing;
  }

  solveLeg(side, targetPosition, footBone) {
    const chain = this.chains.legs[side];
    if (!chain) return;
    this.solveTwoBoneChain(chain, targetPosition);
    const foot = footBone;
    if (!foot) return;
    this.vrm.scene.updateMatrixWorld(true);
    this.rootYawOffset.setFromAxisAngle(
      this.upDirection,
      this.vrm.scene.rotation.y - this.rootRestYaw,
    );
    this.temporaryQuaternion.copy(this.rootYawOffset).multiply(chain.restEndQuaternion);
    this.setWorldQuaternion(foot.node, this.temporaryQuaternion);
  }

  solveTwoBoneChain(chain, targetPosition) {
    const { root, middle, end, upperLength, lowerLength } = chain;
    if (upperLength <= 0 || lowerLength <= 0) return;
    const desiredEnd = this.solverTarget.copy(targetPosition);
    this.vrm.scene.updateMatrixWorld(true);
    const rootPosition = root.node.getWorldPosition(this.worldPosition);
    const middlePosition = middle.node.getWorldPosition(this.temporaryPosition2);
    const endPosition = end.node.getWorldPosition(this.temporaryPosition);
    this.direction.subVectors(desiredEnd, rootPosition);
    const maximumReach = upperLength + lowerLength - 0.0005;
    const minimumReach = Math.abs(upperLength - lowerLength) + 0.0005;
    const distance = clamp(this.direction.length(), minimumReach, maximumReach);
    if (this.direction.lengthSq() < 1e-8) return;
    this.direction.normalize();

    this.bendDirection.set(0, 0, 1);
    this.bendDirection.addScaledVector(this.direction, -this.bendDirection.dot(this.direction));
    if (this.bendDirection.lengthSq() < 1e-6) {
      this.bendDirection.set(1, 0, 0);
      this.bendDirection.addScaledVector(this.direction, -this.bendDirection.dot(this.direction));
    }
    this.bendDirection.normalize();
    const along = (upperLength * upperLength - lowerLength * lowerLength + distance * distance)
      / (2 * distance);
    const height = Math.sqrt(Math.max(0, upperLength * upperLength - along * along));
    this.targetKnee.copy(rootPosition)
      .addScaledVector(this.direction, along)
      .addScaledVector(this.bendDirection, height);

    this.rotateJointTo(root.node, middlePosition.sub(rootPosition), this.targetKnee.clone().sub(rootPosition));
    this.vrm.scene.updateMatrixWorld(true);
    const currentMiddle = middle.node.getWorldPosition(this.temporaryPosition2);
    const currentEnd = end.node.getWorldPosition(this.temporaryPosition);
    this.rotateJointTo(middle.node, currentEnd.sub(currentMiddle), desiredEnd.clone().sub(currentMiddle));
    this.vrm.scene.updateMatrixWorld(true);
  }

  rotateJointTo(node, currentDirection, targetDirection) {
    if (currentDirection.lengthSq() < 1e-8 || targetDirection.lengthSq() < 1e-8) return;
    currentDirection.normalize();
    targetDirection.normalize();
    this.rotationDelta.setFromUnitVectors(currentDirection, targetDirection);
    node.getWorldQuaternion(this.worldQuaternion);
    this.targetQuaternion.copy(this.rotationDelta).multiply(this.worldQuaternion);
    this.setWorldQuaternion(node, this.targetQuaternion);
  }

  setWorldQuaternion(node, quaternion) {
    if (node.parent) {
      node.parent.getWorldQuaternion(this.parentQuaternion);
      node.quaternion.copy(this.parentQuaternion.invert().multiply(quaternion));
    } else {
      node.quaternion.copy(quaternion);
    }
  }

  applyHandIK(action, weight) {
    if (weight <= 0) return;
    const head = this.bones.get("head");
    const hips = this.bones.get("hips");
    if (!head || !hips) return;
    const headPosition = head.node.getWorldPosition(this.worldPosition);
    const actions = ["hand_to_ear", "listen-ear", "scratch_head", "hair_adjust", "hand_on_hip", "hands_together", "thinking-chin", "sit", "kneel"];
    if (!actions.includes(action)) return;
    const targets = {};
    if (action === "hands_together") {
      const chest = this.bones.get("chest") || this.bones.get("spine");
      const chestPosition = chest.node.getWorldPosition(this.temporaryPosition);
      targets.left = chestPosition.clone().add(new this.THREE.Vector3(-0.035, -0.055, 0.14));
      targets.right = chestPosition.clone().add(new this.THREE.Vector3(0.035, -0.055, 0.14));
    } else {
      const side = ["hair_adjust", "hand_on_hip", "kneel"].includes(action) ? "left" : "right";
      const chain = this.chains.arms[side];
      if (!chain) return;
      const shoulder = chain.root.node.getWorldPosition(this.temporaryPosition);
      const sign = Math.sign(shoulder.x - headPosition.x) || (side === "left" ? 1 : -1);
      const target = headPosition.clone();
      if (action === "sit") {
        hips.node.getWorldPosition(target);
        this.addRootSpaceOffset(target, sign * 0.1, -0.18, 0.18);
      } else if (action === "kneel") {
        hips.node.getWorldPosition(target);
        this.addRootSpaceOffset(target, sign * 0.13, -0.34, 0.08);
      } else if (action === "hand_to_ear" || action === "listen-ear") {
        target.x += sign * 0.115;
        target.y -= 0.04;
        target.z += 0.035;
      } else if (action === "scratch_head") {
        target.x += sign * 0.055;
        target.y += 0.09;
        target.z += 0.045;
      } else if (action === "hair_adjust") {
        target.x += sign * 0.075;
        target.y += 0.065;
        target.z += 0.06;
      } else if (action === "hand_on_hip") {
        hips.node.getWorldPosition(target);
        target.x += sign * 0.16;
        target.y -= 0.06;
        target.z += 0.015;
      } else {
        target.x += sign * 0.045;
        target.y -= 0.16;
        target.z += 0.12;
      }
      targets[side] = target;
    }

    ["left", "right"].forEach((side) => {
      const target = targets[side];
      const chain = this.chains.arms[side];
      if (!target || !chain) return;
      this.vrm.scene.updateMatrixWorld(true);
      const current = chain.end.node.getWorldPosition(this.temporaryPosition);
      this.temporaryPosition2.copy(current).lerp(target, weight);
      this.solveTwoBoneChain(chain, this.temporaryPosition2);
    });
  }

  addRootSpaceOffset(target, x, y, z) {
    const yaw = this.vrm.scene.rotation.y;
    target.x += Math.cos(yaw) * x + Math.sin(yaw) * z;
    target.y += y;
    target.z += -Math.sin(yaw) * x + Math.cos(yaw) * z;
  }

  applyAction(pose, action, weight, reducedMotion, progress, gaitPhase = 0) {
    if (!action || weight <= 0) return;
    const amount = weight;
    const addAction = (bone, x = 0, y = 0, z = 0) => {
      add(pose, bone, x * amount, y * amount, z * amount);
    };

    if (action === "reading_down" || action === "read-look") {
      addAction("head", 0.05, 0, 0);
      addAction("neck", 0.025, 0, 0);
      addAction("leftUpperArm", 0, 0, 0.12);
      addAction("rightUpperArm", 0, 0, -0.12);
    } else if (action === "read-nod") {
      addAction("head", reducedMotion ? 0 : Math.sin(this.elapsed * 3.8) * 0.035, 0, 0);
    } else if (action === "read-pause") {
      addAction("head", 0.025, 0, 0);
    } else if (action === "greeting" || action === "farewell" || action === "idle-wave") {
      const wave = reducedMotion ? 0 : Math.sin(this.elapsed * 10) * 0.13;
      addAction("leftUpperArm", 0, 0, 2.08);
      addAction("leftLowerArm", 0, 0, -0.82);
      addAction("leftHand", 0, wave, wave * 0.3);
      addAction("leftIndexProximal", 0.08);
      addAction("leftMiddleProximal", 0.08);
      addAction("head", 0, 0, -0.045);
    } else if (action === "hand_to_ear" || action === "listen-ear") {
      addAction("rightUpperArm", 0, 0, -0.42);
      addAction("rightLowerArm", 0, 0, 0.54);
      addAction("rightHand", 0.025, 0.02, 0);
      addAction("rightIndexProximal", 0.14);
      addAction("rightMiddleProximal", 0.14);
      addAction("rightThumbProximal", 0.1);
    } else if (action === "listen-nod" || action === "nod") {
      addAction("head", reducedMotion ? 0 : Math.sin(this.elapsed * 5) * 0.06, 0, 0);
      addAction("neck", reducedMotion ? 0 : Math.sin(this.elapsed * 5) * 0.025, 0, 0);
    } else if (action === "listen-lean") {
      addAction("spine", 0.035, 0, 0);
      addAction("chest", 0.045, 0, 0);
    } else if (action === "thinking-chin") {
      addAction("rightUpperArm", 0, 0, -0.42);
      addAction("rightLowerArm", 0, 0, 0.58);
      addAction("rightHand", 0.035, 0, -0.035);
      addAction("head", -0.035, 0.025, 0);
    } else if (action === "thinking-look-up" || action === "look-up") {
      addAction("head", -0.11, 0.08, 0);
      addAction("neck", -0.025, 0, 0);
    } else if (action === "thinking-shift" || action === "posture-shift") {
      addAction("hips", 0, 0, 0.04);
      addAction("chest", 0, 0, -0.025);
      addAction("head", 0, 0, 0.025);
    } else if (action === "explain-open" || action === "celebrate") {
      addAction("leftUpperArm", 0, 0, action === "celebrate" ? 0.52 : 0.34);
      addAction("leftLowerArm", 0, 0, -0.32);
      addAction("rightUpperArm", 0, 0, action === "celebrate" ? -0.52 : -0.34);
      addAction("rightLowerArm", 0, 0, 0.32);
      addAction("leftHand", 0, 0.08, -0.08);
      addAction("rightHand", 0, -0.08, 0.08);
      addAction("leftIndexProximal", -0.06);
      addAction("rightIndexProximal", -0.06);
    } else if (action === "enumerate") {
      addAction("rightUpperArm", 0, 0, -0.42);
      addAction("rightLowerArm", 0, 0, 0.64);
      addAction("rightHand", 0.05, 0, 0.12);
      addAction("head", 0, 0, 0.025);
    } else if (action === "point" || action === "emphasis") {
      addAction("rightUpperArm", 0, 0, -0.3);
      addAction("rightLowerArm", 0, 0, 0.42);
      addAction("rightHand", 0, 0, action === "point" ? 0.18 : -0.12);
      addAction("head", 0.015, 0, 0);
    } else if (action === "caution") {
      addAction("leftUpperArm", 0, 0, 0.18);
      addAction("leftLowerArm", 0, 0, -0.24);
      addAction("rightUpperArm", 0, 0, -0.18);
      addAction("rightLowerArm", 0, 0, 0.24);
      addAction("leftHand", 0.12, 0, 0);
      addAction("rightHand", 0.12, 0, 0);
    } else if (action === "reassure" || action === "concern") {
      addAction("chest", -0.015, 0, 0);
      addAction("leftHand", 0, 0.08, 0);
      addAction("rightHand", 0, -0.08, 0);
    } else if (action === "question-tilt" || action === "head-tilt-left") {
      addAction("head", 0, 0, -0.11);
      addAction("neck", 0, 0, -0.025);
    } else if (action === "head-tilt-right") {
      addAction("head", 0, 0, 0.11);
      addAction("neck", 0, 0, 0.025);
    } else if (action === "glance-left") {
      addAction("head", 0, -0.12, 0);
      addAction("neck", 0, -0.05, 0);
    } else if (action === "glance-right") {
      addAction("head", 0, 0.12, 0);
      addAction("neck", 0, 0.05, 0);
    } else if (action === "shoulder-roll") {
      addAction("leftShoulder", 0, 0, 0.055);
      addAction("rightShoulder", 0, 0, -0.055);
      addAction("chest", 0, 0, 0.018);
    } else if (action === "stretch") {
      addAction("chest", -0.045, 0, 0);
      addAction("leftUpperArm", 0, 0, 0.12);
      addAction("rightUpperArm", 0, 0, -0.12);
      addAction("leftHand", 0, 0, -0.06);
      addAction("rightHand", 0, 0, 0.06);
    } else if (action === "weight_shift") {
      addAction("chest", 0, 0, Math.sin(progress * Math.PI * 2) * 0.025);
      addAction("head", 0, 0, -Math.sin(progress * Math.PI * 2) * 0.018);
    } else if (action === "step_left" || action === "step_right" || action === "cross_step") {
      const side = action === "step_left" ? -1 : 1;
      addAction("chest", 0, 0, side * Math.sin(progress * Math.PI) * 0.025);
      addAction("leftUpperArm", 0, 0, -0.05 * Math.sin(progress * Math.PI));
      addAction("rightUpperArm", 0, 0, 0.05 * Math.sin(progress * Math.PI));
    } else if (action === "scratch_head" || action === "hair_adjust") {
      addAction("leftUpperArm", 0, 0, -0.35);
      addAction("leftLowerArm", 0, 0, 0.42);
      addAction("leftIndexProximal", 0.16);
      addAction("leftMiddleProximal", 0.16);
      addAction("leftThumbProximal", 0.1);
    } else if (action === "hand_on_hip") {
      addAction("leftUpperArm", 0, 0, 0.42);
      addAction("leftLowerArm", 0, 0, -0.62);
    } else if (action === "hands_together") {
      addAction("leftUpperArm", 0, 0, 0.22);
      addAction("leftLowerArm", 0, 0, -0.42);
      addAction("rightUpperArm", 0, 0, -0.22);
      addAction("rightLowerArm", 0, 0, 0.42);
      addAction("leftIndexProximal", 0.1);
      addAction("rightIndexProximal", 0.1);
    } else if (action === "run_back" || action === "side_walk") {
      const rhythm = reducedMotion ? 0 : Math.sin(gaitPhase);
      addAction("leftUpperArm", 0, 0, 0.12 + rhythm * 0.16);
      addAction("leftLowerArm", 0, 0, -0.18);
      addAction("rightUpperArm", 0, 0, -0.12 - rhythm * 0.16);
      addAction("rightLowerArm", 0, 0, 0.18);
      addAction("chest", 0, 0, rhythm * 0.018);
    } else if (action === "turns") {
      const rhythm = reducedMotion ? 0 : Math.sin(gaitPhase);
      addAction("leftUpperArm", 0, 0, 0.22 + rhythm * 0.12);
      addAction("rightUpperArm", 0, 0, -0.22 - rhythm * 0.12);
      addAction("leftLowerArm", 0, 0, -0.2);
      addAction("rightLowerArm", 0, 0, 0.2);
    } else if (action === "dance") {
      const rhythm = reducedMotion ? 0 : Math.sin(gaitPhase * 1.4);
      addAction("leftUpperArm", 0, 0, 0.28 + rhythm * 0.2);
      addAction("leftLowerArm", 0, 0, -0.32);
      addAction("rightUpperArm", 0, 0, -0.28 - rhythm * 0.2);
      addAction("rightLowerArm", 0, 0, 0.32);
      addAction("leftHand", 0, rhythm * 0.06, 0);
      addAction("rightHand", 0, -rhythm * 0.06, 0);
    } else if (action === "sit") {
      addAction("leftUpperArm", 0.05, 0, 0.22);
      addAction("leftLowerArm", 0, 0, -0.22);
      addAction("rightUpperArm", 0.05, 0, -0.22);
      addAction("rightLowerArm", 0, 0, 0.22);
    } else if (action === "kneel") {
      addAction("leftUpperArm", 0.08, 0, 0.24);
      addAction("leftLowerArm", 0, 0, -0.32);
      addAction("head", 0.025, 0, -0.025);
    } else if (action === "hops") {
      const rhythm = reducedMotion ? 0 : Math.sin(progress * Math.PI * 4);
      addAction("leftUpperArm", 0, 0, 0.3 + rhythm * 0.18);
      addAction("rightUpperArm", 0, 0, -0.3 - rhythm * 0.18);
      addAction("leftLowerArm", 0, 0, -0.22);
      addAction("rightLowerArm", 0, 0, 0.22);
    } else if (action === "explore") {
      addAction("head", Math.sin(progress * Math.PI * 4) * 0.055, 0, 0);
      addAction("leftUpperArm", 0, 0, 0.08);
      addAction("rightUpperArm", 0, 0, -0.08);
    } else if (action === "funny_gesture" || action === "casual_dance") {
      const movement = reducedMotion ? 0 : Math.sin(this.elapsed * (action === "casual_dance" ? 3.8 : 2.4));
      addAction("leftUpperArm", 0, 0, 0.16 + movement * 0.12);
      addAction("rightUpperArm", 0, 0, -0.16 - movement * 0.12);
      addAction("leftLowerArm", 0, 0, -0.18);
      addAction("rightLowerArm", 0, 0, 0.18);
      addAction("head", 0, movement * 0.04, 0);
    } else if (action === "hand-adjust") {
      addAction("leftHand", 0.08, 0.12, 0);
      addAction("rightHand", -0.08, -0.12, 0);
    }
  }
}
