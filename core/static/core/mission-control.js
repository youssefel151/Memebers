(() => {
  let dashboardRevealed = false;

  const ACCENTS = {
    default: [146, 235, 247],
    task: [196, 178, 255],
    event: [120, 242, 255],
    project: [145, 174, 255],
    message: [242, 168, 247],
  };

  function createSphereLattice(count, maxEdgeDist) {
    const nodes = [];
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < count; i++) {
      const y = 1 - (i / (count - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = golden * i;
      nodes.push({
        x: Math.cos(theta) * r,
        y,
        z: Math.sin(theta) * r,
        phase: i * 0.47,
        major: i % 11 === 0,
      });
    }
    const edges = [];
    const maxSq = maxEdgeDist * maxEdgeDist;
    for (let i = 0; i < count; i++) {
      for (let j = i + 1; j < count; j++) {
        const dx = nodes[i].x - nodes[j].x;
        const dy = nodes[i].y - nodes[j].y;
        const dz = nodes[i].z - nodes[j].z;
        const d2 = dx * dx + dy * dy + dz * dz;
        if (d2 <= maxSq) edges.push([i, j, 1 - Math.sqrt(d2) / maxEdgeDist]);
      }
    }
    return { nodes, edges };
  }

  function createOrionCore() {
    const scale = 0.0168;
    const raw = [
      { x: 50, y: 23, z: 3, size: 2.3, color: '#f6f7fb', core: '#ffffff' },
      { x: 37, y: 33, z: 5, size: 3.2, color: '#8f75f5', core: '#b6a3ff' },
      { x: 62, y: 36, z: -4, size: 2.8, color: '#f6f7fb', core: '#ffffff' },
      { x: 45, y: 51, z: 4, size: 2.1, color: '#f6f7fb', core: '#ffffff' },
      { x: 50, y: 49, z: 2, size: 2.1, color: '#f6f7fb', core: '#ffffff' },
      { x: 56, y: 47, z: -1, size: 2.1, color: '#f6f7fb', core: '#ffffff' },
      { x: 40, y: 70, z: -4, size: 2.5, color: '#f6f7fb', core: '#ffffff' },
      { x: 63, y: 68, z: 5, size: 3.2, color: '#58cfe0', core: '#86e7f5' },
    ];
    const stars = raw.map((s) => ({
      x: (s.x - 50) * scale,
      y: (s.y - 47.5) * scale,
      z: s.z * scale,
      size: s.size,
      color: s.color,
      core: s.core,
    }));
    const links = [
      [1, 0], [0, 2], [2, 5], [5, 4], [4, 3], [3, 1], [3, 6], [5, 7],
    ];
    return { stars, links };
  }

  function rotateVec(x, y, z, sinY, cosY, sinX, cosX) {
    const x1 = x * cosY - z * sinY;
    const z1 = x * sinY + z * cosY;
    const y2 = y * cosX - z1 * sinX;
    const z2 = y * sinX + z1 * cosX;
    return { x: x1, y: y2, z: z2 };
  }

  function rotateEuler(x, y, z, tiltX, tiltZ) {
    const cx = Math.cos(tiltX);
    const sx = Math.sin(tiltX);
    const cz = Math.cos(tiltZ);
    const sz = Math.sin(tiltZ);
    const y1 = y * cx - z * sx;
    const z1 = y * sx + z * cx;
    const x2 = x * cz - y1 * sz;
    const y2 = x * sz + y1 * cz;
    return { x: x2, y: y2, z: z1 };
  }

  function initMissionOrrery(page, signal, reducedMotion) {
    const hero = page.querySelector('.mc-hero');
    const orbit = page.querySelector('[data-mc-orbit]');
    const canvas = orbit && orbit.querySelector('.mc-orbit-canvas');
    if (!hero || !orbit || !canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const tasks = Number(orbit.dataset.mcTasks) || 0;
    const events = Number(orbit.dataset.mcEvents) || 0;
    const projects = Number(orbit.dataset.mcProjects) || 0;
    const messages = Number(orbit.dataset.mcMessages) || 0;
    const activityEnergy = Math.min(1.6, 0.75 + (tasks + events + projects + messages) * 0.045);

    const lattice = createSphereLattice(92, 0.49);
    const orion = createOrionCore();
    const dust = Array.from({ length: 26 }, (_, i) => {
      const a = i * 2.39996;
      const r = 1.25 + (i % 7) * 0.14;
      const y = ((i % 9) - 4) * 0.21;
      return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, r: 0.9 + (i % 3) * 0.45, phase: i * 0.8 };
    });

    const rings = [
      { radius: 1.44, tiltX: 1.14, tiltZ: -0.42, speed: 0.42, color: [146, 235, 247], trailColor: '#92ebf7', phase: 0.4 },
      { radius: 1.32, tiltX: -1.08, tiltZ: 0.44, speed: -0.31, color: [215, 203, 255], trailColor: '#d7cbff', phase: 2.7 },
      { radius: 1.62, tiltX: 1.36, tiltZ: 0.14, speed: 0.18, color: [152, 132, 245], trailColor: '#c4b2ff', phase: 4.5, dashed: true },
    ];

    let width = 0;
    let height = 0;
    let dpr = 1;
    let rafId = 0;
    let lastTime = performance.now();
    let spinY = 0.55;
    let spinX = 0.18;
    let targetTiltX = 0;
    let targetTiltY = 0;
    let currentTiltX = 0;
    let currentTiltY = 0;
    let speedBoost = 0;

    let accent = [...ACCENTS.default];
    let targetAccent = [...ACCENTS.default];

    const pointer = { active: false, x: 0, y: 0 };
    const pulses = [];

    function resize() {
      const rect = orbit.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reducedMotion.matches) renderFrame(lastTime, 0);
    }

    function spawnPulse(clientX, clientY) {
      const rect = orbit.getBoundingClientRect();
      const cx = width * (window.innerWidth >= 680 ? 0.54 : 0.5);
      const cy = height * 0.5;
      const sphereR = Math.min(width, height) * 0.295;
      let ox = 0;
      let oy = 0;
      let oz = 1;
      if (Number.isFinite(clientX) && Number.isFinite(clientY) && rect.width && sphereR > 0) {
        const lx = ((clientX - rect.left) - cx) / sphereR;
        const ly = ((clientY - rect.top) - cy) / sphereR;
        const mag = Math.hypot(lx, ly);
        if (mag > 0.05) {
          const clamp = Math.min(1, mag);
          const scale = clamp / mag;
          ox = lx * scale;
          oy = ly * scale;
          oz = Math.sqrt(Math.max(0.05, 1 - ox * ox - oy * oy));
        }
      }
      pulses.push({ x: ox, y: oy, z: oz, age: 0, duration: 1.45 });
      if (pulses.length > 4) pulses.shift();
      speedBoost = Math.min(1.4, speedBoost + 0.65);
    }

    function project(vx, vy, vz, cx, cy, scale) {
      const fov = 3.5;
      const perspective = fov / (fov - vz);
      return {
        x: cx + vx * scale * perspective,
        y: cy + vy * scale * perspective,
        z: vz,
        p: perspective,
      };
    }

    function drawStarFlare(x, y, radius, color, alpha, coreColor = '#ffffff') {
      ctx.save();
      ctx.globalAlpha = alpha;
      const glow = ctx.createRadialGradient(x, y, 0, x, y, radius * 3.4);
      glow.addColorStop(0, color);
      glow.addColorStop(0.35, color);
      glow.addColorStop(1, 'rgba(17, 19, 44, 0)');
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(x, y, radius * 3.4, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = coreColor;
      ctx.beginPath();
      ctx.moveTo(x, y - radius * 1.9);
      ctx.lineTo(x + radius * 0.42, y - radius * 0.42);
      ctx.lineTo(x + radius * 1.9, y);
      ctx.lineTo(x + radius * 0.42, y + radius * 0.42);
      ctx.lineTo(x, y + radius * 1.9);
      ctx.lineTo(x - radius * 0.42, y + radius * 0.42);
      ctx.lineTo(x - radius * 1.9, y);
      ctx.lineTo(x - radius * 0.42, y - radius * 0.42);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }

    function drawRingLayer(ring, isFront, t, cx, cy, scale, rotY, rotX) {
      const segs = 76;
      const pts = [];
      for (let i = 0; i <= segs; i++) {
        const a = (i / segs) * Math.PI * 2;
        const base = rotateEuler(Math.cos(a) * ring.radius, 0, Math.sin(a) * ring.radius, ring.tiltX, ring.tiltZ);
        const v = rotateVec(base.x, base.y, base.z, Math.sin(rotY * 0.35), Math.cos(rotY * 0.35), Math.sin(rotX), Math.cos(rotX));
        pts.push(project(v.x, v.y, v.z, cx, cy, scale));
      }

      const [r, g, b] = ring.color;
      ctx.save();
      ctx.lineCap = 'round';
      for (let i = 0; i < segs; i++) {
        if (ring.dashed && i % 2 === 1) continue;
        const a = pts[i];
        const c = pts[i + 1];
        const avgZ = (a.z + c.z) * 0.5;
        if ((avgZ >= 0) !== isFront) continue;
        const depthAlpha = isFront ? 0.24 + Math.min(0.48, avgZ * 0.28) : 0.1;
        ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${depthAlpha.toFixed(3)})`;
        ctx.lineWidth = isFront ? 1.4 : 0.9;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(c.x, c.y);
        ctx.stroke();
      }

      // Traveling signal arc + beacon satellite
      const headAngle = ring.phase + t * ring.speed;
      const trailSteps = 14;
      for (let s = 0; s < trailSteps; s++) {
        const a0 = headAngle - (s * 0.065) * Math.sign(ring.speed || 1);
        const a1 = headAngle - ((s + 1) * 0.065) * Math.sign(ring.speed || 1);
        const b0 = rotateEuler(Math.cos(a0) * ring.radius, 0, Math.sin(a0) * ring.radius, ring.tiltX, ring.tiltZ);
        const b1 = rotateEuler(Math.cos(a1) * ring.radius, 0, Math.sin(a1) * ring.radius, ring.tiltX, ring.tiltZ);
        const v0 = rotateVec(b0.x, b0.y, b0.z, Math.sin(rotY * 0.35), Math.cos(rotY * 0.35), Math.sin(rotX), Math.cos(rotX));
        const v1 = rotateVec(b1.x, b1.y, b1.z, Math.sin(rotY * 0.35), Math.cos(rotY * 0.35), Math.sin(rotX), Math.cos(rotX));
        const avgZ = (v0.z + v1.z) * 0.5;
        if ((avgZ >= 0) !== isFront) continue;
        const p0 = project(v0.x, v0.y, v0.z, cx, cy, scale);
        const p1 = project(v1.x, v1.y, v1.z, cx, cy, scale);
        const fade = (1 - s / trailSteps) * (isFront ? 0.9 : 0.35);
        ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${fade.toFixed(3)})`;
        ctx.lineWidth = isFront ? 2.4 * (1 - s / (trailSteps * 1.4)) : 1.3;
        ctx.beginPath();
        ctx.moveTo(p0.x, p0.y);
        ctx.lineTo(p1.x, p1.y);
        ctx.stroke();
      }

      const bHead = rotateEuler(Math.cos(headAngle) * ring.radius, 0, Math.sin(headAngle) * ring.radius, ring.tiltX, ring.tiltZ);
      const vHead = rotateVec(bHead.x, bHead.y, bHead.z, Math.sin(rotY * 0.35), Math.cos(rotY * 0.35), Math.sin(rotX), Math.cos(rotX));
      if ((vHead.z >= 0) === isFront && !ring.dashed) {
        const pHead = project(vHead.x, vHead.y, vHead.z, cx, cy, scale);
        const alpha = isFront ? 1 : 0.42;
        drawStarFlare(pHead.x, pHead.y, isFront ? 2.6 : 1.6, ring.trailColor, alpha);
      }
      ctx.restore();
    }

    function renderFrame(now, dt) {
      if (!width || !height) return;
      const t = now * 0.001;

      if (!reducedMotion.matches) {
        spinY += dt * (0.24 * activityEnergy + speedBoost * 0.85);
        spinX = 0.22 + Math.sin(t * 0.38) * 0.08;
        speedBoost = Math.max(0, speedBoost - dt * 1.35);
      }
      currentTiltX += (targetTiltX - currentTiltX) * Math.min(1, dt * 6 || 1);
      currentTiltY += (targetTiltY - currentTiltY) * Math.min(1, dt * 6 || 1);
      for (let k = 0; k < 3; k++) {
        accent[k] += (targetAccent[k] - accent[k]) * Math.min(1, dt * 5 || 1);
      }

      for (let i = pulses.length - 1; i >= 0; i--) {
        pulses[i].age += dt;
        if (pulses[i].age >= pulses[i].duration) pulses.splice(i, 1);
      }

      ctx.clearRect(0, 0, width, height);

      const cx = width * (window.innerWidth >= 680 ? 0.54 : 0.5);
      const cy = height * 0.5;
      const scale = Math.min(width, height) * 0.295;
      const rotY = spinY + currentTiltY;
      const rotX = spinX + currentTiltX;
      const sinY = Math.sin(rotY);
      const cosY = Math.cos(rotY);
      const sinX = Math.sin(rotX);
      const cosX = Math.cos(rotX);

      const ar = Math.round(accent[0]);
      const ag = Math.round(accent[1]);
      const ab = Math.round(accent[2]);

      // Atmospheric inner core glow
      const coreGlow = ctx.createRadialGradient(cx - scale * 0.22, cy - scale * 0.22, scale * 0.06, cx, cy, scale * 1.15);
      coreGlow.addColorStop(0, `rgba(${ar}, ${ag}, ${ab}, 0.34)`);
      coreGlow.addColorStop(0.45, 'rgba(116, 78, 224, 0.22)');
      coreGlow.addColorStop(0.8, 'rgba(35, 25, 84, 0.08)');
      coreGlow.addColorStop(1, 'rgba(17, 19, 44, 0)');
      ctx.fillStyle = coreGlow;
      ctx.beginPath();
      ctx.arc(cx, cy, scale * 1.15, 0, Math.PI * 2);
      ctx.fill();

      // Ambient outer star dust
      for (const mote of dust) {
        const mv = rotateVec(mote.x, mote.y, mote.z, Math.sin(rotY * 0.25), Math.cos(rotY * 0.25), sinX * 0.5, cosX);
        const mp = project(mv.x, mv.y, mv.z, cx, cy, scale);
        const twinkle = 0.35 + 0.45 * Math.sin(t * 1.7 + mote.phase);
        ctx.fillStyle = `rgba(210, 214, 255, ${(twinkle * (mv.z > 0 ? 0.9 : 0.4)).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(mp.x, mp.y, mote.r * (mv.z > 0 ? 1 : 0.75), 0, Math.PI * 2);
        ctx.fill();
      }

      // Back halves of 3D gyroscope rings
      for (const ring of rings) drawRingLayer(ring, false, t, cx, cy, scale, rotY, rotX);

      // Transform geodesic sphere nodes & compute interactive magnetic/pulse boosts
      const projected = lattice.nodes.map((node) => {
        let pulseBoost = 0;
        for (const p of pulses) {
          const dot = Math.max(-1, Math.min(1, node.x * p.x + node.y * p.y + node.z * p.z));
          const ang = Math.acos(dot);
          const waveFront = (p.age / p.duration) * Math.PI * 1.15;
          const dist = Math.abs(ang - waveFront);
          if (dist < 0.42) {
            pulseBoost = Math.max(pulseBoost, (1 - dist / 0.42) * (1 - p.age / p.duration));
          }
        }
        const radial = 1 + pulseBoost * 0.085;
        const v = rotateVec(node.x * radial, node.y * radial, node.z * radial, sinY, cosY, sinX, cosX);
        const p = project(v.x, v.y, v.z, cx, cy, scale);

        let magnetic = 0;
        if (pointer.active && v.z > -0.15) {
          const pd = Math.hypot(p.x - pointer.x, p.y - pointer.y);
          const influence = scale * 0.68;
          if (pd < influence) magnetic = 1 - pd / influence;
        }
        return { ...p, v, pulseBoost, magnetic, phase: node.phase, major: node.major };
      });

      // Geodesic lattice edges (back-to-front depth feel)
      ctx.lineCap = 'round';
      for (const [i, j, strength] of lattice.edges) {
        const a = projected[i];
        const b = projected[j];
        const avgZ = (a.z + b.z) * 0.5;
        const boost = Math.max(a.pulseBoost, b.pulseBoost, a.magnetic * 0.85, b.magnetic * 0.85);
        const baseAlpha = avgZ > 0
          ? 0.14 + avgZ * 0.24 * strength
          : 0.04 + Math.max(0, avgZ + 1) * 0.04;
        const alpha = Math.min(0.88, baseAlpha + boost * 0.52);
        const mix = Math.min(1, Math.max(0, avgZ * 0.55 + boost * 0.75));
        const lr = Math.round(145 + (ar - 145) * mix);
        const lg = Math.round(118 + (ag - 118) * mix);
        const lb = Math.round(244 + (ab - 244) * mix);
        ctx.strokeStyle = `rgba(${lr}, ${lg}, ${lb}, ${alpha.toFixed(3)})`;
        ctx.lineWidth = avgZ > 0 ? 0.9 + boost * 0.9 : 0.6;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      // Orion Constellation Heart suspended inside the 3D core
      const orionRotY = rotY * 0.65;
      const oSinY = Math.sin(orionRotY);
      const oCosY = Math.cos(orionRotY);
      const orionPts = orion.stars.map((s) => {
        const v = rotateVec(s.x, s.y, s.z, oSinY, oCosY, sinX, cosX);
        return { ...project(v.x, v.y, v.z, cx, cy, scale), star: s };
      });

      ctx.save();
      ctx.strokeStyle = 'rgba(205, 214, 245, 0.72)';
      ctx.lineWidth = 1.35;
      for (const [i, j] of orion.links) {
        ctx.beginPath();
        ctx.moveTo(orionPts[i].x, orionPts[i].y);
        ctx.lineTo(orionPts[j].x, orionPts[j].y);
        ctx.stroke();
      }
      for (const op of orionPts) {
        drawStarFlare(op.x, op.y, op.star.size * op.p * 0.82, op.star.color, 0.96, op.star.core);
      }
      ctx.restore();

      // Geodesic lattice nodes + pointer synaptic tethers
      for (const pt of projected) {
        if (pt.magnetic > 0.28) {
          ctx.strokeStyle = `rgba(${ar}, ${ag}, ${ab}, ${(pt.magnetic * 0.45).toFixed(3)})`;
          ctx.lineWidth = 0.85;
          ctx.beginPath();
          ctx.moveTo(pt.x, pt.y);
          ctx.lineTo(pointer.x, pointer.y);
          ctx.stroke();
        }
        const shimmer = 0.72 + 0.28 * Math.sin(t * 2.2 + pt.phase);
        const radius = (pt.major ? 2.15 : 1.3) * pt.p * (1 + pt.pulseBoost * 0.9 + pt.magnetic * 0.6);
        const alpha = pt.z > 0
          ? Math.min(1, (0.45 + pt.z * 0.5) * shimmer + pt.pulseBoost * 0.4)
          : 0.14 + (pt.z + 1) * 0.12;
        ctx.fillStyle = (pt.major || pt.pulseBoost > 0.25 || pt.magnetic > 0.45)
          ? `rgba(${ar}, ${ag}, ${ab}, ${alpha.toFixed(3)})`
          : `rgba(219, 206, 255, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, radius, 0, Math.PI * 2);
        ctx.fill();
      }

      // Expanding click shockwave halo rings
      for (const p of pulses) {
        const progress = p.age / p.duration;
        const r = scale * (0.25 + progress * 1.45);
        ctx.strokeStyle = `rgba(${ar}, ${ag}, ${ab}, ${((1 - progress) * 0.55).toFixed(3)})`;
        ctx.lineWidth = 1.6 * (1 - progress * 0.6);
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Front halves of 3D gyroscope rings (drawn over core for real 3D occlusion)
      for (const ring of rings) drawRingLayer(ring, true, t, cx, cy, scale, rotY, rotX);
    }

    function tick(now) {
      const dt = Math.min(0.05, Math.max(0, (now - lastTime) * 0.001));
      lastTime = now;
      if (!document.hidden && !reducedMotion.matches) {
        renderFrame(now, dt);
        rafId = window.requestAnimationFrame(tick);
      } else {
        rafId = 0;
      }
    }

    function startLoop() {
      if (reducedMotion.matches) {
        renderFrame(performance.now(), 0);
        return;
      }
      if (!rafId && !document.hidden) {
        lastTime = performance.now();
        rafId = window.requestAnimationFrame(tick);
      }
    }

    hero.addEventListener('pointermove', (event) => {
      const heroRect = hero.getBoundingClientRect();
      const orbitRect = orbit.getBoundingClientRect();
      if (!heroRect.width || !heroRect.height) return;
      const nx = ((event.clientX - heroRect.left) / heroRect.width) * 2 - 1;
      const ny = ((event.clientY - heroRect.top) / heroRect.height) * 2 - 1;
      targetTiltY = nx * 0.48;
      targetTiltX = ny * 0.34;
      pointer.active = true;
      pointer.x = event.clientX - orbitRect.left;
      pointer.y = event.clientY - orbitRect.top;
    }, { signal });

    hero.addEventListener('pointerleave', () => {
      pointer.active = false;
      targetTiltX = 0;
      targetTiltY = 0;
    }, { signal });

    hero.addEventListener('click', (event) => {
      spawnPulse(event.clientX, event.clientY);
      if (reducedMotion.matches) renderFrame(performance.now(), 0);
    }, { signal });

    const statBindings = [
      ['.mc-stat.mc-task', ACCENTS.task],
      ['.mc-stat.mc-event', ACCENTS.event],
      ['.mc-stat.mc-project', ACCENTS.project],
      ['.mc-stat.mc-message', ACCENTS.message],
    ];
    statBindings.forEach(([selector, color]) => {
      const card = page.querySelector(selector);
      if (!card) return;
      const activate = () => {
        targetAccent = [...color];
        speedBoost = Math.min(1.1, speedBoost + 0.32);
      };
      const reset = () => { targetAccent = [...ACCENTS.default]; };
      card.addEventListener('pointerenter', activate, { signal });
      card.addEventListener('focus', activate, { signal });
      card.addEventListener('pointerleave', reset, { signal });
      card.addEventListener('blur', reset, { signal });
    });

    if ('ResizeObserver' in window) {
      const ro = new ResizeObserver(resize);
      ro.observe(orbit);
      signal.addEventListener('abort', () => ro.disconnect(), { once: true });
    } else {
      window.addEventListener('resize', resize, { signal });
    }

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) startLoop();
    }, { signal });

    if (reducedMotion.addEventListener) {
      reducedMotion.addEventListener('change', startLoop, { signal });
    }

    signal.addEventListener('abort', () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      rafId = 0;
    }, { once: true });

    resize();
    startLoop();
  }

  document.addEventListener('workspace:mount', ({ detail: { root, signal, mode } }) => {
    const page = root.querySelector('.mission-page');
    if (!page) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (!dashboardRevealed && mode !== 'refresh' && 'IntersectionObserver' in window && !reducedMotion.matches) {
      dashboardRevealed = true;
      const observer = new IntersectionObserver((entries) => {
        entries.forEach(({ isIntersecting, target }) => {
          if (!isIntersecting) return;
          observer.unobserve(target);
          if (reducedMotion.matches) return;
          target.classList.add('mc-enter');
        });
      });
      signal.addEventListener('abort', () => observer.disconnect(), { once: true });
      page.querySelectorAll('[data-mc-reveal]').forEach((section) => observer.observe(section));
    }

    initMissionOrrery(page, signal, reducedMotion);

    const countdown = page.querySelector('[data-mc-deadline]');
    if (!countdown) return;
    const deadline = Date.parse(countdown.dataset.mcDeadline);
    if (!Number.isFinite(deadline)) return;

    const grid = countdown.querySelector('.mc-countdown-grid');
    const ended = countdown.querySelector('.mc-countdown-ended');
    const digits = Array.from(countdown.querySelectorAll('[data-mc-unit]'), (unit) => unit.firstChild);
    let nextTick;

    function updateCountdown() {
      window.clearTimeout(nextTick);
      const remaining = Math.max(0, deadline - Date.now());
      grid.hidden = remaining === 0;
      ended.hidden = remaining > 0;
      if (!remaining) return;

      const seconds = Math.ceil(remaining / 1000);
      const parts = [
        Math.floor(seconds / 86400),
        Math.floor(seconds / 3600) % 24,
        Math.floor(seconds / 60) % 60,
        seconds % 60,
      ];
      parts.forEach((part, index) => {
        const value = String(part).padStart(2, '0');
        if (digits[index].nodeValue !== value) digits[index].nodeValue = value;
      });

      if (!document.hidden) nextTick = window.setTimeout(updateCountdown, remaining % 1000 || 1000);
    }

    updateCountdown();
    countdown.hidden = false;
    document.addEventListener('visibilitychange', updateCountdown, { signal });
    window.addEventListener('pageshow', updateCountdown, { signal });
    signal.addEventListener('abort', () => window.clearTimeout(nextTick), { once: true });
  });
})();
