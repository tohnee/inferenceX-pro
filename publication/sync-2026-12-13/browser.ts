import { createElement } from "../../InferenceX-app/packages/app/node_modules/react";
import { createRoot } from "../../InferenceX-app/packages/app/node_modules/react-dom/client";
import { ChartHover } from "../../InferenceX-app/packages/app/src/components/inference/agentic-point/chart-hover";
import { buildReplayTimeline } from "../../InferenceX-app/packages/app/src/components/inference/replay/buildReplayTimeline";
import { buildFrameData } from "../../InferenceX-app/packages/app/src/components/inference/replay/replayFrameData";

// In-memory page. The five API records are read from the frozen December catalog.
const rows = window.samples;
function replay(ids: number[], axis = "y_tpPerGpu", basis = "total") {
  return buildReplayTimeline(
    ids.map((i) => rows[i]),
    { chartType: "interactivity", x: "median_intvty", y: "tput_per_gpu" },
    axis,
    null,
    ["fp4"],
    basis,
    "total",
    "p90",
  );
}
const timeline = replay([439228, 439270, 439524]);
const frames = [0, 1].map((t) => buildFrameData(timeline, t).map((p) => [Number(p.id), p.y]));
const deployed = buildFrameData(replay([439309], "y_outputTputPerGpu"), 0)[0].y;
const uncached = buildFrameData(replay([439222], "y_tpPerGpu", "uncached"), 0)[0].y;
window.projection = { deployed, uncached, frames, dates: timeline.dates };
const rates = window.counters;
createRoot(document.getElementById("app")).render(
  createElement(ChartHover, {
    width: 600,
    height: 240,
    pad: { left: 20, right: 20, top: 20, bottom: 20 },
    ariaLabel: "AgentX",
    keyboardSteps: rates.length,
    resolve: (fraction: number) => {
      const [point, value] = rates[Math.min(rates.length - 1, Math.floor(fraction * rates.length))];
      return { items: [{ label: point, value: value.toFixed(9), color: "blue" }] };
    },
    children: createElement("polyline", {
      points: rates.map(([, v], i) => [90 + i * 140, 200 - (v - 0.95) * 10000].join(",")).join(" "),
      stroke: "blue",
      fill: "none",
    }),
  }),
);
