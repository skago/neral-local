"use client";

import { useTranslations } from "next-intl";
import type { EvidenceItem, UnderstandingCard } from "../../services/aboutMeService";
import styles from "../../PcosMvp.module.css";

type Maturity = "E0" | "E1" | "E2" | "E3";
type Ownership = "U0" | "U1" | "U2" | "U3";

const SIGNAL_FORBIDDEN_RE = /你本质上|你潜意识|你其实害怕|你是一个|你总是/;

/** P1-029 Part B: a signal that merely restates the understanding is not a
 * signal — suppress normalized duplicates client-side too (the backend
 * already guards; this is defense in depth). */
function normalizeForCompare(text: string): string {
  return (text || "").toLowerCase().replace(
    /[\s，。、；：？！,.;:?!"'「」『』（）()《》…\-—~]/g,
    "",
  );
}

/**
 * P1-026 — Evidence Maturity × Ownership separation (axes are backend
 * authoritative, client fallback mirrors the same rules).
 *
 * P1-029 — signal quality + copy discipline:
 * - the signal layer renders ONLY when the backend attached a persisted,
 *   non-duplicative PCOS signal to a support row; otherwise the whole
 *   section is omitted — never a copy of the understanding;
 * - ownership copy renders exactly once, at the bottom;
 * - maturity copy never repeats the confirmation.
 *
 * PX-4A: framing copy localizes; evidence titles, signals and the
 * understanding text are user/AI content and render verbatim.
 */
export function EvidenceExplanation({
  meaning,
  userOwned,
  provenance,
  items,
  evidenceMaturity,
  ownershipState,
}: {
  meaning: string;
  userOwned: boolean;
  provenance?: string;
  items: EvidenceItem[];
  evidenceMaturity?: Maturity;
  ownershipState?: Ownership;
}) {
  const t = useTranslations("evidence");
  const support = items.filter((e) => (e.kind ?? "support") === "support");
  const related = items.filter((e) => e.kind === "related").slice(0, 2);
  const independentSources = new Set(
    support.map((e) =>
      e.evidence_source === "outcome_learning" ? `o:${e.relationship_id}` : e.moment_asset_id,
    ),
  );
  const hasOutcome = support.some((e) => e.evidence_source === "outcome_learning");
  const owner: Ownership = ownershipState
    ?? (userOwned ? (provenance === "user_rewritten" ? "U2" : "U1") : "U0");
  const maturity: Maturity = evidenceMaturity
    ?? (independentSources.size >= 2
      ? (hasOutcome ? "E3" : "E2")
      : independentSources.size === 1 ? "E1" : "E0");

  const confirmed = owner === "U1" || owner === "U2";
  const understandingLabel = owner === "U0" ? t("tentativeLead") : t("currentLabel");

  // P1-029: persisted signals only — deduped against the understanding and
  // screened for forbidden interpretation markers (Part M).
  const meaningNorm = normalizeForCompare(meaning);
  const signals = support
    .map((e) => (e.signal ?? "").trim())
    .filter((s) => s.length > 0)
    .filter((s) => normalizeForCompare(s) !== meaningNorm)
    .filter((s) => !SIGNAL_FORBIDDEN_RE.test(s));
  const boundedSignals = maturity === "E1" ? signals.slice(0, 1) : signals.slice(0, 2);

  // P1-029 Part G: ownership appears exactly once, here.
  const ownershipBlock = owner === "U1" ? (
    <>
      <p className={styles.aboutWhyLine}>{t("ownershipConfirmedLine")}</p>
      <p className={styles.aboutEvidenceItem}>{t("ownershipConfirmedItem")}</p>
    </>
  ) : owner === "U2" ? (
    <>
      <p className={styles.aboutWhyLine}>{t("ownershipRewrittenLine")}</p>
      <p className={styles.aboutEvidenceItem}>{t("ownershipRewrittenItem")}</p>
    </>
  ) : null;

  if (maturity === "E0") {
    return (
      <div className={styles.aboutWhyPanel}>
        {related.length ? (
          <>
            <p className={styles.aboutWhyLine}>{t("earlySources")}</p>
            <ul className={styles.aboutEvidenceList}>
              {related.map((e) => (
                <li key={e.relationship_id} className={styles.aboutEvidenceItem}>{e.title}</li>
              ))}
            </ul>
            <p className={styles.aboutWhyLine}>{t("earlyNoEvidenceNote")}</p>
          </>
        ) : null}
        <p className={styles.aboutWhyLine}>{understandingLabel}</p>
        <p className={styles.aboutEvidenceItem}>{meaning}</p>
        <p className={styles.aboutWhyLine}>{t("supportAmountTitle")}</p>
        <p className={styles.aboutWhyLine}>
          {confirmed ? t("e0NoneConfirmed") : t("e0NoneTentative")}
        </p>
        {ownershipBlock}
      </div>
    );
  }

  const experience = support
    .filter((e) => e.evidence_source !== "outcome_learning")
    .slice(0, maturity === "E1" ? 1 : 3);
  const outcome = support.filter((e) => e.evidence_source === "outcome_learning").slice(0, 1);
  const header =
    maturity === "E3" ? t("headerE3")
    : maturity === "E2" ? t("headerE2")
    : t("headerE1");
  const signalLabel = maturity === "E1" ? t("signalE1Label") : t("signalCommonLabel");
  // P1-029 Part G1: maturity copy states the evidence basis only — the
  // confirmation lives in the ownership block below, never repeated here.
  const maturityCopy = confirmed
    ? maturity === "E3" ? t("maturityE3Confirmed")
      : maturity === "E2" ? t("maturityE2Confirmed")
        : t("maturityE1Confirmed")
    : maturity === "E3" ? t("maturityE3Unconfirmed")
      : maturity === "E2" ? t("maturityE2Unconfirmed")
        : t("maturityE1Unconfirmed");

  return (
    <div className={styles.aboutWhyPanel}>
      <p className={styles.aboutWhyLine}>{t("mainSupportHeader", { header })}</p>
      {experience.length ? (
        <>
          <p className={styles.aboutWhyLine}>{t("experiencesLabel")}</p>
          <ol className={styles.aboutEvidenceList}>
            {experience.map((e) => (
              <li key={e.relationship_id} className={styles.aboutEvidenceItem}>{t("experienceItem", { title: e.title })}</li>
            ))}
          </ol>
        </>
      ) : null}
      {outcome.length ? (
        <>
          <p className={styles.aboutWhyLine}>{t("outcomeLabel")}</p>
          <ul className={styles.aboutEvidenceList}>
            {outcome.map((e) => (
              <li key={e.relationship_id} className={styles.aboutEvidenceItem}>「{e.title}」</li>
            ))}
          </ul>
        </>
      ) : null}
      {boundedSignals.length ? (
        <>
          <p className={styles.aboutWhyLine}>{signalLabel}</p>
          {boundedSignals.map((s, i) => (
            <p key={`${i}-${s.slice(0, 12)}`} className={styles.aboutEvidenceItem}>{s}</p>
          ))}
        </>
      ) : null}
      <p className={styles.aboutWhyLine}>{understandingLabel}</p>
      <p className={styles.aboutEvidenceItem}>{meaning}</p>
      <p className={styles.aboutWhyLine}>{t("supportAmountTitle")}</p>
      <p className={styles.aboutWhyLine}>{maturityCopy}</p>
      {ownershipBlock}
    </div>
  );
}

/** Convenience wrapper binding card axes for existing call sites. */
export function CardEvidenceExplanation({ card, items }: { card: UnderstandingCard; items: EvidenceItem[] }) {
  return (
    <EvidenceExplanation
      meaning={card.meaning}
      userOwned={card.user_owned}
      provenance={card.provenance}
      items={items}
      evidenceMaturity={card.evidence_maturity}
      ownershipState={card.ownership_state}
    />
  );
}
