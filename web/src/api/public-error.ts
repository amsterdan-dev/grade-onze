import { notFound } from "@tanstack/react-router";
import { ApiError } from "./transport";

// Route data is serialized into a public document. Keep upstream details private.
export function publicPageFailure(error: unknown): never {
  if (error instanceof ApiError && error.status === 404) throw notFound();
  throw new Error("Loja indisponível");
}
