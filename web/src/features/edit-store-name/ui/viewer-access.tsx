import { Link } from "@tanstack/react-router";
import { ArrowUpRight, Eye } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/shared/ui/button";
import { motionPolicy } from "@/shared/design/motion";

export function ViewerAccess({ busy, logout }: { busy: boolean; logout: () => void }) {
  const reduced = useReducedMotion();
  return (
    <motion.div
      className="viewer-access"
      initial={reduced ? false : { y: 6 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      <h2>
        <Eye aria-hidden="true" size={32} strokeWidth={2.2} />
        Somente leitura
      </h2>
      <p>
        Você pode consultar a vitrine. Para alterar o nome da loja, peça acesso de edição à pessoa
        responsável pela equipe.
      </p>
      <div className="actions">
        <Link to="/">
          Ver vitrine <ArrowUpRight aria-hidden="true" size={20} />
        </Link>
        <Button type="button" variant="secondary" disabled={busy} onClick={logout}>
          Sair
        </Button>
      </div>
    </motion.div>
  );
}
