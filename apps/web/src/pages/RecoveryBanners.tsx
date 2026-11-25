import { useState } from "react";
import type { PendingDisclosure, PendingRequest } from "../local-api";

// R4: persistent recovery surfaces for the Workspace. Purely
// presentational and exported for DOM tests. NOTHING here retries or
// spends automatically: the confirm button is the only path that sends
// `confirm_possibly_charged: true`, and only on an explicit click.
export function RecoveryBanners({ disclosures, pendingRequest, recoveredFromReceipt, onConfirm, onResume, t }: {
  disclosures: PendingDisclosure[];
  pendingRequest: PendingRequest | null;
  recoveredFromReceipt?: boolean;
  onConfirm: () => void;
  onResume: () => void;
  // the parent Workspace passes its own translator (production uses the
  // Intl context; static DOM tests pass a key-passthrough fake)
  t: (key: string) => string;
}) {
  const [declined, setDeclined] = useState(false);
  const [confirming, setConfirming] = useState(false);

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
          <div className="action-row">
            <button type="button" className="primary" disabled={confirming}
              onClick={() => { setConfirming(true); onConfirm(); }}>
              {t("recovery.confirmCta")}
            </button>
            <button type="button" disabled={confirming}
              onClick={() => setDeclined(true)}>
              {t("recovery.declineCta")}
            </button>
          </div>
          {confirming ? (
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
            <button type="button" className="primary" onClick={onResume}>
              {t("recovery.resumeCta")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
