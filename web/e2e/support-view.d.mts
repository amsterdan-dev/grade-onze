import type { Page } from "@playwright/test";
export function supportSamples(page: Page, agent: boolean, firstIncident?: boolean): Promise<void>;
export function openSupport(page: Page, number: number, host: string): Promise<void>;
export function showSupport(page: Page, width: number): Promise<void>;
