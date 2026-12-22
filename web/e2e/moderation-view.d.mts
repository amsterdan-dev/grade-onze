import type { Locator, Page } from "@playwright/test";
export declare function showConfirmation(page: Page): Promise<Locator>;
export declare function showListingQueue(page: Page, width?: number): Promise<void>;
export declare function showHold(page: Page): Promise<Locator>;
