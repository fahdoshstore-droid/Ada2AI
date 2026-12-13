import { useId, useState, type KeyboardEvent } from "react";
import { REGION_BY_ID, type MuscleRegion } from "../lib/muscles";

/**
 * Stylised front/back body map. Original artwork (no third-party assets).
 * Each region is authored once for the body's right half and mirrored for the left.
 *
 * Two modes:
 *  - interactive (picker): pass `onSelect`; regions in `available` are clickable.
 *  - read-only (exercise detail): pass `primary` / `secondary`; nothing is clickable.
 */

const VIEW_W = 220;
const VIEW_H = 440;
const MIRROR = `translate(${VIEW_W} 0) scale(-1 1)`;

/** Silhouette (right half, mirrored). */
const BODY_HALF =
  "M110 60 L130 62 L156 70 L180 78 L188 96 L189 132 L188 162 L198 204 L201 238 L202 258 L190 264 L184 242 L178 224 L170 196 L167 164 L166 128 L156 118 L150 128 L148 164 L146 204 L155 232 L158 266 L161 300 L156 342 L158 374 L152 408 L152 428 L124 432 L128 408 L124 374 L120 342 L116 300 L111 266 L110 262 Z";

type PathMap = Partial<Record<MuscleRegion, string>>;

const FRONT: PathMap = {
  traps: "M110 58 L130 62 L153 72 L150 77 L132 74 L110 70 Z",
  chest: "M112 78 L138 80 L152 88 L156 104 L150 120 L134 128 L112 124 Z",
  front_delts: "M152 76 L168 74 L174 84 L172 104 L176 118 L164 118 L156 106 L153 90 Z",
  side_delts: "M168 74 L181 79 L188 96 L187 114 L176 118 L172 104 L174 84 Z",
  biceps: "M166 122 L187 116 L189 158 L170 162 Z",
  forearms: "M170 168 L189 166 L199 232 L185 240 Z",
  abs: "M112 131 L134 133 L136 170 L134 210 L112 218 Z",
  quads: "M114 256 L156 240 L160 298 L153 340 L128 340 L118 300 Z",
  calves: "M128 350 L152 348 L155 374 L149 406 L131 404 L128 374 Z",
};

const BACK: PathMap = {
  traps: "M110 58 L130 62 L154 72 L144 94 L128 106 L110 118 Z",
  rear_delts: "M152 76 L168 74 L181 79 L188 96 L187 114 L176 118 L164 116 L156 104 L153 90 Z",
  upper_back: "M110 122 L128 110 L144 98 L152 114 L150 136 L134 148 L110 154 Z",
  lats: "M153 118 L158 125 L154 160 L144 198 L126 206 L124 182 L136 156 L151 140 Z",
  lower_back: "M110 158 L132 153 L126 182 L128 208 L110 214 Z",
  triceps: "M166 122 L187 116 L189 158 L170 162 Z",
  forearms: "M170 168 L189 166 L199 232 L185 240 Z",
  glutes: "M110 218 L130 211 L152 221 L158 244 L148 264 L110 268 Z",
  hamstrings: "M112 273 L153 269 L161 300 L153 340 L128 340 L118 304 Z",
  calves: "M126 349 L152 347 L156 374 L149 408 L131 406 L125 376 Z",
};

/** Non-interactive anatomical hints so the figure reads as a body. */
function Decor({ view }: { view: "front" | "back" }) {
  const line = "stroke-white/[0.07] fill-none";
  return view === "front" ? (
    <g className={line} strokeWidth={1} pointerEvents="none">
      <path d="M110 131 V218" />
      <path d="M112 152 H135 M112 174 H136 M112 196 H135" />
      <path d="M110 80 V124" />
    </g>
  ) : (
    <g className={line} strokeWidth={1} pointerEvents="none">
      <path d="M110 58 V214" />
      <path d="M110 216 V268" />
    </g>
  );
}

type Tone = "idle" | "available" | "hover" | "selected" | "primary" | "secondary";

const TONE_CLASS: Record<Tone, string> = {
  idle: "fill-white/[0.045] stroke-white/[0.08]",
  available: "fill-ada-teal/[0.10] stroke-ada-teal/30 cursor-pointer",
  hover: "fill-ada-teal/[0.34] stroke-ada-teal/80 cursor-pointer",
  selected: "fill-ada-teal/[0.62] stroke-ada-teal",
  primary: "fill-ada-teal/[0.72] stroke-ada-teal",
  secondary: "fill-ada-teal/[0.26] stroke-ada-teal/50",
};

