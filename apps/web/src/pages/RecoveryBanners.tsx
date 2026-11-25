import { useRef, useState } from "react";
import type { PendingDisclosure, PendingRequest } from "../local-api";

// R4/R5: persistent recovery surfaces for the Workspace. Purely
// presentational and exported for DOM tests. NOTHING here retries or
// spends automatically: the confirm button is the only path that sends
// `confirm_possibly_charged: true`, and only on an explicit click.
// R6: recovery progress is ACTION-SPECIFIC — `activeAction` is
// "recovery-confirm" | "recovery-resume" | null (set by the parent),
// so ordinary workspace actions NEVER show a charged-call progress
// message; a failed action clears it and re-enables the buttons; a
// synchronous double-click guard suppresses rapid repeat clicks in
// one tab while the server-side marker binding stays authoritative
// across tabs.
export function RecoveryBanners({ disclosures, pendingRequest, recoveredFromReceipt, activeAction, onConfirm, onResume, t }: {
  disclosures: PendingDisclosure[];
  pendingRequest: PendingRequest | null;
  recoveredFromReceipt?: boolean;
  activeAction: "recovery-confirm" | "recovery-resume" | null;
  onConfirm: (disclosure: PendingDisclosure) => void;
  onResume: () => void;
  // the parent Workspace passes its own translator (production uses the
  // Intl context; static DOM tests pass a key-passthrough fake)
  t: (key: string) => string;
}) {
  const [declined, setDeclined] = useState(false);
  // one synchronous click per action: suppressed until the parent
  // clears activeAction (or immediately after the callback returns if
  // the parent keeps it set — the guard only blocks same-tick repeats)
  const clickGuard = useRef(false);
  const guarded = (fn: () => void) => () => {
    if (clickGuard.current || activeAction !== null) return;
    clickGuard.current = true;
    try {
      fn();
    } finally {
      clickGuard.current = false;
    }
  };

  const charged = disclosures.find(
    (d) => d.code === "provider.possibly_charged_result_not_saved");
  const showCharged = charged !== null && charged !== undefined && !declined;
  const showPending = pendingRequest !== null && pendingRequest !== undefined;

  return (
    <div className="recovery-banners">
      {recoveredFromReceipt ? (
        <p className="note" role="status">{t("recovery.recoveredNote")}</p>
      ) : null}

      {showCharged ? (
        <div className="confirm-box" role="alert">
          <p className="confirm-title">{t("recovery.chargedTitle")}</p>
          <p>{charged!.message || t("recovery.chargedBody")}</p>
          <p className="muted">{t("recovery.chargedBody")}</p>
          {!charged!.context ? (
            <p className="muted">{t("recovery.noContextNote")}</p>
          ) : null}
          {charged!.context?.angle ? (
            <p className="muted">{t("recovery.preservedAngle")}: {charged!.context.angle}</p>
          ) : null}
          {charged!.context?.supplement_sequence != null ? (
            <p className="muted">{t("recovery.pendingSupplement")}
              {" "}#{charged!.context.supplement_sequence}</p>
          ) : null}
          <div className="action-row">
            <button
              type="button"
              className="primary"
              disabled={activeAction !== null}
              data-confirm-marker={charged!.marker}
              data-confirm-angle={charged!.context?.angle ?? ""}
              data-confirm-seq={charged!.context?.supplement_sequence ?? ""}
              onClick={guarded(() => onConfirm(charged!))}
            >
              {t("recovery.confirmCta")}
            </button>
            <button type="button" disabled={activeAction !== null}
              onClick={() => setDeclined(true)}>
              {t("recovery.declineCta")}
            </button>
          </div>
          {activeAction === "recovery-confirm" ? (
            <p className="working" role="status" aria-busy="true">
              <progress aria-hidden="true" /> {t("recovery.confirming")}
            </p>
          ) : null}
        </div>
      ) : null}

      {showPending ? (
        <div className="note" role="note">
          <p>{pendingRequest.message || t("recovery.pendingBody")}</p>
          {pendingRequest.angle ? (
            <p className="muted">{t("read.angle")}: {pendingRequest.angle}</p>
          ) : null}
          {pendingRequest.supplement_sequence != null ? (
            <p className="muted">{t("recovery.pendingSupplement")}
              {" "}#{pendingRequest.supplement_sequence}</p>
          ) : null}
          <div className="action-row">
            <button type="button" className="primary"
              disabled={activeAction !== null}
              onClick={guarded(onResume)}>
              {t("recovery.resumeCta")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
