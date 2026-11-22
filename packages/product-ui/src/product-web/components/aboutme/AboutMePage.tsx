"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import {
  aboutMeService,
  type EvidenceItem,
  type TentativeUnderstandingCard,
  type UnderstandingCard,
} from "../../services/aboutMeService";
import { EvidenceExplanation } from "./EvidenceExplanation";
import { UnderstandingMeaning } from "./UnderstandingMeaning";
import { ErrorState, LoadingState } from "../ui/AsyncState";
import styles from "../../PcosMvp.module.css";
import { analytics } from "@web-analytics";

// P0-021: the line reflects the card's REAL origin — user rewrites are
// labelled as rewrites, affirmed proposals as confirmed; tentative keeps
// its decision-sourced hint. Never one constant for everything.
// PX-4A: copy resolves from the about.provenance catalog keys.
function provenanceKeyOf(u: UnderstandingCard): string {
  return `provenance.${u.provenance}`;
}

export function AboutMePage() {
  const t = useTranslations("about");
  const tRoot = useTranslations();
  const tc = useTranslations("common");
  const [view, setView] = useState<{ understandings: UnderstandingCard[]; inactive: UnderstandingCard[]; tentative: TentativeUnderstandingCard[]; excluded: UnderstandingCard[] } | null>(null);
  const [error, setError] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [whyOpenId, setWhyOpenId] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Record<string, EvidenceItem[]>>({});
  const [toast, setToast] = useState("");

  const load = async () => {
    setError(false);
    try {
      setView(await aboutMeService.list());
    } catch {
      setError(true);
    }
  };

  useEffect(() => {
    analytics.page("about_me");
    void load();
  }, []);

  useEffect(() => {
    if (view === null) return;
    analytics.track("understanding_viewed", {
      understanding_count: view.understandings.length,
      inactive_count: view.inactive.length,
    });
  }, [view]);

  const withBusy = async (
    id: string,
    fn: () => Promise<unknown>,
    toastKey: string,
    event?: Parameters<typeof analytics.track>[0],
  ) => {
    setBusyId(id);
    setActionError("");
    try {
      await fn();
      setToast(t(toastKey));
      if (event) analytics.track(event, {});
      setTimeout(() => setToast(""), 2500);
      await load();
    } catch {
      analytics.track("understanding_correction_failed", { error_code: "save_failed" });
      setActionError(tc("saveFailed"));
    } finally {
      setBusyId(null);
    }
  };

  if (error) {
    return <ErrorState message={tc("errorRetryHint")} onRetry={() => void load()} />;
  }
  if (view === null) {
    return <LoadingState label={tc("opening")} />;
  }

  const empty = view.understandings.length === 0 && view.inactive.length === 0 && (view.tentative?.length ?? 0) === 0 && (view.excluded?.length ?? 0) === 0;

  const provenanceLine = (key: string): string =>
    tRoot.has(`about.${key}`) ? tRoot(`about.${key}`) : t("provenance.user_confirmed");

  return (
    <div className={styles.aboutShell}>
      <header className={styles.aboutHeader}>
        <h1 className={styles.aboutTitle}>{t("title")}</h1>
        <p className={styles.aboutSub}>{t("sub")}</p>
      </header>

      {actionError ? <p className={styles.aboutActionError} role="alert">{actionError}</p> : null}
      {toast ? <p className={styles.aboutToast} role="status">{toast}</p> : null}

      {empty ? (
        <section className={styles.aboutEmpty}>
          <p className={styles.aboutEmptyText}>{t("emptyText")}</p>
          <p className={styles.aboutEmptyHint}>{t("emptyHint")}</p>
        </section>
      ) : null}

      {view.understandings.length > 0 ? (
        <section aria-label={t("supportedAria")} className={styles.aboutGroup}>
          <h2 className={styles.aboutGroupTitlePrimary}>{t("supportedTitle")}</h2>
          <ul className={styles.aboutList}>
            {view.understandings.map((u) => (
              <li key={u.asset_id} className={styles.aboutCard}>
                <p className={styles.aboutMeaning}>{u.meaning}</p>
                <p className={styles.aboutOrigin}>{provenanceLine(provenanceKeyOf(u))}</p>

                {editingId === u.asset_id ? (
                  <div className={styles.aboutEditBox}>
                    <label className={styles.srOnly} htmlFor={`edit-${u.asset_id}`}>
                      {t("editConfirmedAria")}
                    </label>
                    <textarea
                      id={`edit-${u.asset_id}`}
                      className={styles.aboutEditText}
                      value={editText}
                      onChange={(e) => setEditText(e.target.value)}
                      rows={3}
                    />
                    <div className={styles.aboutActionRow}>
                      <button
                        className={styles.primaryBtn}
                        disabled={busyId === u.asset_id || !editText.trim()}
                        onClick={() =>
                          void withBusy(u.asset_id, () => aboutMeService.correct(u.asset_id, editText.trim()), "toastCorrected", "understanding_corrected")
                            .then(() => { setEditingId(null); setEditText(""); })
                        }
                      >
                        {t("saveCorrectionCta")}
                      </button>
                      <button
                        className={styles.ghostBtn}
                        onClick={() => { setEditingId(null); setEditText(""); }}
                      >
                        {tc("cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className={styles.aboutActionRow}>
                    <button
                      className={styles.aboutChip}
                      disabled={busyId === u.asset_id}
                      onClick={() => { setEditingId(u.asset_id); setEditText(u.meaning); }}
                    >
                      {t("reviseChip")}
                    </button>
                    <button
                      className={styles.aboutChipDanger}
                      disabled={busyId === u.asset_id}
                      onClick={() =>
                        void withBusy(u.asset_id, () => aboutMeService.exclude(u.asset_id), "toastExcluded", "understanding_excluded")
                      }
                    >
                      {t("excludeChip")}
                    </button>
                  </div>
                )}

                <UnderstandingMeaning
                  assetId={u.asset_id}
                  evidenceMaturity={u.evidence_maturity ?? "E0"}
                  ownershipState={u.ownership_state ?? "U1"}
                  onReviewUnderstanding={() => { setEditingId(u.asset_id); setEditText(u.meaning); }}
                />

                <button
                  className={styles.linkBtn}
                  aria-expanded={whyOpenId === u.asset_id}
                  onClick={async () => {
                    if (whyOpenId === u.asset_id) {
                      setWhyOpenId(null);
                      return;
                    }
                    analytics.track("provenance_expanded", {
                      has_evidence: (evidence[u.asset_id]?.length ?? 0) > 0,
                    });
                    setWhyOpenId(u.asset_id);
                    if (!evidence[u.asset_id]) {
                      try {
                        const ev = await aboutMeService.evidence(u.asset_id);
                        setEvidence((prev) => ({ ...prev, [u.asset_id]: ev.slice(0, 5) }));
                      } catch {
                        setEvidence((prev) => ({ ...prev, [u.asset_id]: [] }));
                      }
                    }
                  }}
                >
                  {t("whyToggle")}
                </button>
                {whyOpenId === u.asset_id ? (
                  <EvidenceExplanation
                    meaning={u.meaning}
                    userOwned={u.user_owned}
                    provenance={u.provenance}
                    items={evidence[u.asset_id] ?? []}
                    evidenceMaturity={u.evidence_maturity}
                    ownershipState={u.ownership_state}
                  />
                ) : null}

              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {(view.tentative?.length ?? 0) > 0 ? (
        <section aria-label={t("tentativeAria")} className={styles.aboutGroup}>
          <h2 className={styles.aboutGroupTitle}>{t("tentativeTitle")}</h2>
          <p className={styles.aboutGroupHint}>{t("tentativeHint")}</p>
          <ul className={styles.aboutList}>
            {view.tentative.map((u) => (
              <li key={u.asset_id} className={styles.aboutCard}>
                <p className={styles.aboutMeaning}>{u.meaning}</p>
                <p className={styles.aboutOrigin}>{provenanceLine(`provenance.${u.provenance_hint}`)}</p>
                <UnderstandingMeaning
                  assetId={u.asset_id}
                  evidenceMaturity={u.evidence_maturity ?? "E0"}
                  ownershipState={u.ownership_state ?? "U0"}
                  onReviewUnderstanding={() => { setEditingId(u.asset_id); setEditText(u.meaning); }}
                />
                <button
                  className={styles.linkBtn}
                  aria-expanded={whyOpenId === u.asset_id}
                  onClick={() => {
                    if (whyOpenId === u.asset_id) {
                      setWhyOpenId(null);
                      return;
                    }
                    setWhyOpenId(u.asset_id);
                    if (!evidence[u.asset_id]) {
                      aboutMeService.evidence(u.asset_id)
                        .then((ev) => setEvidence((prev) => ({ ...prev, [u.asset_id]: ev.slice(0, 5) })))
                        .catch(() => setEvidence((prev) => ({ ...prev, [u.asset_id]: [] })));
                    }
                  }}
                >
                  {t("whyToggle")}
                </button>
                {whyOpenId === u.asset_id ? (
                  <EvidenceExplanation
                    meaning={u.meaning}
                    userOwned={false}
                    provenance={undefined}
                    items={evidence[u.asset_id] ?? []}
                    evidenceMaturity={u.evidence_maturity}
                    ownershipState={u.ownership_state}
                  />
                ) : null}

                {editingId === u.asset_id ? (
                  <div className={styles.aboutEditBox}>
                    <label className={styles.srOnly} htmlFor={`edit-${u.asset_id}`}>
                      {t("editTentativeAria")}
                    </label>
                    <textarea
                      id={`edit-${u.asset_id}`}
                      className={styles.aboutEditText}
                      value={editText}
                      onChange={(e) => setEditText(e.target.value)}
                      rows={3}
                      placeholder={t("editTentativePlaceholder")}
                    />
                    <div className={styles.aboutActionRow}>
                      <button
                        className={styles.primaryBtn}
                        disabled={busyId === u.asset_id || !editText.trim()}
                        onClick={() =>
                          void withBusy(u.asset_id, () => aboutMeService.correct(u.asset_id, editText.trim()), "toastCorrected", "understanding_corrected")
                            .then(() => { setEditingId(null); setEditText(""); })
                        }
                      >
                        {t("updateUnderstandingCta")}
                      </button>
                      <button
                        className={styles.ghostBtn}
                        onClick={() => { setEditingId(null); setEditText(""); }}
                      >
                        {tc("cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className={styles.aboutActionRow}>
                    <button
                      className={styles.aboutChip}
                      disabled={busyId === u.asset_id}
                      onClick={() => void withBusy(u.asset_id, () => aboutMeService.affirmTentative(u.asset_id), "toastConfirmed", "understanding_confirmed")}
                    >
                      {t("affirmChip")}
                    </button>
                    <button
                      className={styles.aboutChip}
                      disabled={busyId === u.asset_id}
                      onClick={() => { setEditingId(u.asset_id); setEditText(u.meaning); }}
                    >
                      {t("needsRevisionChip")}
                    </button>
                    <button
                      className={styles.aboutChipDanger}
                      disabled={busyId === u.asset_id}
                      onClick={() =>
                        void withBusy(u.asset_id, () => aboutMeService.exclude(u.asset_id), "toastExcluded", "understanding_excluded")
                      }
                    >
                      {t("excludeChip")}
                    </button>
                  </div>
                )}
                {u.ai_usage_policy === "EXCLUDE_AUTOMATIC_REUSE" ? (
                  <p className={styles.aboutExcludedNote}>{t("excludedNote")}</p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {(view.excluded?.length ?? 0) > 0 ? (
        <section aria-label={t("excludedAria")} className={`${styles.aboutGroup} ${styles.aboutGroupQuiet}`}>
          <h2 className={styles.aboutGroupTitle}>{t("excludedTitle")}</h2>
          <ul className={styles.aboutList}>
            {view.excluded.map((u) => (
              <li key={u.asset_id} className={`${styles.aboutCard} ${styles.aboutCardMuted}`}>
                <p className={styles.aboutMeaning}>{u.meaning}</p>
                <p className={styles.aboutOrigin}>{t("excludedLine")}</p>
                <UnderstandingMeaning
                  assetId={u.asset_id}
                  evidenceMaturity={u.evidence_maturity ?? "E0"}
                  ownershipState={u.ownership_state ?? "U3"}
                />
                <button
                  className={styles.aboutChip}
                  disabled={busyId === u.asset_id}
                  onClick={() => void withBusy(u.asset_id, () => aboutMeService.reactivate(u.asset_id), "toastReactivated", "understanding_reactivated")}
                >
                  {t("reactivateChip")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {view.inactive.length > 0 ? (
        <section aria-label={t("inactiveAria")} className={styles.aboutGroup}>
          <h2 className={styles.aboutGroupTitle}>{t("inactiveTitle")}</h2>
          <ul className={styles.aboutList}>
            {view.inactive.map((u) => (
              <li key={u.asset_id} className={`${styles.aboutCard} ${styles.aboutCardMuted}`}>
                <p className={styles.aboutMeaning}>{u.meaning}</p>
                <p className={styles.aboutOrigin}>{t("inactiveLine")}</p>
                <button
                  className={styles.aboutChip}
                  disabled={busyId === u.asset_id}
                  onClick={() => void withBusy(u.asset_id, () => aboutMeService.reactivate(u.asset_id), "toastReactivated", "understanding_reactivated")}
                >
                  {t("reactivateChip")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <footer className={styles.aboutFooter}>
        <p className={styles.trustCue}>
          {t("footerLead")}{tc("trustCue")}
        </p>
      </footer>
    </div>
  );
}
