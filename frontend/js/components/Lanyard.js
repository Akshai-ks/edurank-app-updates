/**
 * React Bits Lanyard — EduRank Portrait 3D Student ID Card (Three.js).
 * Exact React Bits Three.js physics, woven strap, metallic clamp & ring,
 * studio PMREM lighting, beveled card with slot hole, drag/throw & click-to-flip,
 * ResizeObserver responsiveness, full resource disposal, and static fallback.
 */

import { escapeHtml } from "../ui.js";

const THREE_LOCAL = "../vendor/three.module.js";
const THREE_CDN = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

const CARD_SIZES = {
  portrait: [1.6, 2.25],
  landscape: [2.25, 1.6],
};
const ANCHORS = { left: 0.27, center: 0.5, right: 0.73 };
const THICKNESS = 0.018;
const BEVEL = 0.007;
const JOINTS = 4;
const NODE_WEIGHT = 1 / 0.05;
const MAX_STEP = 1 / 960;
const ITERATIONS = 2;
const SAMPLES = typeof window !== "undefined" && window.innerWidth <= 768 ? 48 : 64;
const FOV = 24;
const STRAP_WIDTH = 0.36;
const RING_RADIUS = 0.095;
const RING_TUBE = 0.0135;
const EYELET_RADIUS = 0.036;
const CLAMP_BODY = 0.15;
const FACE_WIDTH = typeof window !== "undefined" && window.innerWidth <= 768 ? 1024 : 1280;

const FINISHES = {
  glossy: { roughness: 0.58, metalness: 0, clearcoat: 0.12, clearcoatRoughness: 0.18, foil: 0, anisotropy: 0 },
  matte: { roughness: 0.85, metalness: 0, clearcoat: 0, clearcoatRoughness: 0.6, foil: 0, anisotropy: 0 },
  holographic: { roughness: 0.3, metalness: 0, clearcoat: 0.6, clearcoatRoughness: 0.08, foil: 1, anisotropy: 0 },
  metallic: { roughness: 0.36, metalness: 0.75, clearcoat: 0.4, clearcoatRoughness: 0.18, foil: 0, anisotropy: 0.7 },
};

const BAND_COLUMNS = [0, 0.07, 0.93, 1];
const BAND_BEND = [-0.95, -0.28, 0.28, 0.95];
const FLIP_SPIN = 9;

const FOIL_VERTEX_HEAD = `
varying vec2 vFoilUv;
varying vec3 vFoilX;
varying vec3 vFoilY;
`;

const FOIL_VERTEX_BODY = `
vFoilUv = uv;
vFoilX = normalize((modelViewMatrix * vec4(1.0, 0.0, 0.0, 0.0)).xyz);
vFoilY = normalize((modelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
`;

const FOIL_FRAGMENT_HEAD = `
uniform float foilStrength;
uniform float foilAspect;
uniform vec3 foilKey;
uniform vec3 foilFill;
uniform vec3 foilTop;
varying vec2 vFoilUv;
varying vec3 vFoilX;
varying vec3 vFoilY;

float foilHash(vec2 p) {
  p = fract(p * vec2(234.34, 435.345));
  p += dot(p, p + 34.23);
  return fract(p.x * p.y);
}

float foilBump(float t, float center, float width) {
  float x = (t - center) / width;
  return max(0.0, 1.0 - x * x);
}

vec3 foilSpectrum(float t) {
  return vec3(
    foilBump(t, 0.82, 0.32) + 0.4 * foilBump(t, 0.02, 0.12),
    foilBump(t, 0.5, 0.26),
    foilBump(t, 0.18, 0.24)
  );
}

vec3 foilGrating(float u, float spacing) {
  vec3 color = vec3(0.0);
  for (int m = 1; m <= 2; m++) {
    float order = float(m);
    float t = (spacing * abs(u) / order - 0.38) / 0.32;
    color += foilSpectrum(t) / order;
  }
  return color;
}

vec3 foilShard(vec2 p) {
  vec2 base = floor(p);
  float best = 9.0;
  float edge = 9.0;
  vec2 id = base;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 cell = base + vec2(float(i), float(j));
      vec2 site = cell + vec2(foilHash(cell), foilHash(cell + 7.31)) * 0.9 + 0.05;
      float d = length(site - p);
      if (d < best) {
        edge = best;
        best = d;
        id = cell;
      } else if (d < edge) {
        edge = d;
      }
    }
  }
  return vec3(foilHash(id + 3.17), foilHash(id + 11.73), edge - best);
}
`;

const FOIL_FRAGMENT_BODY = `
if (foilStrength > 0.0) {
  vec3 foilView = normalize(vViewPosition);
  vec3 foilNormal = normalize(normal);
  vec2 foilP = vec2(vFoilUv.x, vFoilUv.y * foilAspect);
  vec3 shard = foilShard(foilP * 26.0);
  vec2 ray = foilP - vec2(-1.6, 2.6 * foilAspect);
  float angle = atan(ray.y, ray.x) + (shard.x - 0.5) * 0.16;
  vec3 grating = normalize(vFoilX * cos(angle) + vFoilY * sin(angle));
  float spacing = 1.7 * (0.95 + shard.y * 0.1);
  vec3 rainbow = foilGrating(dot(foilKey + foilView, grating), spacing);
  rainbow += 0.6 * foilGrating(dot(foilTop + foilView, grating), spacing);
  rainbow *= 0.8 + 0.2 * smoothstep(0.0, 0.04, shard.z);
  rainbow = max(rainbow - 0.35 * min(rainbow.r, min(rainbow.g, rainbow.b)), 0.0);
  vec2 grid = foilP * 64.0;
  vec2 cell = floor(grid);
  vec2 jitter = vec2(foilHash(cell + 1.7), foilHash(cell + 9.2));
  float flake = smoothstep(0.32, 0.06, length(fract(grid) - jitter * 0.6 - 0.2)) * step(0.45, foilHash(cell + 4.4));
  vec3 facet = normalize(foilNormal + (vFoilX * (jitter.x - 0.5) + vFoilY * (jitter.y - 0.5)) * 0.8);
  float glint = pow(max(dot(reflect(-foilKey, facet), foilView), 0.0), 28.0);
  glint += 0.7 * pow(max(dot(reflect(-foilTop, facet), foilView), 0.0), 28.0);
  float fine = 1.0 - smoothstep(0.35, 0.9, max(fwidth(grid.x), fwidth(grid.y)));
  vec3 sparkle = flake * glint * fine * (vec3(0.7) + foilGrating(dot(foilKey + foilView, grating) + jitter.x * 0.4, spacing));
  float ink = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));
  float foil = foilStrength * (0.08 + 0.92 * smoothstep(0.04, 0.7, ink));
  float facing = clamp(dot(foilNormal, foilView), 0.0, 1.0);
  float tint = clamp(dot(rainbow, vec3(0.4)), 0.0, 1.0);
  outgoingLight = outgoingLight * (1.0 - foil * (0.3 + 0.32 * tint)) + (rainbow * 0.62 * (0.4 + 0.6 * facing) + sparkle * 1.6) * foil;
}
`;

const METALS = {
  silver: { color: "#d9dce2", roughness: 0.16 },
  gold: { color: "#e4b965", roughness: 0.2 },
  graphite: { color: "#4d4f55", roughness: 0.28 },
};

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const mix = (a, b, t) => a + (b - a) * t;

function hasWebGL() {
  try {
    const c = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
      (c.getContext("webgl2") || c.getContext("webgl") || c.getContext("experimental-webgl"))
    );
  } catch {
    return false;
  }
}

