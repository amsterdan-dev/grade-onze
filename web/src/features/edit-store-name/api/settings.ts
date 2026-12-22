import { queryOptions } from "@tanstack/react-query";
import {
  getReadSessionQueryKey,
  readSession,
  getReadSettingsQueryKey,
  readSettings,
  startSession,
  endSession,
  useEditStoreName,
} from "@/api/generated/platform";
import { scoped } from "@/api/scope";
export { startSession, endSession, useEditStoreName };

export function settings(host: string) {
  return queryOptions({
    queryKey: scoped(host, "private", [...getReadSessionQueryKey(), ...getReadSettingsQueryKey()]),
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: 0,
    gcTime: 0,
    queryFn: async ({ signal }) => {
      const session = await readSession({ signal });
      if (session.status !== 200 || session.data.host !== host || !session.data.csrf)
        throw new Error("A sessão não corresponde à loja.");
      if (session.data.role === "viewer")
        return { role: "viewer" as const, csrf: session.data.csrf };
      if (session.data.role !== "editor") throw new Error("Acesso desconhecido.");
      const result = await readSettings({ signal });
      const tag = result.headers.get("etag");
      const csrf = result.headers.get("x-csrf-token");
      if (result.status !== 200 || !tag || !csrf || csrf !== session.data.csrf)
        throw new Error("Consulta incompleta");
      return { ...result.data, role: "editor" as const, tag, csrf };
    },
  });
}
