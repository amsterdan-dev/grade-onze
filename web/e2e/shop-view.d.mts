import type { Page, Response } from "@playwright/test";
export declare function openShop(page: Page, origin: string): Promise<Response | null>;
export declare function showShop(page: Page, host: string, width: number): Promise<void>;
