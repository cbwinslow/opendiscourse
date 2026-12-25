import { useLayoutEffect, useMemo, useRef, useState } from "react";

export interface ChartPoint {
  /** Position in time, as a decimal year. */
  x: number;
  label: string;
  value: number | null;
  margin?: number | null;
}

interface LineChartProps {
  points: ChartPoint[];
  title: string;
  format: (value: number) => string;
  /** The largest step between neighbours that still belongs together; a wider gap breaks the line. */
  maxStep?: number;
  height?: number;
}

const PAD = { top: 12, right: 16, bottom: 26, left: 64 };
const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 });

function ticks(low: number, high: number, wanted: number): number[] {
  const span = high - low || Math.abs(high) || 1;
  const rough = span / wanted;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough) || rough;
  const found: number[] = [];
  for (let at = Math.ceil(low / step); at * step <= high + step * 1e-9; at += 1) found.push(at * step);
  return found;
}

/** One series over time: a single line, margins of error as whiskers, a crosshair that reads the nearest point. */
export function LineChart({ points, title, format, maxStep = Infinity, height = 260 }: LineChartProps) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [active, setActive] = useState<number | null>(null);

  useLayoutEffect(() => {
    if (!box.current) return;
    const measure = (wide: number) => wide > 0 && setWidth(Math.max(240, Math.floor(wide)));
    measure(box.current.clientWidth);
    const observer = new ResizeObserver(([entry]) => measure(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const known = useMemo(() => points.filter((p): p is ChartPoint & { value: number } => p.value !== null), [points]);
  const drawing = useMemo(() => {
    if (!known.length) return null;
    let low = Infinity;
    let high = -Infinity;
    for (const p of known) {
      low = Math.min(low, p.value - (p.margin || 0));
      high = Math.max(high, p.value + (p.margin || 0));
    }
    const room = (high - low || Math.abs(high) || 1) * 0.06;
    low = low >= 0 ? Math.max(0, low - room) : low - room;
    high += room;
    const first = known[0].x;
    const last = known[known.length - 1].x;
    const sx = (x: number) =>
      last === first ? (PAD.left + width - PAD.right) / 2 : PAD.left + ((x - first) / (last - first)) * (width - PAD.left - PAD.right);
    const sy = (y: number) => height - PAD.bottom - ((y - low) / (high - low)) * (height - PAD.top - PAD.bottom);
    let path = "";
    let previous: number | null = null;
    for (const p of points) {
      if (p.value === null) {
        previous = null;
        continue;
      }
      path += `${previous === null || p.x - previous > maxStep ? "M" : "L"}${sx(p.x).toFixed(1)},${sy(p.value).toFixed(1)}`;
      previous = p.x;
    }
    const years = ticks(first, last, Math.max(2, Math.floor(width / 110))).filter(Number.isInteger);
    return { sx, sy, path, years: years.length ? years : [Math.floor(first)], levels: ticks(low, high, 4) };
  }, [known, points, width, height, maxStep]);

  if (!drawing) return <div ref={box} className="py-6 text-sm text-[var(--ink-muted)]">There is no figure to draw.</div>;
  const { sx, sy, path, years, levels } = drawing;
  const dots = known.length <= 30;
  const shown = active === null ? null : known[Math.min(active, known.length - 1)];

  function nearest(clientX: number) {
    const at = clientX - (box.current?.getBoundingClientRect().left || 0);
    let best = 0;
    let distance = Infinity;
    known.forEach((p, n) => {
      const away = Math.abs(sx(p.x) - at);
      if (away < distance) [best, distance] = [n, away];
    });
    setActive(best);
  }

  return (
    <div ref={box} className="relative w-full min-w-0 overflow-hidden">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`${title}: ${known.length} values from ${known[0].label} to ${known[known.length - 1].label}. Use the arrow keys to read them.`}
        tabIndex={0}
        className="block outline-none focus-visible:ring-2 focus-visible:ring-[var(--link)]"
        onPointerMove={(e) => nearest(e.clientX)}
        onPointerDown={(e) => nearest(e.clientX)}
        onPointerLeave={() => setActive(null)}
        onBlur={() => setActive(null)}
        onKeyDown={(e) => {
          const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
          if (!step) return;
          e.preventDefault();
          setActive((n) => Math.max(0, Math.min(known.length - 1, (n ?? (step > 0 ? -1 : known.length)) + step)));
        }}
      >
        {levels.map((y) => (
          <g key={y}>
            <line x1={PAD.left} x2={width - PAD.right} y1={sy(y)} y2={sy(y)} stroke="var(--border)" strokeWidth={1} />
            <text x={PAD.left - 8} y={sy(y) + 4} textAnchor="end" fontSize={11} fill="var(--ink-muted)">
              {compact.format(y)}
            </text>
          </g>
        ))}
        {years.map((x) => (
          <text key={x} x={sx(x)} y={height - 8} textAnchor="middle" fontSize={11} fill="var(--ink-muted)">
            {x}
          </text>
        ))}
        {dots &&
          known.map((p) =>
            p.margin ? (
              <line key={`m${p.x}`} x1={sx(p.x)} x2={sx(p.x)} y1={sy(p.value - p.margin)} y2={sy(p.value + p.margin)} stroke="var(--ink-muted)" strokeWidth={1.5} />
            ) : null
          )}
        <path d={path} fill="none" stroke="var(--series)" strokeWidth={2} strokeLinejoin="round" />
        {dots && known.map((p) => <circle key={p.x} cx={sx(p.x)} cy={sy(p.value)} r={4} fill="var(--series)" stroke="var(--surface)" strokeWidth={2} />)}
        {shown && (
          <g pointerEvents="none">
            <line x1={sx(shown.x)} x2={sx(shown.x)} y1={PAD.top} y2={height - PAD.bottom} stroke="var(--ink-muted)" strokeWidth={1} />
            <circle cx={sx(shown.x)} cy={sy(shown.value)} r={5} fill="var(--series)" stroke="var(--surface)" strokeWidth={2} />
          </g>
        )}
      </svg>
      {shown && (
        <div
          role="status"
          className="pointer-events-none absolute top-2 whitespace-nowrap rounded border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1.5 text-xs shadow"
          style={sx(shown.x) > width / 2 ? { right: width - sx(shown.x) + 10 } : { left: sx(shown.x) + 10 }}
        >
          <div className="font-semibold text-[var(--ink)]">{format(shown.value)}</div>
          <div className="text-[var(--ink-muted)]">
            {shown.label}
            {shown.margin ? ` · ± ${format(shown.margin)}` : ""}
          </div>
        </div>
      )}
    </div>
  );
}