function getInitials(name) {
  const parts = String(name || "ST").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "ST";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

const parseColor = (value, fallback) => {
  try {
    const ctx = document.createElement("canvas").getContext("2d");
    if (!ctx) return fallback;
    ctx.fillStyle = "#000000";
    ctx.fillStyle = value;
    const resolved = ctx.fillStyle;
    if (resolved.startsWith("#")) {
      const n = parseInt(resolved.slice(1), 16);
      return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
    }
    const parts = resolved.match(/[\d.]+/g);
    if (!parts || parts.length < 3) return fallback;
    return [Number(parts[0]) / 255, Number(parts[1]) / 255, Number(parts[2]) / 255];
  } catch {
    return fallback;
  }
};

const luminance = (rgb) => 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
const toCss = (rgb, alpha = 1) =>
  `rgba(${Math.round(rgb[0] * 255)}, ${Math.round(rgb[1] * 255)}, ${Math.round(rgb[2] * 255)}, ${alpha})`;

const seeded = (start) => {
  let state = start >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const traceRoundedRect = (path, x, y, width, height, radius) => {
  const r = Math.max(0, Math.min(radius, width / 2, height / 2));
  const k = r * 0.4477;
  path.moveTo(x + r, y);
  path.lineTo(x + width - r, y);
  path.bezierCurveTo(x + width - k, y, x + width, y + k, x + width, y + r);
  path.lineTo(x + width, y + height - r);
  path.bezierCurveTo(x + width, y + height - k, x + width - k, y + height, x + width - r, y + height);
  path.lineTo(x + r, y + height);
  path.bezierCurveTo(x + k, y + height, x, y + height - k, x, y + height - r);
  path.lineTo(x, y + r);
  path.bezierCurveTo(x, y + k, x + k, y, x + r, y);
};

function drawCanvasRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  if (typeof ctx.roundRect === "function") {
    ctx.roundRect(x, y, w, h, r);
  } else {
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }
}

const loadImage = (cache, url, { bypassCorsCache = false } = {}) => {
  if (!url) return Promise.resolve(null);
  const fetchUrl =
    bypassCorsCache && /^https?:\/\//i.test(url)
      ? `${url}${url.includes("?") ? "&" : "?"}cb=${Date.now()}`
      : url;
  const cached = cache.get(url);
  if (cached) return cached;
  const promise = new Promise((resolve) => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.decoding = "async";
    image.onload = () => resolve(image);
    image.onerror = () => resolve(null);
    image.src = fetchUrl;
  });
  cache.set(url, promise);
  return promise;
};

function paintStudentCardFace(canvas, student, side = "front", assets = {}) {
  const W = canvas.width;
  const H = canvas.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const S = W / 1024;
  ctx.save();
  ctx.scale(S, S);
  const VW = 1024;
  const VH = Math.round(H / S);

  const schoolShort = student.school_short_name || "VIVEKODAYAM BHSS";
  const schoolFull = student.school_name || "Vivekodayam Boys Higher Secondary School";
  const schoolLocation = student.school_location || "Thrissur, Kerala, India";
  const fullName = String(student.full_name || "Student").trim();
  const className = String(student.school_class || "—");
  const divisionName = String(student.division || "—");
  const regNo = String(student.register_number || "—");
  const academicYear = String(student.academic_year || "—");

  // Soft White card base (no outer rectangular border)
  ctx.fillStyle = "#F3F6FA";
  ctx.fillRect(0, 0, VW, VH);

  if (side === "front") {
    // TOP: Royal Blue + Silver 135deg gradient header
    const headerGrad = ctx.createLinearGradient(0, 0, VW, 286);
    headerGrad.addColorStop(0, "#102C54");
    headerGrad.addColorStop(0.55, "#245B91");
    headerGrad.addColorStop(1, "#BFC9D5");
    ctx.fillStyle = headerGrad;
    ctx.fillRect(0, 0, VW, 280);

    // Subtle silver accent line
    ctx.fillStyle = "#BFC9D5";
    ctx.fillRect(0, 280, VW, 6);

    if (assets.logoImg) {
      ctx.save();
      drawCanvasRoundedRect(ctx, VW / 2 - 48, 86, 96, 96, 20);
      ctx.fillStyle = "#FFFFFF";
      ctx.fill();
      ctx.clip();
      ctx.drawImage(assets.logoImg, VW / 2 - 48, 86, 96, 96);
      ctx.restore();
    } else {
      ctx.fillStyle = "#F3F6FA";
      drawCanvasRoundedRect(ctx, VW / 2 - 48, 86, 96, 96, 22);
      ctx.fill();
      ctx.fillStyle = "#102C54";
      ctx.font = "bold 40px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("VB", VW / 2, 148);
    }

    ctx.textAlign = "center";
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 40px system-ui, sans-serif";
    ctx.fillText(schoolShort, VW / 2, 226);

    ctx.fillStyle = "#E2E8F0";
    ctx.font = "700 22px system-ui, sans-serif";
    ctx.fillText("STUDENT IDENTITY CARD", VW / 2, 260);

    // CENTER: Large circular student photograph
    const photoCX = VW / 2;
    const photoCY = 445;
    const photoR = 135;

    if (assets.photoImg) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(photoCX, photoCY, photoR, 0, Math.PI * 2);
      ctx.clip();
      const imgScale = Math.max((photoR * 2) / assets.photoImg.width, (photoR * 2) / assets.photoImg.height);
      const dw = assets.photoImg.width * imgScale;
      const dh = assets.photoImg.height * imgScale;
      ctx.drawImage(assets.photoImg, photoCX - dw / 2, photoCY - dh / 2, dw, dh);
      ctx.restore();
      ctx.strokeStyle = "#BFC9D5";
      ctx.lineWidth = 9;
      ctx.beginPath();
      ctx.arc(photoCX, photoCY, photoR, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = "#FFFFFF";
      ctx.beginPath();
      ctx.arc(photoCX, photoCY, photoR, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "#BFC9D5";
      ctx.lineWidth = 8;
      ctx.beginPath();
      ctx.arc(photoCX, photoCY, photoR, 0, Math.PI * 2);
      ctx.stroke();

      ctx.textAlign = "center";
      ctx.fillStyle = "#102C54";
      ctx.font = "bold 88px system-ui, sans-serif";
      ctx.fillText(getInitials(fullName), photoCX, photoCY + 30);
    }

    // Student full name
    let nameFontSize = 66;
    ctx.font = `800 ${nameFontSize}px system-ui, sans-serif`;
    while (ctx.measureText(fullName).width > VW - 96 && nameFontSize > 40) {
      nameFontSize -= 2;
      ctx.font = `800 ${nameFontSize}px system-ui, sans-serif`;
    }
    ctx.fillStyle = "#102C54";
    ctx.fillText(fullName, VW / 2, 654);

    // Class & division pill with Royal Blue gradient
    const pillGrad = ctx.createLinearGradient(VW / 2 - 270, 686, VW / 2 + 270, 760);
    pillGrad.addColorStop(0, "#102C54");
    pillGrad.addColorStop(1, "#245B91");
    ctx.fillStyle = pillGrad;
    drawCanvasRoundedRect(ctx, VW / 2 - 270, 686, 540, 74, 37);
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 38px system-ui, sans-serif";
    ctx.fillText(`Class ${className}  •  Division ${divisionName}`, VW / 2, 736);

    // LOWER SECTION: Large, high-contrast light silver info card
    ctx.fillStyle = "#E9EFF6";
    drawCanvasRoundedRect(ctx, 56, 792, VW - 112, 540, 32);
    ctx.fill();

    const rows = [
      ["Register No.", regNo],
      ["Class", className],
      ["Division", divisionName],
      ["Academic Year", academicYear],
    ];
    rows.forEach(([label, val], idx) => {
      const y = 892 + idx * 124;
      ctx.textAlign = "left";
      ctx.fillStyle = "#245B91";
      ctx.font = "700 38px system-ui, sans-serif";
      ctx.fillText(label, 100, y);

      const valStr = String(val);
      let valSize = 44;
      ctx.font = `800 ${valSize}px system-ui, sans-serif`;
      while (ctx.measureText(valStr).width > VW / 2 - 90 && valSize > 28) {
        valSize -= 2;
        ctx.font = `800 ${valSize}px system-ui, sans-serif`;
      }
      ctx.textAlign = "right";
      ctx.fillStyle = "#102C54";
      ctx.fillText(valStr, VW - 100, y);

      if (idx < rows.length - 1) {
        ctx.strokeStyle = "#BFC9D5";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(100, y + 40);
        ctx.lineTo(VW - 100, y + 40);
        ctx.stroke();
      }
    });

    ctx.textAlign = "center";
    ctx.fillStyle = "#245B91";
    ctx.font = "700 26px system-ui, sans-serif";
    ctx.fillText("DRAG TO SWING  •  TAP TO FLIP", VW / 2, 1392);
  } else {
    // BACK FACE: Royal Blue + Silver header
    const backGrad = ctx.createLinearGradient(0, 0, VW, 360);
    backGrad.addColorStop(0, "#102C54");
    backGrad.addColorStop(0.55, "#245B91");
    backGrad.addColorStop(1, "#BFC9D5");
    ctx.fillStyle = backGrad;
    ctx.fillRect(0, 0, VW, 360);
    ctx.fillStyle = "#BFC9D5";
    ctx.fillRect(0, 360, VW, 6);

    ctx.textAlign = "center";
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 46px system-ui, sans-serif";
    ctx.fillText(schoolShort, VW / 2, 195);

    ctx.fillStyle = "#F3F6FA";
    ctx.font = "600 30px system-ui, sans-serif";
    ctx.fillText(schoolFull.slice(0, 44), VW / 2, 255);
    ctx.fillText(schoolLocation, VW / 2, 300);

    // Back circular photo or initials badge
    const backPhotoCY = 540;
    const backPhotoR = 96;
    if (assets.photoImg) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(VW / 2, backPhotoCY, backPhotoR, 0, Math.PI * 2);
      ctx.clip();
      const imgScale = Math.max((backPhotoR * 2) / assets.photoImg.width, (backPhotoR * 2) / assets.photoImg.height);
      const dw = assets.photoImg.width * imgScale;
      const dh = assets.photoImg.height * imgScale;
      ctx.drawImage(assets.photoImg, VW / 2 - dw / 2, backPhotoCY - dh / 2, dw, dh);
      ctx.restore();
      ctx.strokeStyle = "#BFC9D5";
      ctx.lineWidth = 7;
      ctx.beginPath();
      ctx.arc(VW / 2, backPhotoCY, backPhotoR, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = "#FFFFFF";
      ctx.strokeStyle = "#BFC9D5";
      ctx.lineWidth = 7;
      ctx.beginPath();
      ctx.arc(VW / 2, backPhotoCY, backPhotoR, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#102C54";
      ctx.font = "bold 62px system-ui, sans-serif";
      ctx.fillText(getInitials(fullName), VW / 2, backPhotoCY + 22);
    }

    ctx.fillStyle = "#102C54";
    ctx.font = "700 38px system-ui, sans-serif";
    ctx.fillText("Official Student Identification", VW / 2, 740);
    ctx.fillStyle = "#245B91";
    ctx.font = "600 30px system-ui, sans-serif";
    ctx.fillText("Verified digital identity card issued", VW / 2, 796);
    ctx.fillText("via Student Portal.", VW / 2, 838);

    ctx.fillStyle = "#E9EFF6";
    drawCanvasRoundedRect(ctx, 76, 896, VW - 152, 290, 28);
    ctx.fill();

    ctx.fillStyle = "#102C54";
    ctx.font = "bold 42px system-ui, sans-serif";
    ctx.fillText(fullName, VW / 2, 976);
    ctx.font = "700 36px system-ui, sans-serif";
    ctx.fillStyle = "#245B91";
    ctx.fillText(`Class ${className}  •  Division ${divisionName}`, VW / 2, 1048);
    ctx.fillStyle = "#102C54";
    ctx.fillText(`Register No: ${regNo}  |  ${academicYear}`, VW / 2, 1120);

    ctx.fillStyle = "#245B91";
    ctx.font = "700 30px system-ui, sans-serif";
    ctx.fillText("STUDENT PORTAL", VW / 2, 1296);

    ctx.fillStyle = "#245B91";
    ctx.font = "700 26px system-ui, sans-serif";
    ctx.fillText("TAP TO RETURN TO FRONT", VW / 2, 1392);
  }
  ctx.restore();
}

const cardLayout = (orientation, cornerRadius) => {
  const [width, height] = CARD_SIZES[orientation] || CARD_SIZES.portrait;
  const radius = mix(0.03, Math.min(width, height) * 0.2, clamp(cornerRadius, 0, 1));
  const slot = { width: 0.34, height: 0.07, y: height / 2 - 0.13 };
  const ringY = height / 2 - 0.055;
  return { width, height, radius, slot, ringY, hangY: ringY + RING_RADIUS };
};

const buildCardGeometry = (THREE, layout) => {
  const { width, height, radius, slot } = layout;
  const outline = new THREE.Shape();
  traceRoundedRect(
    outline,
    -width / 2 + BEVEL,
    -height / 2 + BEVEL,
    width - BEVEL * 2,
    height - BEVEL * 2,
    Math.max(radius - BEVEL, 0.005)
  );
  const hole = new THREE.Path();
  traceRoundedRect(
    hole,
    -slot.width / 2 - BEVEL,
    slot.y - slot.height / 2 - BEVEL,
    slot.width + BEVEL * 2,
    slot.height + BEVEL * 2,
    slot.height / 2 + BEVEL
  );
  outline.holes.push(hole);
  const body = new THREE.ExtrudeGeometry(outline, {
    depth: THICKNESS,
    bevelEnabled: true,
    bevelThickness: BEVEL,
    bevelSize: BEVEL,
    bevelSegments: 5,
    curveSegments: 24,
  });
  body.translate(0, 0, -THICKNESS / 2);
  const face = new THREE.ShapeGeometry(outline, 24);
  const position = face.getAttribute("position");
  const uv = face.getAttribute("uv");
  for (let i = 0; i < position.count; i++) {
    uv.setXY(i, (position.getX(i) + width / 2) / width, (position.getY(i) + height / 2) / height);
  }
  uv.needsUpdate = true;
  return { body, face };
};

const buildClampGeometry = (THREE, width) => {
  const shape = new THREE.Shape();
  const w = width * 1.16;
  traceRoundedRect(shape, -w / 2 + 0.014, -CLAMP_BODY / 2 + 0.014, w - 0.028, CLAMP_BODY - 0.028, 0.024);
  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth: 0.02,
    bevelEnabled: true,
    bevelThickness: 0.014,
    bevelSize: 0.014,
    bevelSegments: 6,
    curveSegments: 10,
  });
  geometry.translate(0, 0, -0.01);
  return geometry;
};

