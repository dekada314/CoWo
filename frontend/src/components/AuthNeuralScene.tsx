import { useEffect, useRef } from "react";

type Point = { x: number; y: number; z: number; size: number; hemisphere?: number };
type Edge = { a: number; b: number; length: number };

function createNetwork() {
  let seed = 3187;
  const random = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  const nodes: Point[] = [];
  function lobe(count: number, cx: number, cy: number, cz: number, rx: number, ry: number, rz: number) {
    for (let i = 0; i < count; i++) {
      const theta = random() * Math.PI * 2;
      const v = random() * 2 - 1;
      const ring = Math.sqrt(1 - v * v);
      const fold = 1 + .035 * Math.sin(theta * 9 + v * 12) * Math.cos(v * 16);
      const depth = random() < .16 ? .65 + random() * .3 : 1;
      nodes.push({ x: cx + rx * ring * Math.cos(theta) * fold * depth, y: cy + ry * v * fold * depth, z: cz + rz * ring * Math.sin(theta) * depth, size: .65 + random() * .9 });
    }
  }
  for (const hemisphere of [-1, 1]) {
    for (let i = 0; i < 460; i++) {
      const theta = random() * Math.PI;
      const v = random() * 2 - 1;
      const ring = Math.sqrt(1 - v * v);
      const longitudinal = ring * Math.cos(theta);
      const lateral = ring * Math.sin(theta);
      const fold = 1 + .045 * Math.sin(theta * 11 + v * 7) * Math.cos(v * 17);
      const depth = random() < .12 ? .83 + random() * .14 : 1;
      const fissure = .09 * Math.exp(-lateral * lateral / .018) * Math.max(0, -v);
      const temporal = .06 * Math.exp(-((longitudinal + .15) ** 2) / .3) * Math.max(0, v);
      nodes.push({
        x: -.08 + 1.04 * longitudinal * fold * depth,
        y: -.12 + .68 * v * fold * depth + fissure + temporal,
        z: hemisphere * (.025 + .72 * lateral * fold * depth),
        size: .65 + random() * .9,
        hemisphere,
      });
    }
  }
  lobe(90, .48, .49, -.2, .37, .27, .25);
  lobe(90, .48, .49, .2, .37, .27, .25);
  lobe(42, .23, .76, 0, .1, .23, .13);
  const edges: Edge[] = [];
  nodes.forEach((point, a) => {
    const nearest = nodes.map((other, b) => ({ a, b, length: Math.hypot(point.x - other.x, point.y - other.y, point.z - other.z) }))
      .filter(edge => {
        const other = nodes[edge.b];
        const crossesFissure = point.hemisphere && other.hemisphere && point.hemisphere !== other.hemisphere && Math.min(point.y, other.y) < .15;
        return edge.b !== a && edge.length < .225 && !crossesFissure;
      }).sort((left, right) => left.length - right.length).slice(0, 3);
    nearest.forEach(edge => {
      if (!edges.some(other => other.a === edge.b && other.b === edge.a)) edges.push(edge);
    });
  });
  const stars = Array.from({ length: 170 }, () => ({ x: random(), y: random(), size: .45 + random() * .5 }));
  return { nodes, edges, stars };
}

