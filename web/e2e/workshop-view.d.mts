import type { Page } from "@playwright/test";
export declare function showWorkshop(
  page: Page,
  width: number,
  role: "captain" | "editor",
): Promise<void>;
