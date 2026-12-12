import type { InferenceData } from '../types';
export interface PerStepValue {
  visible: boolean;
  observation?: InferenceData;
  interpolated?: boolean;
  x: number;
  y: number;
}

export function interpolateAtStep(
  stepValues: readonly PerStepValue[],
  idxFloat: number,
): PerStepValue {
  const n = stepValues.length;
  if (n === 0) return { visible: false, x: 0, y: 0 };

  const clamped = Math.max(0, Math.min(n - 1, idxFloat));
  const idxLow = Math.min(n - 1, Math.floor(clamped));
  const idxHigh = Math.min(n - 1, idxLow + 1);
  const a = stepValues[idxLow];
  const b = stepValues[idxHigh];

  if (
    clamped === idxLow ||
    !a.visible ||
    !b.visible ||
    (a.observation && a.observation === b.observation)
  )
    return a;

  const frac = clamped - idxLow;
  return {
    visible: true,
    interpolated: true,
    observation: a.observation,
    x: a.x + (b.x - a.x) * frac,
    y: a.y + (b.y - a.y) * frac,
  };
}
