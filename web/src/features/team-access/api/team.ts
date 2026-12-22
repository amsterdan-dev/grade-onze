import { queryOptions } from "@tanstack/react-query";
import {
  beginTeamCheck,
  completeTeamCheck,
  getReadTeamAccessQueryKey,
  readTeamAccess,
} from "@/api/generated/platform";
import { scoped } from "@/api/scope";

export function teamAccess(host: string) {
  return queryOptions({
    queryKey: scoped(host, "private", getReadTeamAccessQueryKey()),
    enabled: host.endsWith(".localhost"),
    staleTime: 0,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    queryFn: async ({ signal }) => {
      const access = await readTeamAccess({ signal });
      return access.status === 200 && access.data.owner === true;
    },
  });
}

export function supportsPasskeys() {
  return (
    window.isSecureContext &&
    typeof PublicKeyCredential !== "undefined" &&
    typeof PublicKeyCredential.parseCreationOptionsFromJSON === "function" &&
    typeof PublicKeyCredential.parseRequestOptionsFromJSON === "function" &&
    typeof PublicKeyCredential.prototype.toJSON === "function"
  );
}

export async function checkIdentity(password: string, csrf: string, signal: AbortSignal) {
  // Direct client calls keep the password, challenge and roster out of Query caches.
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginTeamCheck({ password }, headers, { signal });
  signal.throwIfAborted();
  if (challenge.status !== 200) throw new Error("Desafio indisponível");
  const { mode, options, id } = challenge.data;

  let answer: Credential | null;
  if (mode === "register") {
    const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(
      options as unknown as PublicKeyCredentialCreationOptionsJSON,
    );
    if (publicKey.rp.id !== window.location.hostname) throw new Error("Loja inválida");
    answer = await navigator.credentials.create({ publicKey, signal });
  } else if (mode === "verify") {
    const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(
      options as unknown as PublicKeyCredentialRequestOptionsJSON,
    );
    if (publicKey.rpId !== window.location.hostname) throw new Error("Loja inválida");
    answer = await navigator.credentials.get({ publicKey, signal });
  } else {
    throw new Error("Operação desconhecida");
  }
  signal.throwIfAborted();
  if (!(answer instanceof PublicKeyCredential)) throw new Error("Chave indisponível");

  const result = await completeTeamCheck({ id, credential: { ...answer.toJSON() } }, headers, {
    signal,
  });
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Resposta inválida");
  if (mode === "register" && result.data.status === "registered") return null;
  if (mode === "verify" && result.data.status === "verified") return result.data.members;
  throw new Error("Operação divergente");
}