const buildBandGeometry = (THREE, count) => {
  const columns = BAND_COLUMNS.length;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(count * columns * 3), 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(new Float32Array(count * columns * 3), 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(count * columns * 2), 2));
  const index = [];
  for (let i = 0; i < count - 1; i++) {
    for (let c = 0; c < columns - 1; c++) {
      const a = i * columns + c;
      index.push(a, a + columns, a + 1, a + 1, a + columns, a + columns + 1);
    }
  }
  geometry.setIndex(index);
  return geometry;
};

const buildEnvironment = (THREE, renderer) => {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0.035, 0.035, 0.04);
  const geometry = new THREE.PlaneGeometry(1, 1);
  const materials = [];
  const panel = (intensity, position, scale, rotation = 0) => {
    const material = new THREE.MeshBasicMaterial({
      color: new THREE.Color(intensity, intensity, intensity),
      side: THREE.DoubleSide,
    });
    materials.push(material);
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(...position);
    mesh.scale.set(scale[0], scale[1], 1);
    mesh.lookAt(0, 0, 0);
    mesh.rotateZ(rotation);
    scene.add(mesh);
  };
  panel(2.6, [0, 4.5, 8], [9, 4]);
  panel(6, [-5.5, 0.5, 7], [0.9, 14]);
  panel(4, [5, -0.5, 8], [0.6, 14]);
  panel(3.5, [0, -1, 9], [24, 0.35], Math.PI / 3);
  panel(2.5, [1, 2.5, 9], [24, 0.2], Math.PI / 3);
  panel(1.4, [0, 6, -6], [12, 4]);
  panel(0.5, [0, -7, 1], [16, 6]);
  panel(0.9, [8, 0, -2], [4, 10]);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const target = pmrem.fromScene(scene, 0.035);
  pmrem.dispose();
  geometry.dispose();
  materials.forEach((material) => material.dispose());
  return target;
};

const makeCanvasTexture = (THREE, canvas, anisotropy) => {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.generateMipmaps = false;
  texture.anisotropy = anisotropy;
  return texture;
};

