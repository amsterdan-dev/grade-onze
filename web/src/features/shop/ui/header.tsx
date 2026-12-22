import { LogOut, ReceiptText, Store } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { Account } from "./use-account";
import { useInteractive } from "./use-interactive";

type Props = {
  account: Account;
  name: string;
  host: string;
  orders: (scope: "personal" | "store") => void;
  back?: () => void;
};

export function ShopHeader({ account, name, host, orders, back }: Props) {
  const { session, busy, notice } = account;
  const ready = useInteractive();
  return (
    <div className="shop-account" data-store={host}>
      <div className="shop-account-row">
        <p>
          <bdi>{name}</bdi> <span>{host}</span>
        </p>
        <div className="actions">
          {back && (
            <Button type="button" variant="secondary" onClick={back}>
              Ver a coleção
            </Button>
          )}
          {session ? (
            <>
              <Button type="button" variant="secondary" onClick={() => orders("personal")}>
                <ReceiptText aria-hidden="true" size={16} /> Meus pedidos
              </Button>
              {session.role === "editor" && (
                <Button type="button" variant="secondary" onClick={() => orders("store")}>
                  <Store aria-hidden="true" size={16} /> Vendas da loja
                </Button>
              )}
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => void account.logout()}
              >
                <LogOut aria-hidden="true" size={16} /> Sair
              </Button>
            </>
          ) : (
            <Button
              type="button"
              variant="secondary"
              disabled={!ready || busy}
              onClick={account.signIn}
            >
              Entrar
            </Button>
          )}
        </div>
      </div>
      {!account.open && notice && (
        <p className="shop-notice" role="status">
          {notice}
        </p>
      )}
      {account.open && <SignIn host={host} account={account} />}
    </div>
  );
}

function SignIn({ host, account }: Pick<Props, "host" | "account">) {
  const modal = useRef<HTMLDialogElement>(null);
  const reduced = useReducedMotion();
  useLayoutEffect(() => {
    const dialog = modal.current;
    if (!dialog) return;
    dialog.showModal();
    dialog.querySelector("input")?.focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={modal}
      className="shop-login"
      aria-labelledby="shop-login-title"
      onCancel={(event) => {
        event.preventDefault();
        account.close();
      }}
    >
      <motion.form
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        onSubmit={(event) => {
          event.preventDefault();
          void account.login(event.currentTarget);
        }}
      >
        <p>{host}</p>
        <h2 id="shop-login-title">Sua conta</h2>
        <label>
          E-mail
          <input name="email" type="email" autoComplete="username" required />
        </label>
        <label>
          Senha
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {account.notice && <p role="alert">{account.notice}</p>}
        <div className="actions">
          <Button type="submit" disabled={account.busy}>
            {account.busy ? "Entrando…" : "Entrar na loja"}
          </Button>
          <Button type="button" variant="secondary" disabled={account.busy} onClick={account.close}>
            Cancelar
          </Button>
        </div>
      </motion.form>
    </dialog>
  );
}
