"use client";

import { useTranslations } from "next-intl";
import type { ConsultativeView } from "../../services/threadService";
import { splitReasonItems, stripLeadingListMarker } from "../../services/analysisFormat";
import styles from "../../PcosMvp.module.css";

const clean = (text: string) => stripLeadingListMarker(text.trim()).trim();
// P1-007B: one provider line may pack "1. …。2）…" — split on explicit
// numbered boundaries only (null-safe), like every other item list.
const cleanAll = (items: string[]) =>
  items
    .flatMap((item) => splitReasonItems(clean(item)) ?? [clean(item)])
    .filter(Boolean);

/**
 * P1-006: the CONSULTATIVE comparative structure. Renders ONLY what the
 * authoritative producer block contains — no invented symmetric lists, no
 * placeholder copy, empty sections stay hidden. Never rewrites meaning.
 * PX-4A: section framing localizes; option/factor content is generated
 * output and renders verbatim.
 */
export function ConsultativeStructure({ data }: { data: ConsultativeView }) {
  const t = useTranslations("consultative");
  const problemFrame = clean(data.problem_frame);
  const allOptions = data.options
    .map((option) => ({
      label: clean(option.label),
      meaning: clean(option.meaning),
      strengths: cleanAll(option.strengths),
      costsOrRisks: cleanAll(option.costs_or_risks),
      keyCondition: clean(option.key_condition),
      suggested: option.source === "PCOS_SUGGESTED",
      userLabeled: option.source === "USER",
    }))
    .filter((option) => option.meaning);
  // P1-007 provenance, NAE-01 R1-R1 revision: cards render strictly in
  // data.options order — no source-based regrouping, no divider cells.
  // B8-R3 (Owner 方案 A): the source label renders ONLY for explicitly known
  // origins (USER / PCOS_SUGGESTED). A missing or unknown source shows NO
  // label at all — an unlabeled option is never asserted to be
  // user-proposed (matrix D5/N1; legacy options keep rendering without it).
  const decisiveFactors = cleanAll(data.decisive_factors);
  const currentRanking = cleanAll(data.current_ranking);

  const optionCard = (option: (typeof allOptions)[number]) => (
    <div key={`${option.label || option.meaning}`} className={styles.consultOption}>
      {option.suggested || option.userLabeled ? (
        <p className={`${styles.consultOptionSource} ${option.suggested ? styles.consultOptionSourceSuggested : ""}`.trim()}>
          {option.suggested ? t("suggestedOptionSource") : t("yourOptionSource")}
        </p>
      ) : null}
      <p className={styles.consultOptionTitle}>{option.label || option.meaning}</p>
      {option.label && option.meaning !== option.label ? (
        <p className={styles.analysisReason}>{option.meaning}</p>
      ) : null}
      {option.strengths.length ? (
        <div className={styles.consultOptionBlock}>
          <p className={styles.consultOptionSub}>{t("strengthsLabel")}</p>
          <ul className={styles.analysisActionList}>
            {option.strengths.map((s, j) => <li key={`${j}-${s}`} className={styles.analysisReason}>{s}</li>)}
          </ul>
        </div>
      ) : null}
      {option.costsOrRisks.length ? (
        <div className={styles.consultOptionBlock}>
          <p className={styles.consultOptionSub}>{t("costsLabel")}</p>
          <ul className={styles.analysisActionList}>
            {option.costsOrRisks.map((s, j) => <li key={`${j}-${s}`} className={styles.analysisReason}>{s}</li>)}
          </ul>
        </div>
      ) : null}
      {option.keyCondition ? (
        <p className={styles.consultOptionCondition}>{t("keyCondition", { condition: option.keyCondition })}</p>
      ) : null}
    </div>
  );

  return <>
    {problemFrame ? (
      <div className={styles.analysisNextAction}>
        <p className={styles.analysisNextLabel}>{t("problemFrameLabel")}</p>
        <p className={styles.analysisReason}>{problemFrame}</p>
      </div>
    ) : null}
    {allOptions.length ? (
      <div className={styles.analysisNextAction}>
        <p className={styles.analysisNextLabel}>{t("optionsLabel")}</p>
        <div className={styles.consultOptions}>
          {allOptions.map(optionCard)}
        </div>
      </div>
    ) : null}
    {decisiveFactors.length ? (
      <div className={styles.analysisNextAction}>
        <p className={styles.analysisNextLabel}>{t("factorsLabel")}</p>
        <ul className={styles.analysisActionList}>
          {decisiveFactors.map((f, i) => <li key={`${i}-${f}`} className={styles.analysisReason}>{f}</li>)}
        </ul>
      </div>
    ) : null}
    {currentRanking.length ? (
      <div className={styles.analysisNextAction}>
        <p className={styles.analysisNextLabel}>{t("rankingLabel")}</p>
        <ol className={styles.analysisReasonList}>
          {currentRanking.map((r, i) => <li key={`${i}-${r}`} className={styles.analysisReason}>{r}</li>)}
        </ol>
      </div>
    ) : null}
  </>;
}
