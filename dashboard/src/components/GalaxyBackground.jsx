import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";

/* Theme-aware warm palettes for the decorative galaxy. */
const PALETTES = {
  light: {
    core: ["#9A6238", "#B0764A", "#8A5632", "#C48D5F", "#A96F42"],
    arms: ["#A96C45", "#B87D5E", "#A96A78", "#8E6C92", "#BE8E4E", "#86749A", "#C08B58"],
    field: ["#7E6A59", "#8F6F56", "#A97549", "#867295", "#B08860", "#6F5D4F", "#97806E"],
    nebula: ["#F0BE90", "#E6A99F", "#CDB0D6", "#F5D6AC"],
    glow: "#E0A878",
    glowOpacity: 0.5,
    nebulaOpacity: 0.34,
    opacity: 1,
    twinkle: 0.55,
    flare: 0,
    blending: THREE.NormalBlending,
  },
  dark: {
    core: ["#FFF4DF", "#FFE3BD", "#F7CE9C", "#FFEFD2", "#F2BF86"],
    arms: ["#FFE7C4", "#F5C594", "#EFA98A", "#D8A0C4", "#C6B0E0", "#FFD9A8", "#F0B796"],
    field: ["#FFF6E8", "#F3D5B3", "#E7B488", "#D9B9D6", "#C9D2EA", "#FFEBD1", "#E9C9A6"],
    nebula: ["#D98A55", "#B5657F", "#7C6BB0", "#E0A868"],
    glow: "#F5BC82",
    glowOpacity: 0.62,
    nebulaOpacity: 0.3,
    opacity: 1,
    twinkle: 1,
    flare: 1,
    blending: THREE.AdditiveBlending,
  },
};

