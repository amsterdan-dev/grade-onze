import { createIsomorphicFn } from "@tanstack/react-start";
import type { Problem } from "./generated/models/problem";
import { updateStoreSession } from "./session";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly problem: Problem,
    readonly headers: Headers,
  ) {
    super(problem.title);
  }
}

const send = createIsomorphicFn()
  .server(async (path: string, init: RequestInit) => {
    const { publicRequest } = await import("./public.server");
    return publicRequest(path, init);
  })
  .client(async (path: string, init: RequestInit) => {
    const response = await fetch(path, { ...init, credentials: "same-origin", redirect: "error" });
    updateStoreSession(path, init.method, response);
    return response;
  });

export async function transport<T>(path: string, options: RequestInit = {}): Promise<T> {
  if (!path.startsWith("/api/")) throw new Error("Destino fora da API");
  const response = await send(path, options);
  const { status, headers } = response;
  const data: unknown = status === 204 ? undefined : await response.json();
  if (!response.ok) {
    const problem = data as Problem;
    if (
      typeof problem?.code !== "string" ||
      typeof problem.title !== "string" ||
      problem.status !== status
    )
      throw new Error("Resposta inesperada da API");
    throw new ApiError(status, problem, headers);
  }
  return { data, status, headers } as T;
}