const buildGrainTexture = (THREE) => {
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return new THREE.CanvasTexture(canvas);
  const random = seeded(7);
  const field = Float32Array.from({ length: size * size }, () => random());
  const height = (x, y) => {
    let sum = 0;
    for (let j = -1; j <= 1; j++) {
      for (let i = -1; i <= 1; i++) sum += field[((y + j + size) % size) * size + ((x + i + size) % size)];
    }
    return (sum / 9) * 1.6;
  };
  const image = ctx.createImageData(size, size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const nx = height((x - 1 + size) % size, y) - height((x + 1) % size, y);
      const ny = height(x, (y - 1 + size) % size) - height(x, (y + 1) % size);
      const length = Math.hypot(nx, ny, 1);
      const i = (y * size + x) * 4;
      image.data[i] = ((nx / length) * 0.5 + 0.5) * 255;
      image.data[i + 1] = ((ny / length) * 0.5 + 0.5) * 255;
      image.data[i + 2] = ((1 / length) * 0.5 + 0.5) * 255;
      image.data[i + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(5, 7);
  return texture;
};

const buildWeaveTexture = (THREE) => {
  const size = 128;
  const threads = 8;
  const random = seeded(19);
  const fiber = Float32Array.from({ length: size * size }, () => random());
  const profile = (f) => Math.sqrt(Math.max(0, 1 - 4 * f * f));
  const height = (x, y) => {
    const px = ((x % size) + size) % size;
    const py = ((y % size) + size) % size;
    const u = (px / size) * threads;
    const v = (py / size) * threads;
    const cu = Math.floor(u);
    const cv = Math.floor(v);
    const fu = u - cu - 0.5;
    const fv = v - cv - 0.5;
    const lift = (cu + cv) % 2 === 0;
    const warp = profile(fu) * (0.55 + 0.45 * Math.cos(fv * Math.PI * (lift ? 1 : 0.6)));
    const weft = profile(fv) * (0.55 + 0.45 * Math.cos(fu * Math.PI * (lift ? 0.6 : 1)));
    return (lift ? Math.max(warp, weft * 0.7) : Math.max(weft, warp * 0.7)) + fiber[py * size + px] * 0.08;
  };
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const nx = (height(x - 1, y) - height(x + 1, y)) * 1.6;
      const ny = (height(x, y - 1) - height(x, y + 1)) * 1.6;
      const length = Math.hypot(nx, ny, 1);
      const i = (y * size + x) * 4;
      data[i] = ((nx / length) * 0.5 + 0.5) * 255;
      data[i + 1] = ((ny / length) * 0.5 + 0.5) * 255;
      data[i + 2] = ((1 / length) * 0.5 + 0.5) * 255;
      data[i + 3] = 255;
    }
  }
  const texture = new THREE.DataTexture(data, size, size);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return texture;
};

const paintStrap = (canvas, image, color) => {
  const across = 192;
  const along = image ? Math.max(64, Math.round((image.width / image.height) * across)) : across * 2;
  canvas.width = across;
  canvas.height = along;
  const ctx = canvas.getContext("2d");
  if (!ctx) return along / across;
  ctx.fillStyle = toCss(color);
  ctx.fillRect(0, 0, across, along);
  if (image) {
    ctx.save();
    ctx.translate(across, 0);
    ctx.rotate(Math.PI / 2);
    ctx.drawImage(image, 0, 0, along, across);
    ctx.restore();
    return along / across;
  }
  const ink = luminance(color) > 0.5 ? [0, 0, 0] : [1, 1, 1];
  ctx.fillStyle = toCss(ink, 0.05);
  for (let y = 0; y < along; y += 4) ctx.fillRect(0, y, across, 1);
  ctx.fillStyle = toCss(ink, 0.2);
  for (let y = 0; y < along; y += 14) {
    ctx.fillRect(across * 0.075, y, 2, 8);
    ctx.fillRect(across * 0.925 - 2, y, 2, 8);
  }
  return along / across;
};

const createSimulation = (THREE) => {
  const vectors = () => Array.from({ length: JOINTS + 1 }, () => new THREE.Vector3());
  return {
    nodes: vectors(),
    previous: vectors(),
    velocities: vectors(),
    lengths: new Float64Array(JOINTS),
    impulses: new Float64Array(JOINTS),
    rest: 1,
    anchor: new THREE.Vector3(),
    body: {
      position: new THREE.Vector3(),
      previous: new THREE.Vector3(),
      velocity: new THREE.Vector3(),
      quaternion: new THREE.Quaternion(),
      previousQuaternion: new THREE.Quaternion(),
      angular: new THREE.Vector3(),
      mass: 1,
      inverseInertia: new THREE.Vector3(1, 1, 1),
      hang: new THREE.Vector3(),
    },
    grab: null,
    turn: 0,
    twist: 0,
    twistRaw: 0,
    calm: 0,
  };
};

function renderStaticFallback(stageEl, student, onPhotoClick) {
  const schoolShort = student.school_short_name || "VIVEKODAYAM BHSS";
  const logoSrc = escapeHtml(student.logo_url || "../assets/logo.png");
  const avatarHtml = student.photo_url
    ? `<img src="${escapeHtml(student.photo_url)}" alt="${escapeHtml(student.full_name || "Student")}" class="lanyard-static-photo" />`
    : typeof onPhotoClick === "function"
      ? `<button type="button" class="lanyard-static-add-photo" aria-label="Add Profile Photo">
           <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>
           <span>Add Photo</span>
         </button>`
      : `<div class="lanyard-static-avatar">${escapeHtml(getInitials(student.full_name))}</div>`;

  stageEl.innerHTML = `
    <div class="lanyard-static-portrait" aria-label="Student Identity Card">
      <div class="lanyard-static-topbar"></div>
      <img src="${logoSrc}" alt="${escapeHtml(schoolShort)} Logo" class="lanyard-static-logo" style="background:#fff;object-fit:contain;padding:2px;" onerror="this.outerHTML='<div class=&quot;lanyard-static-logo&quot;>VB</div>'" />
      <div class="lanyard-static-school">${escapeHtml(schoolShort)}</div>
      <div class="lanyard-static-label">STUDENT IDENTITY CARD</div>
      ${avatarHtml}
      <div class="lanyard-static-name">${escapeHtml(student.full_name || "Student")}</div>
      <div class="lanyard-static-details">
        <div><span>Class</span><strong>${escapeHtml(student.school_class || "—")}</strong></div>
        <div><span>Division</span><strong>${escapeHtml(student.division || "—")}</strong></div>
        <div><span>Register No.</span><strong>${escapeHtml(student.register_number || "—")}</strong></div>
        <div><span>Academic Year</span><strong>${escapeHtml(student.academic_year || "—")}</strong></div>
      </div>
    </div>
  `;

  if (!student.photo_url && typeof onPhotoClick === "function") {
    stageEl.querySelector(".lanyard-static-add-photo")?.addEventListener("click", onPhotoClick);
  }
}

