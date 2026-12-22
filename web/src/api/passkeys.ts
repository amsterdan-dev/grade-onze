import type { TeamChallenge } from "./generated/models";

export function supportsPasskeys() {
  return (
    window.isSecureContext &&
    typeof PublicKeyCredential !== "undefined" &&
    typeof PublicKeyCredential.parseCreationOptionsFromJSON === "function" &&
    typeof PublicKeyCredential.parseRequestOptionsFromJSON === "function" &&
    typeof PublicKeyCredential.prototype.toJSON === "function"
  );
}

export async function sign({ mode, options, id }: TeamChallenge, signal: AbortSignal) {
  signal.throwIfAborted();

  let answer: Credential | null;
  if (mode === "register") {
    const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(
      options as unknown as PublicKeyCredentialCreationOptionsJSON,
    );
    if (publicKey.rp.id !== window.location.hostname) throw new Error("Origem inválida");
    answer = await navigator.credentials.create({ publicKey, signal });
  } else if (mode === "verify") {
    const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(
      options as unknown as PublicKeyCredentialRequestOptionsJSON,
    );
    if (publicKey.rpId !== window.location.hostname) throw new Error("Origem inválida");
    answer = await navigator.credentials.get({ publicKey, signal });
  } else {
    throw new Error("Operação desconhecida");
  }
  signal.throwIfAborted();
  if (!(answer instanceof PublicKeyCredential)) throw new Error("Chave indisponível");
  return { id, credential: { ...answer.toJSON() } };
}
