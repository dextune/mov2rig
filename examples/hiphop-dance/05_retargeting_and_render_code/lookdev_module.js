/**
 * MOV2RIG v2 — W2: 3D Lookdev & Studio Lighting Module
 * Exclusive owner: W2 (3D Lookdev & Studio Lighting Artist)
 *
 * Contract v1 interface:
 *   window.LookdevModule = { setupStudioScene, applyWhiteLeggingsLook }
 *
 * Asset grounding (Michelle.glb, Python-verified):
 *   - Mesh: Mesh (16,340 vertices, single primitive, material: Ch03_Body)
 *   - Bounds (bind pose, meters): X=[-0.7279, 0.7279], Y=[-0.0028, 1.6616], Z=[-0.1806, 0.2065]
 *   - Original textures: Ch03_1001_Diffuse (512x512), Ch03_1001_Normal (512x512),
 *     Ch03_1001_Glossiness/MR (512x512, G mean=109.1, B mean=255.0), SpecularColor
 *   - Original material quirk: metallicFactor=0.5 with MR.B=1.0 everywhere (over-metallic)
 *   - Verified anatomical Y regions (bind pose):
 *       Feet / Shoes:          Y=[-0.0028, 0.14]  (ankle cuff ~0.14..0.24)
 *       Yellow pants/leggings: Y=[0.245, 1.027], |X| <= 0.213 (target white leggings zone)
 *       Waistband / transition:Y=[0.985, 1.035]
 *       Midriff skin:          Y=[1.04, 1.10]
 *       Athletic top (torso):  Y=[1.10, 1.33], |X| <= 0.145..0.195
 *       Arms / Hands (T-pose): Y=[1.20, 1.30], |X| > 0.12 (up to 0.728)
 *       Head / Face / Hair:    Y=[1.32, 1.6616]
 */