export function AuthNeuralScene() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const { nodes, edges, stars } = createNetwork();
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0, height = 0, frame = 0, last = 0, elapsed = 0;
    let targetX = 0, targetY = 0, tiltX = 0, tiltY = 0;
    const neighbors = nodes.map((_, node) => edges.filter(edge => edge.a === node || edge.b === node).map(edge => edge.a === node ? edge.b : edge.a));
    const pulses = Array.from({ length: 9 }, (_, i) => {
      const edge = edges[(i * 79) % edges.length];
      return { from: edge.a, to: edge.b, length: edge.length, distance: 0 };
    });
    function resize() {
      const rect = canvas!.getBoundingClientRect();
      width = rect.width; height = rect.height;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas!.width = Math.round(width * dpr); canvas!.height = Math.round(height * dpr);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (motion.matches || document.hidden) render(0);
    }
    function pointer(event: PointerEvent) {
      const rect = canvas!.getBoundingClientRect();
      const x = event.clientX - rect.left, y = event.clientY - rect.top;
      if (x > width * .68 || width < 760) { targetX = 0; targetY = 0; return; }
      targetY = Math.max(-1, Math.min(1, (x - width * .37) / (width * .34))) * .3;
      targetX = Math.max(-1, Math.min(1, (y - height * .52) / (height * .5))) * .16;
    }
    function leave() { targetX = 0; targetY = 0; }
    function render(delta: number) {
      ctx!.clearRect(0, 0, width, height);
      const mobile = width < 760;
      const cx = width * (mobile ? .5 : .37), cy = height * (mobile ? .3 : .53);
      const scale = Math.min(width * (mobile ? .42 : .28), height * .43);
      stars.forEach((star, i) => {
        const x = star.x * width, y = star.y * height;
        const fade = Math.max(0, Math.min(1, (Math.hypot((x - cx) / (scale * 1.3), (y - cy) / scale) - .7) * 2));
        ctx!.fillStyle = `rgba(130, 145, 157, ${.23 * fade})`;
        ctx!.beginPath(); ctx!.arc(x, y, star.size, 0, Math.PI * 2); ctx!.fill();
        stars.slice(i + 1).forEach(other => {
          if (Math.hypot((star.x - other.x) * width, (star.y - other.y) * height) > 110) return;
          ctx!.strokeStyle = `rgba(113, 134, 152, ${.085 * fade})`; ctx!.lineWidth = .55;
          ctx!.beginPath(); ctx!.moveTo(x, y); ctx!.lineTo(other.x * width, other.y * height); ctx!.stroke();
        });
      });
      const smooth = 1 - Math.exp(-delta * 4);
      tiltX += (targetX - tiltX) * smooth; tiltY += (targetY - tiltY) * smooth;
      const yaw = elapsed * .018 + tiltY, pitch = -.06 + tiltX;
      const projected = nodes.map(node => {
        const x = node.x * Math.cos(yaw) + node.z * Math.sin(yaw);
        const z = -node.x * Math.sin(yaw) + node.z * Math.cos(yaw);
        const y = node.y * Math.cos(pitch) - z * Math.sin(pitch);
        const depth = node.y * Math.sin(pitch) + z * Math.cos(pitch);
        const perspective = 3.8 / (3.8 - depth);
        return { x: cx + x * scale * perspective, y: cy + y * scale * perspective, alpha: .42 + (depth + 1) * .23, size: node.size * perspective };
      });
      edges.forEach(edge => {
        const a = projected[edge.a], b = projected[edge.b];
        ctx!.strokeStyle = `rgba(125, 147, 166, ${(a.alpha + b.alpha) * .115})`; ctx!.lineWidth = .55;
        ctx!.beginPath(); ctx!.moveTo(a.x, a.y); ctx!.lineTo(b.x, b.y); ctx!.stroke();
      });
      projected.forEach(node => {
        ctx!.fillStyle = `rgba(180, 191, 202, ${node.alpha})`;
        ctx!.beginPath(); ctx!.arc(node.x, node.y, node.size, 0, Math.PI * 2); ctx!.fill();
      });
      pulses.forEach((pulse, i) => {
        const a = projected[pulse.from], b = projected[pulse.to];
        pulse.distance += delta * 26 / Math.max(1, Math.hypot(b.x - a.x, b.y - a.y));
        if (pulse.distance >= 1) {
          pulse.distance = 0;
          const next = neighbors[pulse.to].filter(node => node !== pulse.from);
          const destination = next.length ? next[Math.floor(elapsed + i) % next.length] : pulse.from;
          pulse.from = pulse.to; pulse.to = destination;
        }
        const start = projected[pulse.from], end = projected[pulse.to];
        const t = pulse.distance;
        const x = start.x + (end.x - start.x) * t, y = start.y + (end.y - start.y) * t;
        const glow = ctx!.createRadialGradient(x, y, 0, x, y, 13);
        glow.addColorStop(0, "rgba(160, 199, 231, .16)"); glow.addColorStop(1, "rgba(160, 199, 231, 0)");
        ctx!.fillStyle = glow; ctx!.fillRect(x - 13, y - 13, 26, 26);
        ctx!.fillStyle = "rgba(210, 230, 247, .9)";
        ctx!.beginPath(); ctx!.arc(x, y, 1.25, 0, Math.PI * 2); ctx!.fill();
      });
    }
    function animate(now: number) {
      const delta = last ? Math.min((now - last) / 1000, .05) : 0;
      last = now; elapsed += delta; render(delta);
      frame = requestAnimationFrame(animate);
    }
    function resume() {
      cancelAnimationFrame(frame); last = 0;
      if (!motion.matches && !document.hidden) frame = requestAnimationFrame(animate);
      else render(0);
    }
    const observer = new ResizeObserver(resize);
    observer.observe(canvas); resize(); resume();
    window.addEventListener("pointermove", pointer);
    document.addEventListener("pointerleave", leave);
    document.addEventListener("visibilitychange", resume);
    motion.addEventListener("change", resume);
    return () => {
      observer.disconnect(); cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", pointer);
      document.removeEventListener("pointerleave", leave);
      document.removeEventListener("visibilitychange", resume);
      motion.removeEventListener("change", resume);
    };
  }, []);
  return <canvas className="auth-neural-scene" ref={canvasRef} aria-hidden="true" />;
}
