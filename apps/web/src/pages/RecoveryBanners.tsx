import { useRef, useState } from "react";
import type { PendingDisclosure, PendingRequest } from "../local-api";

// R4/R5: persistent recovery surfaces for the Workspace. Purely
// presentational and exported for DOM tests. NOTHING here retries or
// spends automatically: the confirm button is the only path that sends
// `confirm_possibly_charged: true`, and only on an explicit click.
// R6: recovery progress is ACTION-SPECIFIC — `activeAction` is
// "recovery-confirm" | "recovery-resume" | null (set by the parent),
// so ordinary workspace actions NEVER show a charged-call progress
// message; a failed action clears it and re-enables the buttons.
// R7: controls are disabled when `busy || activeAction !== null` —
// ordinary mutations disable them but never display charged progress —
// and the synchronous click guard stays CLAIMED until the onClick
// Promise settles (one-tab rapid double-click sends exactly one
// request; two-tab protection remains server-authoritative).
export function RecoveryBanners({ disclosures, pendingRequest, recoveredFromReceipt, busy, activeAction, onConfirm, onResume, t }: {
  disclosures: PendingDisclosure[];
  pendingRequest: PendingRequest | null;
  recoveredFromReceipt?: boolean;
  busy: boolean;
  activeAction: "recovery-confirm" | "recovery-resume" | null;
  onConfirm: (disclosure: PendingDisclosure) => Promise<unknown> | void;
  onResume: () => Promise<unknown> | void;
  // the parent Workspace passes its own translator (production uses the
  // Intl context; static DOM tests pass a key-passthrough fake)
  t: (key: string) => string;
}) {
  const [declined, setDeclined] = useState(false);
  const controlsDisabled = busy || activeAction !== null;
  // R7: the guard stays claimed until the returned Promise settles —
  // released in `finally`, so a failure also re-enables the controls.
  const clickGuard = useRef(false);
  const guarded = (fn: () => Promise<unknown> | void) => () => {
    if (clickGuard.current || controlsDisabled) return;
    clickGuard.current = true;
    try {
      // the parent's action() handles its own errors (typed error
      // rendering); the guard chain only guarantees release-on-settle
      void Promise.resolve(fn())
        .finally(() => { clickGuard.current = false; })
        .catch(() => { clickGuard.current = false; });
    } catch (err) {
      clickGuard.current = false;
      throw err;
    }
  };

  // R11 (OD-P1-UX-01-R11 clause 4): explicit ACTIVE selection. The
  // confirmable banner is the disclosure carrying a structurally valid
  // replay context (toPendingDisclosure already degrades malformed
  // contexts to null) — the ACTIVE marker. corrupt/context_null
  // disclosures are DEFERRED: they render only when no active
  // disclosure exists, so filename ordering can never bind the visible
  // confirm button to a marker the server cannot safely replay. After
  // the active disclosure is handled (confirmed or declined), the
  // deferred ones render on the next pass/reload.
  const activeDisclosure = disclosures.find(
    (d) => d.code === "provider.possibly_charged_result_not_saved"
      && d.context != null) ?? null;
  const deferred = activeDisclosure !== null
    ? []
    : disclosures.filter(
      (d) => d.code === "provider.possibly_charged_result_not_saved");
  const charged = activeDisclosure ?? deferred[0] ?? null;
  const showCharged = charged !== null && !declined;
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
              disabled={controlsDisabled}
              data-confirm-marker={charged!.marker}
              data-confirm-angle={charged!.context?.angle ?? ""}
              data-confirm-seq={charged!.context?.supplement_sequence ?? ""}
              onClick={guarded(() => onConfirm(charged!))}
            >
              {t("recovery.confirmCta")}
            </button>
            <button type="button" disabled={controlsDisabled}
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
              disabled={controlsDisabled}
              onClick={guarded(onResume)}>
              {t("recovery.resumeCta")}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