export function mountLanyard(
  stageEl,
  student = {},
  {
    orientation = "portrait",
    finish = "glossy",
    cornerRadius = 0.3,
    size = 0.68,
    anchor = "center",
    strapLength = 0.34,
    strapImage = undefined,
    strapColor = "#102C54",
    strapWidth = 0.65,
    metal = "silver",
    gravity = 1,
    damping = 0.5,
    elasticity = 0.5,
    breeze = 0.5,
    interactive = true,
    intro = true,
    cardColor = "#F3F6FA",
    onPhotoClick = null,
  } = {}
) {
  if (!stageEl) return;

  if (typeof stageEl._lanyardCleanup === "function") {
    stageEl._lanyardCleanup();
    stageEl._lanyardCleanup = null;
  }

  renderStaticFallback(stageEl, student, onPhotoClick);

  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  if (!hasWebGL()) return;

  let alive = true;
  let cleanupFn = null;

  const loadThree = () =>
    import(THREE_LOCAL).catch(() =>
      Promise.race([
        import(THREE_CDN),
        new Promise((_, reject) => setTimeout(() => reject(new Error("Three.js CDN timeout")), 8000)),
      ])
    );

  loadThree()
    .then((THREE) => {
      if (!alive || !document.body.contains(stageEl)) return;

      const scratch = {
        a: new THREE.Vector3(),
        b: new THREE.Vector3(),
        c: new THREE.Vector3(),
        d: new THREE.Vector3(),
        e: new THREE.Vector3(),
        f: new THREE.Vector3(),
        g: new THREE.Vector3(),
        pin: new THREE.Vector3(),
        q: new THREE.Quaternion(),
        r: new THREE.Quaternion(),
      };

      const applyInverseInertia = (body, vector, out) => {
        scratch.r.copy(body.quaternion).invert();
        out.copy(vector).applyQuaternion(scratch.r);
        out.set(
          out.x * body.inverseInertia.x,
          out.y * body.inverseInertia.y,
          out.z * body.inverseInertia.z
        );
        return out.applyQuaternion(body.quaternion);
      };

      const rotateBody = (q, w) => {
        const { x: qx, y: qy, z: qz, w: qw } = q;
        q.x += 0.5 * (w.x * qw + w.y * qz - w.z * qy);
        q.y += 0.5 * (w.y * qw + w.z * qx - w.x * qz);
        q.z += 0.5 * (w.z * qw + w.x * qy - w.y * qx);
        q.w += 0.5 * (-w.x * qx - w.y * qy - w.z * qz);
        q.normalize();
      };

      const bodyWeight = (body, r, normal) => {
        const rn = scratch.c.crossVectors(r, normal);
        return 1 / body.mass + rn.dot(applyInverseInertia(body, rn, scratch.d));
      };

      const pushBody = (body, r, impulse) => {
        body.position.addScaledVector(impulse, 1 / body.mass);
        rotateBody(
          body.quaternion,
          applyInverseInertia(body, scratch.e.crossVectors(r, impulse), scratch.f)
        );
      };

      const solveSegment = (sim, i, h, phys) => {
        const { nodes, body } = sim;
        const a = nodes[i];
        const wa = i === 0 ? 0 : NODE_WEIGHT;
        const last = i === JOINTS - 1;
        const r = scratch.g;
        let b = nodes[i + 1];
        if (last) {
          r.copy(body.hang).applyQuaternion(body.quaternion);
          b = scratch.b.copy(body.position).add(r);
        }
        const delta = scratch.a.subVectors(b, a);
        const length = delta.length();
        const stretch = length - sim.rest;
        if (stretch <= 0 || length < 1e-9) return;
        const normal = delta.divideScalar(length);
        const wb = last ? bodyWeight(body, r, normal) : NODE_WEIGHT;
        const rate = (length - sim.lengths[i]) / h;
        const tension =
          phys.hold * Math.tanh((phys.stiffness * stretch) / phys.hold) +
          phys.spring * stretch +
          phys.bandDamping * Math.max(0, rate);
        const room = tension * h * h - sim.impulses[i];
        if (room <= 0) return;
        const lambda = Math.min(stretch / (wa + wb), room);
        sim.impulses[i] += lambda;
        if (wa) a.addScaledVector(normal, lambda * wa);
        if (last) pushBody(body, r, normal.multiplyScalar(-lambda));
        else b.addScaledVector(normal, -lambda * wb);
      };

      const solvePin = (body, grab, target) => {
        const r = scratch.g.copy(grab.local).applyQuaternion(body.quaternion);
        const delta = scratch.a.copy(target).sub(body.position).sub(r);
        const distance = delta.length();
        if (distance < 1e-9) return;
        const normal = delta.divideScalar(distance);
        const lambda = distance / bodyWeight(body, r, normal);
        pushBody(body, r, normal.multiplyScalar(lambda));
      };

      const placeHanging = (sim, layout, withIntro) => {
        const { nodes, previous, velocities, body, anchor: anchorVec } = sim;
        nodes[0].copy(anchorVec);
        for (let i = 1; i <= JOINTS; i++) {
          nodes[i].copy(nodes[i - 1]);
          if (withIntro) nodes[i].x += sim.rest;
          else nodes[i].y -= sim.rest;
        }
        body.quaternion.identity();
        if (withIntro) body.quaternion.setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2);
        body.hang.set(0, layout.hangY, 0);
        const offset = scratch.a.copy(body.hang).applyQuaternion(body.quaternion);
        body.position.copy(nodes[JOINTS]).sub(offset);
        body.previous.copy(body.position);
        body.previousQuaternion.copy(body.quaternion);
        body.velocity.set(0, 0, 0);
        body.angular.set(0, 0, 0);
        for (let i = 0; i <= JOINTS; i++) {
          previous[i].copy(nodes[i]);
          velocities[i].set(0, 0, 0);
        }
        sim.lengths.fill(sim.rest);
        sim.turn = 0;
        sim.twist = 0;
        sim.twistRaw = 0;
        sim.calm = 0;
      };

      const configureSimulation = (sim, layout, length) => {
        sim.rest = length / JOINTS;
        const { width, height } = layout;
        const body = sim.body;
        const t = THICKNESS + BEVEL * 2;
        body.mass = 1;
        body.inverseInertia.set(
          12 / (height * height + t * t),
          12 / (width * width + t * t),
          12 / (width * width + height * height)
        );
        body.hang.set(0, layout.hangY, 0);
      };

      const stepSimulation = (sim, dt, phys, time) => {
        const steps = Math.max(1, Math.ceil(dt / MAX_STEP - 1e-6));
        const h = dt / steps;
        const { nodes, previous, velocities, body } = sim;
        const windX = phys.breeze * (Math.sin(time * 0.53) * 0.7 + Math.sin(time * 1.31 + 1.7) * 0.3) * 3;
        const windZ = phys.breeze * Math.sin(time * 0.37 + 0.6) * 2;
        const grab = sim.grab;
        const pin = scratch.pin;
        const nodeDrag = Math.exp(-phys.nodeDrag * h);
        const linearDrag = Math.exp(-phys.linearDrag * h);
        const angularDrag = Math.exp(-phys.angularDrag * h);

        for (let s = 0; s < steps; s++) {
          for (let i = 1; i < JOINTS; i++) {
            const v = velocities[i];
            v.y -= phys.gravity * h;
            v.x += windX * h;
            v.z += windZ * h;
            previous[i].copy(nodes[i]);
            nodes[i].addScaledVector(v, h);
          }

          body.previous.copy(body.position);
          body.previousQuaternion.copy(body.quaternion);
          const q = body.quaternion;
          if (grab) {
            const turn = scratch.q.copy(grab.rotation).multiply(scratch.r.copy(q).invert());
            if (turn.w < 0) turn.set(-turn.x, -turn.y, -turn.z, -turn.w);
            const torque = scratch.a.set(turn.x, turn.y, turn.z).multiplyScalar(2 * phys.grip);
            torque.addScaledVector(body.angular, -phys.gripDamping);
            body.angular.addScaledVector(applyInverseInertia(body, torque, scratch.b), h);
          }
          const up = scratch.a.set(0, 1, 0).applyQuaternion(q);
          const front = scratch.b.set(-up.x * up.z, -up.y * up.z, 1 - up.z * up.z);
          if (front.lengthSq() > 1e-3) {
            const facing = scratch.d.set(0, 0, 1).applyQuaternion(q);
            const raw = Math.atan2(scratch.e.crossVectors(front, facing).dot(up), front.dot(facing));
            let turned = raw - sim.twistRaw;
            if (turned > Math.PI) turned -= Math.PI * 2;
            else if (turned < -Math.PI) turned += Math.PI * 2;
            sim.twist += turned;
            sim.twistRaw = raw;
          }
          if (!grab) {
            const spin = body.angular.dot(up);
            body.angular.addScaledVector(
              up,
              (phys.twist * (sim.turn - sim.twist) - phys.twistDamping * spin) * h
            );
          }
          body.velocity.y -= phys.gravity * h;
          body.velocity.x += windX * 0.35 * h;
          body.velocity.z += windZ * 0.35 * h;
          body.position.addScaledVector(body.velocity, h);
          rotateBody(body.quaternion, scratch.f.copy(body.angular).multiplyScalar(h));

          sim.impulses.fill(0);
          if (grab) pin.lerpVectors(grab.from, grab.target, (s + 1) / steps);
          for (let iteration = 0; iteration < ITERATIONS; iteration++) {
            for (let i = 0; i < JOINTS; i++) solveSegment(sim, i, h, phys);
            if (grab) solvePin(body, grab, pin);
          }

          for (let i = 1; i < JOINTS; i++) {
            const v = velocities[i].subVectors(nodes[i], previous[i]).divideScalar(h).multiplyScalar(nodeDrag);
            v.multiplyScalar(1 / (1 + phys.nodeAir * v.length() * h));
          }
          body.velocity.subVectors(body.position, body.previous).divideScalar(h);
          const dq = scratch.q.copy(body.previousQuaternion).invert().premultiply(body.quaternion);
          body.angular.set(dq.x, dq.y, dq.z).multiplyScalar((2 / h) * (dq.w < 0 ? -1 : 1));

          const normal = scratch.a.set(0, 0, 1).applyQuaternion(body.quaternion);
          const across = body.velocity.dot(normal);
          const along = scratch.b.copy(body.velocity).addScaledVector(normal, -across);
          along.multiplyScalar(1 / (1 + phys.air * along.length() * h));
          body.velocity
            .copy(along)
            .addScaledVector(normal, across / (1 + phys.broadside * Math.abs(across) * h))
            .multiplyScalar(linearDrag);
          body.angular.multiplyScalar(angularDrag / (1 + phys.spinAir * body.angular.length() * h));
          if (body.velocity.lengthSq() > 3600) body.velocity.setLength(60);
          if (body.angular.lengthSq() > 1600) body.angular.setLength(40);

          nodes[JOINTS].copy(body.hang).applyQuaternion(body.quaternion).add(body.position);
          for (let i = 0; i < JOINTS; i++) sim.lengths[i] = nodes[i].distanceTo(nodes[i + 1]);
        }

        if (grab) grab.from.copy(grab.target);

        let energy = body.velocity.lengthSq() + body.angular.lengthSq() * 0.3;
        for (let i = 1; i < JOINTS; i++) energy += velocities[i].lengthSq() * 0.05;
        sim.calm = energy < 2e-4 ? sim.calm + dt : 0;
      };

      let renderer;
      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
      } catch (err) {
        console.warn("WebGLRenderer init failed:", err);
        return;
      }

      renderer.setClearColor(0x000000, 0);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.NeutralToneMapping ?? THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1;

      const wrapper = document.createElement("div");
      wrapper.className = "lanyard";
      const canvas = renderer.domElement;
      canvas.className = "lanyard-canvas";
      canvas.setAttribute("aria-label", `3D Student ID Card for ${student.full_name || "Student"}`);
      wrapper.appendChild(canvas);

      const anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
      const scene = new THREE.Scene();
      const environment = buildEnvironment(THREE, renderer);
      scene.environment = environment.texture;
      const camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 200);
      const keyLight = new THREE.DirectionalLight(0xffffff, 1.15);
      keyLight.position.set(-2.5, 4, 6);
      const fillLight = new THREE.DirectionalLight(0xffffff, 0.45);
      fillLight.position.set(3, -1, 4);
      scene.add(keyLight, fillLight);

      const imageCache = new Map();
      const frontCanvas = document.createElement("canvas");
      const backCanvas = document.createElement("canvas");
      const strapCanvas = document.createElement("canvas");
      const frontTexture = makeCanvasTexture(THREE, frontCanvas, anisotropy);
      const backTexture = makeCanvasTexture(THREE, backCanvas, anisotropy);
      const strapTexture = makeCanvasTexture(THREE, strapCanvas, anisotropy);
      strapTexture.wrapS = THREE.ClampToEdgeWrapping;
      strapTexture.wrapT = THREE.RepeatWrapping;
      const grain = buildGrainTexture(THREE);
      const weave = buildWeaveTexture(THREE);

      const foilUniforms = {
        foilStrength: { value: 0 },
        foilAspect: { value: 1.4 },
        foilKey: { value: new THREE.Vector3() },
        foilFill: { value: new THREE.Vector3() },
        foilTop: { value: new THREE.Vector3() },
      };

      const injectFoil = (shader) => {
        Object.assign(shader.uniforms, foilUniforms);
        shader.vertexShader = shader.vertexShader
          .replace("#include <common>", `#include <common>\n${FOIL_VERTEX_HEAD}`)
          .replace("#include <project_vertex>", `#include <project_vertex>\n${FOIL_VERTEX_BODY}`);
        shader.fragmentShader = shader.fragmentShader
          .replace("#include <common>", `#include <common>\n${FOIL_FRAGMENT_HEAD}`)
          .replace("#include <opaque_fragment>", `${FOIL_FRAGMENT_BODY}\n#include <opaque_fragment>`);
      };

      const frontMaterial = new THREE.MeshPhysicalMaterial({
        map: frontTexture,
      });
      const backMaterial = new THREE.MeshPhysicalMaterial({
        map: backTexture,
      });
      frontMaterial.onBeforeCompile = injectFoil;
      backMaterial.onBeforeCompile = injectFoil;
      const edgeMaterial = new THREE.MeshPhysicalMaterial();
      const metalMaterial = new THREE.MeshStandardMaterial({ metalness: 1 });
      const bandMaterial = new THREE.MeshPhysicalMaterial({
        map: strapTexture,
        normalMap: weave,
        normalScale: new THREE.Vector2(0.7, 0.7),
        roughness: 0.68,
        sheen: 1,
        sheenRoughness: 0.42,
        sheenColor: new THREE.Color(0.32, 0.32, 0.34),
        side: THREE.DoubleSide,
      });

      const cardGroup = new THREE.Group();
      const bodyMesh = new THREE.Mesh(undefined, edgeMaterial);
      const frontMesh = new THREE.Mesh(undefined, frontMaterial);
      const backMesh = new THREE.Mesh(undefined, backMaterial);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(RING_RADIUS, RING_TUBE, 18, 72), metalMaterial);
      ring.rotation.y = Math.PI / 2 - 0.7;
      cardGroup.add(bodyMesh, frontMesh, backMesh, ring);
      scene.add(cardGroup);

      const bandGeometry = buildBandGeometry(THREE, SAMPLES);
      const band = new THREE.Mesh(bandGeometry, bandMaterial);
      band.frustumCulled = false;
      scene.add(band);

      const clampGroup = new THREE.Group();
      const clampMesh = new THREE.Mesh(buildClampGeometry(THREE, STRAP_WIDTH), metalMaterial);
      clampMesh.position.y = EYELET_RADIUS + CLAMP_BODY / 2 - 0.004;
      const eyelet = new THREE.Mesh(new THREE.TorusGeometry(EYELET_RADIUS, 0.0105, 14, 40), metalMaterial);
      clampGroup.add(clampMesh, eyelet);
      scene.add(clampGroup);

      const sim = createSimulation(THREE);
      const controls = [];
      const mouth = new THREE.Vector3();
      const tuck = new THREE.Vector3();
      const curve = new THREE.CatmullRomCurve3(controls, false, "centripetal");
      const view = { width: 1, height: 1 };
      const layout = cardLayout(orientation, cornerRadius);
      const strapScale = STRAP_WIDTH * clamp(strapWidth, 0.4, 2);
      let tileRatio = 2;
      let raf = 0;
      let last = performance.now();
      let time = 0;
      let visible = true;
      let placed = false;
      let hovering = false;
      let press = null;

      const assets = { logoImg: null, photoImg: null, strapImg: null };

      const paintFaces = () => {
        const width = FACE_WIDTH;
        const height = Math.round((FACE_WIDTH * layout.height) / layout.width);
        if (frontCanvas.width !== width || frontCanvas.height !== height) {
          frontCanvas.width = width;
          frontCanvas.height = height;
          backCanvas.width = width;
          backCanvas.height = height;
          frontTexture.dispose();
          backTexture.dispose();
        }
        paintStudentCardFace(frontCanvas, student, "front", assets);
        paintStudentCardFace(backCanvas, student, "back", assets);
        frontTexture.needsUpdate = true;
        backTexture.needsUpdate = true;
      };

      const repaintStrap = () => {
        tileRatio = paintStrap(strapCanvas, assets.strapImg, parseColor(strapColor, [0.08, 0.14, 0.23]));
        weave.repeat.set(2, 2 * tileRatio);
        strapTexture.needsUpdate = true;
      };

      const frameView = () => {
        const aspect = view.width / view.height;
        let viewHeight = layout.height / clamp(size, 0.15, 0.9);
        const minimumWidth = layout.width / 0.85;
        if (viewHeight * aspect < minimumWidth) viewHeight = minimumWidth / aspect;
        const viewWidth = viewHeight * aspect;
        camera.aspect = aspect;
        camera.position.set(0, 0, viewHeight / 2 / Math.tan((FOV * Math.PI) / 360));
        camera.lookAt(0, 0, 0);
        camera.updateProjectionMatrix();
        camera.updateMatrixWorld();
        foilUniforms.foilKey.value.set(-2.5, 4, 6).normalize().transformDirection(camera.matrixWorldInverse);
        foilUniforms.foilFill.value.set(3, -1, 4).normalize().transformDirection(camera.matrixWorldInverse);
        foilUniforms.foilTop.value.set(0.5, 4.5, 8).normalize().transformDirection(camera.matrixWorldInverse);
        const anchorX = ((ANCHORS[anchor] ?? 0.5) - 0.5) * viewWidth;
        const anchorY = viewHeight / 2 + 0.35;
        const cardTop = viewHeight / 2 - viewHeight * mix(0.18, 0.42, clamp(strapLength, 0, 1));
        const hangTop = cardTop + (layout.hangY - layout.height / 2);
        sim.anchor.set(anchorX, anchorY, 0);
        configureSimulation(sim, layout, anchorY - hangTop);
        sim.nodes[0].copy(sim.anchor);
        sim.previous[0].copy(sim.anchor);
      };

      const geometry = buildCardGeometry(THREE, layout);
      bodyMesh.geometry = geometry.body;
      frontMesh.geometry = geometry.face;
      backMesh.geometry = geometry.face.clone();
      frontMesh.position.z = THICKNESS / 2 + BEVEL + 0.0006;
      backMesh.rotation.y = Math.PI;
      backMesh.position.z = -(THICKNESS / 2 + BEVEL + 0.0006);
      ring.position.set(0, layout.ringY, 0);

      const finishCfg = FINISHES[finish] || FINISHES.glossy;
      const card = parseColor(cardColor, [1, 1, 1]);
      [frontMaterial, backMaterial].forEach((material) => {
        material.roughness = finishCfg.roughness;
        material.metalness = finishCfg.metalness;
        material.clearcoat = finishCfg.clearcoat;
        material.clearcoatRoughness = finishCfg.clearcoatRoughness;
        material.anisotropy = finishCfg.anisotropy;
      });
      foilUniforms.foilStrength.value = finishCfg.foil;
      foilUniforms.foilAspect.value = layout.height / layout.width;
      edgeMaterial.color.setRGB(card[0], card[1], card[2], THREE.SRGBColorSpace);
      edgeMaterial.roughness = 0.6;
      edgeMaterial.metalness = 0;
      edgeMaterial.clearcoat = 0.2;
      edgeMaterial.clearcoatRoughness = 0.14;
      const metalLook = METALS[metal] || METALS.gold;
      metalMaterial.color.set(metalLook.color);
      metalMaterial.roughness = metalLook.roughness;

      clampMesh.geometry.dispose();
      clampMesh.geometry = buildClampGeometry(THREE, strapScale);
      canvas.style.touchAction = interactive ? "none" : "auto";

      paintFaces();
      repaintStrap();

      Promise.all([
        loadImage(imageCache, student.logo_url || "../assets/logo.png"),
        loadImage(imageCache, student.photo_url || "", { bypassCorsCache: true }),
        loadImage(imageCache, strapImage || ""),
      ]).then(([logoImg, photoImg, strapImg]) => {
        if (!alive) return;
        assets.logoImg = logoImg;
        assets.photoImg = photoImg;
        assets.strapImg = strapImg;
        paintFaces();
        if (strapImg) repaintStrap();
        render();
      });

      const points = Array.from({ length: SAMPLES }, () => new THREE.Vector3());
      const sides = Array.from({ length: SAMPLES }, () => new THREE.Vector3());
      const bends = BAND_BEND.map((angle) => [Math.cos(angle), Math.sin(angle)]);
      const work = {
        tangent: new THREE.Vector3(),
        toCamera: new THREE.Vector3(),
        basis: new THREE.Matrix4(),
        up: new THREE.Vector3(),
        across: new THREE.Vector3(),
        facing: new THREE.Vector3(),
        end: new THREE.Vector3(),
      };

      const updateBand = () => {
        const hang = sim.nodes[JOINTS];
        const reach = EYELET_RADIUS + CLAMP_BODY + 0.05;
        let guide = JOINTS - 1;
        while (guide > 0 && sim.nodes[guide].distanceTo(hang) < reach * 1.1) guide--;
        const axis = work.up.subVectors(sim.nodes[guide], hang);
        if (axis.lengthSq() < 1e-8) axis.set(0, 1, 0).applyQuaternion(sim.body.quaternion);
        axis.normalize();
        mouth.copy(hang).addScaledVector(axis, reach);
        tuck.copy(hang).addScaledVector(axis, EYELET_RADIUS + CLAMP_BODY * 0.35);
        controls.length = 0;
        for (let i = 0; i <= guide; i++) controls.push(sim.nodes[i]);
        controls.push(mouth, tuck);
        curve.updateArcLengths();
        for (let i = 0; i < SAMPLES; i++) curve.getPointAt(i / (SAMPLES - 1), points[i]);
        const length = curve.getLength();
        const held = 1 - mouth.distanceTo(tuck) / Math.max(length, 0.001);
        const position = bandGeometry.getAttribute("position");
        const normal = bandGeometry.getAttribute("normal");
        const uv = bandGeometry.getAttribute("uv");
        const columns = BAND_COLUMNS.length;
        const restLength = sim.rest * JOINTS;
        const repeats = restLength / (strapScale * tileRatio);
        const width = strapScale / Math.pow(Math.max(1, length / Math.max(restLength, 0.001)), 0.35);
        const { tangent, toCamera, across, facing } = work;
        for (let i = 0; i < SAMPLES; i++) {
          tangent.subVectors(points[Math.min(SAMPLES - 1, i + 1)], points[Math.max(0, i - 1)]);
          if (tangent.lengthSq() < 1e-12) tangent.set(0, -1, 0);
          tangent.normalize();
          toCamera.subVectors(camera.position, points[i]).normalize();
          const side = sides[i].crossVectors(toCamera, tangent);
          if (side.lengthSq() < 1e-10) side.copy(i > 0 ? sides[i - 1] : scratch.a.set(1, 0, 0));
          side.normalize();
          if (i > 0 && side.dot(sides[i - 1]) < 0) side.negate();
          const angle = -sim.twist * Math.pow(Math.min(1, i / (SAMPLES - 1) / held), 1.3);
          facing.crossVectors(tangent, side);
          across.copy(side).multiplyScalar(Math.cos(angle)).addScaledVector(facing, Math.sin(angle));
          facing.crossVectors(tangent, across);
          const p = points[i];
          const v = (1 - i / (SAMPLES - 1)) * repeats;
          for (let c = 0; c < columns; c++) {
            const k = i * columns + c;
            const offset = (BAND_COLUMNS[c] - 0.5) * width;
            const [bendCos, bendSin] = bends[c];
            position.setXYZ(k, p.x + across.x * offset, p.y + across.y * offset, p.z + across.z * offset);
            normal.setXYZ(
              k,
              facing.x * bendCos + across.x * bendSin,
              facing.y * bendCos + across.y * bendSin,
              facing.z * bendCos + across.z * bendSin
            );
            uv.setXY(k, BAND_COLUMNS[c], v);
          }
        }
        work.end.copy(across);
        position.needsUpdate = true;
        normal.needsUpdate = true;
        uv.needsUpdate = true;

        across.copy(work.end).addScaledVector(axis, -work.end.dot(axis)).normalize();
        facing.crossVectors(across, axis).normalize();
        work.basis.makeBasis(across, axis, facing);
        clampGroup.quaternion.setFromRotationMatrix(work.basis);
        clampGroup.position.copy(hang);
      };

      const render = () => {
        cardGroup.position.copy(sim.body.position);
        cardGroup.quaternion.copy(sim.body.quaternion);
        updateBand();
        renderer.render(scene, camera);
      };

      const grav = 40 * clamp(gravity, 0, 3);
      const weight = Math.max(grav, 20);
      const springy = clamp(elasticity, 0, 1);
      const settle = clamp(damping, 0, 1);
      const phys = {
        gravity: grav,
        hold: weight * mix(2.2, 5.5, springy),
        stiffness: weight * 10 * JOINTS,
        spring: weight * mix(0.1, 0.4, springy) * JOINTS,
        bandDamping: weight * mix(0.3, 0.08, springy) * JOINTS,
        linearDrag: 0.25 * Math.pow(16, settle),
        angularDrag: 0.5 * Math.pow(12, settle),
        air: 0.15,
        broadside: 0.5,
        spinAir: 0.03,
        nodeDrag: 2,
        nodeAir: 0.2,
        twist: 30,
        twistDamping: 3,
        grip: 40,
        gripDamping: 6,
        breeze: reducedMotion ? 0 : clamp(breeze, 0, 1),
      };

      let lastIdleRender = 0;
      const tick = (now) => {
        raf = 0;
        if (!alive || !visible || document.hidden) return;
        const isIdleBreeze = !sim.grab && sim.calm > 0.5 && phys.breeze > 0;
        if (isIdleBreeze && now - lastIdleRender < 32) {
          raf = requestAnimationFrame(tick);
          return;
        }
        lastIdleRender = now;
        const dt = Math.min(1 / 30, Math.max(1 / 240, (now - last) / 1000));
        last = now;
        time += dt;
        stepSimulation(sim, dt, phys, time);
        const body = sim.body;
        if (!Number.isFinite(body.position.x + body.position.y + body.position.z + body.quaternion.w)) {
          sim.grab = null;
          placeHanging(sim, layout, false);
        }
        render();
        const resting = sim.calm > 1.2 && !sim.grab && phys.breeze === 0;
        if (visible && !document.hidden && !resting) raf = requestAnimationFrame(tick);
      };

      const start = () => {
        if (raf || !visible || !alive) return;
        sim.calm = 0;
        last = performance.now();
        raf = requestAnimationFrame(tick);
      };

      const raycaster = new THREE.Raycaster();
      const pointer = new THREE.Vector2();

      const toPointer = (event) => {
        const rect = canvas.getBoundingClientRect();
        pointer.set(
          ((event.clientX - rect.left) / rect.width) * 2 - 1,
          -((event.clientY - rect.top) / rect.height) * 2 + 1
        );
        raycaster.setFromCamera(pointer, camera);
      };

      const pickCard = () => {
        cardGroup.updateMatrixWorld();
        const hits = raycaster.intersectObjects([bodyMesh, frontMesh, backMesh], false);
        return hits[0] || null;
      };

      const setCursor = (value) => {
        if (canvas.style.cursor !== value) canvas.style.cursor = value;
      };

      const flip = (point) => {
        const body = sim.body;
        const up = scratch.a.set(0, 1, 0).applyQuaternion(body.quaternion);
        let direction = sim.turn > 0 ? -1 : 1;
        if (sim.turn === 0) {
          const away = scratch.c.subVectors(point, camera.position).normalize();
          direction = scratch.b.subVectors(point, body.position).cross(away).dot(up) < 0 ? -1 : 1;
        }
        sim.turn = sim.turn === 0 ? Math.PI * direction : 0;
        body.angular.addScaledVector(up, FLIP_SPIN * direction);
      };

      const isHitInsidePhotoCircle = (hit) => {
        if (!hit || hit.object !== frontMesh || !hit.uv) return false;
        const dx = (hit.uv.x - 0.5) * 1024;
        const dy = (1 - hit.uv.y) * 1440 - 445;
        return Math.hypot(dx, dy) <= 135;
      };

      const onPointerDown = (event) => {
        if (!interactive || event.button > 0) return;
        toPointer(event);
        const hit = pickCard();
        if (!hit) return;
        sim.grab = {
          local: hit.point.clone().sub(sim.body.position).applyQuaternion(sim.body.quaternion.clone().invert()),
          rotation: sim.body.quaternion.clone(),
          reach: hit.distance,
          from: hit.point.clone(),
          target: hit.point.clone(),
        };
        press = {
          x: event.clientX,
          y: event.clientY,
          time: performance.now(),
          point: hit.point.clone(),
          inPhotoCircle: !student.photo_url && typeof onPhotoClick === "function" && isHitInsidePhotoCircle(hit),
        };
        canvas.setPointerCapture?.(event.pointerId);
        setCursor("grabbing");
        event.preventDefault();
        start();
      };

      let lastHoverCheck = 0;
      const onPointerMove = (event) => {
        if (!interactive) return;
        if (sim.grab) {
          toPointer(event);
          if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 6) press = null;
          raycaster.ray.at(sim.grab.reach, sim.grab.target);
          start();
          return;
        }
        if (event.pointerType === "touch") return;
        const now = performance.now();
        if (now - lastHoverCheck < 40) return;
        lastHoverCheck = now;
        toPointer(event);
        const hit = pickCard();
        hovering = !!hit;
        if (hit && !student.photo_url && typeof onPhotoClick === "function" && isHitInsidePhotoCircle(hit)) {
          setCursor("pointer");
        } else {
          setCursor(hovering ? "grab" : "");
        }
      };

      const onPointerUp = (event) => {
        if (!sim.grab) return;
        sim.grab = null;
        if (press && event.type === "pointerup" && performance.now() - press.time < 450) {
          if (press.inPhotoCircle && typeof onPhotoClick === "function") {
            onPhotoClick();
          } else {
            flip(press.point);
          }
        }
        press = null;
        canvas.releasePointerCapture?.(event.pointerId);
        setCursor(hovering && event.pointerType !== "touch" ? "grab" : "");
        start();
      };

      const onTouchStart = (event) => {
        if (!interactive || event.touches.length !== 1) return;
        toPointer(event.touches[0]);
        if (pickCard()) event.preventDefault();
      };

      const onContextLost = (event) => {
        event.preventDefault();
        if (!alive) return;
        alive = false;
        cancelAnimationFrame(raf);
        raf = 0;
        if (document.body.contains(stageEl)) {
          renderStaticFallback(stageEl, student, onPhotoClick);
        }
      };

      canvas.addEventListener("webglcontextlost", onContextLost);
      canvas.addEventListener("pointerdown", onPointerDown);
      canvas.addEventListener("pointermove", onPointerMove);
      canvas.addEventListener("pointerup", onPointerUp);
      canvas.addEventListener("pointercancel", onPointerUp);
      canvas.addEventListener("lostpointercapture", onPointerUp);
      canvas.addEventListener("touchstart", onTouchStart, { passive: false });

      stageEl.innerHTML = "";
      stageEl.appendChild(wrapper);

      const resize = () => {
        const rawW = stageEl.clientWidth;
        const rawH = stageEl.clientHeight;
        if (rawW <= 0 || rawH <= 0) return;
        view.width = rawW;
        view.height = rawH;
        const maxDpr = view.width <= 768 ? 1.5 : 2;
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr));
        renderer.setSize(view.width, view.height, false);
        frameView();
        if (!placed) {
          placeHanging(sim, layout, intro && !reducedMotion);
          placed = true;
        }
        render();
        start();
      };

      const resizeObserver = new ResizeObserver(resize);
      resizeObserver.observe(stageEl);
      const intersectionObserver = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
        if (visible) start();
      });
      intersectionObserver.observe(stageEl);
      const onVisibility = () => {
        if (!document.hidden) start();
      };
      document.addEventListener("visibilitychange", onVisibility);

      resize();

      cleanupFn = () => {
        alive = false;
        cancelAnimationFrame(raf);
        resizeObserver.disconnect();
        intersectionObserver.disconnect();
        document.removeEventListener("visibilitychange", onVisibility);
        canvas.removeEventListener("webglcontextlost", onContextLost);
        canvas.removeEventListener("pointerdown", onPointerDown);
        canvas.removeEventListener("pointermove", onPointerMove);
        canvas.removeEventListener("pointerup", onPointerUp);
        canvas.removeEventListener("pointercancel", onPointerUp);
        canvas.removeEventListener("lostpointercapture", onPointerUp);
        canvas.removeEventListener("touchstart", onTouchStart);
        [bodyMesh, frontMesh, backMesh, ring, clampMesh, eyelet, band].forEach((mesh) =>
          mesh.geometry?.dispose()
        );
        [frontMaterial, backMaterial, edgeMaterial, metalMaterial, bandMaterial].forEach((material) =>
          material.dispose()
        );
        [frontTexture, backTexture, strapTexture, grain, weave].forEach((texture) => texture.dispose());
        environment.dispose();
        renderer.dispose();
        if (wrapper.parentNode) wrapper.parentNode.removeChild(wrapper);
      };
      stageEl._lanyardCleanup = cleanupFn;
    })
    .catch((err) => {
      console.warn("3D Lanyard fallback active:", err);
      if (alive && document.body.contains(stageEl) && !stageEl.querySelector(".lanyard-static-portrait")) {
        renderStaticFallback(stageEl, student, onPhotoClick);
      }
    });

  stageEl._lanyardCleanup = () => {
    alive = false;
    if (cleanupFn) cleanupFn();
  };
}