function prefersReducedMotion() {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

function hasWebGL() {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

function mulberry32(seed) {
  let value = seed >>> 0;
  return () => {
    value = (value + 0x6d2b79f5) >>> 0;
    let t = value;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* Approximate unit gaussian (std ~0.5) from a uniform generator. */
function gaussian(rand) {
  return (rand() + rand() + rand() + rand() - 2) * 0.87;
}

function createPointCloud({
  positions,
  colors,
  sizes,
  phases,
  speeds,
  brights,
  flares,
}) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
  geometry.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
  geometry.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  geometry.setAttribute("aSpeed", new THREE.BufferAttribute(speeds, 1));
  geometry.setAttribute("aBright", new THREE.BufferAttribute(brights, 1));
  geometry.setAttribute("aFlare", new THREE.BufferAttribute(flares, 1));
  geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 120);
  return geometry;
}

function allocBuffers(count) {
  return {
    count,
    positions: new Float32Array(count * 3),
    colors: new Float32Array(count * 3),
    sizes: new Float32Array(count),
    phases: new Float32Array(count),
    speeds: new Float32Array(count),
    brights: new Float32Array(count),
    flares: new Float32Array(count),
  };
}

function writePoint(rand, buffers, index, x, y, z, color, size, bright, flare) {
  const i3 = index * 3;
  buffers.positions[i3] = x;
  buffers.positions[i3 + 1] = y;
  buffers.positions[i3 + 2] = z;
  buffers.colors[i3] = color.r;
  buffers.colors[i3 + 1] = color.g;
  buffers.colors[i3 + 2] = color.b;
  buffers.sizes[index] = size;
  buffers.phases[index] = rand() * Math.PI * 2;
  buffers.speeds[index] = 0.5 + rand() * 1.8;
  buffers.brights[index] = bright;
  buffers.flares[index] = flare;
}

/* Spiral galaxy: dense warm bulge, three trailing arms, soft halo dust. */
function buildGalaxy(palette) {
  const rand = mulberry32(20261220);
  const bulgeCount = 900;
  const armCount = 3100;
  const haloCount = 550;
  const buffers = allocBuffers(bulgeCount + armCount + haloCount);

  const coreColors = palette.core.map((hex) => new THREE.Color(hex));
  const armColors = palette.arms.map((hex) => new THREE.Color(hex));
  let index = 0;

  // Bulge
  for (let k = 0; k < bulgeCount; k += 1) {
    const r = Math.pow(rand(), 1.75) * 2.7;
    const theta = rand() * Math.PI * 2;
    const x = Math.cos(theta) * r;
    const z = Math.sin(theta) * r;
    const y = gaussian(rand) * 0.55 * (1 - r / 4);
    const color = coreColors[Math.floor(rand() * coreColors.length)];
    const size = (1.5 + rand() * 2.4) * (1 - Math.min(0.45, r / 7));
    const bright = 0.86 + (1 - Math.min(1, r / 3)) * 0.14;
    writePoint(rand, buffers, index, x, y, z, color, size, bright, 0);
    index += 1;
  }

  // Spiral arms
  for (let k = 0; k < armCount; k += 1) {
    const radius = 1.1 + Math.pow(rand(), 0.72) * 8.6;
    const arm = Math.floor(rand() * 3) * ((Math.PI * 2) / 3);
    const angle =
      arm +
      radius * 0.58 +
      gaussian(rand) * (0.34 + (1 - radius / 10) * 0.3);
    const scatter = radius * 0.05;
    const x = Math.cos(angle) * radius + gaussian(rand) * scatter;
    const z = Math.sin(angle) * radius + gaussian(rand) * scatter;
    const y = gaussian(rand) * (0.1 + radius * 0.032);

    const outer = radius / 9.7;
    const color =
      rand() < 0.28 || outer < 0.4
        ? coreColors[Math.floor(rand() * coreColors.length)]
        : armColors[Math.floor(rand() * armColors.length)];
    const size =
      (1.25 + rand() * 2.1 + (outer < 0.35 ? 0.6 : 0)) * (1 - outer * 0.14);
    const bright = 0.7 + (1 - outer) * 0.24 + rand() * 0.06;
    writePoint(rand, buffers, index, x, y, z, color, size, bright, 0);
    index += 1;
  }

  // Halo dust around the disc
  for (let k = 0; k < haloCount; k += 1) {
    const radius = 2 + Math.pow(rand(), 0.8) * 9.5;
    const angle = rand() * Math.PI * 2;
    const x = Math.cos(angle) * radius;
    const z = Math.sin(angle) * radius;
    const y = gaussian(rand) * (0.4 + radius * 0.07);
    const color = armColors[Math.floor(rand() * armColors.length)];
    const size = 1.0 + rand() * 1.5;
    const bright = 0.42 + rand() * 0.32;
    writePoint(rand, buffers, index, x, y, z, color, size, bright, 0);
    index += 1;
  }

  return buffers;
}

/* Distant starfield plus a few bright glinting stars. */
function buildField(palette) {
  const rand = mulberry32(77153);
  const fieldCount = 1700;
  const flareCount = 24;
  const buffers = allocBuffers(fieldCount + flareCount);
  const fieldColors = palette.field.map((hex) => new THREE.Color(hex));
  const coreColors = palette.core.map((hex) => new THREE.Color(hex));
  let index = 0;

  for (let k = 0; k < fieldCount; k += 1) {
    const x = (rand() - 0.5) * 78;
    const y = (rand() - 0.5) * 46;
    const z = (rand() - 0.5) * 26 - 20;
    const color = fieldColors[Math.floor(rand() * fieldColors.length)];
    const size = 1.25 + Math.pow(rand(), 2.2) * 2.4;
    const bright = 0.5 + rand() * 0.5;
    writePoint(rand, buffers, index, x, y, z, color, size, bright, 0);
    index += 1;
  }

  for (let k = 0; k < flareCount; k += 1) {
    const x = (rand() - 0.5) * 62;
    const y = (rand() - 0.5) * 36;
    const z = -18 - rand() * 12;
    const color = coreColors[Math.floor(rand() * coreColors.length)];
    const size = palette.flare ? 8 + rand() * 6 : 4 + rand() * 3;
    const bright = 0.9 + rand() * 0.1;
    writePoint(rand, buffers, index, x, y, z, color, size, bright, palette.flare);
    index += 1;
  }

  return buffers;
}

function buildGlowTexture(size) {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  const gradient = context.createRadialGradient(
    size / 2,
    size / 2,
    0,
    size / 2,
    size / 2,
    size / 2
  );
  gradient.addColorStop(0, "rgba(255,255,255,1)");
  gradient.addColorStop(0.16, "rgba(255,255,255,0.72)");
  gradient.addColorStop(0.36, "rgba(255,255,255,0.32)");
  gradient.addColorStop(0.64, "rgba(255,255,255,0.09)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  context.fillStyle = gradient;
  context.fillRect(0, 0, size, size);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

const starVertexShader = `
  attribute float aSize;
  attribute float aPhase;
  attribute float aSpeed;
  attribute float aBright;
  attribute float aFlare;
  attribute vec3 aColor;
  uniform float uTime;
  uniform float uPixelRatio;
  uniform float uTwinkle;
  uniform float uScale;
  varying vec3 vColor;
  varying float vTwinkle;
  varying float vFlare;
  void main() {
    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    float wave = 0.5 + 0.5 * sin(uTime * aSpeed * uTwinkle + aPhase);
    float twinkle = aBright * (0.74 + 0.26 * wave);
    gl_PointSize = aSize * uPixelRatio * (0.9 + 0.18 * wave) * (uScale / max(1.0, -mvPosition.z));
    gl_Position = projectionMatrix * mvPosition;
    vColor = aColor;
    vTwinkle = twinkle;
    vFlare = aFlare;
  }
`;

const starFragmentShader = `
  uniform float uOpacity;
  varying vec3 vColor;
  varying float vTwinkle;
  varying float vFlare;
  void main() {
    vec2 p = gl_PointCoord - vec2(0.5);
    float d = length(p);
    if (d > 0.5) discard;
    float halo = smoothstep(0.5, 0.0, d);
    halo *= halo;
    float core = smoothstep(0.14, 0.0, d);
    float glint = vFlare * (
      exp(-abs(p.x) * 52.0) * exp(-abs(p.y) * 7.0) +
      exp(-abs(p.y) * 52.0) * exp(-abs(p.x) * 7.0)
    );
    float alpha = (halo * 0.68 + core * 0.92 + glint * 0.6) * vTwinkle * uOpacity;
    if (alpha < 0.004) discard;
    gl_FragColor = vec4(vColor, clamp(alpha, 0.0, 1.0));
  }
`;

function Scene({ theme }) {
  const palette = PALETTES[theme] || PALETTES.light;
  const { viewport, gl } = useThree();
  const rootRef = useRef(null);
  const galaxySpinRef = useRef(null);
  const fieldSpinRef = useRef(null);
  const galaxyMatRef = useRef(null);
  const fieldMatRef = useRef(null);
  const reducedMotion = useMemo(() => prefersReducedMotion(), []);
  const nebulaTexture = useMemo(() => buildGlowTexture(256), []);
  const coreTexture = useMemo(() => buildGlowTexture(512), []);

  const galaxyGeometry = useMemo(
    () => createPointCloud(buildGalaxy(palette)),
    [palette]
  );
  const fieldGeometry = useMemo(
    () => createPointCloud(buildField(palette)),
    [palette]
  );

  const uniforms = useMemo(
    () => ({
      uTime: { value: 0 },
      uPixelRatio: { value: 1 },
      uScale: { value: 46 },
      uTwinkle: { value: reducedMotion ? 0.25 : palette.twinkle },
      uOpacity: { value: palette.opacity },
    }),
    [palette, reducedMotion]
  );

  useEffect(() => () => galaxyGeometry.dispose(), [galaxyGeometry]);
  useEffect(() => () => fieldGeometry.dispose(), [fieldGeometry]);
  useEffect(
    () => () => {
      nebulaTexture.dispose();
      coreTexture.dispose();
    },
    [nebulaTexture, coreTexture]
  );

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const t = state.clock.elapsedTime * (reducedMotion ? 0.25 : 1);
    const pixelRatio = gl.getPixelRatio();
    if (galaxyMatRef.current) {
      galaxyMatRef.current.uniforms.uTime.value = t;
      galaxyMatRef.current.uniforms.uPixelRatio.value = pixelRatio;
    }
    if (fieldMatRef.current) {
      fieldMatRef.current.uniforms.uTime.value = t;
      fieldMatRef.current.uniforms.uPixelRatio.value = pixelRatio;
    }

    if (galaxySpinRef.current && !reducedMotion) {
      galaxySpinRef.current.rotation.y = t * 0.055;
    }
    if (fieldSpinRef.current && !reducedMotion) {
      fieldSpinRef.current.rotation.y = -t * 0.004;
    }
    if (rootRef.current) {
      const pointerX = reducedMotion ? 0 : state.pointer.x;
      const pointerY = reducedMotion ? 0 : state.pointer.y;
      const ease = 1 - Math.pow(0.0015, dt);
      rootRef.current.position.x +=
        (pointerX * 0.9 - rootRef.current.position.x) * ease;
      rootRef.current.position.y +=
        (pointerY * 0.5 - rootRef.current.position.y) * ease;
      rootRef.current.rotation.y +=
        (pointerX * 0.05 - rootRef.current.rotation.y) * ease;
      rootRef.current.rotation.x +=
        (-pointerY * 0.035 - rootRef.current.rotation.x) * ease;
    }
  });

  const galaxyX = viewport.width * 0.23;
  const galaxyY = viewport.height * 0.06;
  const galaxyScale = Math.min(1.24, Math.max(0.62, viewport.width / 27));

  const nebulaClouds = [
    { position: [-3.5, 2.2, -6], scale: [24, 17, 1], color: 0 },
    { position: [3.8, -1.8, -7], scale: [27, 19, 1], color: 1 },
    { position: [0.6, 4.6, -8], scale: [20, 15, 1], color: 2 },
    { position: [-6.2, -3.2, -9], scale: [22, 16, 1], color: 3 },
  ];

  return (
    <group ref={rootRef}>
      <group position={[galaxyX, galaxyY, -4]} scale={galaxyScale}>
        {nebulaClouds.map((cloud, index) => (
          <sprite key={index} position={cloud.position} scale={cloud.scale}>
            <spriteMaterial
              map={nebulaTexture}
              color={palette.nebula[cloud.color % palette.nebula.length]}
              transparent
              opacity={palette.nebulaOpacity}
              depthWrite={false}
              blending={palette.blending}
            />
          </sprite>
        ))}

        <group rotation={[-0.56, 0, 0.34]}>
          <group ref={galaxySpinRef}>
            <sprite scale={[12.5, 7.8, 1]}>
              <spriteMaterial
                map={coreTexture}
                color={palette.glow}
                transparent
                opacity={palette.glowOpacity}
                depthWrite={false}
                blending={palette.blending}
              />
            </sprite>
            <points geometry={galaxyGeometry} frustumCulled={false}>
              <shaderMaterial
                ref={galaxyMatRef}
                vertexShader={starVertexShader}
                fragmentShader={starFragmentShader}
                uniforms={uniforms}
                transparent
                depthWrite={false}
                depthTest={false}
                blending={palette.blending}
              />
            </points>
          </group>
        </group>
      </group>

      <group ref={fieldSpinRef}>
        <points geometry={fieldGeometry} frustumCulled={false}>
          <shaderMaterial
            ref={fieldMatRef}
            vertexShader={starVertexShader}
            fragmentShader={starFragmentShader}
            uniforms={uniforms}
            transparent
            depthWrite={false}
            depthTest={false}
            blending={palette.blending}
          />
        </points>
      </group>
    </group>
  );
}

export default function GalaxyBackground({ theme = "light" }) {
  const [webgl] = useState(() => hasWebGL());
  const reducedMotion = useMemo(() => prefersReducedMotion(), []);

  return (
    <div className="galaxy-background" aria-hidden="true">
      {webgl && (
        <Canvas
          dpr={[1, 1.6]}
          camera={{ position: [0, 0, 24], fov: 50, near: 0.1, far: 200 }}
          gl={{ antialias: false, alpha: true, powerPreference: "low-power" }}
          style={{ pointerEvents: "none" }}
        >
          <Scene key={theme} theme={theme} />
        </Canvas>
      )}
      {!reducedMotion && (
        <>
          <span className="galaxy-shooting-star star-one" />
          <span className="galaxy-shooting-star star-two" />
        </>
      )}
    </div>
  );
}
