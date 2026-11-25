import { useState } from "react";
import type { PendingDisclosure, PendingRequest } from "../local-api";

// R4/R5: persistent recovery surfaces for the Workspace. Purely
// presentational and exported for DOM tests. NOTHING here retries or
// spends automatically: the confirm button is the only path that sends
// `confirm_possibly_charged: true`, and only on an explicit click.
// R5: the confirm/resume buttons are disabled by the PARENT-controlled
// busy state — a failed confirmation always re-enables them (no
// component-local stuck flag) — and the preserved replay context
// travels with the click (data attributes make it observable in
// static DOM tests).
export function RecoveryBanners({ disclosures, pendingRequest, recoveredFromReceipt, busy, onConfirm, onResume, t }: {
  disclosures: PendingDisclosure[];
  pendingRequest: PendingRequest | null;
  recoveredFromReceipt?: boolean;
  busy: boolean;
  onConfirm: (disclosure: PendingDisclosure) => void;
  onResume: () => void;
  // the parent Workspace passes its own translator (production uses the
  // Intl context; static DOM tests pass a key-passthrough fake)
  t: (key: string) => string;
}) {
  const [declined, setDeclined] = useState(false);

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
              disabled={busy}
              data-confirm-marker={charged!.marker}
              data-confirm-angle={charged!.context?.angle ?? ""}
              data-confirm-seq={charged!.context?.supplement_sequence ?? ""}
              onClick={() => onConfirm(charged!)}
            >
              {t("recovery.confirmCta")}
            </button>
            <button type="button" disabled={busy}
              onClick={() => setDeclined(true)}>
              {t("recovery.declineCta")}
            </button>
          </div>
          {busy ? (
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
            <button type="button" className="primary" disabled={busy}
              onClick={onResume}>
              {t("recovery.resumeCta")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
