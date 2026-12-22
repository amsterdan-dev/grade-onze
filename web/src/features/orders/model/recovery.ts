export type Attempt = {
  intent: string;
  phase: "checking" | "unavailable" | "absent" | "confirmed";
  generation: number;
  order: string | null;
};

type Result = { intent: string; generation: number; order: string | null | undefined };

export function advance(current: Attempt, result: Result): Attempt {
  if (result.intent !== current.intent || result.generation < current.generation || current.order)
    return current;
  const phase =
    result.order === undefined ? "unavailable" : result.order === null ? "absent" : "confirmed";
  return { ...current, generation: result.generation, order: result.order ?? null, phase };
}
