import { queryOptions } from "@tanstack/react-query";
import type { TeamChallenge, TeamIntent } from "@/api/generated/models";
import {
  beginTeamChange,
  beginTeamCheck,
  completeTeamChange,
  completeTeamCheck,
  getReadTeamAccessQueryKey,
  readTeamAccess,
} from "@/api/generated/platform";
import { scoped } from "@/api/scope";

export type Roster = NonNullable<Awaited<ReturnType<typeof checkIdentity>>>;
export type TeamDecision = Parameters<typeof changeTeam>[0];
export type DecisionReceipt = Awaited<ReturnType<typeof changeTeam>>;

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

async function sign({ mode, options, id }: TeamChallenge, signal: AbortSignal) {
  signal.throwIfAborted();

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
  return { id, credential: { ...answer.toJSON() } };
}

// Direct client calls keep passwords, approvals and the roster out of Query caches.
export async function checkIdentity(password: string, csrf: string, signal: AbortSignal) {
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginTeamCheck({ password }, headers, { signal });
  if (challenge.status !== 200) throw new Error("Desafio indisponível");
  const { mode } = challenge.data;
  const answer = await sign(challenge.data, signal);
  const result = await completeTeamCheck(answer, headers, { signal });
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Resposta inválida");
  if (mode === "register" && result.data.status === "registered") return null;
  if (mode === "verify" && result.data.status === "verified") return result.data.members;
  throw new Error("Operação divergente");
}

const expectedAccess = {
  consultar: "reader",
  editar: "editor",
  transferir: "owner",
  remover: "inactive",
} as const;

export async function changeTeam(
  intent: TeamIntent,
  password: string,
  csrf: string,
  signal: AbortSignal,
) {
  if (intent.host !== window.location.hostname) throw new Error("Loja inválida");
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginTeamChange({ password, intent }, headers, { signal });
  if (challenge.status !== 200 || challenge.data.mode !== "verify")
    throw new Error("Confirmação indisponível");
  const answer = await sign(challenge.data, signal);
  const result = await completeTeamChange({ ...answer, intent }, headers, { signal });
  signal.throwIfAborted();
  if (
    result.status !== 200 ||
    !result.data.reference ||
    result.data.access !== expectedAccess[intent.action]
  )
    throw new Error("Recibo inválido");
  return result.data;
}