function Body({
  view,
  toneOf,
  interactive,
  onHover,
  onPick,
  labelOf,
}: {
  view: "front" | "back";
  toneOf: (region: MuscleRegion) => Tone;
  interactive: (region: MuscleRegion) => boolean;
  onHover: (region: MuscleRegion | null) => void;
  onPick: (region: MuscleRegion) => void;
  labelOf: (region: MuscleRegion) => string;
}) {
  const paths = view === "front" ? FRONT : BACK;
  const glowId = useId();
  return (
    <svg
      viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
      className="h-full w-full"
      role="group"
      aria-label={view === "front" ? "Body, front view" : "Body, back view"}
    >
      <defs>
        <filter id={glowId} x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="3" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* silhouette */}
      <g className="fill-[#0F161A] stroke-white/[0.07]" strokeWidth={1} strokeLinejoin="round" pointerEvents="none">
        <path d={BODY_HALF} />
        <path d={BODY_HALF} transform={MIRROR} />
        <circle cx={110} cy={30} r={19} />
        <path d="M99 46 L121 46 L124 64 L96 64 Z" />
      </g>
      <Decor view={view} />

      {/* regions */}
      {(Object.keys(paths) as MuscleRegion[]).map((region) => {
        const d = paths[region]!;
        const tone = toneOf(region);
        const can = interactive(region);
        const glow = tone === "selected" || tone === "primary" || tone === "hover";
        const common = {
          className: `${TONE_CLASS[tone]} transition-[fill,stroke] duration-300 outline-none`,
          strokeWidth: 1.25,
          strokeLinejoin: "round" as const,
          filter: glow ? `url(#${glowId})` : undefined,
        };
        const handlers = can
          ? {
              role: "button" as const,
              tabIndex: 0,
              "aria-label": labelOf(region),
              onMouseEnter: () => onHover(region),
              onMouseLeave: () => onHover(null),
              onFocus: () => onHover(region),
              onBlur: () => onHover(null),
              onClick: () => onPick(region),
              onKeyDown: (event: KeyboardEvent<SVGGElement>) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onPick(region);
                }
              },
            }
          : { "aria-hidden": true as const };
        return (
          <g key={region} {...handlers}>
            <path d={d} {...common} />
            <path d={d} transform={MIRROR} {...common} />
          </g>
        );
      })}
    </svg>
  );
}

export interface MuscleMapProps {
  /** Interactive mode: regions that have at least one exercise. */
  available?: ReadonlySet<MuscleRegion>;
  /** Interactive mode: currently selected region. */
  selected?: MuscleRegion | null;
  onSelect?: (region: MuscleRegion | null) => void;
  /** Read-only mode: highlighted regions. */
  primary?: readonly MuscleRegion[];
  secondary?: readonly MuscleRegion[];
  /** Exercises per region, shown in the hover label (interactive mode). */
  counts?: Partial<Record<MuscleRegion, number>>;
  className?: string;
  /** Hide the hover/selection caption (used in tight spaces). */
  hideCaption?: boolean;
  /** Figure width cap per body: "md" 150px (default), "sm" 112px. */
  size?: "md" | "sm";
}

export function MuscleMap({
  available,
  selected = null,
  onSelect,
  primary = [],
  secondary = [],
  counts,
  className = "",
  hideCaption = false,
  size = "md",
}: MuscleMapProps) {
  const [hover, setHover] = useState<MuscleRegion | null>(null);
  const interactiveMode = typeof onSelect === "function";

  const toneOf = (region: MuscleRegion): Tone => {
    if (interactiveMode) {
      if (selected === region) return "selected";
      if (!available?.has(region)) return "idle";
      return hover === region ? "hover" : "available";
    }
    if (primary.includes(region)) return "primary";
    if (secondary.includes(region)) return "secondary";
    return "idle";
  };

  const isInteractive = (region: MuscleRegion) => interactiveMode && Boolean(available?.has(region));
  const labelOf = (region: MuscleRegion) => {
    const meta = REGION_BY_ID[region];
    const n = counts?.[region];
    return n != null ? `${meta.label} — ${n} exercise${n === 1 ? "" : "s"}` : meta.label;
  };

  const shown = hover ?? selected;
  const caption = shown ? REGION_BY_ID[shown] : null;

  return (
    <div className={className}>
      <div className="grid grid-cols-2 gap-1">
        {(["front", "back"] as const).map((view) => (
          <figure key={view} className="m-0 min-w-0">
            <div className={`mx-auto aspect-[220/440] w-full ${size === "sm" ? "max-w-[112px]" : "max-w-[150px]"}`}>
              <Body
                view={view}
                toneOf={toneOf}
                interactive={isInteractive}
                onHover={setHover}
                onPick={(region) => onSelect?.(selected === region ? null : region)}
                labelOf={labelOf}
              />
            </div>
            <figcaption className="mt-1 text-center text-[10px] font-medium uppercase tracking-wider text-ada-faint">
              {view}
            </figcaption>
          </figure>
        ))}
      </div>
      {!hideCaption ? (
        <div className="mt-2 min-h-[2.5rem] text-center" aria-live="polite">
          {caption ? (
            <>
              <div className="text-sm font-semibold text-ada-text">
                {caption.label}
                <span className="mx-2 text-xs font-normal text-ada-teal" dir="rtl">
                  {caption.labelAr}
                </span>
              </div>
              {counts && shown ? (
                <div className="font-mono-num text-xs text-ada-muted">
                  {counts[shown] ?? 0} exercise{(counts[shown] ?? 0) === 1 ? "" : "s"}
                </div>
              ) : null}
            </>
          ) : interactiveMode ? (
            <div className="text-xs text-ada-muted">Tap a muscle to filter exercises</div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
