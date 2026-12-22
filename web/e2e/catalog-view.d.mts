import type { Page } from "@playwright/test";
export declare function openCatalog(page: Page, held?: boolean): Promise<void>;
export declare function reviewOffer(page: Page): Promise<void>;
export declare function createShirt(page: Page): Promise<void>;
export declare function showVisitor(page: Page, sku: string): Promise<void>;
