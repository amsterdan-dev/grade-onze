import { KeyRound, PencilLine, ShieldCheck, UserRoundMinus } from "lucide-react";
import { useEffect, useRef, useState, type Ref } from "react";
import type { RosterMember, TeamChangeReceipt, TeamIntent } from "@/api/generated/models";
import { Button } from "@/shared/ui/button";

const actions = {
  editar: {
    label: "Permitir edição",
    confirm: "Confirmar edição",
    effect: "A pessoa poderá editar o nome público da loja depois de entrar novamente.",
  },
  consultar: {
    label: "Retirar edição",
    confirm: "Confirmar somente leitura",
    effect: "A pessoa perderá a edição do nome da loja. Ao entrar novamente, terá somente leitura.",
  },
  remover: {
    label: "Remover da equipe",
    confirm: "Confirmar remoção",
    effect: "A pessoa perderá o acesso à loja. Você não poderá convidar esse endereço de novo.",
  },
  transferir: {
    label: "Transferir titularidade",
    confirm: "Confirmar transferência",
    effect:
      "A pessoa assumirá a equipe e você perderá a gestão. As duas contas ficarão em leitura, as sessões serão encerradas e os convites pendentes da equipe serão cancelados.",
  },
};

type ListProps = {
  host: string;
  members: RosterMember[];
  review: (intent: TeamIntent) => void;
};

export function RosterList({ host, members, review }: ListProps) {
  if (members.length === 0) return <p>Nenhuma outra pessoa na equipe.</p>;
  return (
    <>
      <p>
        Você tem um minuto para consultar a lista e revisar uma mudança. Sair desta aba fecha a
        equipe.
      </p>
      <ol className="team-roster">
        {members.map(({ email, role, preview }, index) => {
          const access = role === "editor" ? "consultar" : "editar";
          const select = (action: TeamIntent["action"]) =>
            review({ host, recipient: email, preview, action });
          return (
            <li key={email}>
              <span className="team-number" aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              <bdi>{email}</bdi>
              <b>{role === "editor" ? "Edição" : "Leitura"}</b>
              <div className="team-actions" role="group" aria-label={email}>
                <Button type="button" variant="secondary" onClick={() => select(access)}>
                  <PencilLine aria-hidden="true" size={18} />
                  {actions[access].label}
                </Button>
                <Button type="button" variant="secondary" onClick={() => select("remover")}>
                  <UserRoundMinus aria-hidden="true" size={18} />
                  {actions.remover.label}
                </Button>
                <Button type="button" variant="secondary" onClick={() => select("transferir")}>
                  <ShieldCheck aria-hidden="true" size={18} />
                  {actions.transferir.label}
                </Button>
              </div>
            </li>
          );
        })}
      </ol>
    </>
  );
}

type ReviewProps = {
  intent: TeamIntent;
  busy: boolean;
  password: Ref<HTMLInputElement>;
  cancel: () => void;
  confirm: () => void;
};

export function Review({ intent, busy, password, cancel, confirm }: ReviewProps) {
  const [address, setAddress] = useState("");
  const { action, recipient, host } = intent;
  const decision = actions[action];
  const requiresAddress = action === "transferir" || action === "remover";
  const ready = !requiresAddress || address === host;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (ready && !busy) confirm();
      }}
      aria-busy={busy}
    >
      <div className="team-decision">
        <strong>{decision.label}</strong>
        <bdi>{recipient}</bdi>
        <p>{decision.effect}</p>
      </div>
      {requiresAddress && (
        <>
          <p id="team-address">
            Para confirmar a loja, digite <strong>{host}</strong>.
          </p>
          <label>
            Endereço da loja
            <input
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              aria-describedby="team-address"
              required
              readOnly={busy}
              value={address}
              onChange={(event) => setAddress(event.target.value)}
            />
          </label>
        </>
      )}
      <p>Confirme esta mudança com sua senha e a chave de acesso da loja.</p>
      <label>
        Senha atual
        <input
          ref={password}
          type="password"
          autoComplete="current-password"
          required
          readOnly={busy}
        />
      </label>
      <div className="actions">
        <Button type="submit" disabled={busy || !ready}>
          <KeyRound aria-hidden="true" size={20} />
          {busy ? "Aguardando confirmação…" : decision.confirm}
        </Button>
        <Button type="button" disabled={busy} variant="secondary" onClick={cancel}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}

const outcomes = {
  reader: "A pessoa agora tem somente leitura.",
  editor: "A pessoa agora pode editar o nome da loja.",
  inactive: "O acesso da pessoa à loja foi encerrado.",
  owner: "Sua sessão foi encerrada. Entre novamente para consultar a loja.",
};

export function Receipt({ access, reference }: TeamChangeReceipt) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  return (
    <div className="team-receipt">
      <h2 ref={heading} tabIndex={-1}>
        {access === "owner" ? "Titularidade transferida" : "Alteração confirmada"}
      </h2>
      <p>{outcomes[access]}</p>
      <p>Guarde a referência do recibo.</p>
      <strong>{reference}</strong>
    </div>
  );
}
