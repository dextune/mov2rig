(function (global) {
  'use strict';

  /**
   * MOV2RIG v2 - Retargeting & Rig Solver Module (W1)
   * Exposes: window.RetargetModule = { initRetarget, applyFrame }
   * Also exports via module.exports when loaded in CommonJS/Node environments.
   *
   * Verified Left/Right Mapping (425/425 frames in motion_data.json vs Michelle.glb):
   *   - motion_data.json pelvis +X axis (qX):
   *       arm1   dot qX > 0 (min +0.1584, max +0.1660, 425/425) -> mixamorig:LeftArm   (bind X = +0.1024)
   *       arm-1  dot qX < 0 (min -0.1660, max -0.1584, 425/425) -> mixamorig:RightArm  (bind X = -0.1024)
   *       thigh1 dot qX > 0 (min +0.0889, max +0.0891, 425/425) -> mixamorig:LeftUpLeg (bind X = +0.0662)
   *       thigh-1 dot qX < 0 (min -0.0891, max -0.0889, 425/425) -> mixamorig:RightUpLeg (bind X = -0.0662)
   */

  var REQUIRED_BONES = [
    'Hips',
    'Spine',
    'Spine1',
    'Spine2',
    'Neck',
    'Head',
    'LeftShoulder',
    'LeftArm',
    'LeftForeArm',
    'LeftHand',
    'RightShoulder',
    'RightArm',
    'RightForeArm',
    'RightHand',
    'LeftUpLeg',
    'LeftLeg',
    'LeftFoot',
    'RightUpLeg',
    'RightLeg',
    'RightFoot'
  ];

  var OPTIONAL_BONES = ['LeftToeBase', 'RightToeBase'];

  var CHILD_MAP = {
    Hips: 'Spine',
    Spine: 'Spine1',
    Spine1: 'Spine2',
    Spine2: 'Neck',
    Neck: 'Head',
    LeftShoulder: 'LeftArm',
    LeftArm: 'LeftForeArm',
    LeftForeArm: 'LeftHand',
    RightShoulder: 'RightArm',
    RightArm: 'RightForeArm',
    RightForeArm: 'RightHand',
    LeftUpLeg: 'LeftLeg',
    LeftLeg: 'LeftFoot',
    LeftFoot: 'LeftToeBase',
    RightUpLeg: 'RightLeg',
    RightLeg: 'RightFoot',
    RightFoot: 'RightToeBase'
  };

  // Module state (reset on every initRetarget call)
  var state = null;

  function findBoneByShortName(root, shortName) {
    var candidates = [
      'mixamorig:' + shortName,
      'mixamorig' + shortName,
      shortName
    ];
    var found = null;
    root.traverse(function (obj) {
      if (found) return;
      if (!obj || !obj.name) return;
      for (var i = 0; i < candidates.length; i++) {
        if (obj.name === candidates[i]) {
          found = obj;
          return;
        }
      }
    });
    if (!found) {
      // Case-insensitive suffix fallback for unexpected prefixes
      var targetLower = shortName.toLowerCase();
      root.traverse(function (obj) {
        if (found) return;
        if (!obj || !obj.name) return;
        var nm = obj.name.toLowerCase();
        if (nm.endsWith(':' + targetLower) || nm === 'mixamorig' + targetLower) {
          found = obj;
        }
      });
    }
    return found;
  }

  function readBoneEntry(motionData, boneName, frameIdx) {
    var arr = motionData && motionData.bones && motionData.bones[boneName];
    if (!arr || arr.length === 0) return null;
    var idx = Math.max(0, Math.min(arr.length - 1, frameIdx | 0));
    var e = arr[idx];
    if (!e || e.length < 7) return null;
    return e;
  }

  function computeMotionBootToHeadHeight(motionData) {
    var frames = motionData.frames || (motionData.bones.pelvis ? motionData.bones.pelvis.length : 0);
    if (frames <= 0) return 1.27;
    var samples = [];
    for (var i = 0; i < frames; i++) {
      var h = readBoneEntry(motionData, 'head', i);
      var b1 = readBoneEntry(motionData, 'boot1', i);
      var b2 = readBoneEntry(motionData, 'boot-1', i);
      if (!h || !b1 || !b2) continue;
      var minBootY = Math.min(b1[1], b2[1]);
      var dh = h[1] - minBootY;
      if (dh > 0.5 && dh < 2.5) {
        samples.push(dh);
      }
    }
    if (samples.length === 0) return 1.27;
    samples.sort(function (a, b) { return a - b; });
    // Use 75th percentile (captures upright standing/dancing posture cleanly)
    return samples[Math.floor(samples.length * 0.75)];
  }

  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  /**
   * Aligns quaternion q to be in the same hemisphere as refQ (avoids double-cover flips).
   */
  function alignHemisphere(q, refQ) {
    if (q.dot(refQ) < 0) {
      q.set(-q.x, -q.y, -q.z, -q.w);
    }
    return q;
  }

  /**
   * Computes a safe unit-vector swing quaternion from `fromUnit` to `toUnit`.
   * Handles the near-180° antipodal case without NaNs or erratic axis flips.
   */
  function safeSetFromUnitVectors(outQuat, fromUnit, toUnit, fallbackAxis) {
    var d = fromUnit.dot(toUnit);
    if (d > 0.999999) {
      return outQuat.identity();
    }
    if (d < -0.999999) {
      var ax = fallbackAxis;
      outQuat.setFromAxisAngle(ax, Math.PI);
      return outQuat;
    }
    return outQuat.setFromUnitVectors(fromUnit, toUnit);
  }

  /**
   * Computes relative angle between two unit quaternions (radians in [0, PI]).
   */
  function quatAngle(a, b) {
    var d = clamp(Math.abs(a.dot(b)), 0, 1);
    return 2 * Math.acos(d);
  }

  /**
   * Clamps local rotation deviation from restLocalQuat to maxAngleRad.
   */
  function clampLocalDeviation(THREE, localQ, restLocalQ, maxAngleRad) {
    var ang = quatAngle(localQ, restLocalQ);
    if (ang > maxAngleRad && ang > 1e-6) {
      var t = maxAngleRad / ang;
      var tmp = restLocalQ.clone();
      alignHemisphere(localQ, tmp);
      tmp.slerp(localQ, t);
      localQ.copy(tmp);
    }
    return localQ;
  }

  /**
   * Stops and clears any built-in animations attached to the glTF scene.
   */
  function stopEmbeddedAnimations(gltfScene) {
    if (!gltfScene) return;
    if (gltfScene.animations && Array.isArray(gltfScene.animations)) {
      gltfScene.animations = [];
    }
    if (gltfScene.userData) {
      if (gltfScene.userData.mixer && typeof gltfScene.userData.mixer.stopAllAction === 'function') {
        gltfScene.userData.mixer.stopAllAction();
        gltfScene.userData.mixer.uncacheRoot(gltfScene);
      }
      if (gltfScene.userData.animations) {
        gltfScene.userData.animations = [];
      }
    }
  }

  /**
   * Initializes retargeting state for a Mixamo humanoid GLB and mov2rig motionData.
   *
   * @param {object} THREE - Three.js namespace object.
   * @param {THREE.Object3D} gltfScene - Root scene/object of Michelle.glb.
   * @param {object} motionData - Parsed motion_data.json ({ frames, fps, bones }).
   * @returns {object} Diagnostic summary (mapping, scaleFactor, heights, validation).
   */
  function initRetarget(THREE, gltfScene, motionData) {
    if (!THREE || !gltfScene || !motionData || !motionData.bones) {
      throw new Error('initRetarget requires (THREE, gltfScene, motionData)');
    }

    stopEmbeddedAnimations(gltfScene);

    // 1. Discover & cache Mixamo bones
    var bones = {};
    var missing = [];
    for (var i = 0; i < REQUIRED_BONES.length; i++) {
      var shortName = REQUIRED_BONES[i];
      var b = findBoneByShortName(gltfScene, shortName);
      if (b) {
        bones[shortName] = b;
      } else {
        missing.push(shortName);
      }
    }
    for (var j = 0; j < OPTIONAL_BONES.length; j++) {
      var optName = OPTIONAL_BONES[j];
      var ob = findBoneByShortName(gltfScene, optName);
      if (ob) {
        bones[optName] = ob;
      }
    }

    if (missing.length > 0) {
      console.warn('[RetargetModule] Missing Mixamo bones:', missing.join(', '));
    }

    // 2. Measure bind pose in current scale first
    gltfScene.updateMatrixWorld(true);

    // Measure raw boot -> head distance and foot sole offsets
    var tmpV = new THREE.Vector3();
    var tmpV2 = new THREE.Vector3();

    var modelHeadPos = new THREE.Vector3();
    var modelLeftFootPos = new THREE.Vector3();
    var modelRightFootPos = new THREE.Vector3();

    if (bones.Head) bones.Head.getWorldPosition(modelHeadPos);
    if (bones.LeftFoot) bones.LeftFoot.getWorldPosition(modelLeftFootPos);
    if (bones.RightFoot) bones.RightFoot.getWorldPosition(modelRightFootPos);

    var avgFootY = 0.5 * (modelLeftFootPos.y + modelRightFootPos.y);
    var modelBootHeadDist = Math.max(0.1, modelHeadPos.y - avgFootY);

    // Compute mesh bounding box bottom if geometry exists
    var restBoxMinY = 0;
    try {
      var box = new THREE.Box3().setFromObject(gltfScene);
      if (isFinite(box.min.y)) {
        restBoxMinY = box.min.y;
      }
    } catch (err) {
      restBoxMinY = 0;
    }

    // 3. Auto-scale gltfScene so boot -> head matches motionData (~1.55m-1.65m full height)
    var motionBootHeadDist = computeMotionBootToHeadHeight(motionData);
    var scaleFactor = clamp(motionBootHeadDist / modelBootHeadDist, 0.25, 4.0);
    gltfScene.scale.multiplyScalar(scaleFactor);
    gltfScene.updateMatrixWorld(true);

    // Re-measure after scaling
    if (bones.Head) bones.Head.getWorldPosition(modelHeadPos);
    if (bones.LeftFoot) bones.LeftFoot.getWorldPosition(modelLeftFootPos);
    if (bones.RightFoot) bones.RightFoot.getWorldPosition(modelRightFootPos);

    var scaledMinY = restBoxMinY * scaleFactor;
    var leftSoleOffset = Math.max(0, modelLeftFootPos.y - scaledMinY);
    var rightSoleOffset = Math.max(0, modelRightFootPos.y - scaledMinY);
    var toeSoleOffset = 0.012 * scaleFactor;

    if (bones.LeftToeBase) {
      bones.LeftToeBase.getWorldPosition(tmpV);
      toeSoleOffset = Math.max(0, tmpV.y - scaledMinY);
    }

    // 4. Cache rest pose transforms (local/world positions, quaternions, and directions)
    var restLocalQuat = {};
    var restLocalPos = {};
    var restWorldQuat = {};
    var restWorldPos = {};
    var restWorldDir = {};
    var restLocalDir = {};

    var allNames = Object.keys(bones);
    for (var k = 0; k < allNames.length; k++) {
      var name = allNames[k];
      var bone = bones[name];
      restLocalQuat[name] = bone.quaternion.clone();
      restLocalPos[name] = bone.position.clone();
      restWorldQuat[name] = bone.getWorldQuaternion(new THREE.Quaternion());
      restWorldPos[name] = bone.getWorldPosition(new THREE.Vector3());
    }

    // Measure each bone's rest direction toward its anatomical child
    var childKeys = Object.keys(CHILD_MAP);
    for (var c = 0; c < childKeys.length; c++) {
      var pName = childKeys[c];
      var cName = CHILD_MAP[pName];
      if (bones[pName] && bones[cName]) {
        var dirW = tmpV.copy(restWorldPos[cName]).sub(restWorldPos[pName]);
        if (dirW.lengthSq() > 1e-8) {
          dirW.normalize();
          restWorldDir[pName] = dirW.clone();
          // Express restWorldDir in the bone's own rest local space
          var invWorldQ = restWorldQuat[pName].clone().invert();
          restLocalDir[pName] = dirW.clone().applyQuaternion(invWorldQ).normalize();
        }
      }
    }

    // Hand fallback rest dir follows ForeArm direction
    if (bones.LeftHand && restWorldDir.LeftForeArm) {
      restWorldDir.LeftHand = restWorldDir.LeftForeArm.clone();
      restLocalDir.LeftHand = restWorldDir.LeftHand.clone().applyQuaternion(restWorldQuat.LeftHand.clone().invert()).normalize();
    }
    if (bones.RightHand && restWorldDir.RightForeArm) {
      restWorldDir.RightHand = restWorldDir.RightForeArm.clone();
      restLocalDir.RightHand = restWorldDir.RightHand.clone().applyQuaternion(restWorldQuat.RightHand.clone().invert()).normalize();
    }

    // 5. Runtime Left/Right sign consistency verification
    var leftArmBindX = restWorldPos.LeftArm ? restWorldPos.LeftArm.x : 0;
    var rightArmBindX = restWorldPos.RightArm ? restWorldPos.RightArm.x : 0;
    var leftLegBindX = restWorldPos.LeftUpLeg ? restWorldPos.LeftUpLeg.x : 0;
    var rightLegBindX = restWorldPos.RightUpLeg ? restWorldPos.RightUpLeg.x : 0;

    var p0 = readBoneEntry(motionData, 'pelvis', 0);
    var a1 = readBoneEntry(motionData, 'arm1', 0);
    var a2 = readBoneEntry(motionData, 'arm-1', 0);
    var motionArm1LocalX = 0;
    var motionArmNeg1LocalX = 0;
    if (p0 && a1 && a2) {
      var pq = new THREE.Quaternion(p0[3], p0[4], p0[5], p0[6]);
      var qX = new THREE.Vector3(1, 0, 0).applyQuaternion(pq);
      motionArm1LocalX = tmpV.set(a1[0] - p0[0], a1[1] - p0[1], a1[2] - p0[2]).dot(qX);
      motionArmNeg1LocalX = tmpV2.set(a2[0] - p0[0], a2[1] - p0[1], a2[2] - p0[2]).dot(qX);
    }

    // Store module state + reusable scratch math objects (zero GC per frame)
    state = {
      THREE: THREE,
      gltfScene: gltfScene,
      motionData: motionData,
      bones: bones,
      missing: missing,
      scaleFactor: scaleFactor,
      modelBootHeadDist: modelBootHeadDist,
      motionBootHeadDist: motionBootHeadDist,
      leftSoleOffset: leftSoleOffset,
      rightSoleOffset: rightSoleOffset,
      toeSoleOffset: toeSoleOffset,
      restLocalQuat: restLocalQuat,
      restLocalPos: restLocalPos,
      restWorldQuat: restWorldQuat,
      restWorldPos: restWorldPos,
      restWorldDir: restWorldDir,
      restLocalDir: restLocalDir,
      // Continuity tracker for pelvis/head/spine quaternions
      prevQuats: {},
      // Scratch objects
      vA: new THREE.Vector3(),
      vB: new THREE.Vector3(),
      vDir: new THREE.Vector3(),
      vRefDir: new THREE.Vector3(),
      vFallback: new THREE.Vector3(0, 0, 1),
      vLeftFoot: new THREE.Vector3(),
      vRightFoot: new THREE.Vector3(),
      vLeftToe: new THREE.Vector3(),
      vRightToe: new THREE.Vector3(),
      vHipsW: new THREE.Vector3(),
      vHipsLocal: new THREE.Vector3(),
      qMotion: new THREE.Quaternion(),
      qParentW: new THREE.Quaternion(),
      qRefW: new THREE.Quaternion(),
      qTargetW: new THREE.Quaternion(),
      qSwing: new THREE.Quaternion(),
      qLocal: new THREE.Quaternion(),
      qInvParent: new THREE.Quaternion(),
      qDelta: new THREE.Quaternion(),
      qPelvisTargetW: new THREE.Quaternion(),
      qChestTargetW: new THREE.Quaternion(),
      qSpineRel: new THREE.Quaternion(),
      qIdent: new THREE.Quaternion(),
      diagnostics: {
        discoveredBones: allNames.length,
        missingBones: missing,
        scaleFactor: scaleFactor,
        modelBootHeadDist: modelBootHeadDist,
        motionBootHeadDist: motionBootHeadDist,
        leftSoleOffset: leftSoleOffset,
        rightSoleOffset: rightSoleOffset,
        toeSoleOffset: toeSoleOffset,
        bindSignCheck: {
          leftArmX: leftArmBindX,
          rightArmX: rightArmBindX,
          leftLegX: leftLegBindX,
          rightLegX: rightLegBindX,
          motionArm1LocalX: motionArm1LocalX,
          motionArmNeg1LocalX: motionArmNeg1LocalX,
          lrConsistent: (leftArmBindX > 0 && rightArmBindX < 0 && motionArm1LocalX > 0 && motionArmNeg1LocalX < 0)
        }
      }
    };

    return state.diagnostics;
  }

  function setWorldQuatFromMotion(boneName, motionQuatEntry, prevKey, maxLocalDeviationRad) {
    var bone = state.bones[boneName];
    if (!bone || !motionQuatEntry) return;

    var qMotion = state.qMotion.set(
      motionQuatEntry[3],
      motionQuatEntry[4],
      motionQuatEntry[5],
      motionQuatEntry[6]
    ).normalize();

    if (prevKey && state.prevQuats[prevKey]) {
      alignHemisphere(qMotion, state.prevQuats[prevKey]);
    }
    if (prevKey) {
      if (!state.prevQuats[prevKey]) {
        state.prevQuats[prevKey] = qMotion.clone();
      } else {
        state.prevQuats[prevKey].copy(qMotion);
      }
    }

    var restW = state.restWorldQuat[boneName];
    state.qTargetW.copy(qMotion).multiply(restW);

    if (bone.parent) {
      bone.parent.updateMatrixWorld(true);
      bone.parent.getWorldQuaternion(state.qParentW);
      state.qInvParent.copy(state.qParentW).invert();
      state.qLocal.copy(state.qInvParent).multiply(state.qTargetW).normalize();
    } else {
      state.qLocal.copy(state.qTargetW).normalize();
    }

    if (maxLocalDeviationRad && state.restLocalQuat[boneName]) {
      clampLocalDeviation(state.THREE, state.qLocal, state.restLocalQuat[boneName], maxLocalDeviationRad);
    }

    bone.quaternion.copy(state.qLocal);
    bone.updateMatrixWorld(true);
  }

  /**
   * Aims a bone's anatomical axis toward targetWorldDir using parent-propagated
   * rest orientation as reference (prevents 180° flips, shoulder collapse, and twist drift).
   */
  function aimBoneToDir(boneName, targetWorldDir, blendWeight, maxLocalDeviationRad) {
    var bone = state.bones[boneName];
    var restLocalQ = state.restLocalQuat[boneName];
    var restLocalD = state.restLocalDir[boneName];
    if (!bone || !restLocalQ || !restLocalD) return;
    if (targetWorldDir.lengthSq() < 1e-8) return;

    var w = (blendWeight === undefined) ? 1.0 : blendWeight;

    if (bone.parent) {
      bone.parent.updateMatrixWorld(true);
      bone.parent.getWorldQuaternion(state.qParentW);
    } else {
      state.qParentW.identity();
    }

    // Current reference world orientation if this bone stayed at rest relative to parent
    state.qRefW.copy(state.qParentW).multiply(restLocalQ);
    state.vRefDir.copy(restLocalD).applyQuaternion(state.qRefW).normalize();

    // Shortest-arc swing in world space from refDir -> targetWorldDir
    safeSetFromUnitVectors(state.qSwing, state.vRefDir, targetWorldDir, state.vFallback);
    if (w < 1.0) {
      state.qIdent.identity();
      alignHemisphere(state.qSwing, state.qIdent);
      state.qIdent.slerp(state.qSwing, w);
      state.qSwing.copy(state.qIdent);
    }

    state.qTargetW.copy(state.qSwing).multiply(state.qRefW);
    state.qInvParent.copy(state.qParentW).invert();
    state.qLocal.copy(state.qInvParent).multiply(state.qTargetW).normalize();

    if (maxLocalDeviationRad) {
      clampLocalDeviation(state.THREE, state.qLocal, restLocalQ, maxLocalDeviationRad);
    }

    bone.quaternion.copy(state.qLocal);
    bone.updateMatrixWorld(true);
  }

  function computeDir(outVec, entryFrom, entryTo) {
    outVec.set(
      entryTo[0] - entryFrom[0],
      entryTo[1] - entryFrom[1],
      entryTo[2] - entryFrom[2]
    );
    var len = outVec.length();
    if (len > 1e-6) {
      outVec.divideScalar(len);
    }
    return len > 1e-6;
  }

  /**
   * Applies a single frame of motionData onto the initialized Mixamo rig.
   *
   * @param {number} frameIdx - 0-based frame index (clamped to valid range).
   */
  function applyFrame(frameIdx) {
    if (!state) {
      throw new Error('RetargetModule.initRetarget must be called before applyFrame');
    }

    var md = state.motionData;
    var bones = state.bones;
    var vDir = state.vDir;

    var pelvis = readBoneEntry(md, 'pelvis', frameIdx);
    var core   = readBoneEntry(md, 'core', frameIdx);
    var chest  = readBoneEntry(md, 'chest', frameIdx);
    var neck   = readBoneEntry(md, 'neck', frameIdx);
    var head   = readBoneEntry(md, 'head', frameIdx);

    // Verified Left (+X side in pelvis frame): arm1/fore1/hand1, thigh1/shin1/boot1
    var armL   = readBoneEntry(md, 'arm1', frameIdx);
    var foreL  = readBoneEntry(md, 'fore1', frameIdx);
    var handL  = readBoneEntry(md, 'hand1', frameIdx);
    var thighL = readBoneEntry(md, 'thigh1', frameIdx);
    var shinL  = readBoneEntry(md, 'shin1', frameIdx);
    var bootL  = readBoneEntry(md, 'boot1', frameIdx);

    // Verified Right (-X side in pelvis frame): arm-1/fore-1/hand-1, thigh-1/shin-1/boot-1
    var armR   = readBoneEntry(md, 'arm-1', frameIdx);
    var foreR  = readBoneEntry(md, 'fore-1', frameIdx);
    var handR  = readBoneEntry(md, 'hand-1', frameIdx);
    var thighR = readBoneEntry(md, 'thigh-1', frameIdx);
    var shinR  = readBoneEntry(md, 'shin-1', frameIdx);
    var bootR  = readBoneEntry(md, 'boot-1', frameIdx);

    if (!pelvis) return;

    // ------------------------------------------------------------------
    // 1. ROOT (Hips): World Position (XZ + initial Y) & Pelvis Rotation
    // ------------------------------------------------------------------
    if (bones.Hips) {
      var hips = bones.Hips;
      // Place Hips at motion pelvis world position (ground offset corrected at step 7)
      state.vHipsW.set(pelvis[0], pelvis[1], pelvis[2]);
      if (hips.parent) {
        hips.parent.updateMatrixWorld(true);
        state.vHipsLocal.copy(state.vHipsW);
        hips.parent.worldToLocal(state.vHipsLocal);
        hips.position.copy(state.vHipsLocal);
      } else {
        hips.position.copy(state.vHipsW);
      }
      hips.updateMatrixWorld(true);

      setWorldQuatFromMotion('Hips', pelvis, 'pelvis', null);
      bones.Hips.getWorldQuaternion(state.qPelvisTargetW);
    }

    // ------------------------------------------------------------------
    // 2. SPINE CHAIN: Distribute pelvis -> chest twist smoothly (anti-180°)
    // ------------------------------------------------------------------
    if (chest && bones.Spine && bones.Spine1 && bones.Spine2) {
      var qPelvisM = state.qMotion.set(pelvis[3], pelvis[4], pelvis[5], pelvis[6]).normalize();
      var qChestM = state.qTargetW.set(chest[3], chest[4], chest[5], chest[6]).normalize();
      alignHemisphere(qChestM, qPelvisM);

      // Relative chest rotation over pelvis (clamped to prevent extreme waist twist)
      state.qSpineRel.copy(qPelvisM).invert().multiply(qChestM).normalize();
      var spineNames = ['Spine', 'Spine1', 'Spine2'];
      var spineWeights = [0.33, 0.67, 1.0];

      // First slerp pelvis -> chest orientation across the 3 spine bones
      for (var s = 0; s < 3; s++) {
        var sName = spineNames[s];
        var sBone = bones[sName];
        var sWeight = spineWeights[s];
        var qStepW = state.qSwing.copy(qPelvisM).slerp(qChestM, sWeight);
        // Apply to bone rest world orientation
        var qFinalW = state.qRefW.copy(qStepW).multiply(state.restWorldQuat[sName]);
        sBone.parent.updateMatrixWorld(true);
        sBone.parent.getWorldQuaternion(state.qParentW);
        state.qInvParent.copy(state.qParentW).invert();
        state.qLocal.copy(state.qInvParent).multiply(qFinalW).normalize();
        // Clamp each spine segment to ±55° from rest to eliminate waist snapping/180° twist
        clampLocalDeviation(state.THREE, state.qLocal, state.restLocalQuat[sName], 0.96);
        sBone.quaternion.copy(state.qLocal);
        sBone.updateMatrixWorld(true);
      }
      // Subtle positional tilt refinement toward actual pelvis->chest vector
      if (computeDir(vDir, pelvis, chest)) {
        aimBoneToDir('Spine', vDir, 0.35, 0.96);
      }
      if (core && computeDir(vDir, core, chest)) {
        aimBoneToDir('Spine1', vDir, 0.30, 0.96);
      }
    } else if (pelvis && chest && computeDir(vDir, pelvis, chest)) {
      if (bones.Spine) aimBoneToDir('Spine', vDir, 0.5, 0.96);
      if (bones.Spine1) aimBoneToDir('Spine1', vDir, 0.5, 0.96);
      if (bones.Spine2) aimBoneToDir('Spine2', vDir, 0.5, 0.96);
    }

    // ------------------------------------------------------------------
    // 3. NECK & HEAD
    // ------------------------------------------------------------------
    if (neck && head && bones.Neck) {
      if (chest && computeDir(vDir, chest, neck)) {
        aimBoneToDir('Neck', vDir, 0.65, 0.85);
      } else {
        setWorldQuatFromMotion('Neck', neck, 'neck', 0.85);
      }
    }
    if (head && bones.Head) {
      // Full world orientation keeps head gaze, tilt, and turn exact (ear1-ear-1 dot head_qX = +1.0)
      setWorldQuatFromMotion('Head', head, 'head', 1.15);
    }

    // ------------------------------------------------------------------
    // 4. LEFT ARM (arm1 -> fore1 -> hand1) [+X side]
    // ------------------------------------------------------------------
    if (chest && armL && bones.LeftShoulder) {
      if (computeDir(vDir, chest, armL)) {
        // Gentle clavicle follow (35%) prevents shoulder collapse without pinching
        aimBoneToDir('LeftShoulder', vDir, 0.35, 0.45);
      }
    }
    if (armL && foreL && bones.LeftArm && computeDir(vDir, armL, foreL)) {
      aimBoneToDir('LeftArm', vDir, 1.0, 2.35);
    }
    if (foreL && handL && bones.LeftForeArm && computeDir(vDir, foreL, handL)) {
      aimBoneToDir('LeftForeArm', vDir, 1.0, 2.55);
    }
    if (bones.LeftHand && state.restLocalQuat.LeftHand) {
      // Preserve neutral bind-pose wrist extension (avoids ~80-90° axis-mismatch bend from hand1 quat)
      bones.LeftHand.quaternion.copy(state.restLocalQuat.LeftHand);
      bones.LeftHand.updateMatrixWorld(true);
    }

    // ------------------------------------------------------------------
    // 5. RIGHT ARM (arm-1 -> fore-1 -> hand-1) [-X side]
    // ------------------------------------------------------------------
    if (chest && armR && bones.RightShoulder) {
      if (computeDir(vDir, chest, armR)) {
        aimBoneToDir('RightShoulder', vDir, 0.35, 0.45);
      }
    }
    if (armR && foreR && bones.RightArm && computeDir(vDir, armR, foreR)) {
      aimBoneToDir('RightArm', vDir, 1.0, 2.35);
    }
    if (foreR && handR && bones.RightForeArm && computeDir(vDir, foreR, handR)) {
      aimBoneToDir('RightForeArm', vDir, 1.0, 2.55);
    }
    if (bones.RightHand && state.restLocalQuat.RightHand) {
      // Preserve neutral bind-pose wrist extension (avoids ~80-90° axis-mismatch bend from hand-1 quat)
      bones.RightHand.quaternion.copy(state.restLocalQuat.RightHand);
      bones.RightHand.updateMatrixWorld(true);
    }

    // ------------------------------------------------------------------
    // 6. LEFT LEG (thigh1 -> shin1 -> boot1) [+X side]
    // ------------------------------------------------------------------
    if (thighL && shinL && bones.LeftUpLeg && computeDir(vDir, thighL, shinL)) {
      aimBoneToDir('LeftUpLeg', vDir, 1.0, 2.15);
    }
    if (shinL && bootL && bones.LeftLeg && computeDir(vDir, shinL, bootL)) {
      aimBoneToDir('LeftLeg', vDir, 1.0, 2.50);
    }
    if (bootL && bones.LeftFoot) {
      setWorldQuatFromMotion('LeftFoot', bootL, 'boot1', 1.05);
    }

    // ------------------------------------------------------------------
    // 7. RIGHT LEG (thigh-1 -> shin-1 -> boot-1) [-X side]
    // ------------------------------------------------------------------
    if (thighR && shinR && bones.RightUpLeg && computeDir(vDir, thighR, shinR)) {
      aimBoneToDir('RightUpLeg', vDir, 1.0, 2.15);
    }
    if (shinR && bootR && bones.RightLeg && computeDir(vDir, shinR, bootR)) {
      aimBoneToDir('RightLeg', vDir, 1.0, 2.50);
    }
    if (bootR && bones.RightFoot) {
      setWorldQuatFromMotion('RightFoot', bootR, 'boot-1', 1.05);
    }

    // ------------------------------------------------------------------
    // 8. GROUND CONTACT: Align lowest foot/toe sole to y = 0 via Hips Y
    // ------------------------------------------------------------------
    if (bones.Hips && bones.LeftFoot && bones.RightFoot) {
      state.gltfScene.updateMatrixWorld(true);

      bones.LeftFoot.getWorldPosition(state.vLeftFoot);
      bones.RightFoot.getWorldPosition(state.vRightFoot);

      var lowestSoleY = Math.min(
        state.vLeftFoot.y - state.leftSoleOffset,
        state.vRightFoot.y - state.rightSoleOffset
      );

      if (bones.LeftToeBase) {
        bones.LeftToeBase.getWorldPosition(state.vLeftToe);
        lowestSoleY = Math.min(lowestSoleY, state.vLeftToe.y - state.toeSoleOffset);
      }
      if (bones.RightToeBase) {
        bones.RightToeBase.getWorldPosition(state.vRightToe);
        lowestSoleY = Math.min(lowestSoleY, state.vRightToe.y - state.toeSoleOffset);
      }

      if (isFinite(lowestSoleY)) {
        bones.Hips.getWorldPosition(state.vHipsW);
        state.vHipsW.y -= lowestSoleY;
        if (bones.Hips.parent) {
          state.vHipsLocal.copy(state.vHipsW);
          bones.Hips.parent.worldToLocal(state.vHipsLocal);
          bones.Hips.position.copy(state.vHipsLocal);
        } else {
          bones.Hips.position.copy(state.vHipsW);
        }
        bones.Hips.updateMatrixWorld(true);
      }
    }
  }

  var api = {
    initRetarget: initRetarget,
    applyFrame: applyFrame
  };

  if (global) {
    global.RetargetModule = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
