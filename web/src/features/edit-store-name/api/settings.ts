import { queryOptions } from "@tanstack/react-query";
import {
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
    queryKey: scoped(host, "private", getReadSettingsQueryKey()),
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: 0,
    gcTime: 0,
    queryFn: async ({ signal }) => {
      const result = await readSettings({ signal });
      const tag = result.headers.get("etag");
      const csrf = result.headers.get("x-csrf-token");
      if (result.status !== 200 || !tag || !csrf) throw new Error("Consulta incompleta");
      return { ...result.data, tag, csrf };
    },
  });
}
