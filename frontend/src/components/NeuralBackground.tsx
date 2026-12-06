import { useEffect, useRef } from "react";

type Neuron = { x: number; y: number; size: number; lit: number; neighbors: number[]; label?: string };
type Synapse = { from: number; to: number; lit: number };
type Signal = { from: number; to: number; distance: number; hops: number };
type Props = { animated?: boolean; labels?: string[]; className?: string };

export function NeuralBackground({ animated = true, labels = [], className = "library-neural-canvas" }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const labelKey = labels.join("\n");
  useEffect(() => {
    const canvas = ref.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0, height = 0, frame = 0, lastTime = 0, elapsed = 0, nextSignal = 0;
    let seed = 13847;
    const random = () => { seed = seed * 16807 % 2147483647; return (seed - 1) / 2147483646; };
    let neurons: Neuron[] = [], synapses: Synapse[] = [], signals: Signal[] = [];
    const speed = 72;
    const connect = (from: number, to: number) => {
      if (neurons[from].neighbors.includes(to)) return;
      neurons[from].neighbors.push(to);
      neurons[to].neighbors.push(from);
      synapses.push({ from, to, lit: -10 });
    };
    const resize = () => {
      const bounds = canvas.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = bounds.width; height = bounds.height;
      canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      seed = 13847; neurons = []; synapses = []; signals = [];
      const spacing = 78;
      const count = Math.min(600, Math.max(8, Math.round(width * height / 6100)));
      for (let i = 0; i < count; i++) {
        let best = { x: 0, y: 0 }, bestDistance = -1;
        for (let candidate = 0; candidate < 24; candidate++) {
          const point = { x: 8 + random() * Math.max(1, width - 16), y: 8 + random() * Math.max(1, height - 16) };
          const distance = neurons.reduce((closest, node) => Math.min(closest, Math.hypot(node.x - point.x, node.y - point.y)), Infinity);
          if (distance > bestDistance) { best = point; bestDistance = distance; }
        }
        neurons.push({ ...best, size: 1.1 + random() * 1.1, lit: -10, neighbors: [] });
      }
      neurons.forEach((node, i) => {
        const nearest = neurons.map((other, j) => ({ j, distance: Math.hypot(node.x - other.x, node.y - other.y) }))
          .filter((item) => item.j !== i && item.distance < spacing * 1.65)
          .sort((a, b) => a.distance - b.distance);
        nearest.slice(0, 2).forEach(({ j }) => connect(i, j));
        if (nearest.length > 3 && random() > .55) connect(i, nearest[3].j);
      });
      const anchors = [[.22, .29], [.79, .25], [.16, .56], [.83, .68], [.22, .85], [.71, .86]];
      labelKey.split("\n").filter(Boolean).slice(0, 6).forEach((label, i) => {
        const [x, y] = anchors[i];
        const node = neurons.reduce<Neuron | undefined>((best, next) => !best || Math.hypot(next.x - x * width, next.y - y * height) < Math.hypot(best.x - x * width, best.y - y * height) ? next : best, undefined);
        if (node) { node.label = label.replace(/\.[^.]+$/, ""); node.size = 3.5; }
      });
      elapsed = 0; nextSignal = 0; lastTime = 0;
      for (let i = 0; i < Math.min(8, Math.ceil(neurons.length / 18)); i++) {
        const from = Math.floor(random() * neurons.length);
        const to = neurons[from].neighbors[0];
        if (to !== undefined) signals.push({ from, to, distance: random() * Math.hypot(neurons[to].x - neurons[from].x, neurons[to].y - neurons[from].y), hops: 6 });
      }
    };
    const launch = (from: number, previous = -1, hops = 6) => {
      const options = neurons[from].neighbors.filter((id) => id !== previous);
      if (!options.length || !hops) return;
      signals.push({ from, to: options[Math.floor(random() * options.length)], distance: 0, hops });
      neurons[from].lit = elapsed;
    };
    const render = (time: number) => {
      const moving = animated && !reduced.matches && !document.hidden;
      const dt = lastTime ? Math.min((time - lastTime) / 1000, .05) : 0;
      lastTime = time;
      if (moving) {
        elapsed += dt;
        if (elapsed >= nextSignal && neurons.length) {
          if (signals.length < Math.max(4, Math.round(neurons.length / 18))) launch(Math.floor(random() * neurons.length));
          nextSignal = elapsed + .55;
        }
        const arrivals: Signal[] = [];
        signals = signals.filter((signal) => {
          signal.distance += speed * dt;
          const a = neurons[signal.from], b = neurons[signal.to];
          if (signal.distance < Math.hypot(b.x - a.x, b.y - a.y)) return true;
          b.lit = elapsed; arrivals.push(signal); return false;
        });
        arrivals.forEach((signal) => launch(signal.to, signal.from, signal.hops - 1));
      }
      context.clearRect(0, 0, width, height);
      synapses.forEach((edge) => {
        const a = neurons[edge.from], b = neurons[edge.to];
        const active = moving && signals.some((signal) => signal.from === edge.from && signal.to === edge.to || signal.from === edge.to && signal.to === edge.from);
        if (active) edge.lit = elapsed;
        const light = moving ? Math.max(0, 1 - (elapsed - edge.lit) / .8) : 0;
        context.beginPath(); context.moveTo(a.x, a.y); context.lineTo(b.x, b.y);
        context.strokeStyle = `rgba(146, 172, 198, ${.055 + light * .48})`;
        context.lineWidth = .65 + light * .35; context.stroke();
      });
      if (moving) signals.forEach((signal) => {
        const a = neurons[signal.from], b = neurons[signal.to];
        const t = signal.distance / Math.hypot(b.x - a.x, b.y - a.y);
        context.fillStyle = "#dae6ee";
        context.beginPath(); context.arc(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, 1.1, 0, Math.PI * 2); context.fill();
      });
      neurons.forEach((node) => {
        const light = moving ? Math.max(0, 1 - (elapsed - node.lit) / 1.15) : 0;
        if (light) {
          const radius = 25;
          const glow = context.createRadialGradient(node.x, node.y, 0, node.x, node.y, radius);
          glow.addColorStop(0, `rgba(171, 204, 235, ${light * .29})`);
          glow.addColorStop(.35, `rgba(158, 195, 227, ${light * .12})`);
          glow.addColorStop(1, "rgba(158, 195, 227, 0)");
          context.fillStyle = glow; context.beginPath(); context.arc(node.x, node.y, radius, 0, Math.PI * 2); context.fill();
        }
        context.fillStyle = light > .1 ? `rgba(184, 212, 237, ${.65 + light * .35})` : node.label ? "#afb6bf" : "#737d89";
        context.beginPath(); context.arc(node.x, node.y, node.size, 0, Math.PI * 2); context.fill();
        if (node.label && width > 600) {
          context.font = "11px ui-monospace, monospace"; context.textAlign = "center"; context.fillStyle = "#727b87";
          context.fillText(node.label.length > 28 ? node.label.slice(0, 27) + "…" : node.label, node.x, node.y + 18);
        }
      });
      if (moving) frame = requestAnimationFrame(render);
    };
    const restart = () => { cancelAnimationFrame(frame); lastTime = 0; frame = requestAnimationFrame(render); };
    const observer = new ResizeObserver(() => { resize(); restart(); });
    observer.observe(canvas);
    reduced.addEventListener("change", restart);
    document.addEventListener("visibilitychange", restart);
    return () => { observer.disconnect(); reduced.removeEventListener("change", restart); document.removeEventListener("visibilitychange", restart); cancelAnimationFrame(frame); };
  }, [animated, labelKey]);
  return <canvas ref={ref} className={className} aria-hidden="true" />;
}
