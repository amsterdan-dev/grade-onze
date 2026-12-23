import { motion, useReducedMotion } from "motion/react";
import { ArrowDownLeft, RotateCw } from "lucide-react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { SettlementReport } from "../api/journal";
import { amount, running } from "../model/statement";
import { Account } from "./account";
import { Reports } from "./reports";
import { useStatement, type Props } from "./use-statement";

function Net({ report }: { report: SettlementReport }) {
  const reduced = useReducedMotion();
  const { held, sent, confirm, reverse } = running(report.rows);
  const parts = [
    ["Liberado", confirm],
    ["Retido", held],
    ["Repassado", sent],
  ] as const;
  const sum = held + confirm + sent;
  const day = report.daily;
  return (
    <div className="payout-board">
      <section className="payout-current">
        <h2>Liberado para repasse agora</h2>
        <p className="payout-big">{amount(confirm)}</p>
        <div className="payout-bar" aria-hidden="true">
          {sum > 0 &&
            parts.map(([label, value]) => (
              <motion.i
                key={label}
                initial={reduced ? false : { scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
                style={{ flexGrow: value / sum }}
              />
            ))}
        </div>
        <table>
          <caption className="sr-only">Distribuição do saldo de todos os pedidos</caption>
          <tbody>
            {parts.map(([label, value]) => (
              <tr key={label}>
                <th scope="row">
                  <i aria-hidden="true" />
                  {label}
                </th>
                <td>{amount(value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="payout-reverse">
          <ArrowDownLeft aria-hidden="true" size={17} />A reverter{" "}
          <strong>{amount(reverse)}</strong>
        </p>
      </section>
      <section className="payout-daily">
        <h2>Movimentos de {report.day.split("-").reverse().join("/")} (UTC)</h2>
        <table>
          <caption className="sr-only">Fechamento financeiro da loja</caption>
          <tbody>
            <tr>
              <th scope="row">Recebido</th>
              <td>{amount(day.captured_cents)}</td>
            </tr>
            <tr>
              <th scope="row">Devolvido</th>
              <td>{amount(day.refunded_cents)}</td>
            </tr>
            <tr>
              <th scope="row">Comissão líquida</th>
              <td>{amount(day.commission_cents)}</td>
            </tr>
            <tr>
              <th scope="row">Parcela da loja</th>
              <td>{amount(day.seller_cents)}</td>
            </tr>
            <tr>
              <th scope="row">Repasse líquido</th>
              <td>{amount(day.transferred_cents)}</td>
            </tr>
          </tbody>
        </table>
        <p>As reversões entram no dia da confirmação. Um valor negativo reduz o saldo da loja.</p>
      </section>
    </div>
  );
}

export function Settlements(props: Props) {
  const desk = useStatement(props);
  const { query, day, chooseDay, busy, forbidden, pending } = desk;
  const report = query.isError || forbidden ? undefined : query.data;
  return (
    <div className="payouts">
      <header>
        <div>
          <h1>
            Repasses<span>.</span>
          </h1>
          <p className="payout-demo">Simulação local de pagamentos</p>
        </div>
        {!forbidden && (
          <div className="payout-tools">
            <label>
              Fechamento em UTC
              <input
                type="date"
                value={day || report?.day || ""}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(event) => chooseDay(event.target.value)}
                disabled={busy || Boolean(pending)}
              />
            </label>
            <Button
              type="button"
              disabled={busy || Boolean(pending)}
              onClick={() => void query.refetch()}
            >
              <RotateCw aria-hidden="true" size={17} />
              Atualizar
            </Button>
          </div>
        )}
      </header>
      {forbidden ? (
        <p role="alert">Esta conta não tem acesso financeiro nesta loja.</p>
      ) : query.isError ? (
        <p role="alert">Não foi possível consultar os repasses. Atualize o extrato.</p>
      ) : !report ? (
        <p role="status">Consultando o financeiro…</p>
      ) : (
        <>
          <Net report={report} />
          <Reports
            key={report.day}
            {...props}
            day={report.day}
            deny={desk.deny}
            locked={busy || Boolean(pending)}
          />
          <section className="payout-orders" aria-labelledby="payout-orders">
            <h2 id="payout-orders">Extrato por pedido</h2>
            <p>
              A posição atual inclui pendências de outros dias. Abra cada pedido para conferir os
              valores. Nenhuma operação movimenta dinheiro real.
            </p>
            <p role="status" className="payout-response">
              {desk.message}
            </p>
            {!report.rows.length && <p>Quando uma compra for paga, o saldo aparecerá aqui.</p>}
            {report.rows.map((row) => (
              <Account key={row.order_id} row={row} controls={desk} />
            ))}
          </section>
        </>
      )}
    </div>
  );
}