(function (root) {
  'use strict';

  /**
   * Generates a procedural studio HDRI-like environment texture using PMREMGenerator.
   * Built from an overhead softbox, warm key card, cool fill card, crisp rim strips,
   * and a subtle warm/cool studio gradient dome — no external HDR downloads needed.
   */
  function createStudioEnvironment(THREE, renderer) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();

    const envScene = new THREE.Scene();

    // Subtle vertical warm-to-cool studio dome
    const domeGeo = new THREE.SphereGeometry(18, 32, 24);
    const domeMat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        uTopColor: { value: new THREE.Color('#dbe6f4') },
        uHorizonColor: { value: new THREE.Color('#cfd6e0') },
        uBottomColor: { value: new THREE.Color('#9ea9b8') },
      },
      vertexShader: /* glsl */ `
        varying vec3 vWorldDir;
        void main() {
          vWorldDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        uniform vec3 uTopColor;
        uniform vec3 uHorizonColor;
        uniform vec3 uBottomColor;
        varying vec3 vWorldDir;
        void main() {
          float h = vWorldDir.y;
          vec3 col = mix(uHorizonColor, uTopColor, smoothstep(0.0, 0.72, h));
          col = mix(col, uBottomColor, smoothstep(0.0, -0.55, h));
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    });
    const dome = new THREE.Mesh(domeGeo, domeMat);
    envScene.add(dome);

    const tempGeos = [domeGeo];
    const tempMats = [domeMat];

    function addLightPanel(w, h, colorHex, intensity, pos, target) {
      const geo = new THREE.PlaneGeometry(w, h);
      const col = new THREE.Color(colorHex).multiplyScalar(intensity);
      const mat = new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide });
      const panel = new THREE.Mesh(geo, mat);
      panel.position.set(pos[0], pos[1], pos[2]);
      panel.lookAt(target[0], target[1], target[2]);
      envScene.add(panel);
      tempGeos.push(geo);
      tempMats.push(mat);
      return panel;
    }

    // Overhead main softbox (warm neutral)
    addLightPanel(6.5, 4.5, '#fffaf2', 2.4, [0.0, 7.2, 0.8], [0, 0.9, 0]);
    // Key side softbox (warm daylight)
    addLightPanel(4.2, 5.2, '#fff0dc', 2.8, [6.2, 3.6, 4.8], [0, 1.0, 0]);
    // Fill side softbox (cool soft studio)
    addLightPanel(4.8, 4.6, '#d6e7ff', 1.35, [-6.4, 2.8, 3.8], [0, 1.0, 0]);
    // Left rim light strip (crisp cool-white silhouette edge)
    addLightPanel(1.6, 6.2, '#e2f1ff', 3.4, [-4.8, 3.2, -5.6], [0, 1.0, 0]);
    // Right rim light strip (subtle warm kicker)
    addLightPanel(1.5, 5.8, '#ffebd4', 2.6, [5.0, 3.0, -5.4], [0, 1.0, 0]);
    // Soft front eye-catch / fill bounce
    addLightPanel(3.4, 1.6, '#f4f7fb', 1.1, [0.0, 1.6, 7.0], [0, 1.0, 0]);

    const envRT = pmrem.fromScene(envScene, 0.04);

    // Cleanup temporary scene resources
    for (let i = 0; i < tempGeos.length; i++) tempGeos[i].dispose();
    for (let i = 0; i < tempMats.length; i++) tempMats[i].dispose();
    pmrem.dispose();

    return envRT;
  }

  /**
   * Builds a smooth gradient CanvasTexture for the curved infinity cyclorama.
   */
  function createCycloramaTexture(THREE) {
    const w = 512;
    const h = 512;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');

    // Vertical gradient calibrated for ACES Filmic exposure 1.08 + studio key light
    // so rendered screen tone sits at mid-light cool-gray (top ~#c8d2e0 -> horizon ~#dbe2ec -> floor ~#cfd8e5).
    const vGrad = ctx.createLinearGradient(0, h, 0, 0);
    vGrad.addColorStop(0.0, '#b9c5d6');
    vGrad.addColorStop(0.28, '#c8d2e0');
    vGrad.addColorStop(0.50, '#d3dce8');
    vGrad.addColorStop(0.76, '#c1ccd9');
    vGrad.addColorStop(1.0, '#aeb9ca');
    ctx.fillStyle = vGrad;
    ctx.fillRect(0, 0, w, h);

    // Subtle edge vignette without blowing out center behind white leggings
    const rGrad = ctx.createRadialGradient(w * 0.5, h * 0.50, 48, w * 0.5, h * 0.50, w * 0.62);
    rGrad.addColorStop(0.0, 'rgba(219, 226, 236, 0.08)');
    rGrad.addColorStop(0.60, 'rgba(180, 192, 208, 0.06)');
    rGrad.addColorStop(1.0, 'rgba(120, 136, 158, 0.24)');
    ctx.fillStyle = rGrad;
    ctx.fillRect(0, 0, w, h);

    const tex = new THREE.CanvasTexture(canvas);
    if (THREE.SRGBColorSpace) tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  }

  /**
   * Builds a radial soft-edged contact shadow & subtle architectural floor grid texture.
   */
  function createFloorOverlayTexture(THREE) {
    const size = 1024;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    const c = size / 2;

    ctx.clearRect(0, 0, size, size);

    // Crisp concentric studio rings (#94a3b8 tone on #cfd8e5 floor)
    ctx.save();
    for (let i = 1; i <= 5; i++) {
      const r = i * 86;
      ctx.beginPath();
      ctx.arc(c, c, r, 0, Math.PI * 2);
      ctx.strokeStyle = i === 2 ? 'rgba(100, 116, 139, 0.42)' : 'rgba(148, 163, 184, 0.34)';
      ctx.lineWidth = i === 2 ? 2.4 : 1.5;
      ctx.stroke();
    }

    // Crisp precision crosshairs & diagonal guide ticks (#94a3b8)
    const step = 64;
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.30)';
    ctx.lineWidth = 1.2;
    for (let d = -7; d <= 7; d++) {
      const p = c + d * step;
      ctx.beginPath();
      ctx.moveTo(p, 0);
      ctx.lineTo(p, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, p);
      ctx.lineTo(size, p);
      ctx.stroke();
    }

    // Radial fade mask so grid dissolves gracefully into the infinity cove
    ctx.globalCompositeOperation = 'destination-in';
    const maskGrad = ctx.createRadialGradient(c, c, 40, c, c, c * 0.94);
    maskGrad.addColorStop(0.0, 'rgba(255,255,255,1.0)');
    maskGrad.addColorStop(0.54, 'rgba(255,255,255,0.75)');
    maskGrad.addColorStop(0.86, 'rgba(255,255,255,0.18)');
    maskGrad.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = maskGrad;
    ctx.fillRect(0, 0, size, size);
    ctx.restore();

    const tex = new THREE.CanvasTexture(canvas);
    if (THREE.SRGBColorSpace) tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    tex.needsUpdate = true;
    return tex;
  }

  /**
   * Builds a soft contact shadow alpha texture placed directly under the feet.
   */
  function createContactShadowTexture(THREE) {
    const size = 256;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    const c = size / 2;

    const grad = ctx.createRadialGradient(c, c, 6, c, c, c);
    grad.addColorStop(0.0, 'rgba(15, 23, 42, 0.50)');
    grad.addColorStop(0.32, 'rgba(30, 41, 59, 0.28)');
    grad.addColorStop(0.66, 'rgba(51, 65, 85, 0.09)');
    grad.addColorStop(1.0, 'rgba(51, 65, 85, 0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    const tex = new THREE.CanvasTexture(canvas);
    if (THREE.SRGBColorSpace) tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  }

  /**
   * Builds a seamless curved studio cyclorama (infinity cove) BufferGeometry.
   * Flat floor along z=[frontZ .. coveStartZ], smooth quarter-circle cove, vertical back wall.
   */
  function createCycloramaGeometry(THREE) {
    const width = 18.0;
    const frontZ = 6.0;
    const coveStartZ = -1.6;
    const coveRadius = 2.6;
    const wallTopY = 7.2;
    const curveSegs = 28;
    const widthSegs = 1;

    const profile = [];
    // Flat floor
    profile.push([0, frontZ]);
    profile.push([0, coveStartZ]);
    // Smooth curve from floor (y=0, z=coveStartZ) to vertical wall (y=coveRadius, z=coveStartZ-coveRadius)
    for (let i = 1; i <= curveSegs; i++) {
      const a = (i / curveSegs) * (Math.PI / 2);
      const y = coveRadius * (1.0 - Math.cos(a));
      const z = coveStartZ - coveRadius * Math.sin(a);
      profile.push([y, z]);
    }
    // Vertical backdrop wall
    profile.push([wallTopY, coveStartZ - coveRadius]);

    // Compute cumulative arc length for clean UV v mapping
    const arcLen = [0];
    for (let i = 1; i < profile.length; i++) {
      const dy = profile[i][0] - profile[i - 1][0];
      const dz = profile[i][1] - profile[i - 1][1];
      arcLen.push(arcLen[i - 1] + Math.hypot(dy, dz));
    }
    const totalLen = arcLen[arcLen.length - 1] || 1;

    const positions = [];
    const uvs = [];
    const indices = [];

    for (let i = 0; i < profile.length; i++) {
      const y = profile[i][0];
      const z = profile[i][1];
      const v = arcLen[i] / totalLen;
      for (let j = 0; j <= widthSegs; j++) {
        const u = j / widthSegs;
        const x = (u - 0.5) * width;
        positions.push(x, y, z);
        uvs.push(u, v);
      }
    }

    const row = widthSegs + 1;
    for (let i = 0; i < profile.length - 1; i++) {
      for (let j = 0; j < widthSegs; j++) {
        const a = i * row + j;
        const b = a + 1;
        const c = (i + 1) * row + j;
        const d = c + 1;
        indices.push(a, b, d, a, d, c);
      }
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
    geo.setIndex(indices);
    geo.computeVertexNormals();
    return geo;
  }

  /**
   * Sets up cinematic studio environment lighting, 3-point softbox lighting,
   * ACES Filmic tone mapping, and an infinity cyclorama stage.
   *
   * @param {object} THREE - Three.js namespace (r173 compatible)
   * @param {THREE.WebGLRenderer} renderer
   * @param {THREE.Scene} scene
   * @param {THREE.Camera} camera
   */
  function setupStudioScene(THREE, renderer, scene, camera) {
    // 1. Renderer color management & ACES Filmic tone mapping
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    if (THREE.SRGBColorSpace) {
      renderer.outputColorSpace = THREE.SRGBColorSpace;
    }

    // 2. Backdrop & atmospheric depth fog (mid-light cool-gray studio)
    const bgHex = '#c8d2e0';
    scene.background = new THREE.Color(bgHex);
    scene.fog = new THREE.Fog('#cfd8e5', 8.5, 19.5);

    // 3. Procedural studio HDRI environment map
    const envRT = createStudioEnvironment(THREE, renderer);
    scene.environment = envRT.texture;
    if ('environmentIntensity' in scene) {
      scene.environmentIntensity = 0.80;
    }

    // 4. Remove old studio lights/stage if re-initialized
    const prevStage = scene.getObjectByName('MOV2RIG_STUDIO_STAGE');
    if (prevStage) scene.remove(prevStage);
    const prevLights = scene.getObjectByName('MOV2RIG_STUDIO_LIGHTS');
    if (prevLights) scene.remove(prevLights);

    // 5. 3-Point Studio Lighting + Ambient Hemisphere Bounce
    const lightsGroup = new THREE.Group();
    lightsGroup.name = 'MOV2RIG_STUDIO_LIGHTS';

    const hemi = new THREE.HemisphereLight('#f2f6fb', '#9aa8bc', 0.42);
    lightsGroup.add(hemi);

    // Key Light — Warm studio softbox with crisp 2048x2048 PCFSoftShadowMap
    const keyLight = new THREE.DirectionalLight('#fff5e8', 2.20);
    keyLight.position.set(2.4, 4.35, 3.05);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(2048, 2048);
    keyLight.shadow.camera.near = 0.5;
    keyLight.shadow.camera.far = 12.5;
    keyLight.shadow.camera.left = -2.2;
    keyLight.shadow.camera.right = 2.2;
    keyLight.shadow.camera.top = 2.6;
    keyLight.shadow.camera.bottom = -1.2;
    keyLight.shadow.bias = -0.00035;
    if ('normalBias' in keyLight.shadow) keyLight.shadow.normalBias = 0.024;
    if ('radius' in keyLight.shadow) keyLight.shadow.radius = 2.6;
    lightsGroup.add(keyLight);

    // Fill Light — Soft cool studio fill to sculpt folds in white leggings
    const fillLight = new THREE.DirectionalLight('#cfe2ff', 0.72);
    fillLight.position.set(-2.9, 2.25, 2.2);
    lightsGroup.add(fillLight);

    // Rim Light — Strong cool-white backlight emphasizing shoulders, hair & leg silhouette
    const rimLight = new THREE.DirectionalLight('#e2f1ff', 1.65);
    rimLight.position.set(-1.95, 2.85, -2.75);
    lightsGroup.add(rimLight);

    // Subtle secondary warm kicker on right back edge
    const kickerLight = new THREE.DirectionalLight('#ffebd6', 0.60);
    kickerLight.position.set(2.35, 2.05, -2.35);
    lightsGroup.add(kickerLight);

    scene.add(lightsGroup);

    // 6. Seamless Curved Cyclorama Studio Stage + Reflective Floor + Grid + Contact Shadow
    const stageGroup = new THREE.Group();
    stageGroup.name = 'MOV2RIG_STUDIO_STAGE';

    // Infinity cove cyclorama — calibrated albedo so key/fill lights land at mid-light cool-gray
    const cycTex = createCycloramaTexture(THREE);
    const cycGeo = createCycloramaGeometry(THREE);
    const cycMat = new THREE.MeshStandardMaterial({
      color: '#b8c4d4',
      map: cycTex,
      roughness: 0.84,
      metalness: 0.02,
      envMapIntensity: 0.25,
    });
    const cyclorama = new THREE.Mesh(cycGeo, cycMat);
    cyclorama.receiveShadow = true;
    cyclorama.castShadow = false;
    stageGroup.add(cyclorama);

    // Subtle satin-glossy studio floor reflection disc right under the performer
    const sheenGeo = new THREE.CircleGeometry(3.2, 72);
    const sheenMat = new THREE.MeshPhysicalMaterial({
      color: '#cfd8e5',
      roughness: 0.26,
      metalness: 0.05,
      transparent: true,
      opacity: 0.14,
      envMapIntensity: 0.45,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -1,
    });
    const sheenFloor = new THREE.Mesh(sheenGeo, sheenMat);
    sheenFloor.rotation.x = -Math.PI / 2;
    sheenFloor.position.y = 0.001;
    sheenFloor.receiveShadow = true;
    stageGroup.add(sheenFloor);

    // Refined polar/grid studio floor guide fading seamlessly at edges
    const gridTex = createFloorOverlayTexture(THREE);
    const gridGeo = new THREE.PlaneGeometry(5.6, 5.6);
    const gridMat = new THREE.MeshBasicMaterial({
      map: gridTex,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
    });
    const gridPlane = new THREE.Mesh(gridGeo, gridMat);
    gridPlane.rotation.x = -Math.PI / 2;
    gridPlane.position.y = 0.002;
    stageGroup.add(gridPlane);

    // Soft radial contact shadow anchored at floor center
    const contactTex = createContactShadowTexture(THREE);
    const contactGeo = new THREE.PlaneGeometry(1.60, 1.40);
    const contactMat = new THREE.MeshBasicMaterial({
      map: contactTex,
      transparent: true,
      opacity: 0.95,
      depthWrite: false,
    });
    const contactShadow = new THREE.Mesh(contactGeo, contactMat);
    contactShadow.name = 'MOV2RIG_CONTACT_SHADOW';
    contactShadow.rotation.x = -Math.PI / 2;
    contactShadow.position.y = 0.003;
    stageGroup.add(contactShadow);

    scene.add(stageGroup);

    // Keep camera clipping planes clean for studio scale if a PerspectiveCamera is passed
    if (camera && camera.isPerspectiveCamera) {
      if (camera.near > 0.1) camera.near = 0.05;
      if (camera.far < 25) camera.far = 40;
      camera.updateProjectionMatrix();
    }

    return {
      envRT,
      keyLight,
      fillLight,
      rimLight,
      kickerLight,
      hemi,
      stageGroup,
      lightsGroup,
      contactShadow,
    };
  }

  /**
   * Upgrades Michelle.glb (Ch03_Body) materials and patches shaders so that:
   *  - Waist-to-ankle lower garment (bind-pose Y=[0.245, 1.027], |X|<0.26) renders as
   *    matte-satin athletic white leggings (#f3f5f8) with subtle knit weave, waistband seam,
   *    side seam, ankle hem, and soft fabric sheen.
   *  - Upper torso top (bind-pose Y=[1.10, 1.33], |X|<0.19, non-skin pixels) shifts to a
   *    sleek athleisure charcoal/deep-navy (#232b38) for crisp contrast.
   *  - Face, hair, skin, arms, hands, and shoes retain original textures and natural tone.
   *  - Mixamo's over-metallic export bug (metalness=0.5 everywhere) is corrected.
   *  - All SkinnedMeshes get castShadow=true, receiveShadow=true, frustumCulled=false.
   *
   * @param {object} THREE - Three.js namespace (r173 compatible)
   * @param {THREE.Object3D} gltfScene
   */
  function applyWhiteLeggingsLook(THREE, gltfScene) {
    if (!gltfScene || typeof gltfScene.traverse !== 'function') return [];

    const upgradedMaterials = [];
    const seenSourceMats = new Map();

    gltfScene.traverse((obj) => {
      if (!obj.isMesh && !obj.isSkinnedMesh) return;

      // Mandatory shadow & culling configuration for SkinnedMesh
      obj.castShadow = true;
      obj.receiveShadow = true;
      if (obj.isSkinnedMesh) {
        obj.frustumCulled = false;
      }

      const origMat = obj.material;
      if (!origMat) return;

      const mats = Array.isArray(origMat) ? origMat : [origMat];
      const nextMats = mats.map((src) => {
        if (!src) return src;
        if (seenSourceMats.has(src)) return seenSourceMats.get(src);

        // Build MeshPhysicalMaterial preserving original glTF textures
        const phys = new THREE.MeshPhysicalMaterial({
          name: (src.name || 'Ch03_Body') + '_WhiteLeggings',
          color: src.color ? src.color.clone() : new THREE.Color('#ffffff'),
          map: src.map || null,
          normalMap: src.normalMap || null,
          normalScale: src.normalScale ? src.normalScale.clone() : new THREE.Vector2(1, 1),
          roughnessMap: src.roughnessMap || null,
          // Fix Mixamo GLB over-metallic export (was metallicFactor=0.5 with MR.B=1.0)
          metalness: 0.04,
          roughness: 0.78,
          side: src.side !== undefined ? src.side : THREE.DoubleSide,
          transparent: !!src.transparent,
          alphaTest: src.alphaTest || 0,
          // Authentic athletic fabric sheen (Charlie sheen in Three.js r173)
          sheen: 0.42,
          sheenRoughness: 0.58,
          sheenColor: new THREE.Color('#e8eef7'),
          envMapIntensity: 0.92,
        });

        phys.customProgramCacheKey = () => 'mov2rig_white_leggings_v2';

        phys.onBeforeCompile = (shader) => {
          shader.uniforms.uLeggingsColor = { value: new THREE.Color('#f8fafc') };
          shader.uniforms.uWaistbandColor = { value: new THREE.Color('#e2e8f0') };
          shader.uniforms.uSeamColor = { value: new THREE.Color('#cbd5e1') };
          shader.uniforms.uTopColor = { value: new THREE.Color('#232b38') };

          // 1. Vertex shader: capture REST/BIND-POSE position & normal BEFORE skinning
          //    so leggings & top masks stay locked accurately through every animation pose.
          shader.vertexShader = shader.vertexShader
            .replace(
              '#include <common>',
              /* glsl */ `
              #include <common>
              varying vec3 vBindPos;
              varying vec3 vBindNormal;
              `
            )
            .replace(
              '#include <begin_vertex>',
              /* glsl */ `
              #include <begin_vertex>
              vBindPos = position;
              vBindNormal = normal;
              `
            );

          // 2. Fragment shader: region masks, white leggings weave/waistband/seams,
          //    athleisure charcoal-navy top, matte-satin roughness & metalness fix.
          shader.fragmentShader = shader.fragmentShader
            .replace(
              '#include <common>',
              /* glsl */ `
              #include <common>
              varying vec3 vBindPos;
              varying vec3 vBindNormal;
              uniform vec3 uLeggingsColor;
              uniform vec3 uWaistbandColor;
              uniform vec3 uSeamColor;
              uniform vec3 uTopColor;

              float mov2rigLeggingsMask(vec3 p) {
                float yLow  = smoothstep(0.228, 0.258, p.y);
                float yHigh = 1.0 - smoothstep(1.012, 1.038, p.y);
                float xBody = 1.0 - smoothstep(0.225, 0.275, abs(p.x));
                return clamp(yLow * yHigh * xBody, 0.0, 1.0);
              }

              float mov2rigWaistbandMask(vec3 p) {
                float wLow  = smoothstep(0.974, 0.984, p.y);
                float wHigh = 1.0 - smoothstep(1.028, 1.038, p.y);
                float xBody = 1.0 - smoothstep(0.20, 0.24, abs(p.x));
                return clamp(wLow * wHigh * xBody, 0.0, 1.0);
              }

              float mov2rigTopMask(vec3 p, vec3 baseLin) {
                float yLow  = smoothstep(1.092, 1.116, p.y);
                float yHigh = 1.0 - smoothstep(1.318, 1.348, p.y);
                // Strictly exclude arms/hands (T-pose extends along +/-X)
                float xTorso = 1.0 - smoothstep(0.145, 0.205, abs(p.x));
                // Protect warm skin tones (midriff, neck, chest)
                vec3 srgb = pow(max(baseLin, vec3(0.0)), vec3(1.0 / 2.2));
                float warmBias = (srgb.r - srgb.b) - 0.14;
                float isSkin = smoothstep(0.05, 0.22, warmBias) * step(srgb.g * 1.08, srgb.r);
                return clamp(yLow * yHigh * xTorso * (1.0 - isSkin), 0.0, 1.0);
              }
              `
            )
            .replace(
              '#include <map_fragment>',
              /* glsl */ `
              #include <map_fragment>
              vec3 m2rOrigLin = diffuseColor.rgb;
              float m2rLum = dot(m2rOrigLin, vec3(0.2126, 0.7152, 0.0722));
              float m2rLegMask = mov2rigLeggingsMask(vBindPos);
              float m2rBandMask = mov2rigWaistbandMask(vBindPos);
              float m2rTopMask = mov2rigTopMask(vBindPos, m2rOrigLin);

              // --- White Leggings (#f8fafc) ---
              // Crisp matte-satin pure white with enhanced sculptural fold contrast
              float foldDetail = clamp(0.80 + (m2rLum - 0.48) * 0.34, 0.70, 1.06);
              // Fine athletic knit micro-weave pattern (subtle, moire-safe)
              float weaveH = sin(vBindPos.y * 420.0);
              float weaveV = sin((vBindPos.x + vBindPos.z) * 320.0);
              float microWeave = 1.0 + (weaveH * weaveV) * 0.012;

              vec3 legCol = uLeggingsColor * foldDetail * microWeave;

              // Subtle ribbed high-waisted athletic waistband
              float rib = 0.985 + 0.015 * sin(vBindPos.y * 620.0);
              vec3 bandCol = uWaistbandColor * foldDetail * rib;
              legCol = mix(legCol, bandCol, m2rBandMask * 0.92);

              // Hairline waistband seams & ankle hem stitch
              float seamTop   = 1.0 - smoothstep(0.002, 0.007, abs(vBindPos.y - 1.028));
              float seamWaist = 1.0 - smoothstep(0.002, 0.006, abs(vBindPos.y - 0.978));
              float seamAnkle = 1.0 - smoothstep(0.002, 0.007, abs(vBindPos.y - 0.256));
              // Subtle athletic side seam along outer legs
              float sideZ = 1.0 - smoothstep(0.003, 0.011, abs(vBindPos.z));
              float sideX = smoothstep(0.068, 0.095, abs(vBindPos.x));
              float sideSeam = sideZ * sideX * (1.0 - smoothstep(0.96, 1.00, vBindPos.y));
              float seamAmt = clamp(max(max(seamTop, seamWaist), max(seamAnkle, sideSeam * 0.45)), 0.0, 1.0);
              legCol = mix(legCol, uSeamColor * foldDetail, seamAmt * 0.55);

              // Delicate matte-satin Fresnel sheen lift on leggings silhouette
              #ifndef FLAT_SHADED
              vec3 m2rView = normalize(vViewPosition);
              float m2rFresnel = pow(1.0 - clamp(abs(dot(normalize(vNormal), m2rView)), 0.0, 1.0), 2.6);
              legCol += vec3(0.045, 0.050, 0.058) * m2rFresnel;
              #endif

              diffuseColor.rgb = mix(diffuseColor.rgb, legCol, m2rLegMask);

              // --- Athleisure Charcoal / Deep Navy Top (#232b38) ---
              float topShade = clamp(0.76 + m2rLum * 1.15, 0.62, 1.28);
              float topWeave = 1.0 + sin(vBindPos.y * 360.0) * sin(vBindPos.x * 280.0) * 0.015;
              vec3 topCol = uTopColor * topShade * topWeave;
              diffuseColor.rgb = mix(diffuseColor.rgb, topCol, m2rTopMask);
              `
            )
            .replace(
              '#include <roughnessmap_fragment>',
              /* glsl */ `
              #include <roughnessmap_fragment>
              // Keep skin/hair/shoes naturally balanced (avoid plastic wet look)
              roughnessFactor = clamp(roughnessFactor, 0.34, 0.88);
              // Matte-satin leggings: 0.50 on main knit, 0.62 on ribbed waistband
              float legTargetR = mix(0.50, 0.62, m2rBandMask);
              roughnessFactor = mix(roughnessFactor, legTargetR, m2rLegMask);
              // Matte athletic jersey top
              roughnessFactor = mix(roughnessFactor, 0.72, m2rTopMask);
              `
            )
            .replace(
              '#include <metalnessmap_fragment>',
              /* glsl */ `
              #include <metalnessmap_fragment>
              // Guarantee fabric & skin stay dielectric (non-metallic)
              metalnessFactor = clamp(metalnessFactor * 0.12, 0.0, 0.08);
              metalnessFactor = mix(metalnessFactor, 0.02, m2rLegMask);
              `
            );
        };

        phys.needsUpdate = true;
        seenSourceMats.set(src, phys);
        upgradedMaterials.push(phys);
        return phys;
      });

      obj.material = Array.isArray(origMat) ? nextMats : nextMats[0];
    });

    return upgradedMaterials;
  }

  root.LookdevModule = {
    setupStudioScene,
    applyWhiteLeggingsLook,
  };
})(typeof window !== 'undefined' ? window : globalThis);
