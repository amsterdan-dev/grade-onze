import type { CampaignAction } from "../api/office";

// Match the API's treatment of absent optional fields. Reordering a nested
// proposal or rebuilding the same adjustment must not create another charge.
function identity(input: CampaignAction) {
  return JSON.stringify(input, (_key, value: unknown) => {
    if (value === null) return undefined;
    if (typeof value !== "object" || Array.isArray(value)) return value;
    const fields = value as Record<string, unknown>;
    return Object.fromEntries(
      Object.keys(fields)
        .sort()
        .map((key) => [key, fields[key]]),
    );
  });
}

// One instance per authenticated visit, shared across that visit's campaigns.
export class PendingCommands {
  readonly #campaigns = new Map<string, Map<string, string>>();

  begin(id: string, input: CampaignAction): string {
    const commands = this.#campaigns.get(id) ?? new Map<string, string>();
    const signature = identity(input);
    const previous = commands.get(signature);
    if (previous) return previous;
    const key = crypto.randomUUID();
    commands.set(signature, key);
    this.#campaigns.set(id, commands);
    return key;
  }

  done(id: string, input: CampaignAction): void {
    const commands = this.#campaigns.get(id);
    if (!commands) return;
    commands.delete(identity(input));
    if (commands.size === 0) this.#campaigns.delete(id);
  }

  pending(id: string): boolean {
    return this.#campaigns.has(id);
  }
}
