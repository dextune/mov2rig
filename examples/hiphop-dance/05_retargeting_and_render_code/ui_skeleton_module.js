/* global window */
/**
 * MOV2RIG v2 — W3: Skeleton Telemetry & Broadcast UI Module
 * Exposes: window.SkeletonModule = { initSkeletonViews, renderSkeletonViews }
 *
 * Visual features:
 *  - Tapered bone capsules with additive glow sheath
 *  - Glowing joint nodes with inner specular core + outer halo
 *  - Color coding: Left (#38bdf8 cyan), Right (#fb923c coral), Spine (#f8fafc white)
 *  - Ground contact rings (L/R) illuminating smoothly when foot y < 0.14m
 *  - 2D pose skeleton (33 MediaPipe landmarks) with 3-frame fading motion trail
 *  - Calibrated camera framing & 2D padding so badges never overlap head/feet
 */
(function (global) {
  'use strict';

  const GROUND_Y_THRESHOLD = 0.14;

  const VIEWPORTS = {
    canvas2d: { x: 0, y: 720, w: 426, h: 324 },
    front3d:  { x: 426, y: 36, w: 427, h: 324 }, // WebGL Y-bottom: 1080 - (720 + 324) = 36
    depth3d:  { x: 853, y: 36, w: 427, h: 324 }, // WebGL Y-bottom: 1080 - (720 + 324) = 36
  };

  const COLORS = {
    bg:     '#080d18',
    gridA:  '#1e3a5f',
    gridB:  '#111c2e',
    left:   '#38bdf8',
    leftHi: '#7dd3fc',
    right:  '#fb923c',
    rightHi:'#fdba74',
    spine:  '#f8fafc',
    dim:    '#475569',
  };

  // Bone hierarchy: [start, end, side, rTop, rBot]
  // rTop attaches to 'start', rBot attaches to 'end' (tapered distally)
  const SKEL_BONE_DEFS = [
    // Spine (white)
    ['pelvis', 'core',   'spine', 0.020, 0.026],
    ['core',   'chest',  'spine', 0.024, 0.020],
    ['chest',  'neck',   'spine', 0.015, 0.022],
    ['neck',   'head',   'spine', 0.013, 0.016],
    // Left arm (cyan)
    ['chest',  'arm1',   'left',  0.014, 0.019],
    ['arm1',   'fore1',  'left',  0.013, 0.017],
    ['fore1',  'hand1',  'left',  0.010, 0.014],
    // Right arm (coral)
    ['chest',  'arm-1',  'right', 0.014, 0.019],
    ['arm-1',  'fore-1', 'right', 0.013, 0.017],
    ['fore-1', 'hand-1', 'right', 0.010, 0.014],
    // Left leg (cyan)
    ['pelvis', 'thigh1', 'left',  0.018, 0.022],
    ['thigh1', 'shin1',  'left',  0.016, 0.022],
    ['shin1',  'boot1',  'left',  0.012, 0.017],
    // Right leg (coral)
    ['pelvis', 'thigh-1','right', 0.018, 0.022],
    ['thigh-1','shin-1', 'right', 0.016, 0.022],
    ['shin-1', 'boot-1', 'right', 0.012, 0.017],
  ];

  const SKEL_JOINT_NAMES = [
    'pelvis', 'core', 'chest', 'neck', 'head',
    'arm1', 'fore1', 'hand1',
    'arm-1', 'fore-1', 'hand-1',
    'thigh1', 'shin1', 'boot1',
    'thigh-1', 'shin-1', 'boot-1',
  ];

  // MediaPipe 33-landmark edges with side tagging for color coding
  const MP_EDGES = [
    // Torso & head
    [11, 12, 'spine'], [23, 24, 'spine'],
    [0, 11, 'spine'],  [0, 12, 'spine'],
    // Left side (odd landmarks 11,13,15,23,25,27,29,31)
    [11, 23, 'left'],  [11, 13, 'left'],  [13, 15, 'left'],
    [23, 25, 'left'],  [25, 27, 'left'],  [27, 29, 'left'],
    [27, 31, 'left'],  [29, 31, 'left'],
    // Right side (even landmarks 12,14,16,24,26,28,30,32)
    [12, 24, 'right'], [12, 14, 'right'], [14, 16, 'right'],
    [24, 26, 'right'], [26, 28, 'right'], [28, 30, 'right'],
    [28, 32, 'right'], [30, 32, 'right'],
  ];

  const MP_FACE_EDGES = [
    [0, 1], [1, 2], [2, 3], [3, 7],
    [0, 4], [4, 5], [5, 6], [6, 8],
    [9, 10],
  ];

  const MP_KEY_JOINTS = [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32];
  const MP_LEFT_SET = new Set([11, 13, 15, 23, 25, 27, 29, 31]);
  const MP_RIGHT_SET = new Set([12, 14, 16, 24, 26, 28, 30, 32]);

  // Persistent module state (initialized by initSkeletonViews)
  let _state = null;

  function sideColor(side, highlight) {
    if (side === 'left') return highlight ? COLORS.leftHi : COLORS.left;
    if (side === 'right') return highlight ? COLORS.rightHi : COLORS.right;
    return COLORS.spine;
  }

  function jointSide(name) {
    if (name.endsWith('-1')) return 'right';
    if (name.endsWith('1')) return 'left';
    return 'spine';
  }

  function createGroundRing(THREE, hexColor) {
    const grp = new THREE.Group();
    grp.position.set(0, 0.006, 0);

    const col = new THREE.Color(hexColor);

    const innerDiscMat = new THREE.MeshBasicMaterial({
      color: col,
      transparent: true,
      opacity: 0.24,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const innerDisc = new THREE.Mesh(new THREE.CircleGeometry(0.11, 32), innerDiscMat);
    innerDisc.rotation.x = -Math.PI / 2;
    grp.add(innerDisc);

    const mainRingMat = new THREE.MeshBasicMaterial({
      color: col,
      transparent: true,
      opacity: 0.85,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const mainRing = new THREE.Mesh(new THREE.RingGeometry(0.115, 0.148, 36), mainRingMat);
    mainRing.rotation.x = -Math.PI / 2;
    grp.add(mainRing);

    const pulseRingMat = new THREE.MeshBasicMaterial({
      color: col,
      transparent: true,
      opacity: 0.35,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const pulseRing = new THREE.Mesh(new THREE.RingGeometry(0.17, 0.195, 36), pulseRingMat);
    pulseRing.rotation.x = -Math.PI / 2;
    grp.add(pulseRing);

    return { grp, innerDiscMat, mainRingMat, pulseRing, pulseRingMat };
  }

  function updateGroundRing(ringObj, footArr, frameIdx) {
    if (!ringObj || !footArr) return false;
    const fx = footArr[0];
    const fy = footArr[1];
    const fz = footArr[2];
    const grounded = fy < GROUND_Y_THRESHOLD;

    ringObj.grp.position.set(fx, 0.006, fz);

    if (grounded) {
      const proximity = Math.max(0, Math.min(1, (GROUND_Y_THRESHOLD - fy) / 0.045));
      const pulse = 0.5 + 0.5 * Math.sin(frameIdx * 0.35);
      ringObj.innerDiscMat.opacity = 0.18 + 0.22 * proximity;
      ringObj.mainRingMat.opacity = 0.72 + 0.26 * proximity;
      ringObj.pulseRingMat.opacity = 0.18 + 0.34 * pulse;
      const pScale = 1.0 + 0.24 * pulse;
      ringObj.pulseRing.scale.set(pScale, pScale, 1);
      ringObj.grp.scale.set(1.0 + 0.08 * proximity, 1, 1.0 + 0.08 * proximity);
    } else {
      const lift = Math.max(0, Math.min(1, (fy - GROUND_Y_THRESHOLD) / 0.30));
      ringObj.innerDiscMat.opacity = 0.0;
      ringObj.mainRingMat.opacity = 0.18 * (1 - 0.55 * lift);
      ringObj.pulseRingMat.opacity = 0.0;
      ringObj.pulseRing.scale.set(1, 1, 1);
      const shrink = 0.72 - 0.18 * lift;
      ringObj.grp.scale.set(shrink, 1, shrink);
    }
    return grounded;
  }

  function initSkeletonViews(THREE, motion, c2d) {
    const canvas2d = c2d || (global.document && global.document.getElementById('skel2d-canvas'));
    const ctx2d = canvas2d ? canvas2d.getContext('2d') : null;

    // =====================================================================
    // 3D TELEMETRY SKELETON SCENE (Front + 45° Depth)
    // =====================================================================
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(COLORS.bg);
    scene.fog = new THREE.Fog(COLORS.bg, 5.8, 12.5);

    const aspect = VIEWPORTS.front3d.w / VIEWPORTS.front3d.h; // 427 / 324 = 1.3179

    // Calibrated so ear-1 max (1.730m) projects to ~51px (below top badge ~40px)
    // and floor (0.0m) projects to ~287px (above bottom edge 324px).
    const camFront = new THREE.PerspectiveCamera(36, aspect, 0.1, 24);
    camFront.position.set(0.0, 0.98, 3.65);
    camFront.lookAt(0.0, 0.92, 0.0);

    const camDepth = new THREE.PerspectiveCamera(36, aspect, 0.1, 24);
    camDepth.position.set(2.65, 1.18, 2.65);
    camDepth.lookAt(0.0, 0.92, 0.0);

    // Lighting tailored for metallic/emissive capsules
    scene.add(new THREE.HemisphereLight('#bae6fd', '#0f172a', 0.85));

    const keyLight = new THREE.DirectionalLight('#f8fafc', 1.25);
    keyLight.position.set(2.4, 4.2, 3.2);
    scene.add(keyLight);

    const rimCyan = new THREE.DirectionalLight('#38bdf8', 0.65);
    rimCyan.position.set(-2.8, 2.0, -2.0);
    scene.add(rimCyan);

    const rimCoral = new THREE.DirectionalLight('#fb923c', 0.45);
    rimCoral.position.set(2.5, 1.4, -2.2);
    scene.add(rimCoral);

    // Subtle broadcast grid & concentric floor rings
    const grid = new THREE.GridHelper(3.8, 16, COLORS.gridA, COLORS.gridB);
    grid.position.y = 0.001;
    if (grid.material) {
      grid.material.opacity = 0.68;
      grid.material.transparent = true;
    }
    scene.add(grid);

    const stageRingOuter = new THREE.Mesh(
      new THREE.RingGeometry(1.18, 1.205, 64),
      new THREE.MeshBasicMaterial({
        color: '#38bdf8',
        transparent: true,
        opacity: 0.22,
        side: THREE.DoubleSide,
        depthWrite: false,
      })
    );
    stageRingOuter.rotation.x = -Math.PI / 2;
    stageRingOuter.position.y = 0.002;
    scene.add(stageRingOuter);

    const stageRingInner = new THREE.Mesh(
      new THREE.RingGeometry(0.62, 0.635, 48),
      new THREE.MeshBasicMaterial({
        color: '#64748b',
        transparent: true,
        opacity: 0.24,
        side: THREE.DoubleSide,
        depthWrite: false,
      })
    );
    stageRingInner.rotation.x = -Math.PI / 2;
    stageRingInner.position.y = 0.002;
    scene.add(stageRingInner);

    // Tapered bone capsules + additive glow sheaths
    const bones = SKEL_BONE_DEFS.map(([u, v, side, rTop, rBot]) => {
      const col = sideColor(side, false);
      const grp = new THREE.Group();

      const coreMat = new THREE.MeshStandardMaterial({
        color: col,
        emissive: col,
        emissiveIntensity: 0.58,
        roughness: 0.24,
        metalness: 0.32,
      });
      const coreMesh = new THREE.Mesh(new THREE.CylinderGeometry(rTop, rBot, 1.0, 14), coreMat);
      grp.add(coreMesh);

      const glowMat = new THREE.MeshBasicMaterial({
        color: sideColor(side, true),
        transparent: true,
        opacity: 0.22,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const glowMesh = new THREE.Mesh(
        new THREE.CylinderGeometry(rTop * 1.52, rBot * 1.52, 1.0, 10),
        glowMat
      );
      grp.add(glowMesh);

      scene.add(grp);
      return { u, v, side, grp };
    });

    // Glowing joint nodes (inner core + additive halo)
    const joints = {};
    for (const name of SKEL_JOINT_NAMES) {
      const side = jointSide(name);
      const col = sideColor(side, true);
      const isHead = name === 'head';
      const isFoot = name === 'boot1' || name === 'boot-1';
      const isHand = name === 'hand1' || name === 'hand-1';
      const r = isHead ? 0.056 : isFoot ? 0.030 : isHand ? 0.025 : 0.029;

      const nodeGrp = new THREE.Group();

      const coreMat = new THREE.MeshStandardMaterial({
        color: '#ffffff',
        emissive: col,
        emissiveIntensity: isHead ? 0.72 : 0.88,
        roughness: 0.16,
        metalness: 0.25,
      });
      const coreSphere = new THREE.Mesh(new THREE.SphereGeometry(r, 16, 12), coreMat);
      nodeGrp.add(coreSphere);

      const haloMat = new THREE.MeshBasicMaterial({
        color: col,
        transparent: true,
        opacity: isHead ? 0.24 : 0.30,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const haloSphere = new THREE.Mesh(new THREE.SphereGeometry(r * 1.72, 14, 10), haloMat);
      nodeGrp.add(haloSphere);

      if (isHead) {
        const crownRing = new THREE.Mesh(
          new THREE.TorusGeometry(r * 1.38, 0.0045, 8, 32),
          new THREE.MeshBasicMaterial({
            color: '#38bdf8',
            transparent: true,
            opacity: 0.55,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
          })
        );
        crownRing.rotation.x = Math.PI / 2;
        nodeGrp.add(crownRing);
      }

      scene.add(nodeGrp);
      joints[name] = nodeGrp;
    }

    // Ground contact rings for L (boot1, cyan) & R (boot-1, coral)
    const groundRingL = createGroundRing(THREE, COLORS.left);
    const groundRingR = createGroundRing(THREE, COLORS.right);
    scene.add(groundRingL.grp);
    scene.add(groundRingR.grp);

    // Scratch math objects to avoid per-frame allocations
    const _up = new THREE.Vector3(0, 1, 0);
    const _vA = new THREE.Vector3();
    const _vB = new THREE.Vector3();
    const _dir = new THREE.Vector3();
    const _q = new THREE.Quaternion();

    function draw2D(frameIdx) {
      if (!ctx2d || !motion || !motion.pose2d || !motion.pose2d.length) return;
      const W = canvas2d.width || VIEWPORTS.canvas2d.w;
      const H = canvas2d.height || VIEWPORTS.canvas2d.h;

      // Deep broadcast background
      const bgGrad = ctx2d.createLinearGradient(0, 0, 0, H);
      bgGrad.addColorStop(0, '#0a1220');
      bgGrad.addColorStop(1, '#060a13');
      ctx2d.fillStyle = bgGrad;
      ctx2d.fillRect(0, 0, W, H);

      // Subtle telemetry grid
      ctx2d.strokeStyle = 'rgba(56, 189, 248, 0.075)';
      ctx2d.lineWidth = 1;
      for (let x = 24; x < W; x += 36) {
        ctx2d.beginPath();
        ctx2d.moveTo(x, 0);
        ctx2d.lineTo(x, H);
        ctx2d.stroke();
      }
      for (let y = 24; y < H; y += 36) {
        ctx2d.beginPath();
        ctx2d.moveTo(0, y);
        ctx2d.lineTo(W, y);
        ctx2d.stroke();
      }

      // Safe padding keeps top badge (height ~36px) strictly clear of head & bottom clear of feet
      const padTop = 44;
      const padBottom = 18;
      const padSide = 22;
      const availW = W - padSide * 2;
      const availH = H - padTop - padBottom;
      const srcW = 1080;
      const srcH = 1280;
      const scale = Math.min(availW / srcW, availH / srcH);
      const ox = (W - srcW * scale) * 0.5;
      const oy = padTop + (availH - srcH * scale) * 0.5;

      // Subtle baseline
      const baseY = oy + srcH * scale;
      ctx2d.strokeStyle = 'rgba(56, 189, 248, 0.18)';
      ctx2d.lineWidth = 1;
      ctx2d.beginPath();
      ctx2d.moveTo(padSide, baseY);
      ctx2d.lineTo(W - padSide, baseY);
      ctx2d.stroke();

      const drawPoseLayer = (fIdx, alpha, lineScale, isTrail) => {
        if (fIdx < 0 || fIdx >= motion.pose2d.length) return;
        const pts = motion.pose2d[fIdx];
        if (!pts || pts.length < 33) return;
        const toXY = (i) => [ox + pts[i][0] * scale, oy + pts[i][1] * scale, pts[i][2]];

        ctx2d.save();
        ctx2d.globalAlpha = alpha;
        ctx2d.lineCap = 'round';
        ctx2d.lineJoin = 'round';

        // Faint face contour on current frame only
        if (!isTrail) {
          ctx2d.strokeStyle = 'rgba(248, 250, 252, 0.35)';
          ctx2d.lineWidth = 1.2;
          for (const [i, j] of MP_FACE_EDGES) {
            const a = toXY(i);
            const b = toXY(j);
            if (a[2] < 0.2 || b[2] < 0.2) continue;
            ctx2d.beginPath();
            ctx2d.moveTo(a[0], a[1]);
            ctx2d.lineTo(b[0], b[1]);
            ctx2d.stroke();
          }
        }

        // Primary limbs & torso
        for (const [i, j, side] of MP_EDGES) {
          const a = toXY(i);
          const b = toXY(j);
          if (a[2] < 0.2 || b[2] < 0.2) continue;
          const col = sideColor(side, false);

          if (!isTrail) {
            // Soft outer glow stroke
            ctx2d.strokeStyle = col;
            ctx2d.shadowColor = col;
            ctx2d.shadowBlur = 9;
            ctx2d.lineWidth = 4.2 * lineScale;
          } else {
            ctx2d.strokeStyle = col;
            ctx2d.shadowBlur = 0;
            ctx2d.lineWidth = 2.6 * lineScale;
          }

          ctx2d.beginPath();
          ctx2d.moveTo(a[0], a[1]);
          ctx2d.lineTo(b[0], b[1]);
          ctx2d.stroke();
        }

        // Glowing landmark dots
        for (const i of MP_KEY_JOINTS) {
          const p = toXY(i);
          if (p[2] < 0.2) continue;
          const side = MP_LEFT_SET.has(i) ? 'left' : MP_RIGHT_SET.has(i) ? 'right' : 'spine';
          const col = sideColor(side, true);
          const rad = (i === 0 ? 5.2 : 3.5) * lineScale;

          if (!isTrail) {
            ctx2d.shadowColor = col;
            ctx2d.shadowBlur = 10;
            ctx2d.fillStyle = col;
            ctx2d.beginPath();
            ctx2d.arc(p[0], p[1], rad, 0, Math.PI * 2);
            ctx2d.fill();

            // Crisp bright inner core
            ctx2d.shadowBlur = 0;
            ctx2d.fillStyle = '#ffffff';
            ctx2d.beginPath();
            ctx2d.arc(p[0], p[1], rad * 0.45, 0, Math.PI * 2);
            ctx2d.fill();
          } else {
            ctx2d.shadowBlur = 0;
            ctx2d.fillStyle = col;
            ctx2d.beginPath();
            ctx2d.arc(p[0], p[1], rad * 0.72, 0, Math.PI * 2);
            ctx2d.fill();
          }
        }

        ctx2d.restore();
      };

      // Recent 3-frame fading motion trail (oldest -> newest)
      const trailConfigs = [
        { offset: -3, alpha: 0.12, scale: 0.72 },
        { offset: -2, alpha: 0.22, scale: 0.80 },
        { offset: -1, alpha: 0.36, scale: 0.90 },
      ];
      for (const tc of trailConfigs) {
        drawPoseLayer(frameIdx + tc.offset, tc.alpha, tc.scale, true);
      }

      // Main crisp current frame
      drawPoseLayer(frameIdx, 1.0, 1.0, false);

      // Subtle corner frame brackets
      ctx2d.strokeStyle = 'rgba(56, 189, 248, 0.32)';
      ctx2d.lineWidth = 1.5;
      const br = 10;
      ctx2d.beginPath();
      ctx2d.moveTo(8, H - 8 - br); ctx2d.lineTo(8, H - 8); ctx2d.lineTo(8 + br, H - 8);
      ctx2d.moveTo(W - 8 - br, H - 8); ctx2d.lineTo(W - 8, H - 8); ctx2d.lineTo(W - 8, H - 8 - br);
      ctx2d.stroke();
    }

    function update3D(frameIdx) {
      if (!motion || !motion.bones) {
        return { leftGrounded: false, rightGrounded: false, leftY: null, rightY: null };
      }
      const b = motion.bones;
      const maxF = Math.max(0, (motion.frames || 1) - 1);
      const safeF = Math.max(0, Math.min(maxF, frameIdx));
      const get = (k) => (b[k] && b[k][safeF]) ? b[k][safeF] : null;

      for (const name of SKEL_JOINT_NAMES) {
        const arr = get(name);
        if (!arr) continue;
        joints[name].position.set(arr[0], arr[1], arr[2]);
      }

      for (const sb of bones) {
        const pa = get(sb.u);
        const pb = get(sb.v);
        if (!pa || !pb) continue;
        _vA.set(pa[0], pa[1], pa[2]);
        _vB.set(pb[0], pb[1], pb[2]);
        _dir.subVectors(_vA, _vB);
        const len = Math.max(_dir.length(), 0.005);
        sb.grp.position.addVectors(_vA, _vB).multiplyScalar(0.5);
        _q.setFromUnitVectors(_up, _dir.normalize());
        sb.grp.quaternion.copy(_q);
        sb.grp.scale.set(1, len, 1);
      }

      const bootL = get('boot1');
      const bootR = get('boot-1');
      const leftGrounded = updateGroundRing(groundRingL, bootL, safeF);
      const rightGrounded = updateGroundRing(groundRingR, bootR, safeF);

      return {
        leftGrounded,
        rightGrounded,
        leftY: bootL ? bootL[1] : null,
        rightY: bootR ? bootR[1] : null,
      };
    }

    function render3D(renderer) {
      if (!renderer) return;
      renderer.setScissorTest(true);

      renderer.setViewport(VIEWPORTS.front3d.x, VIEWPORTS.front3d.y, VIEWPORTS.front3d.w, VIEWPORTS.front3d.h);
      renderer.setScissor(VIEWPORTS.front3d.x, VIEWPORTS.front3d.y, VIEWPORTS.front3d.w, VIEWPORTS.front3d.h);
      renderer.render(scene, camFront);

      renderer.setViewport(VIEWPORTS.depth3d.x, VIEWPORTS.depth3d.y, VIEWPORTS.depth3d.w, VIEWPORTS.depth3d.h);
      renderer.setScissor(VIEWPORTS.depth3d.x, VIEWPORTS.depth3d.y, VIEWPORTS.depth3d.w, VIEWPORTS.depth3d.h);
      renderer.render(scene, camDepth);
    }

    _state = {
      THREE,
      motion,
      canvas2d,
      ctx2d,
      scene,
      camFront,
      camDepth,
      joints,
      bones,
      groundRingL,
      groundRingR,
      groundThreshold: GROUND_Y_THRESHOLD,
      viewports: VIEWPORTS,
      update3D,
      render3D,
      draw2D,
    };

    return _state;
  }

  function renderSkeletonViews(renderer, frameIdx) {
    if (!_state) {
      return { leftGrounded: false, rightGrounded: false, leftY: null, rightY: null };
    }
    const f = Math.max(0, Math.floor(frameIdx || 0));
    const groundStatus = _state.update3D(f);
    _state.render3D(renderer);
    _state.draw2D(f);
    return groundStatus;
  }

  global.SkeletonModule = {
    initSkeletonViews,
    renderSkeletonViews,
  };
})(typeof window !== 'undefined' ? window : globalThis);
