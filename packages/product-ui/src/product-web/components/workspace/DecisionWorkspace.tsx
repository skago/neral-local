"use client";

import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useLocale, useTranslations } from "next-intl";
import { analytics } from "@web-analytics";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import { contentLocaleForUiLocale, type UiLocale } from "../../i18n/locale";
import {
  threadService,
  type ReflectionResponseView,
  type DecisionEvolution,
  type ResumeState,
  type ThreadView,
  type WorkingContextView,
} from "../../services/threadService";
import { aboutMeService } from "../../services/aboutMeService";
import { PcosApiError } from "../../lib/api/client";
import { usePcosDemo } from "../../context/PcosDemoContext";
import type { DemoActionKind } from "../../lib/demo/allowlist";
import { activePresetOf, type DemoWorkspacePreset } from "../../lib/demo/scenarioPresets";
import { presetLoader } from "../../lib/demo/presetLoader";
import {
  formatJudgmentParagraphs,
  splitActionClauses,
  splitReasonItems,
  stripJudgmentPrefix,
  stripReasonBoilerplate,
} from "../../services/analysisFormat";
import { EmptyState, ErrorState, LoadingState } from "../ui/AsyncState";
import { ConsultativeStructure } from "./ConsultativeStructure";
import styles from "../../PcosMvp.module.css";

type WorkspacePhase =
  | "loading"
  | "not_found"
  | "draft"
  | "thinking"
  | "analysis_failed"
  | "need_information"
  | "analysis_ready"
  | "decided"
  | "paused"
  | "error";

import { JOURNEY_STAGE_LABEL_KEYS, type JourneyStage } from "../../services/consumerStatus";

/** PX-4A: badge/label helpers return catalog KEYS — copy resolves in render,
 *  no hooks at module scope, precedence semantics unchanged. */
function journeyStageBadgeKey(
  thread: ThreadView,
  phase: WorkspacePhase,
  isReflection: boolean,
): string {
  if (isReflection) return "workspace.badgeReflection";
  if (phase === "decided") {
    // detail lives in the body; the badge is the authoritative stage
    const stage: JourneyStage = thread.outcome?.review_available
      ? "ended"
      : thread.outcome?.comparison === "NOT_YET_CLEAR"
        ? "decided"
        : thread.outcome
          ? "ended"
          : "decided";
    return JOURNEY_STAGE_LABEL_KEYS[stage];
  }
  if (phase === "analysis_ready") {
    if (thread.analysis_result && "recommendation_readiness" in thread.analysis_result
      && thread.analysis_result.recommendation_readiness === "NOT_READY_TO_DECIDE") {
      return "workspace.badgeNotReady";
    }
    return JOURNEY_STAGE_LABEL_KEYS.judgment_ready;
  }
  if (phase === "need_information" || phase === "thinking" || phase === "draft") {
    return JOURNEY_STAGE_LABEL_KEYS.in_progress;
  }
  return `workspace.phase.${phase}`;
}

function hashId(id: string): string {
  let h = 5381;
  for (let i = 0; i < id.length; i += 1) h = ((h << 5) + h + id.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

/** Evolution change kinds whose before/after are short enum scalars — safe
 * for a compact side-by-side comparison and for a deterministic one-line
 * brief. Everything else (judgment, next_action, consultative, list
 * projections) renders stacked or as structured lists. */
const SCALAR_EVOLUTION_KINDS = ["readiness", "recommendation_mode", "output_mode"];

/** P1-036: deterministic client-side fingerprint matching the server's
 *  canonical-JSON fingerprint of the stored proposal. */
function proposalFingerprintOf(proposal: Record<string, unknown>): string {
  let material: string;
  try {
    material = JSON.stringify(proposal, Object.keys(proposal).sort());
  } catch {
    material = "";
  }
  // SHA-256 via SubtleCrypto is async; the adoption endpoint validates
  // server-side, so the client only needs a stable ordering-based value.
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < material.length; i++) {
    const ch = material.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  const out = (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16).padStart(16, "0");
  return out.repeat(2).slice(0, 32);
}

/** P0-A「它记得」: the ONE default cognition-aware cue. Deterministic,
 *  fail-closed presentation only — a cue exists solely when a relevant
 *  understanding MATERIALLY affected the committed analysis (exact
 *  source_ref pair + applicability APPLIES/BOUNDARY_CASE + non-empty
 *  effect_summary). NOT_USED / unmatched / missing data never surface
 *  historical influence. First eligible item in the existing authoritative
 *  order; no new ranking. Copy stays natural (no enums/terminology, no
 *  deterministic wording) — Expose Value, Hide Machinery. PX-4A: returns a
 *  catalog key + values; localized copy resolves in render. */
type CueUnderstanding = {
  source_ref: string;
  canonical_understanding: string;
  relevance?: string | null;
  important_difference?: string | null;
};
type CueEffect = {
  source_ref: string;
  applicability: string;
  effect_summary?: string | null;
};

type CueCopy = {
  key: "workspace.cueApplies" | "workspace.cueBoundaryWithDiff" | "workspace.cueBoundaryNoDiff";
  values: Record<string, string>;
};

function cognitionCue(
  understandings: CueUnderstanding[],
  effects: CueEffect[],
): CueCopy | null {
  for (const item of understandings) {
    if (item.relevance && item.relevance !== "RELEVANT" && item.relevance !== "BOUNDARY_CASE") {
      continue;
    }
    const canonical = (item.canonical_understanding ?? "").trim();
    if (!canonical) continue;
    const effect = effects.find((e) => e.source_ref === item.source_ref);
    if (!effect) continue;
    if (effect.applicability !== "APPLIES" && effect.applicability !== "BOUNDARY_CASE") {
      continue;
    }
    const summary = (effect.effect_summary ?? "").trim();
    if (!summary) continue;
    if (effect.applicability === "BOUNDARY_CASE") {
      const difference = (item.important_difference ?? "").trim();
      return difference
        ? { key: "workspace.cueBoundaryWithDiff", values: { canonical, difference, summary } }
        : { key: "workspace.cueBoundaryNoDiff", values: { canonical, summary } };
    }
    return { key: "workspace.cueApplies", values: { canonical, summary } };
  }
  return null;
}

/** P0-B「它变了」: deterministic cognition-delta translation of the ACTUAL
 *  persisted adoption result. Hierarchy: persisted result > adoption_effect
 *  > meaning_stale_reason > proposal_type. A statement change is only ever
 *  claimed when result fields prove it (UNDERSTANDING_CHANGED stale reason
 *  or a version bump); a QUALIFY/REVISE that preserved the wording reports
 *  new-evidence-added, never a rewrite. Natural user-facing copy only —
 *  AI proposes, user owns meaning. PX-4A: returns a catalog key; localized
 *  lead copy resolves in render. */
type AdoptionResult = {
  status?: string;
  proposal_type?: string | null;
  canonical_statement?: string | null;
  final_statement?: string | null;
  target_understanding_version_before?: number | null;
  target_understanding_version_after?: number | null;
  meaning_stale_reason?: string | null;
  adoption_effect?: string | null;
};

// NAE-01 B5-R1: episode fields carry a provenance boundary each. Localized
// copy only — raw classification enums are never rendered. Unknown values
// render nothing (fail-closed).
function episodeBoundaryKey(value: string | null | undefined): string | null {
  if (value === "fact") return "workspace.episodeBoundaryFact";
  if (value === "user_interpretation") return "workspace.episodeBoundaryUserInterpretation";
  if (value === "system_produced") return "workspace.episodeBoundarySystemProduced";
  return null;
}

type AdoptionCopy = { key: string; statement: string };

function adoptionCopyOf(adoption: AdoptionResult): AdoptionCopy | null {
  if (adoption.status !== "ACCEPTED" && adoption.status !== "EDITED_AND_ACCEPTED") {
    return null;
  }
  const statement = (adoption.canonical_statement ?? adoption.final_statement ?? "").trim();
  const statementChanged =
    adoption.meaning_stale_reason === "UNDERSTANDING_CHANGED"
    || ((adoption.target_understanding_version_after ?? 0)
      > (adoption.target_understanding_version_before ?? 0));
  const ptype = adoption.proposal_type ?? "";
  let key: string;
  if (ptype === "NEW_CANDIDATE") {
    key = "workspace.adoptNewCandidateLead";
  } else if (statementChanged && adoption.status === "EDITED_AND_ACCEPTED") {
    // the user's own edited wording became the canonical statement (U2)
    key = "workspace.adoptEditedChangeLead";
  } else if (ptype === "QUESTION" && adoption.adoption_effect === "REVISE_LIKE" && statementChanged) {
    key = "workspace.adoptEditedChangeLead";
  } else if (ptype === "QUESTION") {
    key = "workspace.adoptQuestionLead";
  } else if (ptype === "QUALIFY" && statementChanged) {
    key = "workspace.adoptQualifyChangedLead";
  } else if (ptype === "REVISE" && statementChanged) {
    key = "workspace.adoptReviseChangedLead";
  } else if (ptype === "QUALIFY" || ptype === "REVISE") {
    // proposal suggested a rewrite but the persisted result preserved the
    // statement (user-wording protection / evidence-only change)
    key = "workspace.adoptEvidenceOnlyLead";
  } else {
    key = "workspace.adoptKeepLead";
  }
  return { key, statement };
}

/** PX-2.1: the ONE context anchor — the same "当时你在想" recognition block
 *  reused across every eligible thread state (original user text only:
 *  current_problem → title → omitted; never recommendation/judgment). Pure
 *  presentation over component-local expand state. */
function contextTextOf(thread: { current_problem?: string | null; title?: string | null }): string {
  return ((thread.current_problem ?? "").trim() || (thread.title ?? "").trim());
}

const LONG_CONTEXT_LIMIT = 120;

/** v1.1: the COMPLETE source text always stays in the DOM — collapsed
 *  presentation is the CSS line clamp only (no JavaScript substring slicing,
 *  so no fragment like "still had s" can ever be rendered), and expansion
 *  reveals the exact original text. */
function ContextAnchor({
  text,
  expanded,
  onToggle,
  originalLabel = false,
}: {
  text: string;
  expanded: boolean;
  onToggle: () => void;
  originalLabel?: boolean;
}) {
  const t = useTranslations("workspace");
  const isLong = text.length > LONG_CONTEXT_LIMIT;
  return (
    <div className={styles.endedStoryBlock}>
      <p className={styles.outcomeReviewTitle}>{t(originalLabel ? "contextAnchorOriginalTitle" : "contextAnchorTitle")}</p>
      <p className={`${styles.analysisReason} ${isLong && !expanded ? styles.endedContextClamped : ""}`}>
        {text}
      </p>
      {isLong ? (
        <button type="button" className={styles.linkBtn} onClick={onToggle} aria-expanded={expanded}>
          {expanded ? t("contextCollapse") : t("contextViewFull")}
        </button>
      ) : null}
    </div>
  );
}

/** A directory row for existing review content. The preview is verbatim source
 * text, never a generated summary; opening only changes local presentation. */
function ReviewDisclosure({
  title,
  purpose,
  count,
  preview,
  children,
}: {
  title: string;
  purpose: string;
  count?: string;
  preview: string | null;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const detailId = useId();
  const previewId = useId();
  const excerpt = preview && Array.from(preview).length > 140
    ? `${Array.from(preview).slice(0, 140).join("")}…`
    : preview;
  // B8-R6 收口：aria 名称只拼接实际存在的字段——count 缺省时屏幕阅读器
  // 不得读出 "undefined"；数量 span 同步省略。
  const labelParts = [title, count, purpose].filter((part) => part && part.trim());
  return (
    <div className={styles.reviewDisclosure}>
      <button
        type="button"
        className={styles.reviewDisclosureButton}
        aria-expanded={open}
        aria-controls={detailId}
        aria-label={labelParts.join(", ")}
        aria-describedby={!open && excerpt ? previewId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span className={styles.reviewDisclosureHeading}>
          <span>{title}</span>
          {count ? <span className={styles.reviewDisclosureCount}>{count}</span> : null}
        </span>
        <span className={styles.reviewDisclosurePurpose}>{purpose}</span>
        {!open && excerpt ? <span id={previewId} className={styles.reviewDisclosurePreview}>{excerpt}</span> : null}
        <span className={styles.reviewDisclosureIndicator} aria-hidden="true">{open ? "−" : "+"}</span>
      </button>
      {open ? <div id={detailId} className={styles.reviewDisclosureDetail}>{children}</div> : null}
    </div>
  );
}

/** B8-R6 收口 + 验收 R2 反馈：NOT_READY 未知行——原文是行主标签，序号次要；
 *  长文（>40 字符）收起为两行、原位展开完整原文（clamp 仅是 CSS，完整文本
 *  始终在 DOM）；宽视口下两行本就放得下时不出现在线展开控件（否则点击无
 *  视觉效果），指示符用「展开/收起」文字而非「+」（曾被误读为补充信息）。
 *  无布局环境（jsdom/SSR）回退按长度规则。不为单项编造「为什么重要」。 */
function UnknownItemRow({ index, text }: { index: number; text: string }) {
  const t = useTranslations("workspace");
  const [open, setOpen] = useState(false);
  const [overflows, setOverflows] = useState<boolean | null>(null);
  const textRef = useRef<HTMLSpanElement | null>(null);
  const isLong = Array.from(text).length > 40;
  useLayoutEffect(() => {
    if (!isLong) return;
    const el = textRef.current;
    if (!el) return;
    const check = () => {
      if (el.scrollHeight > 0 || el.clientHeight > 0) {
        setOverflows(el.scrollHeight > el.clientHeight + 1);
      }
    };
    check();
    window.addEventListener("resize", check);
    return () => window.removeEventListener("resize", check);
  }, [isLong, text]);
  const interactive = isLong && overflows !== false;
  return (
    <li className={styles.unknownRow}>
      {interactive ? (
        <button
          type="button"
          className={styles.unknownRowButton}
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          <span className={styles.unknownRowHead}>
            <span className={styles.unknownRowIndex}>{t("unknownItemTitle", { index })}</span>
            <span ref={textRef} className={`${styles.unknownRowText} ${open ? "" : styles.unknownRowClamped}`}>{text}</span>
          </span>
          <span className={styles.unknownRowIndicator} aria-hidden="true">{open ? t("unknownCollapse") : t("unknownExpand")}</span>
        </button>
      ) : (
        <div className={styles.unknownRowStatic}>
          <span className={styles.unknownRowHead}>
            <span className={styles.unknownRowIndex}>{t("unknownItemTitle", { index })}</span>
          </span>
          <span className={styles.unknownRowText}>{text}</span>
        </div>
      )}
    </li>
  );
}

/** Owner-approved v1.1: dedicated Reflection structure — orientation first,
 *  at most one prominent emerging meaning, a quieter evidence boundary, and
 *  an optional carry-forward cue. Sparse fields render nothing (never empty
 *  headings); no numbered Decision sections; legacy payloads never reach
 *  this component. */
function ReflectionStructure({ data }: { data: ReflectionResponseView }) {
  const t = useTranslations("workspace");
  return (
    <div className={styles.analysisBody}>
      <p className={styles.analysisTendency}>{data.orientation}</p>
      {data.emerging_meaning ? (
        <div className={styles.reflectionMeaning}>
          <p className={styles.reflectionLabel}>{t("reflectionMeaningLabel")}</p>
          <p className={styles.reflectionMeaningText}>{data.emerging_meaning}</p>
        </div>
      ) : null}
      {data.evidence_boundary ? (
        <p className={styles.reflectionBoundary}>{data.evidence_boundary}</p>
      ) : null}
      {data.carry_forward_cue ? (
        <div className={styles.reflectionCue}>
          <p className={styles.reflectionLabel}>{t("reflectionCueLabel")}</p>
          <p className={styles.reflectionCueText}>{data.carry_forward_cue}</p>
        </div>
      ) : null}
    </div>
  );
}

export function DecisionWorkspace({ threadId }: { threadId: string }) {
  const t = useTranslations();
  const demo = usePcosDemo();
  // S4 §13.1: explicit typed Demo invocation descriptor — passed as a 5th
  // argument ONLY while demo mode is enabled, so disabled-mode call shapes
  // (and existing spy contracts) stay byte-identical.
  const demoDescriptor = (
    action: DemoActionKind,
  ): DemoActionKind | undefined => (demo.enabled ? action : undefined);
  // NCR-06B: quota rejections get localized, plan-aware copy — Free names
  // the upgrade, Pro names only the monthly reset. All non-AI actions keep
  // working, which the message states explicitly.
  const errorTextFor = (error: unknown, fallbackKey: string): string => {
    if (error instanceof PcosApiError && error.code === "quota_exhausted") {
      const family = error.dimension === "pattern_discovery" ? "Pattern" : "Thinking";
      const tier = error.planTier === "pro" ? "Pro" : error.planTier === "free" ? "Free" : null;
      if (!tier) return t(fallbackKey);
      return t(`workspace.quotaExhausted${family}${tier}`);
    }
    return error instanceof Error ? error.message : t(fallbackKey);
  };
  const tc = useTranslations("common");
  const locale = useLocale() as UiLocale;
  const contentLocale = contentLocaleForUiLocale(locale);

  // S4-R4B-R2 §一: preset-only journey content with SOURCE IDENTITY. The
  // activePreset is derived DURING RENDER by exact (scenarioId, locale)
  // match against the CURRENT demo state — a scenario/locale switch
  // invalidates the old preset immediately. While Demo is enabled and no
  // matching preset is active, every journey control is readonly AND its
  // submit is disabled (zero requests in the window); a rejected dynamic
  // import keeps the disabled state (handled, never unhandled).
  const [loadedPreset, setLoadedPreset] = useState<DemoWorkspacePreset | null>(null);
  useEffect(() => {
    if (process.env.NEXT_PUBLIC_DEMO_MODE !== "true" || !demo.enabled || !demo.scenarioId) {
      setLoadedPreset(null);
      return;
    }
    let active = true;
    // §二 (R4B-R3): the loader seam — production dynamic import, tests a
    // controlled promise. Rejection is handled: fail closed, no unhandled.
    presetLoader()(demo.scenarioId, contentLocale)
      .then((preset) => {
        if (active) setLoadedPreset(preset);
      })
      .catch(() => {
        if (active) setLoadedPreset(null);
      });
    return () => { active = false; };
  }, [contentLocale, demo.enabled, demo.scenarioId]);
  const demoPreset = activePresetOf(loadedPreset, demo.scenarioId, contentLocale);
  // §一.4: in Demo the journey inputs are readonly FROM THE FIRST FRAME —
  // preset-loaded or not (the pending window shows the fixed hint).
  const demoReadOnly = demo.enabled;
  const listJoin = locale === "en" ? ", " : "\u3001";
  // PX-4B: advisory hint only — the backend resolves and persists the
  // thread content locale; later UI switches never change it and never
  // trigger generation by themselves.
  const { locale: uiLocale } = usePcosLocale();
  const hint = contentLocaleForUiLocale(uiLocale);
  const [phase, setPhase] = useState<WorkspacePhase>("loading");
  const [thread, setThread] = useState<ThreadView | null>(null);
  const [resume, setResume] = useState<ResumeState | null>(null);
  const [context, setContext] = useState<WorkingContextView | null>(null);
  const [evolution, setEvolution] = useState<DecisionEvolution | null>(null);
  const [evolutionLoading, setEvolutionLoading] = useState(false);
  const [evolutionError, setEvolutionError] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [activeEvolutionId, setActiveEvolutionId] = useState<string | null>(null);
  // Supplement-history inner disclosures, keyed by revision so switching the
  // active record (or thread) can never leak an open row into another entry.
  const [expandedChangeKeys, setExpandedChangeKeys] = useState<string[]>([]);
  const [fullContentOpenId, setFullContentOpenId] = useState<string | null>(null);
  const [showOlderEvolution, setShowOlderEvolution] = useState(false);
  const evolutionViewedRef = useRef("");
  const evolutionGenRef = useRef(0);
  // B5-R2-R1: the thread whose responses are still authoritative. Written
  // ONLY synchronously at switch time (effect below) — never inside an async
  // callback, so a late response can never re-assert its own validity.
  const activeThreadRef = useRef<string>(threadId);
  // B5-R2-R1: monotonically increasing load generation. Each refresh call
  // starts a new generation synchronously before any await; async callbacks
  // commit only when BOTH their captured generation is still current AND the
  // originating thread is still active.
  const loadGenRef = useRef(0);
  const [problem, setProblem] = useState("");
  const [clientRev, setClientRev] = useState(0);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "conflict">("idle");
  const [busy, setBusy] = useState(false);
  const [errorText, setErrorText] = useState("");
  // PB-01E-2B §五: structured, non-sensitive quota-error state for the
  // workspace commercial offer. No thread ids/messages/dimensions travel —
  // only that a Free quota error box is actually rendered with an actionable
  // /you CTA. At most one workspace_quota_exhausted exposure per mount.
  const [quotaOfferErrorText, setQuotaOfferErrorText] = useState("");
  const workspaceOfferEmittedRef = useRef(false);
  const setPrimaryError = (error: unknown, fallbackKey: string) => {
    const message = errorTextFor(error, fallbackKey);
    const isFreeQuota = error instanceof PcosApiError
      && error.code === "quota_exhausted"
      && error.planTier === "free";
    setQuotaOfferErrorText(isFreeQuota ? message : "");
    setErrorText(message);
  };
  // Exposure fires when the actionable CTA is really rendered (render is not
  // enough by itself — the box must be mounted with the offer); rerenders and
  // dismiss/re-show never re-emit (per-mount guard).
  useEffect(() => {
    const quotaOfferVisible = Boolean(errorText) && errorText === quotaOfferErrorText;
    if (!quotaOfferVisible || workspaceOfferEmittedRef.current) return;
    workspaceOfferEmittedRef.current = true;
    analytics.track("pro_offer_viewed", {
      surface: "workspace_quota_exhausted",
      ui_locale: uiLocale,
      current_plan: "free",
      offered_plan: "pro",
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [errorText, quotaOfferErrorText, uiLocale]);
  const [clarAnswers, setClarAnswers] = useState<Record<string, string>>({});
  const [decisionText, setDecisionText] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  // P1-033 commitment composer: the first click only OPENS the composer;
  // the canonical write happens exclusively after an explicit final
  // confirmation. Recommendation and user decision stay separate artifacts.
  const [composerOpen, setComposerOpen] = useState(false);
  const [composerMode, setComposerMode] = useState<
    "ACCEPTED_RECOMMENDATION" | "CHOSE_DIFFERENTLY" | "CUSTOM" | "INDEPENDENT"
  >("CUSTOM");
  const [composerKey, setComposerKey] = useState("");
  const [outcomeFact, setOutcomeFact] = useState("");
  const [outcomeView, setOutcomeView] = useState("");
  const [outcomePick, setOutcomePick] = useState("");
  const [outcomeOpen, setOutcomeOpen] = useState(false);
  // P1-034 structured observation composer state
  const [execStatus, setExecStatus] = useState("");
  const [execDone, setExecDone] = useState("");   // 实际做了什么
  const [outcomeHappened, setOutcomeHappened] = useState(""); // 后来发生了什么
  const [obsStage, setObsStage] = useState<"INTERIM" | "FINAL">("FINAL");
  const [userEval, setUserEval] = useState("");   // 你的看法（可选）
  const [outcomeKey, setOutcomeKey] = useState("");
  const [followUpOpen, setFollowUpOpen] = useState(false);
  const [reviseOpen, setReviseOpen] = useState(false);
  const outcomeHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const [showWhy, setShowWhy] = useState(false);
  // B5-UI-R1: which episode directory rows are expanded (independent toggles).
  // Reset on thread switch so B never inherits A's open rows.
  const [openEpisodeRows, setOpenEpisodeRows] = useState<Record<string, boolean>>({});
  const [reframeText, setReframeText] = useState("");
  const [reframeOpen, setReframeOpen] = useState(false);
  const [newInformationOpen, setNewInformationOpen] = useState(false);
  const [supplementOpen, setSupplementOpen] = useState(false);
  const [supplementText, setSupplementText] = useState("");
  const [newInformationText, setNewInformationText] = useState("");
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Server-confirmed draft text. The local thread view keeps its pre-edit
  // current_problem after an autosave, so guarding against it alone would
  // retrigger the debounced save forever — one PATCH per 800ms, an
  // ever-inflating client_rev, and a saved confirmation that only flashes
  // a single frame between saves.
  const savedProblemRef = useRef<string | null>(null);
  const providerFailure = resume?.analysis.error_class === "provider_error";
  const clarificationRoundKey = (resume?.clarification_questions ?? [])
    .map((question) => question.id)
    .join("|");

  useEffect(() => {
    // Question ids are scoped to one clarification round. Carrying an answer
    // map into the next round sends stale ids and the API correctly rejects it.
    setClarAnswers({});
  }, [clarificationRoundKey]);

  // B5-R2-R1: thread identity is decided at switch time — synchronously in
  // the same commit that changes threadId, BEFORE any request for the new
  // thread is issued. The previous thread's in-flight responses can then
  // never re-assert their own validity. B5-R2-R2: the loaded view itself is
  // also dropped synchronously (title/judgment/history/error banner must not
  // survive a switch); the render-side ownership gate below backstops this
  // cleanup so stale content can never paint regardless of effect timing.
  useEffect(() => {
    activeThreadRef.current = threadId;
    setThread(null);
    setResume(null);
    setPhase("loading");
    setProblem("");
    setErrorText("");
    setContext(null);
    setEvolution(null);
    setEvolutionLoading(false);
    setEvolutionError(false);
    setHistoryOpen(false);
    setActiveEvolutionId(null);
    setExpandedChangeKeys([]);
    setFullContentOpenId(null);
    setShowOlderEvolution(false);
    evolutionViewedRef.current = "";
    evolutionGenRef.current += 1;
    setShowWhy(false);
    setOpenEpisodeRows({});
    setPastAiOpen(false);
    setContextExpanded(false);
    setAdoptEditOpen(false);
    setAdoptConfirmOpen(false);
  }, [threadId]);

  const loadEvolution = useCallback(async (showLoading = true, autoOpenRevisionId?: string) => {
    const originThread = threadId;
    const generation = ++evolutionGenRef.current;
    if (showLoading) setEvolutionLoading(true);
    setEvolutionError(false);
    try {
      const history = await threadService.getAnalysisRevisions(originThread);
      if (generation !== evolutionGenRef.current || activeThreadRef.current !== originThread || history.thread_id !== originThread) return null;
      setEvolution(history);
      setEvolutionLoading(false);
      if (autoOpenRevisionId && history.entries.some((entry) => entry.revision_id === autoOpenRevisionId)) {
        setHistoryOpen(true);
        setActiveEvolutionId(autoOpenRevisionId);
        setShowOlderEvolution(false);
      }
      return history;
    } catch {
      if (generation !== evolutionGenRef.current || activeThreadRef.current !== originThread) return null;
      setEvolutionLoading(false);
      setEvolutionError(true);
      return null;
    }
  }, [threadId]);

  const refresh = useCallback(
    async (deep = true) => {
      // B5-R2-R1: each refresh call is a new generation, stamped before any
      // await. Every async callback below (success AND failure, main AND
      // relevant-past) re-verifies generation + originating thread before
      // committing anything.
      const gen = ++loadGenRef.current;
      const isCurrentLoad = () =>
        gen === loadGenRef.current && activeThreadRef.current === threadId;
      try {
        const [t, r] = await Promise.all([
          threadService.getThread(threadId),
          threadService.getResumeState(threadId),
        ]);
        // 迟到的响应/代次、或 thread_id 错配 → 拒绝，不改任何状态
        // （thread 与 resume 两个载荷都核对归属，防半新半旧拼装。）
        if (!isCurrentLoad() || t.thread_id !== threadId || r.thread_id !== threadId) return;
        setThread(t);
        setResume(r);
        setProblem(t.current_problem ?? "");
        savedProblemRef.current = t.current_problem ?? "";
        setClientRev(t.client_rev);
        void loadEvolution();
        const action = r.next_required_action;
        if (r.analysis.status === "failed") setPhase("analysis_failed");
        else if (t.lifecycle_stage === "draft") setPhase("draft");
        else if (t.lifecycle_stage === "paused") setPhase("paused");
        else if (t.lifecycle_stage === "need_information") setPhase("need_information");
        else if (t.lifecycle_stage === "decided") setPhase("decided");
        else if (action === "review_analysis" || r.analysis.status === "ready") setPhase("analysis_ready");
        else setPhase("thinking");
        // B5-R2-R1: current-thread commit only. A null/failed relevant-past
        // fetch for the CURRENT load clears the context (fail-safe, never
        // keeps another thread's history); a stale or foreign response is
        // dropped without touching state.
        const applyRelevantPast = (ctx: WorkingContextView | null) => {
          if (!isCurrentLoad()) return;
          if (ctx && ctx.thread_id !== threadId) return;
          setContext(ctx);
        };
        if (deep && r.analysis.status === "ready") {
          threadService
            .getRelevantPast(threadId)
            .then(applyRelevantPast)
            .catch(() => applyRelevantPast(null));
        }
        if (deep && t.lifecycle_stage === "need_information") {
          threadService
            .getRelevantPast(threadId)
            .then(applyRelevantPast)
            .catch(() => applyRelevantPast(null));
        }
      } catch (e) {
        // B5-R2-R1: a stale load's failure must never rewrite the page of
        // the thread the user is looking at now.
        if (!isCurrentLoad()) return;
        // Only a genuine 404 is "not found". Anything else (422/5xx/network)
        // is a load failure and must surface as retryable, never as deletion.
        const status = (e as { status?: number }).status;
        if (status === 404) setPhase("not_found");
        else setErrorText(tc("errorRetryHint"));
      }
    },
    [threadId, loadEvolution],
  );

  useEffect(() => {
    analytics.page("workspace");
    void refresh(true);
  }, [refresh]);

  // analysis_viewed fires once per mount when the analysis-ready surface is
  // (or becomes) visible — funnel anchor between submit and commit.
  useEffect(() => {
    if (phase !== "analysis_ready" || !resume) return;
    analytics.track("analysis_viewed", {
      thread_id_hash: hashId(threadId),
      analysis_status: "ready",
      has_relevant_past: context?.has_relevant_past ?? false,
      has_long_term_understanding: context?.has_long_term_context ?? false,
    });
    const view = thread?.analysis_result;
    if (view && !("incomplete" in view)) {
      analytics.track("analysis_mode_viewed", {
        thread_id_hash: hashId(threadId),
        output_mode: view.output_mode ?? "DIRECT",
        recommendation_readiness: view.recommendation_readiness ?? "READY_TO_DECIDE",
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, threadId]);

  // P0-012: poll while the analysis runs so a running view self-heals when
  // the server-side state settles (ready/failed/clarification) — stale tabs
  // previously showed 分析中 forever (Owner-visible 09:50 / 10:22 / 11:27).
  useEffect(() => {
    if (phase !== "thinking") return;
    const stopped = busy || resume?.next_required_action === "start_analysis"
      || resume?.analysis.status === "ready" || resume?.analysis.status === "failed";
    if (stopped) return;
    const t = setInterval(() => {
      if (document.visibilityState === "visible") void refresh(false);
    }, 5000);
    return () => clearInterval(t);
  }, [phase, busy, resume?.next_required_action, resume?.analysis.status, refresh]);

  // draft autosave (debounced, client_rev guarded)
  useEffect(() => {
    if (phase !== "draft" || !thread) return;
    const savedProblem = savedProblemRef.current ?? thread.current_problem ?? "";
    if (problem === savedProblem && saveState !== "conflict") return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSaveState("saving");
    debounceRef.current = setTimeout(async () => {
      try {
        const r = await threadService.updateDraft(threadId, { current_problem: problem }, clientRev);
        savedProblemRef.current = problem;
        setClientRev(r.client_rev);
        setSaveState("saved");
        analytics.track("draft_saved", { thread_id_hash: hashId(threadId) });
      } catch (e) {
        const msg = e instanceof Error ? e.message : "";
        setSaveState(msg.includes("stale") || msg.includes("409") ? "conflict" : "idle");
      }
    }, 800);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [problem, phase, thread, threadId, clientRev, saveState]);

  const doSubmit = async () => {
    setBusy(true);
    setErrorText("");
    analytics.track("decision_submit_started", { thread_id_hash: hashId(threadId) });
    try {
      await threadService.submit(threadId);
      analytics.track("decision_submitted", { thread_id_hash: hashId(threadId) });
      setPhase("thinking");
      const result = await threadService.runAnalysis(
        threadId,
        false,
        hint,
        ...(demo.enabled
          ? [undefined, demoDescriptor("INITIAL_ANALYSIS")]
          : []),
      );
      await refresh(true);
      if (result.status === "clarification_requested") setPhase("need_information");
    } catch (e) {
      analytics.track("decision_submit_failed", {
        thread_id_hash: hashId(threadId), error_code: "submit_failed",
      });
      setPrimaryError(e, "workspace.errSubmitFailed");
      // Submit may have committed even when the subsequent analysis request
      // failed. Re-read the durable state instead of leaving a false spinner.
      await refresh(true);
    } finally {
      setBusy(false);
    }
  };

  const doRetry = async () => {
    setBusy(true);
    setErrorText("");
    analytics.track("analysis_retry_used", { thread_id_hash: hashId(threadId) });
    try {
      await threadService.runAnalysis(
        threadId,
        true,
        hint,
        ...(demo.enabled
          ? [undefined, demoDescriptor("ANALYSIS_RETRY")]
          : []),
      );
      await refresh(true);
    } catch (e) {
      // State moved on since the page loaded (e.g. analysis parked for a
      // clarification): re-sync instead of surfacing a stale-view error.
      const status = (e as { status?: number }).status;
      if (status === 409) {
        await refresh(true);
      } else {
        setPrimaryError(e, "workspace.errRetryFailed");
      }
    } finally {
      setBusy(false);
    }
  };

  const doStartPendingAnalysis = async () => {
    setBusy(true);
    setErrorText("");
    try {
      await threadService.runAnalysis(
        threadId,
        false,
        hint,
        ...(demo.enabled
          ? [undefined, demoDescriptor("INITIAL_ANALYSIS")]
          : []),
      );
      await refresh(true);
    } catch (e) {
      if ((e as { status?: number }).status === 409) {
        await refresh(true);
      } else {
        setPrimaryError(e, "workspace.errStartFailed");
      }
    } finally {
      setBusy(false);
    }
  };

  const doAnswerClarification = async () => {
    const currentIds = new Set(
      (resume?.clarification_questions ?? []).map((question) => question.id),
    );
    // §一.7/§一.8: the request body uses the ACTIVE preset first; free
    // answers typed during the load window are never submitted under Demo.
    if (demo.enabled && !demoPreset?.clarification_choice) return;
    const presetAnswer = demo.enabled && demoPreset?.clarification_choice
      ? demoPreset.clarification_choice
      : "";
    const currentAnswers = Object.fromEntries(
      [...currentIds].map((questionId) => [
        questionId,
        demo.enabled ? presetAnswer : ((clarAnswers[questionId] ?? "").trim()),
      ]).filter(([, answer]) => (answer as string).trim().length > 0),
    );
    if (Object.keys(currentAnswers).length === 0) {
      setErrorText(t("workspace.errClarifyEmpty"));
      return;
    }
    setBusy(true);
    setErrorText("");
    analytics.track("clarification_answered", {
      thread_id_hash: hashId(threadId),
      question_count: Math.max(1, resume?.clarification_remaining ?? 1),
      remaining_count: 0,
    });
    try {
      const saved = await threadService.answerClarification(threadId, currentAnswers);
      if (saved.remaining > 0) {
        await refresh(false);
        return;
      }
      await threadService.submitClarification(threadId);
      setClarAnswers({});
      setPhase("thinking");
      await threadService.runAnalysis(
        threadId,
        false,
        hint,
        ...(demo.enabled
          ? [undefined, demoDescriptor("CLARIFIED_ANALYSIS")]
          : []),
      );
      await refresh(true);
    } catch (e) {
      if (e instanceof PcosApiError && e.code === "quota_exhausted") {
        setPrimaryError(e, "workspace.errClarifyFailed");
      } else {
        const status = (e as { status?: number }).status;
        if (status === 422) {
          await refresh(false);
          setErrorText(t("workspace.errClarifyStale"));
        } else {
          setErrorText(t("workspace.errClarifyFailed"));
        }
      }
    } finally {
      setBusy(false);
    }
  };

  // P1-033: opening the composer NEVER commits — only the explicit
  // 「确认记录为我的决定」 button performs the canonical write.
  const openComposer = (
    mode: "ACCEPTED_RECOMMENDATION" | "CHOSE_DIFFERENTLY" | "CUSTOM" | "INDEPENDENT",
  ) => {
    setComposerMode(mode);
    setComposerKey(crypto.randomUUID());
    // §一.6: under Demo the composer NEVER falls back to the AI judgment —
    // it opens only when the ACTIVE user_decision preset is ready.
    if (demo.enabled) {
      if (!demoPreset?.user_decision) return;
      setDecisionText(demoPreset.user_decision);
    } else if (mode === "ACCEPTED_RECOMMENDATION" && analysisView && !("incomplete" in analysisView)) {
      setDecisionText(analysisView.judgment || "");
    } else if (!decisionText.trim()) {
      setDecisionText("");
    }
    setComposerOpen(true);
    setErrorText("");
  };

  const cancelComposer = () => {
    setComposerOpen(false);
    setErrorText("");
  };

  const confirmCommitment = async () => {
    // §一.8: the submit re-uses the ACTIVE matching preset — the textarea
    // state alone is never trusted under Demo.
    if (demo.enabled && decisionText.trim() !== (demoPreset?.user_decision ?? "")) return;
    const finalDecision = decisionText.trim();
    if (!finalDecision) return;
    setBusy(true);
    analytics.track("decision_commit_confirmed", {
      thread_id_hash: hashId(threadId),
      commitment_source: composerMode,
    });
    try {
      await threadService.recordDecision(threadId, {
        final_decision: finalDecision,
        decision_note: decisionNote || undefined,
        commitment_source: composerMode,
        ...(composerMode === "ACCEPTED_RECOMMENDATION" && analysisView
          && !("incomplete" in analysisView) && analysisView.recommendation?.attempt_ref
          ? { analysis_attempt_ref: analysisView.recommendation.attempt_ref }
          : {}),
        idempotency_key: composerKey || undefined,
        expected_client_rev: clientRev,
      });
      analytics.track("decision_committed", { thread_id_hash: hashId(threadId) });
      setComposerOpen(false);
      await refresh(false);
    } catch (e) {
      // P1-033 §39: keep the composer open and preserve ALL user input
      analytics.track("decision_commit_failed", {
        thread_id_hash: hashId(threadId), error_code: "commit_failed",
      });
      setPrimaryError(e, "workspace.errCommitFailed");
    } finally {
      setBusy(false);
    }
  };

  const doOpenOutcome = (prefill?: { fact?: string; interpretation?: string | null; comparison?: string | null }) => {
    // S4-R4B-R4 §一: MUTUALLY EXCLUSIVE branches.
    //  • Demo enabled: the prefill (previous_outcome) is IGNORED ENTIRELY —
    //    only the ACTIVE preset's outcome + outcome_action may open the
    //    panel; without them the panel never opens (CTAs are gated too).
    //  • non-Demo with prefill: the existing previous_outcome revise path.
    //  • non-Demo without prefill: the existing blank outcome path.
    if (demo.enabled) {
      if (!demoPreset?.outcome || !demoPreset.outcome_action) return;
      setOutcomeFact("");
      setOutcomeView("");
      setOutcomePick("");
      setOutcomeHappened(demoPreset.outcome);
      setExecStatus(demoPreset.outcome_action.execution_status);
      // §二 (R4B-R4): the observation stage comes from the frozen action
      // ONLY — no hard-coded FINAL fallback on the Demo path.
      setObsStage(demoPreset.outcome_action.observation_stage);
      setExecDone("");
      setUserEval("");
    } else if (prefill) {
      // P1-034: prefill maps the legacy outcome into the structured fields
      setOutcomeFact(prefill.fact ?? "");
      setOutcomeView(prefill.interpretation ?? "");
      setOutcomeHappened(prefill.fact ?? "");
      setUserEval(prefill.interpretation ?? "");
      setOutcomePick(
        prefill.comparison === "MATCHED"
          ? "MATCHED"
          : prefill.comparison === "DIFFERENT"
            ? "DIFFERENT"
            : prefill.comparison === "NOT_YET_CLEAR"
              ? "NOT_YET_CLEAR"
              : "",
      );
      setExecStatus("");
      setExecDone("");
      setObsStage("FINAL");
    } else {
      setOutcomeFact("");
      setOutcomeView("");
      setOutcomePick("");
      setExecStatus("");
      setExecDone("");
      setOutcomeHappened("");
      setUserEval("");
      setObsStage("FINAL");
    }
    setOutcomeKey(crypto.randomUUID());  // P1-034: per-composer idempotency key
    setOutcomeOpen(true);
    analytics.track("outcome_prompt_viewed", { thread_id_hash: hashId(threadId) });
    // Move focus to the expanded section; keyboard users land on the heading,
    // the first choice follows in tab order. No focus trap.
    requestAnimationFrame(() => outcomeHeadingRef.current?.focus());
  };

  const [reviewError, setReviewError] = useState("");
  // PX-2: component-local disclosure state only — long-context clamp and
  // the secondary historical-judgment disclosure. No persisted/URL state.
  const [contextExpanded, setContextExpanded] = useState(false);
  const [pastAiOpen, setPastAiOpen] = useState(false);
  // P1-035: the learning proposal is view-only — adoption (keep/edit/
  // exclude) belongs to P1-036, so no cognition-touching actions here.

  // P1-036: adoption actions on a committed Learning Proposal — one
  // atomic server command; zero provider calls; proposal stays view-only
  // until the user explicitly acts.
  const [adoptBusy, setAdoptBusy] = useState(false);
  const [adoptError, setAdoptError] = useState("");
  const [adoptEditOpen, setAdoptEditOpen] = useState(false);
  const [adoptEditDraft, setAdoptEditDraft] = useState("");
  const [adoptConfirmOpen, setAdoptConfirmOpen] = useState(false);

  const doAdopt = async (
    action: "ACCEPT" | "EDIT_AND_ACCEPT" | "REJECT" | "DEFER",
    edited?: string,
  ) => {
    const lp = thread?.outcome?.review?.learning_proposal;
    if (!lp) return;
    setAdoptBusy(true);
    setAdoptError("");
    analytics.track("learning_proposal_acted", {
      thread_id_hash: hashId(threadId), action,
    });
    try {
      await threadService.adoptLearningProposal(threadId, {
        action,
        review_attempt_ref: thread?.outcome?.review?.review_attempt_ref ?? "",
        proposal_fingerprint: proposalFingerprintOf(lp),
        expected_observation_id: thread?.outcome?.review?.source_refs
          ? String((thread.outcome.review.source_refs as Record<string, unknown>)["observation_id"] ?? "")
          : undefined,
        edited_statement: edited,
        idempotency_key: crypto.randomUUID(),
      });
      if (action === "ACCEPT") analytics.track("learning_proposal_accepted", { thread_id_hash: hashId(threadId) });
      if (action === "EDIT_AND_ACCEPT") analytics.track("learning_proposal_edited", { thread_id_hash: hashId(threadId) });
      if (action === "REJECT") analytics.track("learning_proposal_rejected", { thread_id_hash: hashId(threadId) });
      if (action === "DEFER") analytics.track("learning_proposal_deferred", { thread_id_hash: hashId(threadId) });
      setAdoptEditOpen(false);
      await refresh(true);
    } catch (e) {
      // failure keeps the proposal visible and any edit draft intact
      setAdoptError(errorTextFor(e, "workspace.adoptFailed"));
    } finally {
      setAdoptBusy(false);
    }
  };

  const doGenerateOutcomeReview = async () => {
    setBusy(true);
    setReviewError("");
    try {
      if (demo.enabled) {
        await threadService.generateOutcomeReview(
          threadId,
          demo.locale,
          demoDescriptor("OUTCOME_REVIEW"),
        );
      } else {
        await threadService.generateOutcomeReview(threadId);
      }
      await refresh(true); // committed review persists; reopen shows existing
    } catch {
      setReviewError(t("workspace.reviewGenerateFailed"));
    } finally {
      setBusy(false);
    }
  };

  // P1-034 §31: 稍后再问我 / 条件发生后自己回来 — reschedule follow-up,
  // keep waiting, never create an Outcome.
  const doRescheduleFollowUp = async (days: number | null) => {
    setBusy(true);
    try {
      const at = days === null
        ? new Date(Date.now() + 7 * 86400_000).toISOString()
        : new Date(Date.now() + days * 86400_000).toISOString();
      await threadService.rescheduleFollowUp(threadId, {
        followup_at: at,
        idempotency_key: crypto.randomUUID(),
        expected_client_rev: clientRev,
      });
      analytics.track("outcome_deferred", { thread_id_hash: hashId(threadId) });
      setFollowUpOpen(false);
      setOutcomeOpen(false);
      await refresh(false);
    } catch (e) {
      setPrimaryError(e, "workspace.errRescheduleFailed");
    } finally {
      setBusy(false);
    }
  };

  /** §一.1+§一.2 (R4B-R3): the Demo outcome submit — every field comes from
   *  the frozen preset captured at the call site. actual_execution and
   *  user_evaluation have NO frozen presets in the catalog, so they are
   *  NEVER sent under Demo (the inputs are hidden; see the panel render). */
  const recordOutcomePresetOnly = async (
    outcomeText: string,
    action: { execution_status: "COMPLETED_AS_DECIDED"; observation_stage: "FINAL" },
  ) => {
    setBusy(true);
    analytics.track("outcome_record_started", { thread_id_hash: hashId(threadId) });
    try {
      await threadService.recordOutcome(threadId, {
        execution_status: action.execution_status,
        observation_stage: action.observation_stage,
        actual_outcome: outcomeText,
        idempotency_key: outcomeKey || undefined,
        expected_client_rev: clientRev,
      });
      analytics.track("outcome_recorded", {
        thread_id_hash: hashId(threadId),
        execution_status: action.execution_status,
      });
      setOutcomeOpen(false);
      await refresh(false);
    } catch (e) {
      analytics.track("outcome_record_failed", {
        thread_id_hash: hashId(threadId), error_code: "outcome_failed",
      });
      setPrimaryError(e, "workspace.errOutcomeFailed");
    } finally {
      setBusy(false);
    }
  };

  const doRecordOutcome = async () => {
    // P1-034: Observe records reality (execution + outcome + optional
    // evaluation) — no success/failure forcing, recorded != success.
    // §一.8+§二: under Demo the submit re-derives ALL THREE fields from the
    // ACTIVE preset (never from panel state alone); without an outcome
    // preset nothing is submittable.
    if (demo.enabled) {
      // §一.1 (R4B-R3): the SUBMIT re-reads the ACTIVE preset at call time.
      // The mutable UI states (execStatus/obsStage/outcomeHappened) are NOT
      // the request truth — a stale switch or a tampered field can never
      // reach the request body.
      const action = demoPreset?.outcome_action;
      if (!demoPreset?.outcome || !action) return;
      if (outcomeHappened.trim() !== demoPreset.outcome) return;
      await recordOutcomePresetOnly(demoPreset.outcome, action);
      return;
    }
    const status = execStatus as
      | "NOT_STARTED" | "IN_PROGRESS" | "PARTIALLY_EXECUTED"
      | "COMPLETED_AS_DECIDED" | "CHANGED_COURSE" | "";
    if (!status) return;
    setBusy(true);
    analytics.track("outcome_record_started", { thread_id_hash: hashId(threadId) });
    try {
      // On failure every field stays in local state — the composer is only
      // cleared after a successful save.
      await threadService.recordOutcome(threadId, {
        execution_status: status,
        observation_stage: obsStage,
        actual_execution: execDone.trim() || undefined,
        actual_outcome: outcomeHappened.trim() || undefined,
        user_evaluation: userEval.trim() || undefined,
        idempotency_key: outcomeKey || undefined,
        expected_client_rev: clientRev,
      });
      analytics.track("outcome_recorded", {
        thread_id_hash: hashId(threadId),
        execution_status: status,
      });
      setExecStatus(""); setExecDone(""); setOutcomeHappened("");
      setUserEval(""); setObsStage("FINAL"); setOutcomeKey("");
      setOutcomeFact(""); setOutcomeView(""); setOutcomePick("");
      setOutcomeOpen(false);
      await refresh(false);
    } catch (e) {
      analytics.track("outcome_record_failed", {
        thread_id_hash: hashId(threadId), error_code: "outcome_failed",
      });
      setPrimaryError(e, "workspace.errOutcomeFailed");
    } finally {
      setBusy(false);
    }
  };

  const doPause = async () => {
    setBusy(true);
    try {
      await threadService.pause(threadId);
      analytics.track("decision_paused", { thread_id_hash: hashId(threadId) });
      await refresh(false);
    } finally {
      setBusy(false);
    }
  };

  const doResumeThread = async () => {
    setBusy(true);
    try {
      await threadService.resume(threadId);
      analytics.track("decision_resumed_from_pause", { thread_id_hash: hashId(threadId) });
      await refresh(true);
    } finally {
      setBusy(false);
    }
  };

  const doReframe = async () => {
    setBusy(true);
    try {
      const result = await threadService.reframe(threadId, reframeText, reframeOpen);
      analytics.track("decision_reframed", { thread_id_hash: hashId(threadId) });
      setReframeText("");
      setReframeOpen(false);
      // P0-020: the button says 重新分析 — after a real reframing the same
      // thread must re-run the analysis (reframe only marks prior analysis
      // stale; previously the page just re-showed the old result, which the
      // Owner experienced as "nothing happened"). Idempotent reframes
      // (unchanged text) don't spend a run.
      const idempotent = Boolean((result as { idempotent?: boolean })?.idempotent);
      if (!idempotent) {
        setPhase("thinking");
        setResume(null);
        try {
          await threadService.runAnalysis(threadId, true, hint);
        } catch {
          // the reframed problem is saved; surface the retry affordance
          // through the normal failed/stale path instead of blocking here
        }
      }
      await refresh(true);
    } catch (e) {
      setPrimaryError(e, "workspace.errReframeFailed");
    } finally {
      setBusy(false);
    }
  };

  // P1-032: human labels for internal effect elements (never raw enums) —
  // PX-4A: labels resolve from the catalog with a raw-value fallback.
  const elementLabel = (element: string): string =>
    t.has(`workspace.element.${element}`) ? t(`workspace.element.${element}`) : element;

  const doRejectPast = async () => {
    if (!context?.relevant_past) return;
    setBusy(true);
    try {
      analytics.track("relevant_past_rejected", {
        thread_id_hash: hashId(threadId),
        source_type: context.relevant_past.kind,
      });
      await threadService.rejectRelevantPast(threadId, context.relevant_past.id);
      setContext({ ...context, has_relevant_past: false, relevant_past: null });
    } finally {
      setBusy(false);
    }
  };

  // P1-031: 「这次不相关」— decision-local dismissal of one relevant
  // understanding; never disables the Understanding globally.
  const doDismissUnderstanding = async (sourceRef: string) => {
    if (!context) return;
    const assetId = sourceRef.startsWith("ru:") ? sourceRef.slice(3) : sourceRef;
    setBusy(true);
    try {
      analytics.track("relevant_understanding_dismissed", {
        thread_id_hash: hashId(threadId),
      });
      await threadService.dismissRelevantUnderstanding(threadId, assetId);
      const remaining = (context.relevant_understandings ?? []).filter(
        (item) => item.source_ref !== sourceRef,
      );
      setContext({
        ...context,
        relevant_understandings: remaining,
        relevance_status: remaining.length
          ? context.relevance_status
          : "none_found",
      });
    } finally {
      setBusy(false);
    }
  };

  const showPendingEvolution = (revisionId: string, content: string) => {
    setEvolution((current) => ({
      thread_id: threadId, current: current?.current ?? null,
      entries: [...(current?.entries ?? []).filter((entry) => entry.revision_id !== revisionId), {
        revision_id: revisionId, submitted_at: new Date().toISOString(), new_information: content,
        before: null, after: null, update_status: "pending" as const, changes: [],
      }],
    }));
  };

  const doAddNewInformation = async () => {
    const content = newInformationText.trim();
    if (!content) return;
    setBusy(true);
    setErrorText("");
    const clientRef = crypto.randomUUID();
    let savedRevisionId: string | null = null;
    try {
      const saved = await threadService.addNewInformation(threadId, content, clientRef);
      savedRevisionId = saved.revision_id;
      analytics.track("new_information_submitted", { thread_id_hash: hashId(threadId) });
      setNewInformationText("");
      setNewInformationOpen(false);
      setPhase("thinking");
      showPendingEvolution(saved.revision_id, content);
      void loadEvolution(false);
      const result = await threadService.runAnalysis(threadId, false, hint);
      analytics.track(
        result.status === "failed"
          ? "new_information_analysis_failed"
          : "new_information_analysis_completed",
        { thread_id_hash: hashId(threadId) },
      );
      await refresh(true);
      await loadEvolution(false, savedRevisionId);
    } catch (e) {
      analytics.track("new_information_analysis_failed", { thread_id_hash: hashId(threadId) });
      if (e instanceof PcosApiError && e.code === "quota_exhausted") {
        setPrimaryError(e, "workspace.errNewInfoRetry");
      } else {
        setQuotaOfferErrorText("");
        setErrorText(t("workspace.errNewInfoRetry"));
      }
      await refresh(false);
      if (savedRevisionId) await loadEvolution(false, savedRevisionId);
    } finally {
      setBusy(false);
    }
  };

  const openNewInformation = () => {
    analytics.track("new_information_started", { thread_id_hash: hashId(threadId) });
    setNewInformationOpen(true);
  };

  // P1-012 继续补充: same thread, same revision mechanism as new information
  // — but consumer copy says "more thoughts", NOT "new real-world evidence".
  const openReflectionSupplement = () => {
    setSupplementOpen(true);
  };

  const doAddSupplement = async () => {
    const content = supplementText.trim();
    if (!content) return;
    setBusy(true);
    setErrorText("");
    const clientRef = crypto.randomUUID();
    let saved = false;
    let savedRevisionId: string | null = null;
    try {
      const persisted = await threadService.addNewInformation(threadId, content, clientRef);
      saved = true;
      savedRevisionId = persisted.revision_id;
      analytics.track("new_information_submitted", { thread_id_hash: hashId(threadId) });
      setSupplementText("");
      setSupplementOpen(false);
      setPhase("thinking");
      showPendingEvolution(persisted.revision_id, content);
      void loadEvolution(false);
      await threadService.runAnalysis(threadId, false, hint);
      await refresh(true);
      await loadEvolution(false, savedRevisionId);
    } catch {
      setErrorText(t(saved ? "workspace.errSupplementAnalysisFailed" : "workspace.errSupplementFailed"));
      if (saved) {
        // The append succeeded and is authoritative. Re-read both the run
        // state and owner-scoped history so a persisted failure replaces the
        // optimistic pending entry without ever losing the original text.
        await refresh(true);
        const history = await loadEvolution(false, savedRevisionId ?? undefined);
        if (history?.entries.at(-1)?.update_status === "failed") setPhase("analysis_failed");
      }
    } finally {
      setBusy(false);
    }
  };

  const analysisView = thread?.analysis_result ?? null;
  const evolutionValue = (kind: string, value: unknown) => {
    if (value == null || value === "") return "—";
    if (["readiness", "recommendation_mode", "output_mode"].includes(kind)) {
      const key = `workspace.evolutionValue.${String(value)}`;
      return t.has(key) ? t(key) : t("workspace.evolutionValue.unknown");
    }
    if (Array.isArray(value)) return value.length ? value.join(listJoin) : "—";
    if (typeof value === "object") return t("workspace.evolutionValue.unknown");
    return String(value);
  };
  const evolutionKindLabel = (kind: string) =>
    t.has(`workspace.evolutionChange.${kind}`) ? t(`workspace.evolutionChange.${kind}`) : kind;
  // Long-text before/after: verbatim paragraph for strings, a structured list
  // for array values (never a joined blob), em-dash for an empty side.
  const evolutionTextBlock = (value: unknown) => {
    if (typeof value === "string" && value) return <p className={styles.evolutionLongText}>{value}</p>;
    if (Array.isArray(value) && value.length)
      return <ul className={styles.evolutionValueList}>{value.map((item, index) => <li key={index}>{String(item)}</li>)}</ul>;
    return <p className={styles.evolutionLongText}>—</p>;
  };
  const evolutionEntries = [...(evolution?.entries ?? [])].reverse();
  const visibleEvolutionEntries = showOlderEvolution ? evolutionEntries : evolutionEntries.slice(0, 3);
  const formatEvolutionTime = (value: string | null, compact = false) => {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat(uiLocale, compact
      ? { month: "short", day: "numeric" }
      : { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(date);
  };
  const evolutionStatusKey = (entry: DecisionEvolution["entries"][number]) =>
    entry.update_status === "ready"
      ? entry.changes.length ? "updated" : "unchanged"
      : entry.update_status;
  const openEvolutionHistory = () => {
    const opening = !historyOpen;
    setHistoryOpen(opening);
    if (!opening) return;
    const latest = evolutionEntries[0];
    if (!activeEvolutionId && latest) {
      setActiveEvolutionId(latest.revision_id);
      analytics.track("decision_evolution_entry_expanded", { thread_id_hash: hashId(threadId) });
    }
    if (evolutionViewedRef.current !== threadId) {
      evolutionViewedRef.current = threadId;
      analytics.track("decision_evolution_viewed", {
        thread_id_hash: hashId(threadId), entry_count: evolutionEntries.length,
      });
    }
  };
  const retryEvolutionHistory = () => {
    analytics.track("decision_evolution_history_retry", { thread_id_hash: hashId(threadId) });
    void loadEvolution();
  };
  const evolutionPanel = evolutionEntries.length ? (
    <section className={styles.evolution} aria-labelledby={`decision-evolution-heading-${hashId(threadId)}`}>
      <button
        type="button"
        className={styles.evolutionSummary}
        aria-expanded={historyOpen}
        aria-controls={`decision-evolution-history-${hashId(threadId)}`}
        onClick={openEvolutionHistory}
      >
        <span className={styles.evolutionSummaryTitle} id={`decision-evolution-heading-${hashId(threadId)}`}>
          {t("workspace.evolutionTitle")}
        </span>
        <span className={styles.evolutionSummaryMeta}>
          {t("workspace.evolutionCount", { count: evolutionEntries.length })}
          {evolutionEntries[0]?.submitted_at
            ? ` · ${t("workspace.evolutionRecent", { time: formatEvolutionTime(evolutionEntries[0].submitted_at, true) })}`
            : ""}
        </span>
        <span className={styles.evolutionChevron} aria-hidden="true">›</span>
      </button>
      {historyOpen ? (
        <div className={styles.evolutionHistory} id={`decision-evolution-history-${hashId(threadId)}`}>
          {evolutionError ? (
            <div className={styles.evolutionStatus} role="alert">
              <span>{t("workspace.evolutionError")}</span>
              <button type="button" className={styles.linkBtn} onClick={retryEvolutionHistory}>{t("workspace.evolutionRetry")}</button>
            </div>
          ) : null}
          {visibleEvolutionEntries.map((entry) => {
            const expanded = activeEvolutionId === entry.revision_id;
            const chronologicalIndex = (evolution?.entries ?? []).findIndex((item) => item.revision_id === entry.revision_id) + 1;
            const panelId = `decision-evolution-entry-${hashId(entry.revision_id)}`;
            const statusKey = evolutionStatusKey(entry);
            const fullOpen = fullContentOpenId === entry.revision_id;
            const fullPanelId = `${panelId}-full`;
            // 本次影响 — deterministic material ONLY from the API's own
            // change list: count, kind-label overview (first three), and
            // one-line briefs for short enum scalars. No generative
            // summarizing, no causal wording.
            const kindLabels = entry.changes.map((change) => evolutionKindLabel(change.kind));
            const shownKindLabels = kindLabels.slice(0, 3);
            const kindsText = shownKindLabels.join(listJoin);
            const scalarBriefs = entry.update_status === "ready" ? entry.changes
              .filter((change) => SCALAR_EVOLUTION_KINDS.includes(change.kind)
                && typeof change.before === "string" && change.before
                && typeof change.after === "string" && change.after)
              .map((change) => t("workspace.evolutionScalarBrief", {
                kind: evolutionKindLabel(change.kind),
                before: evolutionValue(change.kind, change.before),
                after: evolutionValue(change.kind, change.after),
              })) : [];
            return <article className={styles.evolutionEntry} key={entry.revision_id}>
              <button
                type="button"
                className={styles.evolutionToggle}
                aria-expanded={expanded}
                aria-controls={panelId}
                onClick={() => {
                  setActiveEvolutionId(expanded ? null : entry.revision_id);
                  if (!expanded) analytics.track("decision_evolution_entry_expanded", { thread_id_hash: hashId(threadId) });
                }}
              >
                <span className={styles.evolutionEntryTitle}>{t("workspace.evolutionEntryTitle", { index: chronologicalIndex })}</span>
                <span className={styles.evolutionEntryTime}>{formatEvolutionTime(entry.submitted_at)}</span>
                <span className={styles.evolutionEntryStatus} data-status={statusKey}>
                  {statusKey === "updated" && entry.changes.length
                    ? t("workspace.evolutionStatusUpdatedCount", { count: entry.changes.length })
                    : t(`workspace.evolutionStatus.${statusKey}`)}
                </span>
                <span className={styles.evolutionChevron} aria-hidden="true">›</span>
              </button>
              {expanded ? <div className={styles.evolutionBody} id={panelId}>
                <div className={styles.evolutionSection}>
                  <h3>{t("workspace.evolutionImpact")}</h3>
                  {entry.update_status === "ready" && entry.changes.length ? <>
                    <p className={styles.evolutionImpactSummary}>{t("workspace.evolutionChangedSummary", { count: entry.changes.length })}</p>
                    <p className={styles.evolutionKindOverview}>
                      {kindLabels.length > shownKindLabels.length
                        ? t("workspace.evolutionChangedKindsMore", { kinds: kindsText, count: entry.changes.length })
                        : t("workspace.evolutionChangedKindsAll", { kinds: kindsText, count: entry.changes.length })}
                    </p>
                    {scalarBriefs.length ? (
                      <ul className={styles.evolutionBriefList}>
                        {scalarBriefs.map((brief) => <li key={brief}>{brief}</li>)}
                      </ul>
                    ) : null}
                  </> : entry.update_status === "ready" ? (
                    <p>{t("workspace.evolutionNoVisibleChange")}</p>
                  ) : entry.update_status === "pending" ? (
                    <p role="status" aria-live="polite">{t("workspace.evolutionPendingMessage")}</p>
                  ) : entry.update_status === "failed" ? (
                    <div className={styles.evolutionFailure}>
                      <p>{t("workspace.evolutionFailedMessage")}</p>
                      <button type="button" className={styles.linkBtn} onClick={doRetry} disabled={busy}>
                        {busy ? t("workspace.retrying") : t("workspace.retryCta")}
                      </button>
                    </div>
                  ) : (
                    <p>{t("workspace.evolutionUnavailableMessage")}</p>
                  )}
                </div>
                {entry.update_status === "ready" && entry.changes.length ? (
                  <div className={styles.evolutionSection}>
                    <h3>{t("workspace.evolutionChangesTitle")}</h3>
                    <ul className={styles.evolutionChangeList}>
                      {entry.changes.map((change, index) => {
                        const changeKey = `${entry.revision_id}:${index}`;
                        const changeOpen = expandedChangeKeys.includes(changeKey);
                        const changePanelId = `${panelId}-change-${index}`;
                        const isSetChange = Boolean(change.added?.length || change.removed?.length);
                        const rowMeta = isSetChange ? [
                          change.added?.length ? t("workspace.evolutionAddedCount", { count: change.added.length }) : null,
                          change.removed?.length ? t("workspace.evolutionRemovedCount", { count: change.removed.length }) : null,
                        ].filter(Boolean).join(" · ") : t("workspace.evolutionChangedRowMeta");
                        return <li key={`${change.kind}-${index}`}>
                          <button
                            type="button"
                            className={styles.evolutionChangeToggle}
                            aria-expanded={changeOpen}
                            aria-controls={changePanelId}
                            onClick={() => setExpandedChangeKeys((keys) => changeOpen
                              ? keys.filter((key) => key !== changeKey)
                              : [...keys, changeKey])}
                          >
                            <span className={styles.evolutionChangeLabel}>{evolutionKindLabel(change.kind)}</span>
                            <span className={styles.evolutionChangeMeta}>{rowMeta}</span>
                            <span className={styles.evolutionChevron} aria-hidden="true">›</span>
                          </button>
                          {changeOpen ? (
                            <div className={styles.evolutionChangeBody} id={changePanelId}>
                              {isSetChange ? (
                                <div className={styles.evolutionSetChange}>
                                  {change.added?.length ? <div>
                                    <p className={styles.evolutionChangeGroupLabel}>{t("workspace.evolutionAddedLabel")}</p>
                                    <ul className={styles.evolutionValueList}>
                                      {change.added.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}
                                    </ul>
                                  </div> : null}
                                  {change.removed?.length ? <div>
                                    <p className={styles.evolutionChangeGroupLabel}>{t("workspace.evolutionRemovedLabel")}</p>
                                    <ul className={styles.evolutionValueList}>
                                      {change.removed.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}
                                    </ul>
                                  </div> : null}
                                </div>
                              ) : SCALAR_EVOLUTION_KINDS.includes(change.kind) && !Array.isArray(change.before) && !Array.isArray(change.after) ? (
                                <dl className={styles.evolutionScalarChange}>
                                  <div><dt>{t("workspace.evolutionOriginalLabel")}</dt><dd>{evolutionValue(change.kind, change.before)}</dd></div>
                                  <div><dt>{t("workspace.evolutionCurrentLabel")}</dt><dd>{evolutionValue(change.kind, change.after)}</dd></div>
                                </dl>
                              ) : (
                                <div className={styles.evolutionLongChange}>
                                  <div>
                                    <p className={styles.evolutionChangeGroupLabel}>{t("workspace.evolutionOriginalLabel")}</p>
                                    {evolutionTextBlock(change.before)}
                                  </div>
                                  <div>
                                    <p className={styles.evolutionChangeGroupLabel}>{t("workspace.evolutionCurrentLabel")}</p>
                                    {evolutionTextBlock(change.after)}
                                  </div>
                                </div>
                              )}
                            </div>
                          ) : null}
                        </li>;
                      })}
                    </ul>
                  </div>
                ) : null}
                <div className={styles.evolutionFullSection}>
                  <button
                    type="button"
                    className={styles.evolutionChangeToggle}
                    aria-expanded={fullOpen}
                    aria-controls={fullPanelId}
                    onClick={() => setFullContentOpenId(fullOpen ? null : entry.revision_id)}
                  >
                    <span className={styles.evolutionChangeLabel}>{t("workspace.evolutionFullToggle")}</span>
                    <span className={styles.evolutionChevron} aria-hidden="true">›</span>
                  </button>
                  {fullOpen ? (
                    <div className={styles.evolutionFullBody} id={fullPanelId}>
                      <p className={styles.evolutionFullNote}>{t("workspace.evolutionFullNote")}</p>
                      <p className={styles.evolutionOriginal}>{entry.new_information}</p>
                    </div>
                  ) : null}
                </div>
              </div> : null}
            </article>;
          })}
          {!showOlderEvolution && evolutionEntries.length > 3 ? (
            <button type="button" className={styles.evolutionOlder} onClick={() => setShowOlderEvolution(true)}>
              {t("workspace.evolutionOlder")}
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  ) : evolutionLoading ? (
    <p className={styles.evolutionStatus} role="status" aria-live="polite">{t("workspace.evolutionLoading")}</p>
  ) : evolutionError ? (
    <div className={styles.evolutionStatus} role="alert">
      <span>{t("workspace.evolutionError")}</span>
      <button type="button" className={styles.linkBtn} onClick={retryEvolutionHistory}>{t("workspace.evolutionRetry")}</button>
    </div>
  ) : null;
  const staleJudgment = analysisView && !("incomplete" in analysisView)
    && (resume?.analysis.stale || phase === "thinking" || phase === "analysis_failed") ? (
    <div className={styles.recoveryBox}>
      <p className={styles.sectionTitle}>{t("workspace.previousJudgmentTitle")}</p>
      <p className={styles.analysisTendency}>{analysisView.judgment}</p>
      <p className={styles.hintText}>{t("workspace.previousJudgmentStale")}</p>
    </div>
  ) : null;
  const isNotReady = Boolean(
    analysisView
      && !("incomplete" in analysisView)
      && analysisView.recommendation_readiness === "NOT_READY_TO_DECIDE",
  );
  // P1-012: a reflection/non-decision input gets reflection semantics —
  // no decision CTAs, no pause, supplement/convert instead.
  const isReflection = Boolean(
    analysisView && !("incomplete" in analysisView) && analysisView.response_intent === "REFLECTION",
  );
  // P1-033 §36/§37: a fresh, ready, DIRECTIONAL recommendation offers the
  // accept path; consultative / no-strong states offer only 记录我的决定.
  // NOT_READY / stale offer update-analysis + independent commit only.
  const hasDirectionalRecommendation = Boolean(
    analysisView
      && !("incomplete" in analysisView)
      && analysisView.recommendation_readiness === "READY_TO_DECIDE"
      && !resume?.analysis.stale
      && (analysisView.output_mode ?? "DIRECT") !== "CONSULTATIVE"
      && analysisView.recommendation?.mode !== "MULTIPLE_VALID_OPTIONS"
      && analysisView.recommendation?.mode !== "EXPERIMENT_FIRST",
  );
  // P1-021: the top badge uses the SAME consumer journey-stage projection as
  // Home/History — never raw lifecycle (a decided thread with a complete
  // outcome badges as 已结束).
  const analysisPending = phase === "thinking"
    && resume?.next_required_action === "start_analysis";
  const workspaceStageLabel = thread
    ? t(analysisPending ? "workspace.badgeAnalysisPending" : journeyStageBadgeKey(thread, phase, isReflection))
    : t("workspace.loadingThread");
  // P1-021: a complete committed Outcome makes the original decision part of
  // the historical record — no ordinary 修改决定 from the ended state.
  const outcomeEnded = Boolean(
    thread?.outcome
      && thread.outcome.comparison !== "NOT_YET_CLEAR"
      && (thread.outcome.comparison === "MATCHED" || thread.outcome.comparison === "DIFFERENT"),
  );

  // B5-R2-R2: ownership gate — the loaded view belongs to a thread that is
  // no longer the current threadId (a switch happened; the new thread has
  // not committed yet). This must not depend on effect timing: gate the
  // render synchronously by thread identity and show the neutral load state.
  if (thread && thread.thread_id !== threadId) {
    return <LoadingState label={t("workspace.loadingThread")} />;
  }
  if (phase === "loading") {
    if (errorText) return <ErrorState message={errorText} onRetry={() => void refresh(true)} />;
    return <LoadingState label={t("workspace.loadingThread")} />;
  }
  if (phase === "not_found")
    return <EmptyState title={t("workspace.phase.not_found")} detail={t("workspace.notFoundDetail")} />;

  return (
    <div className={styles.workspaceShell}>
      <header className={styles.workspaceHeader}>
        <div>
          <p className={styles.workspaceEyebrow}>{t("workspace.eyebrow")}</p>
          <h1 className={styles.workspaceTitle}>{thread?.title || tc("fallbackThreadTitle")}</h1>
        </div>
        <span className={styles.statusPill} data-phase={analysisPending ? "analysis_pending" : phase}>
          {workspaceStageLabel}
        </span>
      </header>

      {errorText ? (
        <div className={styles.recoveryBox} role="alert">
          <p className={styles.sectionTitle}>{t("workspace.errorBoxTitle")}</p>
          <p>{errorText}</p>
          {errorText === quotaOfferErrorText && quotaOfferErrorText ? (
            <p>
              <a
                className={styles.secondaryButton}
                href="/you"
                data-testid="workspace-quota-upgrade-cta"
              >
                {tc("workspaceQuotaUpgradeCta")}
              </a>
            </p>
          ) : null}
          <button className={styles.secondaryButton} onClick={() => {
            setErrorText("");
            setQuotaOfferErrorText("");
          }}>{tc("dismiss")}</button>
        </div>
      ) : null}

      {phase === "draft" ? (
        <section className={styles.workspaceCard}>
          <label className={styles.fieldLabel} htmlFor="problem">
            {t("workspace.draftLabel")}
          </label>
          <textarea
            id="problem"
            className={styles.workspaceTextarea}
            value={problem}
            onChange={(e) => setProblem(e.target.value)}
            placeholder={t("workspace.draftPlaceholder")}
            rows={5}
          />
          <footer className={styles.workspaceFooter}>
            <span aria-live="polite">
              {saveState === "saving"
                ? tc("saving")
                : saveState === "saved"
                  ? t("workspace.statusText.draftSaved")
                  : saveState === "conflict"
                    ? t("workspace.saveConflict")
                    : ""}
            </span>
            <button
              className={styles.primaryBtn}
              onClick={doSubmit}
              disabled={busy || !problem.trim()}
            >
              {t("workspace.submitCta")}
            </button>
          </footer>
        </section>
      ) : null}

      {phase === "thinking" ? (
        <section className={styles.workspaceCard} aria-busy={busy || !analysisPending}>
          {contextTextOf(thread ?? {}) ? (
            <ContextAnchor
              text={contextTextOf(thread ?? {})}
              expanded={contextExpanded}
              onToggle={() => setContextExpanded((v) => !v)}
            />
          ) : null}
          {staleJudgment}
          {analysisPending && !busy ? (
            <>
              <p className={styles.sectionTitle}>{t("workspace.pendingAnalysisTitle")}</p>
              <p className={styles.hintText}>{t("workspace.pendingAnalysisBody")}</p>
              <div className={styles.workspaceFooter}>
                <button className={styles.primaryBtn} onClick={doStartPendingAnalysis}>
                  {t("workspace.submitCta")}
                </button>
              </div>
            </>
          ) : (
            <>
              <p className={styles.thinkingText}>{t("workspace.thinkingText")}</p>
              <p className={styles.hintText}>{t("workspace.thinkingHint")}</p>
            </>
          )}
          {evolutionPanel}
        </section>
      ) : null}

      {phase === "analysis_failed" ? (
        <section className={styles.workspaceCard}>
          {contextTextOf(thread ?? {}) ? (
            <ContextAnchor
              text={contextTextOf(thread ?? {})}
              expanded={contextExpanded}
              onToggle={() => setContextExpanded((v) => !v)}
            />
          ) : null}
          {staleJudgment}
          <div className={styles.recoveryBox} role="alert">
            <p className={styles.sectionTitle}>{t("workspace.failedTitle")}</p>
            <p>{t("workspace.failedBody")}</p>
            <p className={styles.hintText}>
              {busy
                ? t("workspace.failedBusyHint")
                : providerFailure
                  ? t("workspace.failedProviderHint")
                  : t("workspace.failedHint")}
            </p>
            <button className={styles.primaryBtn} onClick={doRetry} disabled={busy}>
              {busy ? t("workspace.retrying") : t("workspace.retryCta")}
            </button>
          </div>
          {evolutionPanel}
        </section>
      ) : null}

      {phase === "need_information" ? (
        <section className={styles.workspaceCard}>
          {contextTextOf(thread ?? {}) ? (
            <ContextAnchor
              text={contextTextOf(thread ?? {})}
              expanded={contextExpanded}
              onToggle={() => setContextExpanded((v) => !v)}
            />
          ) : null}
          <p className={styles.sectionTitle}>{t("workspace.needInfoTitle")}</p>
          <p className={styles.hintText}>{t("workspace.needInfoHint")}</p>
          {(resume?.clarification_questions?.length ?? 0) > 0 ? (
            <div className={styles.questionList}>
              {(resume?.clarification_questions ?? []).map((q, idx) => (
                <div key={q.id} className={styles.clarQuestionBlock}>
                  <p className={styles.clarQuestionText}>
                    {resume?.clarification_questions && resume.clarification_questions.length > 1
                      ? t("workspace.questionLabel", { index: idx + 1, question: q.question })
                      : q.question}
                  </p>
                  <label className={styles.srOnly} htmlFor={`clar-${q.id}`}>
                    {t("workspace.answerAria", { question: q.question })}
                  </label>
                  <textarea
                    id={`clar-${q.id}`}
                    className={styles.workspaceTextarea}
                    rows={2}
                    value={demo.enabled && demoPreset?.clarification_choice
                      ? demoPreset.clarification_choice
                      : (clarAnswers[q.id] ?? "")}
                    readOnly={demoReadOnly}
                    onChange={(e) =>
                      setClarAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                    }
                    placeholder={t("workspace.answerPlaceholder")}
                  />
                </div>
              ))}
              <p className={styles.hintText} aria-live="polite">
                {t("workspace.remaining", { count: resume?.clarification_remaining ?? 0 })}
              </p>
            </div>
          ) : resume?.clarification_degraded ? (
            <div className={styles.recoveryBox} role="alert">
              <p>{t("workspace.degradedTitle")}</p>
              <p className={styles.hintText}>{t("workspace.degradedHint")}</p>
              <button
                className={styles.primaryBtn}
                onClick={() => {
                  setReframeText(problem);
                  setReframeOpen(false);
                }}
                disabled={busy}
              >
                {t("workspace.reframeTitle")}
              </button>
            </div>
          ) : (
            <div className={styles.recoveryBox} role="alert">
              <p>{t("workspace.loadFailedTitle")}</p>
              <button className={styles.primaryBtn} onClick={() => void refresh(true)} disabled={busy}>
                {t("workspace.reloadCta")}
              </button>
            </div>
          )}
          {resume?.clarification_degraded ? null : (
          <footer className={styles.workspaceFooter}>
            <span className={styles.hintText}>{t("workspace.partialAnswerHint")}</span>
            <button
              className={styles.primaryBtn}
              onClick={doAnswerClarification}
              disabled={busy || (demo.enabled && !demoPreset?.clarification_choice)}
            >
              {demo.enabled && !demoPreset?.clarification_choice
                ? t("workspace.demoPresetPending")
                : busy ? tc("saving") : t("workspace.submitAnswersCta")}
            </button>
          </footer>
          )}
        </section>
      ) : null}

      {phase === "analysis_ready" ? (
        <section className={styles.workspaceCard}>
          {/* PX-2.1: user context first; the AI judgment stays primary while
              the user is still deciding, and a stale analysis must never
              visually outrank the need-to-update state */}
          {contextTextOf(thread ?? {}) ? (
            <ContextAnchor
              text={contextTextOf(thread ?? {})}
              expanded={contextExpanded}
              onToggle={() => setContextExpanded((v) => !v)}
              originalLabel={Boolean(analysisView && "recommendation_readiness" in analysisView && analysisView.recommendation_readiness === "NOT_READY_TO_DECIDE" && !resume?.analysis.stale)}
            />
          ) : null}
          {resume?.analysis.stale ? (
            <p className={styles.hintText}>{t("workspace.staleNotice")}</p>
          ) : null}
            {demo.enabled && !demoPreset?.user_decision ? (
              <p className={styles.hintText}>{t("workspace.demoPresetPending")}</p>
            ) : null}
          {/* 来源分界：上方是用户的原始描述，下方开始是 Neral 的分析产出。
              明确区分两类内容来源，避免用户把 AI 分析误读为自己的表述。 */}
          {contextTextOf(thread ?? {}) ? (
            <div className={styles.analysisSourceBoundary} aria-hidden="true" />
          ) : null}
          <p className={styles.sectionTitle}>
            {isReflection
              ? t("workspace.sectionReflection")
              : analysisView && !("incomplete" in analysisView) && analysisView.recommendation_readiness === "NOT_READY_TO_DECIDE"
              ? t("workspace.sectionNotReady")
              : analysisView && !("incomplete" in analysisView) && analysisView.recommendation?.mode === "MULTIPLE_VALID_OPTIONS"
                ? t("workspace.sectionMultiple")
                : analysisView && !("incomplete" in analysisView) && analysisView.output_mode === "CONDITIONAL"
                  ? t("workspace.sectionConditional")
                  : t("workspace.sectionRecommendation")}
          </p>
          {analysisView && !("incomplete" in analysisView) && analysisView.judgment ? (
            (() => {

              // P1-003: deterministic, meaning-preserving presentation
              // normalization (format only — no rewriting, no truncation).
              const judgmentParas = formatJudgmentParagraphs(
                stripJudgmentPrefix(analysisView.judgment),
              );


              const reasons = analysisView.key_reasons
                // P1-005: a single provider line may pack "1）…；2）…" —
                // split on explicit numbered boundaries only (null-safe).
                .flatMap((reason) => splitReasonItems(stripReasonBoilerplate(reason)) ?? [stripReasonBoilerplate(reason)])
                .filter(Boolean);
              const actions = analysisView.next_action
                ? splitActionClauses(analysisView.next_action)
                : null;
              // P1-005/P1-006: CONDITIONAL and CONSULTATIVE surface their
              // turning rules in the main body — the authoritative
              // what_would_change list as-is, never invented bullets.
              const showsTurningRules = analysisView.output_mode === "CONDITIONAL" || analysisView.output_mode === "CONSULTATIVE";
              const turningRules = showsTurningRules
                ? analysisView.what_would_change
                    .flatMap((item) => splitReasonItems(stripReasonBoilerplate(item)) ?? [stripReasonBoilerplate(item)])
                    .filter(Boolean)
                : [];
              // P1-006: the consultative comparative structure replaces the
              // generic reasons/sections presentation when the authoritative
              // block exists (legacy payloads keep the generic path).
              const consultative = analysisView.output_mode === "CONSULTATIVE"
                ? analysisView.consultative ?? null
                : null;
              // NAE-01 R2: an empty consultative block (no frame, no options
              // with meaning, no factors, no ranking) must not produce an
              // empty relations region — mirror the component's own
              // renderable-content predicate here.
              const consultativeShows = Boolean(
                consultative
                && (consultative.problem_frame.trim()
                  || consultative.options.some((option) => option.meaning.trim())
                  || consultative.decisive_factors.some((factor) => factor.trim())
                  || consultative.current_ranking.some((ranking) => ranking.trim())),
              );
              // P0-A: the default cognition-aware cue — only when the
              // current analysis is usable (not stale) and a remembered
              // understanding materially affected it. Secondary to the
              // recommendation, visible without expansion.
              const cue = thread?.analysis?.stale
                ? null
                : cognitionCue(
                    (context?.relevant_understandings ?? []) as CueUnderstanding[],
                    (analysisView.relevant_context_effects ?? []) as CueEffect[],
                  );
              // Owner-approved v1.1: a first-class Reflection payload renders
              // through the dedicated structure (no numbered Decision
              // sections, no duplicated judgment paragraph — the projection
              // mirrors the orientation into `judgment` for legacy consumers).
              const reflection = analysisView.reflection_response ?? null;
              if (reflection && reflection.orientation) {
                return <ReflectionStructure data={reflection} />;
              }
              if (analysisView.recommendation_readiness === "NOT_READY_TO_DECIDE") {
                const hasRelations = analysisView.output_mode === "CONSULTATIVE" && (consultativeShows || turningRules.length > 0);
                // B8-R6：标题数量与实际渲染行数一致——packed「1）…2）…」先拆分
                const unknownItems = (analysisView.critical_unknowns ?? [])
                  .flatMap((item) => splitReasonItems(item) ?? [item]);
                return (
                  <div className={styles.analysisBody}>
                    {judgmentParas.map((p, i) => (
                      <p key={i} className={styles.analysisTendency}>{p}</p>
                    ))}
                    {cue ? <p className={styles.cognitionCue}>{t(cue.key, cue.values)}</p> : null}
                    {/* NAE-01 slice: for NOT_READY the unknowns ARE the focus —
                        they come straight after the judgment, before anything
                        option-shaped (honest insufficiency first). */}
                    {(analysisView.critical_unknowns ?? []).length || (!hasRelations && analysisView.next_action) ? (
                      <div className={styles.readingRegion}>
                        {/* B8-R6 体验门一轮：推进动作先行（首屏可见），未知目录
                            随后逐项展开；标题带总数。 */}
                        {!hasRelations && analysisView.next_action ? (
                          <div className={styles.analysisNextAction}>
                            <p className={styles.analysisNextLabel}>{t("workspace.notReadyActionTitle")}</p>
                            <p className={styles.analysisReason}>{analysisView.next_action}</p>
                          </div>
                        ) : null}
                        {unknownItems.length === 1 ? (
                          <div className={styles.analysisNextAction}>
                            <p className={styles.analysisNextLabel}>{t("workspace.notReadyUnknownTitle")}</p>
                            <p className={styles.analysisReason}>{unknownItems[0]}</p>
                          </div>
                        ) : unknownItems.length > 1 ? (
                          <div className={styles.analysisNextAction}>
                            <p className={styles.analysisNextLabel}>
                              {t("workspace.notReadyUnknownTitleCount", { count: unknownItems.length })}
                            </p>
                            <ol className={styles.unknownDirectory}>
                              {unknownItems.map((item, i) => (
                                <UnknownItemRow key={`unk${i}`} index={i + 1} text={item} />
                              ))}
                            </ol>
                          </div>
                        ) : null}
                        <p className={styles.hintText}>{t("workspace.notReadyNextHint")}</p>
                      </div>
                    ) : <p className={styles.hintText}>{t("workspace.notReadyNextHint")}</p>}
                  {analysisView.output_mode === "CONSULTATIVE" && (consultativeShows || turningRules.length > 0) ? (
                    <div className={styles.readingRegion}>
                      {consultativeShows && consultative ? <ConsultativeStructure data={consultative} /> : null}
                      {analysisView.output_mode === "CONSULTATIVE" && turningRules.length > 0 ? (
                        <div className={styles.analysisNextAction}>
                          <p className={styles.analysisNextLabel}>{t("workspace.turningTitle")}</p>
                          <ul className={styles.analysisActionList}>
                            {turningRules.map((c, i) => (
                              <li key={`${i}-${c}`} className={styles.analysisReason}>{c}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                  {hasRelations && analysisView.next_action ? (
                    <div className={styles.readingRegion}>
                      <p className={styles.analysisNextLabel}>{t("workspace.notReadyActionTitle")}</p>
                      <p className={styles.analysisReason}>{analysisView.next_action}</p>
                      <p className={styles.hintText}>{t("workspace.notReadyNextHint")}</p>
                    </div>
                  ) : null}
                  </div>
                );
              }
              // NAE-01 UI-R1: CONDITIONAL reads as 已知道/还不知道 contrast
              // (reasons are the analysis' known basis — never labeled as
              // verified facts), then the turning-conditions group, then an
              // independent next step.
              if (analysisView.output_mode === "CONDITIONAL") {
                return (
                  <div className={styles.analysisBody}>
                    {judgmentParas.map((p, i) => (
                      <p key={i} className={styles.analysisTendency}>{p}</p>
                    ))}
                    {cue ? <p className={styles.cognitionCue}>{t(cue.key, cue.values)}</p> : null}
                    <div className={styles.contrastColumns}>
                      <div className={styles.contrastCol}>
                        <p className={`${styles.contrastLabel} ${styles.contrastLabelKnown}`}>{t("workspace.knownLabel")}</p>
                        {reasons.length > 0 ? (
                          <ul className={styles.contrastList}>
                            {reasons.map((reason, i) => <li key={`${i}-${reason}`}>{reason}</li>)}
                          </ul>
                        ) : null}
                      </div>
                      {(analysisView.critical_unknowns ?? []).length ? (
                        <div className={styles.contrastCol}>
                          <p className={`${styles.contrastLabel} ${styles.contrastLabelUnknown}`}>{t("workspace.unknownLabel")}</p>
                          <ul className={styles.contrastList}>
                            {(analysisView.critical_unknowns ?? [])
                              .flatMap((item) => splitReasonItems(item) ?? [item])
                              .map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}
                          </ul>
                        </div>
                      ) : null}
                    </div>
                    {turningRules.length > 0 ? (
                      <div className={styles.readingRegion}>
                        <div className={styles.analysisNextAction}>
                          <p className={styles.analysisNextLabel}>{t("workspace.turningTitle")}</p>
                          <ul className={styles.analysisActionList}>
                            {turningRules.map((c, i) => (
                              <li key={`${i}-${c}`} className={styles.analysisReason}>{c}</li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    ) : null}
                    {analysisView.next_action ? (
                      <div className={styles.readingRegion}>
                        <div className={styles.analysisNextAction}>
                          <p className={styles.analysisNextLabel}>{t("workspace.nextStepLabel")}</p>
                          {actions ? (
                            <ul className={styles.analysisActionList}>
                              {actions.map((a, i) => (
                                <li key={`${i}-${a}`} className={styles.analysisReason}>{a}</li>
                              ))}
                            </ul>
                          ) : (
                            <p className={styles.analysisReason}>{analysisView.next_action}</p>
                          )}
                        </div>
                      </div>
                    ) : null}
                  </div>
                );
              }
              return (
                <div className={styles.analysisBody}>
                  {judgmentParas.map((p, i) => (
                    <p key={i} className={styles.analysisTendency}>{p}</p>
                  ))}
                  {cue ? <p className={styles.cognitionCue}>{t(cue.key, cue.values)}</p> : null}
                  {/* NAE-01 slice: the key unknowns are part of the focus
                      region for every decision output — visible by default,
                      never gated behind expansion (legacy reflections keep
                      their dedicated non-decision structure). */}
                  {!isReflection && (analysisView.critical_unknowns ?? []).length ? (
                    <div className={styles.analysisNextAction}>
                      <p className={styles.analysisNextLabel}>{t("workspace.confirmFirstTitle")}</p>
                      <ul className={styles.analysisActionList}>
                        {(analysisView.critical_unknowns ?? [])
                          .flatMap((item) => splitReasonItems(item) ?? [item])
                          .map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}
                      </ul>
                    </div>
                  ) : null}
                  {consultativeShows || reasons.length > 0 || turningRules.length > 0 || ((analysisView.output_mode === "CONSULTATIVE" || isReflection) && analysisView.sections && Object.keys(analysisView.sections).length > 0) ? (
                  <div className={styles.readingRegion}>
                  {consultativeShows && consultative ? (
                    <ConsultativeStructure data={consultative} />
                  ) : (
                    <>
                      {reasons.length > 0 ? (
                        <p className={styles.analysisNextLabel}>{t("workspace.whyLabel")}</p>
                      ) : null}
                      {reasons.length > 0 ? (
                        <ol className={styles.analysisReasonList}>
                          {reasons.map((reason, i) => (
                            <li key={`${i}-${reason}`} className={styles.analysisReason}>{reason}</li>
                          ))}
                        </ol>
                      ) : null}
                      {(analysisView.output_mode === "CONSULTATIVE" || isReflection) && analysisView.sections ? (
                        <div className={styles.whyPanel}>
                          {Object.entries(analysisView.sections).map(([kind, content], index) => (
                            <section key={kind}>
                              <p className={styles.analysisNextLabel}>
                                {String(index + 1).padStart(2, "0")}{" "}
                                {t.has(`workspace.sectionKind.${kind}`)
                                  ? t(`workspace.sectionKind.${kind}`)
                                  : t("workspace.sectionKind.fallback")}
                              </p>
                              <p className={styles.analysisReason}>{content}</p>
                            </section>
                          ))}
                        </div>
                      ) : null}
                    </>
                  )}
                  {turningRules.length > 0 ? (
                    <div className={styles.analysisNextAction}>
                      <p className={styles.analysisNextLabel}>{t("workspace.turningTitle")}</p>
                      <ul className={styles.analysisActionList}>
                        {turningRules.map((c, i) => (
                          <li key={`${i}-${c}`} className={styles.analysisReason}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  </div>
                  ) : null}
                  {analysisView.next_action ? (
                    <div className={styles.readingRegion}>
                    {analysisView.next_action ? (
                      <div className={styles.analysisNextAction}>
                        <p className={styles.analysisNextLabel}>{t("workspace.nextStepLabel")}</p>
                        {actions ? (
                          <ul className={styles.analysisActionList}>
                            {actions.map((a, i) => (
                              <li key={`${i}-${a}`} className={styles.analysisReason}>{a}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className={styles.analysisReason}>{analysisView.next_action}</p>
                        )}
                      </div>
                    ) : null}
                  </div>
                  ) : null}
                </div>
              );
            })()
          ) : analysisView && "incomplete" in analysisView ? (
            <div className={styles.recoveryBox} role="alert">
              <p>{t("workspace.incompleteRenderError")}</p>
              <button className={styles.primaryBtn} onClick={() => void refresh(true)} disabled={busy}>
                {t("workspace.reloadCta")}
              </button>
            </div>
          ) : (
            <div className={styles.analysisBody}>
              <p className={styles.analysisTendency}>{thread?.final_decision}</p>
              {thread?.decision_note ? (
                <p className={styles.analysisReason}>{thread.decision_note}</p>
              ) : null}
            </div>
          )}
          {(() => {
            // P1-003: expansion adds depth only — deduplicate anything the
            // default view already shows; hide the control when nothing
            // deeper exists (no relevant past, no long-term context, no
            // not-yet-visible "what would change" items).
            const complete =
              analysisView && !("incomplete" in analysisView) && analysisView.judgment
                ? analysisView
                : null;
            const visibleReasons = complete
              ? complete.key_reasons.map(stripReasonBoilerplate)
              : [];
            const reasonSet = new Set(visibleReasons);
            // P1-005/P1-006: CONDITIONAL and CONSULTATIVE already show the
            // full what_would_change list as turning rules in the main body
            // — the expanded panel must not repeat them.
            const turningSet = new Set(
              complete && (complete.output_mode === "CONDITIONAL" || complete.output_mode === "CONSULTATIVE")
                ? complete.what_would_change.map(stripReasonBoilerplate)
                : [],
            );
            const deeperChanges = complete
              ? complete.what_would_change.filter((w) => {
                  const stripped = stripReasonBoilerplate(w);
                  return !reasonSet.has(w) && !reasonSet.has(stripped) && !turningSet.has(stripped);
                })
              : [];
            const relevantPastOnly = Boolean(
              context?.has_relevant_past
                && context.relevant_past
                && (context?.relevant_understandings ?? []).length === 0
                && deeperChanges.length === 0,
            );
            const hasDeeper =
              deeperChanges.length > 0 ||
              (context?.has_relevant_past ?? false) ||
              (context?.has_long_term_context ?? false);
            if (!hasDeeper) return null;
            return (
              <>
                <button
                  className={styles.linkBtn}
                  onClick={() => {
                    analytics.track("analysis_explanation_expanded", { thread_id_hash: hashId(threadId) });
                    if (context?.has_relevant_past) {
                      analytics.track("relevant_past_viewed", {
                        thread_id_hash: hashId(threadId),
                        source_type: context.relevant_past?.kind ?? "other",
                      });
                    }
                    setShowWhy((v) => !v);
                  }}
                  aria-expanded={showWhy}
                >
                  {/* NAE-01 B5-R1: when the only history is a relevant past
                      experience (no understanding/effect), the entry names it
                      directly instead of promising reasoning depth. B5-R2-R1:
                      when an experience AND understandings coexist, the entry
                      still names the experience so it stays discoverable. */}
                  {relevantPastOnly
                    ? t("workspace.pastOnlyToggle")
                    : Boolean(context?.has_relevant_past)
                      && (context?.relevant_understandings ?? []).length > 0
                    ? t("workspace.pastWithUnderstandingToggle")
                    : showWhy
                      ? t("workspace.whyToggleOpen")
                      : t("workspace.whyToggleClosed")}
                </button>
                {showWhy ? (
                  <div className={styles.whyPanel}>
                    {(context?.relevant_understandings ?? []).length > 0 ? (
                      <div className={styles.pastCard}>
                        <p className={styles.pastTitle}>
                          {t("workspace.whyLongtermTitle")}
                        </p>
                        {(context?.relevant_understandings ?? []).map((item) => {
                          // P1-032: what this understanding actually changed
                          // in the committed analysis (NOT_USED = honest zero)
                          const effect = (
                            thread?.analysis_result?.relevant_context_effects ?? []
                          ).find(
                            (e: { source_ref: string }) =>
                              e.source_ref === item.source_ref,
                          );
                          return (
                          <div key={item.source_ref} className={styles.pastBody}>
                            <p className={styles.pastBody}>{item.canonical_understanding}</p>
                            {item.relevance_reason ? (
                              <p className={styles.pastReason}>{t("workspace.whyRelevance", { reason: item.relevance_reason })}</p>
                            ) : null}
                            {item.important_difference ? (
                              <p className={styles.pastReason}>{t("workspace.whyDifference", { difference: item.important_difference })}</p>
                            ) : null}
                            {item.decision_question ? (
                              <p className={styles.pastReason}>{t("workspace.whyQuestion", { question: item.decision_question })}</p>
                            ) : null}
                            <p className={styles.hintText}>
                              {item.mode === "hypothesis_testing"
                                ? t("workspace.hypothesisLine", { level: item.evidence_maturity })
                                : t("workspace.supportedLine", { level: item.evidence_maturity })}
                            </p>
                            {effect && effect.applicability !== "NOT_USED" && effect.effect_summary ? (
                              <p className={styles.pastReason}>
                                {t("workspace.effectLine", { summary: effect.effect_summary })}
                                {effect.affected_elements?.length
                                  ? t("workspace.effectAffected", { elements: effect.affected_elements.map(elementLabel).join(listJoin) })
                                  : ""}
                              </p>
                            ) : effect && effect.applicability === "NOT_USED" ? (
                              <p className={styles.hintText}>
                                {t("workspace.notUsedLine")}
                              </p>
                            ) : null}
                            <button
                              className={styles.linkBtn}
                              onClick={() => void doDismissUnderstanding(item.source_ref)}
                              disabled={busy}
                            >
                              {t("workspace.dismissCta")}
                            </button>
                          </div>
                          );
                        })}
                      </div>
                    ) : null}
                    {context?.has_relevant_past && context.relevant_past ? (
                      <div className={styles.pastCard}>
                        <p className={styles.pastTitle}>{t("workspace.whyPastTitle")}</p>
                        <p className={styles.pastBody}>{context.relevant_past.title}</p>
                        {context.relevant_past.reason ? (
                          <p className={styles.pastReason}>
                            {t("workspace.whyListedHere", { reason: context.relevant_past.reason })}
                          </p>
                        ) : null}
                        {context.relevant_past.episode ? (
                          <div className={styles.pastBody}>
                            {(() => {
                              // B5-UI-R1: the episode card is a fixed four-row
                              // directory (situation → decision → action →
                              // outcome). Each row shows a visually truncated
                              // preview; the full original text appears in
                              // place only while expanded (no AI summaries).
                              // fact rows share ONE card-level source note —
                              // never repeated per row; user_interpretation /
                              // system_produced keep their own per-row labels;
                              // unknown boundaries render no label at all
                              // (fail-closed, raw enums never surface).
                              const ep = context.relevant_past?.episode;
                              const factKey = "workspace.episodeBoundaryFact";
                              const rowDefs = [
                                {
                                  key: "situation",
                                  title: t("workspace.episodeSituationLabel"),
                                  value: ep?.situation_snapshot?.current_problem ?? null,
                                  boundary: episodeBoundaryKey(ep?.situation_snapshot?.boundary),
                                },
                                {
                                  key: "decision",
                                  title: t("workspace.episodeDecisionLabel"),
                                  value: ep?.decision?.value ?? null,
                                  boundary: episodeBoundaryKey(ep?.decision?.boundary),
                                },
                                {
                                  key: "execution",
                                  title: t("workspace.episodeExecutionLabel"),
                                  value: ep?.execution?.actual_execution ?? null,
                                  boundary: episodeBoundaryKey(ep?.execution?.boundary),
                                },
                                {
                                  key: "outcome",
                                  title: t("workspace.episodeOutcomeLabel"),
                                  value: ep?.outcome?.actual_outcome ?? null,
                                  boundary: episodeBoundaryKey(ep?.outcome?.boundary),
                                },
                              ];
                              const showFactNote = rowDefs.some((row) => row.boundary === factKey);
                              return (
                                <>
                                  {showFactNote ? (
                                    <p className={styles.episodeSourceNote}>{t(factKey)}</p>
                                  ) : null}
                                  <div className={styles.episodeRows}>
                                    {rowDefs.map((row) => {
                                      if (!row.value) {
                                        return (
                                          <div key={row.key} className={styles.episodeRowMissing}>
                                            <span className={styles.episodeRowTitle}>{row.title}</span>
                                            <span className={styles.episodeNotRecorded}>
                                              {t("workspace.episodeNotRecorded")}
                                            </span>
                                          </div>
                                        );
                                      }
                                      const open = Boolean(openEpisodeRows[row.key]);
                                      const perRowBoundary =
                                        row.boundary && row.boundary !== factKey
                                          ? t(row.boundary)
                                          : null;
                                      return (
                                        <div key={row.key} className={styles.episodeRow}>
                                          <button
                                            type="button"
                                            className={styles.episodeRowBtn}
                                            aria-expanded={open}
                                            data-episode-row={row.key}
                                            onClick={() =>
                                              setOpenEpisodeRows((prev) => ({
                                                ...prev,
                                                [row.key]: !prev[row.key],
                                              }))
                                            }
                                          >
                                            <span className={styles.episodeRowHead}>
                                              <span className={styles.episodeRowTitle}>{row.title}</span>
                                              {perRowBoundary ? (
                                                <span className={styles.episodeRowBoundary}>
                                                  {perRowBoundary}
                                                </span>
                                              ) : null}
                                              <span className={styles.episodeRowIndicator} aria-hidden="true">
                                                {open ? "−" : "+"}
                                              </span>
                                            </span>
                                            {open ? null : (
                                              <span
                                                className={styles.episodeRowPreview}
                                                data-episode-preview={row.key}
                                              >
                                                {row.value}
                                              </span>
                                            )}
                                          </button>
                                          {open ? (
                                            <p
                                              className={styles.episodeRowFull}
                                              data-episode-detail={row.key}
                                            >
                                              {row.value}
                                            </p>
                                          ) : null}
                                        </div>
                                      );
                                    })}
                                  </div>
                                  <p className={styles.pastReason}>{t("workspace.episodeBoundaryNote")}</p>
                                </>
                              );
                            })()}
                          </div>
                        ) : null}
                        <button className={styles.linkBtn} onClick={doRejectPast} disabled={busy}>
                          {t("workspace.rejectPastCta")}
                        </button>
                      </div>
                    ) : null}
                    {deeperChanges.length > 0 ? (
                      <div className={styles.whyChangeBlock}>
                        <p className={styles.whySubtitle}>{t("workspace.deeperTitle")}</p>
                        <ul className={styles.analysisActionList}>
                          {deeperChanges.map((c, i) => (
                            <li key={`${i}-${c}`} className={styles.analysisReason}>{c}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                    {/* PX-2.1: the stale notice is hoisted above the AI
                        judgment; not repeated inside the why panel */}
                    {!context?.has_relevant_past ? (
                      <p className={styles.hintText}>
                        {t("workspace.contextNoteBase")}
                        {context?.has_long_term_context ? t("workspace.contextNoteLongSuffix") : t("workspace.contextNoteShortSuffix")}
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </>
            );
          })()}
          {evolutionPanel}
          <footer className={styles.workspaceFooter}>
            <div className={styles.actionRow}>
              {isReflection ? (
                <>
                  {/* v1.1: both reflection CTAs are secondary/low-emphasis —
                      a reflection invites continuation, not a decision push. */}
                  <button className={styles.ghostBtn} onClick={openReflectionSupplement} disabled={busy}>
                    {t("workspace.supplementCta")}
                  </button>
                  <button
                    className={styles.ghostBtn}
                    onClick={() => {
                      setReframeText(problem);
                      setReframeOpen(true);
                    }}
                    disabled={busy}
                  >
                    {t("workspace.toQuestionCta")}
                  </button>
                </>
              ) : isNotReady || resume?.analysis.stale ? (
                <>
                  <button className={styles.primaryBtn} onClick={openNewInformation} disabled={busy}>
                    {t("workspace.newInfoUpdateCta")}
                  </button>
                  <button
                    className={styles.ghostBtn}
                    onClick={() => openComposer("INDEPENDENT")}
                    disabled={busy || (demo.enabled && !demoPreset?.user_decision)}
                  >
                    {t("workspace.independentCommitCta")}
                  </button>
                </>
              ) : hasDirectionalRecommendation ? (
                <>
                  <button
                    className={styles.primaryBtn}
                    onClick={() => openComposer("ACCEPTED_RECOMMENDATION")}
                    disabled={busy || (demo.enabled && !demoPreset?.user_decision)}
                  >
                    {t("workspace.acceptRecommendationCta")}
                  </button>
                  <button
                    className={styles.ghostBtn}
                    onClick={() => openComposer("CHOSE_DIFFERENTLY")}
                    disabled={busy || (demo.enabled && !demoPreset?.user_decision)}
                  >
                    {t("workspace.recordDifferentCta")}
                  </button>
                  <button className={styles.ghostBtn} onClick={openNewInformation} disabled={busy}>
                    {t("workspace.newInfoCta")}
                  </button>
                </>
              ) : (
                <>
                  <button
                    className={styles.primaryBtn}
                    onClick={() => openComposer("CUSTOM")}
                    disabled={busy || (demo.enabled && !demoPreset?.user_decision)}
                  >
                    {t("workspace.recordDecisionCta")}
                  </button>
                  <button className={styles.ghostBtn} onClick={openNewInformation} disabled={busy}>
                    {t("workspace.newInfoCta")}
                  </button>
                </>
              )}
              {!isReflection ? (
                <>
                  <button
                    className={styles.ghostBtn}
                    onClick={() => {
                      setReframeText(problem);
                      setReframeOpen(true);
                    }}
                    disabled={busy}
                  >
                    {t("workspace.reframeTitle")}
                  </button>
                  <button className={styles.tertiaryActionBtn} onClick={doPause} disabled={busy}>
                    {t("workspace.pauseCta")}
                  </button>
                </>
              ) : null}
            </div>
            {composerOpen && !isReflection ? (
              <div className={styles.composerBox}>
                {analysisView && !("incomplete" in analysisView) && analysisView.judgment ? (
                  <div className={styles.composerRecommendation}>
                    <p className={styles.composerLabel}>{t("workspace.composerRecLabel")}</p>
                    <p className={styles.composerRecText}>{analysisView.judgment}</p>
                  </div>
                ) : (
                  <p className={styles.composerLabel}>{t("workspace.composerNoRecLabel")}</p>
                )}
                <label className={styles.srOnly} htmlFor="commit-decision">{t("workspace.composerDecisionAria")}</label>
                <textarea
                  id="commit-decision"
                  className={styles.composerInput}
                  value={decisionText}
                  readOnly={demoReadOnly}
                  onChange={(e) => setDecisionText(e.target.value)}
                  rows={3}
                  placeholder={t("workspace.composerDecisionPlaceholder")}
                />
                <label className={styles.srOnly} htmlFor="commit-note">{t("workspace.composerNoteAria")}</label>
                <textarea
                  id="commit-note"
                  className={styles.composerInput}
                  value={decisionNote}
                  onChange={(e) => setDecisionNote(e.target.value)}
                  rows={2}
                  placeholder={t("workspace.composerNotePlaceholder")}
                />
                <div className={styles.actionRow}>
                  <button
                    className={styles.primaryBtn}
                    onClick={() => void confirmCommitment()}
                    disabled={busy || !decisionText.trim()}
                  >
                    {t("workspace.confirmCommitCta")}
                  </button>
                  <button className={styles.ghostBtn} onClick={cancelComposer} disabled={busy}>
                    {tc("cancel")}
                  </button>
                </div>
              </div>
            ) : null}
          </footer>
        </section>
      ) : null}

      {newInformationOpen ? (
        <section className={styles.workspaceCard} aria-label={t("workspace.newInfoTitle")}>
          <p className={styles.sectionTitle}>{t("workspace.newInfoTitle")}</p>
          <label className={styles.fieldLabel} htmlFor="new-information">
            {t("workspace.newInfoLabel")}
          </label>
          <textarea
            id="new-information"
            className={styles.workspaceTextarea}
            rows={3}
            value={newInformationText}
            onChange={(event) => setNewInformationText(event.target.value)}
            placeholder={t("workspace.newInfoPlaceholder")}
          />
          <footer className={styles.workspaceFooter}>
            <button className={styles.primaryBtn} onClick={doAddNewInformation} disabled={busy || !newInformationText.trim()}>
              {busy ? t("workspace.analyzingWithNewBusy") : t("workspace.analyzingWithNewCta")}
            </button>
            <button className={styles.ghostBtn} onClick={() => setNewInformationOpen(false)} disabled={busy}>{tc("cancel")}</button>
          </footer>
        </section>
      ) : null}

      {supplementOpen ? (
        <section className={styles.workspaceCard} aria-label={t("workspace.supplementTitle")}>
          <p className={styles.sectionTitle}>{t("workspace.supplementTitle")}</p>
          <label className={styles.fieldLabel} htmlFor="reflection-supplement">
            {t("workspace.supplementLabel")}
          </label>
          <textarea
            id="reflection-supplement"
            className={styles.workspaceTextarea}
            rows={3}
            value={supplementText}
            onChange={(event) => setSupplementText(event.target.value)}
            placeholder={t("workspace.supplementPlaceholder")}
          />
          <footer className={styles.workspaceFooter}>
            <button className={styles.primaryBtn} onClick={doAddSupplement} disabled={busy || !supplementText.trim()}>
              {busy ? t("workspace.supplementBusy") : t("workspace.supplementSaveCta")}
            </button>
            <button className={styles.ghostBtn} onClick={() => setSupplementOpen(false)} disabled={busy}>{tc("cancel")}</button>
          </footer>
        </section>
      ) : null}

      {phase === "decided" ? (
        <section className={styles.workspaceCard}>
          {thread?.outcome ? (
            <>
              <p className={styles.sectionTitle}>{t("workspace.outcomeRecordedTitle")}</p>
              {/* PX-2: the ended thread recovers the whole story in order —
                  what you were thinking → what you decided → what happened
                  later — so the user never needs Home to reconstruct it.
                  PX-2.1: the anchor is the shared ContextAnchor helper. */}
              {(() => {
                const originalContext = contextTextOf(thread);
                const pastJudgment = thread.commitment?.recommendation_snapshot ?? null;
                return (
                  <>
                    {originalContext ? (
                      <ContextAnchor
                        text={originalContext}
                        expanded={contextExpanded}
                        onToggle={() => setContextExpanded((v) => !v)}
                      />
                    ) : null}
                    <div className={styles.endedStoryBlock}>
                      <p className={styles.outcomeReviewTitle}>{t("workspace.youDecidedLabel")}</p>
                      {thread.final_decision ? (
                        <p className={styles.analysisTendency}>{thread.final_decision}</p>
                      ) : (
                        <p className={styles.hintText}>{t("workspace.noDecisionFound")}</p>
                      )}
                      {thread.decision_note ? (
                        <p className={styles.analysisReason}>{thread.decision_note}</p>
                      ) : null}
                    </div>
                    {thread.outcome?.comparison === "NOT_YET_CLEAR" ? (
                      <p className={styles.hintText}>{t("workspace.notClearYetHint")}</p>
                    ) : (
                      <p className={styles.hintText}>{t("workspace.futureReferenceHint")}</p>
                    )}
                    {pastJudgment ? (
                      <div className={styles.endedStoryBlock}>
                        <button
                          className={styles.linkBtn}
                          onClick={() => setPastAiOpen((v) => !v)}
                          aria-expanded={pastAiOpen}
                        >
                          {t("workspace.pastAiToggle")}
                        </button>
                        {pastAiOpen ? (
                          <>
                            <p className={styles.hintText}>{t("workspace.pastAiNote")}</p>
                            <p className={styles.analysisReason}>{pastJudgment}</p>
                          </>
                        ) : null}
                      </div>
                    ) : null}
                  </>
                );
              })()}
              <div className={styles.outcomeReview}>
                <p className={styles.outcomeReviewTitle}>{t("workspace.laterTitle")}</p>
                <p className={styles.outcomeReviewLine}>{t("workspace.actualHappened", { fact: thread.outcome.fact })}</p>
                {thread.outcome.comparison ? (
                  <p className={styles.outcomeReviewLine}>
                    {t("workspace.comparedWithJudgment")}
                    {thread.outcome.comparison === "MATCHED"
                      ? t("workspace.comparisonMatched")
                      : thread.outcome.comparison === "DIFFERENT"
                        ? t("workspace.comparisonDifferent")
                        : t("workspace.comparisonUnclear")}
                  </p>
                ) : null}
              </div>
              {thread.outcome.interpretation ? (
                <ReviewDisclosure
                  key={`${threadId}:lookback`}
                  title={t("workspace.yourLookbackTitle")}
                  purpose={t("workspace.reviewLookbackPurpose")}
                  count={t("workspace.reviewItemCount", { count: 1 })}
                  preview={thread.outcome.interpretation}
                >
                  <p className={styles.outcomeReviewLine}>{thread.outcome.interpretation}</p>
                </ReviewDisclosure>
              ) : null}
              {thread.outcome.review_available && thread.outcome.review ? (
                <div className={styles.outcomeReview}>
                  <p className={styles.outcomeReviewTitle}>{t("workspace.reviewTitle")}</p>
                  {thread.outcome.review.summary ? (
                    <p className={styles.outcomeReviewLine}>{thread.outcome.review.summary}</p>
                  ) : <p className={styles.hintText}>{t("workspace.reviewSummaryMissing")}</p>}
                  {/* B8 收口（学习状态按 typed 真相三分） */}
                  {(() => {
                    const lp = thread.outcome.review.learning_proposal;
                    if (lp && lp.proposal_type !== "NO_LEARNING_YET") {
                      return <p className={styles.hintText}>{t("workspace.reviewLearningStatusHint")}</p>;
                    }
                    if (lp && lp.proposal_type === "NO_LEARNING_YET") {
                      return <p className={styles.hintText}>{t("workspace.reviewNoLearningStatusHint")}</p>;
                    }
                    if (thread.outcome.review.learning_candidate && !lp) {
                      return <p className={styles.hintText}>{t("workspace.reviewLegacyCandidateHint")}</p>;
                    }
                    return null;
                  })()}
                  {/* N_L_Y：学习结论副行（沿用 B4 起的标题+结论双行文案行为） */}
                  {thread.outcome.review.learning_proposal?.proposal_type === "NO_LEARNING_YET" ? (
                    <>
                      <p className={styles.outcomeReviewSub}>{t("workspace.reviewTitle")}</p>
                      <p className={styles.analysisReason}>{t("workspace.noLearningLine")}</p>
                    </>
                  ) : null}
                  {/* 可处理提议：表述+免责+四动作+依据详情（先于目录行，独占分组） */}
                  {thread.outcome.review.learning_proposal && thread.outcome.review.learning_proposal.proposal_type !== "NO_LEARNING_YET" ? (
                    <div className={styles.readingRegion}>
                      <p className={styles.outcomeReviewSub}>{t("workspace.proposalTitle")}</p>
                      <p className={styles.analysisReason}>
                        {thread.outcome.review.learning_proposal.proposal_statement}
                      </p>
                      <p className={styles.hintText}>{t("workspace.proposalDisclaimer")}</p>
                      {(() => {
                        const adoption = thread?.outcome?.review?.adoption;
                        const outcomeCopy = adoption ? adoptionCopyOf(adoption) : null;
                        if (outcomeCopy) {
                          return (
                            <div className={styles.outcomeReviewCtaRow}>
                              <p className={styles.hintText}>{t(outcomeCopy.key)}</p>
                              {outcomeCopy.statement ? (
                                <p className={styles.analysisReason}>「{outcomeCopy.statement}」</p>
                              ) : null}
                            </div>
                          );
                        }
                        if (adoption?.status === "REJECTED") {
                          return <p className={styles.hintText}>{t("workspace.adoptedRejectedNote")}</p>;
                        }
                        if (adoptEditOpen) {
                          return (
                            <div className={styles.outcomeReviewCtaRow}>
                              <label className={styles.srOnly} htmlFor="adopt-edit">{t("workspace.adoptEditAria")}</label>
                              <textarea
                                id="adopt-edit"
                                className={styles.workspaceTextarea}
                                rows={3}
                                value={adoptEditDraft}
                                onChange={(e) => setAdoptEditDraft(e.target.value)}
                                placeholder={t("workspace.adoptEditPlaceholder")}
                              />
                              <div className={styles.actionRow}>
                                <button
                                  className={styles.primaryBtn}
                                  disabled={adoptBusy || !adoptEditDraft.trim()}
                                  onClick={() => { void doAdopt("EDIT_AND_ACCEPT", adoptEditDraft.trim()); }}
                                >
                                  {t("workspace.adoptEditConfirmCta")}
                                </button>
                                <button className={styles.ghostBtn} disabled={adoptBusy} onClick={() => setAdoptEditOpen(false)}>
                                  {tc("cancel")}
                                </button>
                                {adoptError ? (
                                  <p className={styles.aboutActionError} role="alert">{adoptError}</p>
                                ) : null}
                              </div>
                            </div>
                          );
                        }
                        return (
                          <div className={styles.outcomeReviewCtaRow}>
                            <div className={styles.actionRow}>
                              <button
                                className={styles.aboutChip}
                                disabled={adoptBusy}
                                onClick={() => setAdoptConfirmOpen(true)}
                              >
                                {t("workspace.adoptHelpfulCta")}
                              </button>
                              <button
                                className={styles.aboutChip}
                                disabled={adoptBusy}
                                onClick={() => { setAdoptEditDraft(thread?.outcome?.review?.learning_proposal?.proposal_statement ?? ""); setAdoptEditOpen(true); }}
                              >
                                {t("workspace.adoptEditKeepCta")}
                              </button>
                              <button
                                className={styles.aboutChip}
                                disabled={adoptBusy}
                                onClick={() => { void doAdopt("REJECT"); }}
                              >
                                {t("workspace.adoptDisagreeCta")}
                              </button>
                              <button
                                className={styles.ghostBtn}
                                disabled={adoptBusy}
                                onClick={() => { void doAdopt("DEFER"); }}
                              >
                                {t("workspace.adoptDeferCta")}
                              </button>
                            </div>
                            {adoptConfirmOpen ? (
                              <div className={styles.outcomeReviewCtaRow}>
                                <p className={styles.hintText}>
                                  {t("workspace.adoptConfirmLead")}
                                </p>
                                <p className={styles.analysisReason}>
                                  {thread?.outcome?.review?.learning_proposal?.proposal_statement}
                                </p>
                                <div className={styles.actionRow}>
                                  <button
                                    className={styles.primaryBtn}
                                    disabled={adoptBusy}
                                    onClick={() => { void doAdopt("ACCEPT"); }}
                                  >
                                    {t("workspace.adoptConfirmCta")}
                                  </button>
                                  <button className={styles.ghostBtn} disabled={adoptBusy} onClick={() => setAdoptConfirmOpen(false)}>
                                    {tc("cancel")}
                                  </button>
                                </div>
                              </div>
                            ) : null}
                            {adoptError ? <p className={styles.aboutActionError} role="alert">{adoptError}</p> : null}
                          </div>
                        );
                      })()}
                      {/* B8-R6 体验门终审：依据/边界/待观察三组全空时隐藏详情入口，
                          不渲染可展开的空详情；非空时行为不变。 */}
                      {(() => {
                        const lp = thread.outcome.review.learning_proposal;
                        const hasProposalDetails = [
                          lp.basis, lp.limitations, lp.what_to_watch_next,
                        ].some((group) => (group ?? []).some((item) => item.trim().length > 0));
                        if (!hasProposalDetails) return null;
                        return (
                      <ReviewDisclosure
                        key={`${threadId}:proposal-details`}
                        title={t("workspace.reviewProposalDetailsTitle")}
                        purpose={t("workspace.reviewProposalPurpose")}
                        preview={thread.outcome.review.learning_proposal.basis?.[0] ?? thread.outcome.review.learning_proposal.what_to_watch_next?.[0] ?? null}
                      >
                        {thread.outcome.review.learning_proposal.basis?.length ? (
                          <div className={styles.outcomeReviewBlock}>
                            <p className={styles.outcomeReviewSub}>{t("workspace.proposalBasisTitle")}</p>
                            <ul className={styles.analysisActionList}>
                              {thread.outcome.review.learning_proposal.basis.map((item: string, i: number) => (
                                <li key={`pb${i}-${item}`} className={styles.analysisReason}>{item}</li>
                              ))}
                            </ul>
                          </div>
                        ) : null}
                        {thread.outcome.review.learning_proposal.limitations?.length ? (
                          <ul className={styles.analysisActionList}>
                            {thread.outcome.review.learning_proposal.limitations.map((item: string, i: number) => (
                              <li key={`pl${i}-${item}`} className={styles.analysisReason}>{t("workspace.stillMissing", { item })}</li>
                            ))}
                          </ul>
                        ) : null}
                        {thread.outcome.review.learning_proposal.what_to_watch_next?.length ? (
                          <div className={styles.outcomeReviewBlock}>
                            <p className={styles.outcomeReviewSub}>{t("workspace.watchNextTitle")}</p>
                            <ul className={styles.analysisActionList}>
                              {thread.outcome.review.learning_proposal.what_to_watch_next.map((item: string, i: number) => (
                                <li key={`pw${i}-${item}`} className={styles.analysisReason}>{item}</li>
                              ))}
                            </ul>
                          </div>
                        ) : null}
                      </ReviewDisclosure>
                        );
                      })()}
                    </div>
                  ) : null}
                  {/* 目录行（独立于学习提案条件） */}
                  {thread.outcome.review.verified.length || thread.outcome.review.differed.length ? (
                  <div className={styles.readingRegion}>
                  {thread.outcome.review.verified.length ? (
                    <ReviewDisclosure
                      key={`${threadId}:verified`}
                      title={t("workspace.reviewVerifiedTitle")}
                      purpose={t("workspace.reviewVerifiedPurpose")}
                      count={t("workspace.reviewItemCount", { count: thread.outcome.review.verified.length })}
                      preview={thread.outcome.review.verified[0]}
                    >
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.verified.map((item, i) => <li key={`${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </ReviewDisclosure>
                  ) : null}
                  {thread.outcome.review.differed.length ? (
                    <ReviewDisclosure
                      key={`${threadId}:differed`}
                      title={t("workspace.reviewDifferedTitle")}
                      purpose={t("workspace.reviewDifferedPurpose")}
                      count={t("workspace.reviewItemCount", { count: thread.outcome.review.differed.length })}
                      preview={thread.outcome.review.differed[0]}
                    >
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.differed.map((item, i) => <li key={`${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </ReviewDisclosure>
                  ) : null}
                  </div>
                  ) : null}
                  {thread.outcome.review.new_information?.length || thread.outcome.review.new_choices?.length || thread.outcome.review.new_outcomes?.length ? (
                  <div className={styles.readingRegion}>
                  <ReviewDisclosure
                    key={`${threadId}:changes`}
                    title={t("workspace.reviewChangesTitle")}
                    purpose={t("workspace.reviewChangesPurpose")}
                    count={t("workspace.reviewItemCount", { count: (thread.outcome.review.new_information?.length ?? 0) + (thread.outcome.review.new_choices?.length ?? 0) + (thread.outcome.review.new_outcomes?.length ?? 0) })}
                    preview={thread.outcome.review.new_information?.[0] ?? thread.outcome.review.new_choices?.[0] ?? thread.outcome.review.new_outcomes?.[0] ?? null}
                  >
                  {thread.outcome.review.new_information?.length ? (
                    <div className={styles.outcomeReviewBlock}>
                      <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewInfoTitle")}</p>
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.new_information.map((item, i) => <li key={`ni${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </div>
                  ) : null}
                  {thread.outcome.review.new_choices?.length ? (
                    <div className={styles.outcomeReviewBlock}>
                      <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewChoicesTitle")}</p>
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.new_choices.map((item, i) => <li key={`nc${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </div>
                  ) : null}
                  {thread.outcome.review.new_outcomes?.length ? (
                    <div className={styles.outcomeReviewBlock}>
                      <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewOutcomesTitle")}</p>
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.new_outcomes.map((item, i) => <li key={`no${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </div>
                  ) : null}
                  </ReviewDisclosure>
                  </div>
                  ) : null}
                  {thread.outcome.review.future.length ? (
                  <div className={styles.readingRegion}>
                    <ReviewDisclosure
                      key={`${threadId}:future`}
                      title={t("workspace.reviewFutureTitle")}
                      purpose={t("workspace.reviewFuturePurpose")}
                      count={t("workspace.reviewItemCount", { count: thread.outcome.review.future.length })}
                      preview={thread.outcome.review.future[0]}
                    >
                      <ul className={styles.analysisActionList}>
                        {thread.outcome.review.future.map((item, i) => <li key={`${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                      </ul>
                    </ReviewDisclosure>
                  </div>
                  ) : null}
                  {/* N_L_Y 不确定细节（仅 N_L_Y 时显示，独占分组） */}
                  {thread.outcome.review.learning_proposal?.proposal_type === "NO_LEARNING_YET" && (thread.outcome.review.learning_proposal.limitations?.length || thread.outcome.review.learning_proposal.what_to_watch_next?.length) ? (
                    <div className={styles.readingRegion}>
                    <ReviewDisclosure
                      key={`${threadId}:no-learning`}
                      title={t("workspace.stillUncertainTitle")}
                      purpose={t("workspace.reviewNoLearningPurpose")}
                      count={t("workspace.reviewItemCount", { count: (thread.outcome.review.learning_proposal.limitations?.length ?? 0) + (thread.outcome.review.learning_proposal.what_to_watch_next?.length ?? 0) })}
                      preview={thread.outcome.review.learning_proposal.limitations?.[0] ?? thread.outcome.review.learning_proposal.what_to_watch_next?.[0] ?? null}
                    >
                      {thread.outcome.review.learning_proposal.limitations?.length ? (
                        <ul className={styles.analysisActionList}>
                          {thread.outcome.review.learning_proposal.limitations.map((item: string, i: number) => (
                            <li key={`lim${i}-${item}`} className={styles.analysisReason}>{t("workspace.stillMissing", { item })}</li>
                          ))}
                        </ul>
                      ) : null}
                      {thread.outcome.review.learning_proposal.what_to_watch_next?.length ? (
                        <div className={styles.outcomeReviewBlock}>
                          <p className={styles.outcomeReviewSub}>{t("workspace.watchNextTitle")}</p>
                          <ul className={styles.analysisActionList}>
                            {thread.outcome.review.learning_proposal.what_to_watch_next.map((item: string, i: number) => (
                              <li key={`nw${i}-${item}`} className={styles.analysisReason}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </ReviewDisclosure>
                    </div>
                  ) : null}
                  {/* legacy candidate 历史（仅有 candidate 时显示，独占分组） */}
                  {thread.outcome.review.learning_candidate && !thread.outcome.review.learning_proposal ? (
                    <div className={styles.readingRegion}>
                    <ReviewDisclosure
                      key={`${threadId}:candidate`}
                      title={t("workspace.learningCandidateHistoryTitle")}
                      purpose={t("workspace.reviewCandidatePurpose")}
                      count={t("workspace.reviewItemCount", { count: 1 })}
                      preview={thread.outcome.review.learning_candidate}
                    >
                      <p className={styles.analysisReason}>{thread.outcome.review.learning_candidate}</p>
                    </ReviewDisclosure>
                    </div>
                  ) : null}
                </div>
              ) : thread.outcome.review_eligible && !thread.outcome.review_available ? (
                /* PX-1: the real-world event may be finished while learning
                   is still available — one optional, value-oriented
                   invitation. Shown ONLY when the outcome is clear and no
                   persisted review exists yet. */
                <div className={styles.outcomeReviewCtaRow}>
                  <div className={styles.outcomeLearnInvite}>
                    <p className={styles.outcomeReviewTitle}>{t("workspace.learnInviteTitle")}</p>
                    <p className={styles.hintText}>
                      {t("workspace.learnInviteBody")}
                    </p>
                  </div>
                  {/* B8 验收 R2：失败信息渲染在 CTA 之前——390px 下按钮贴近视口
                      底部，错误在按钮下方会被固定底栏挡住；role=alert 与重试行为
                      保持不变。 */}
                  {reviewError ? <p className={styles.hintText} role="alert">{reviewError}</p> : null}
                  <button
                    className={thread.outcome.comparison === "DIFFERENT" ? styles.primaryBtn : styles.ghostBtn}
                    onClick={doGenerateOutcomeReview}
                    disabled={busy}
                  >
                    {busy ? t("workspace.learnInviteBusy") : t("workspace.learnInviteCta")}
                  </button>
                </div>
              ) : null}
            </>
          ) : outcomeOpen ? (
            <>
              <h3
                className={styles.sectionTitle}
                ref={outcomeHeadingRef}
                tabIndex={-1}
              >
                {t("workspace.outcomeHeading")}
              </h3>
              <label className={styles.fieldLabel} htmlFor="exec-status">
                {t("workspace.q1Execution")}
              </label>
              <div className={styles.outcomePicker} id="exec-status">
                {[
                  ["NOT_STARTED", t("workspace.execNotStarted")],
                  ["IN_PROGRESS", t("workspace.execInProgress")],
                  ["PARTIALLY_EXECUTED", t("workspace.execPartial")],
                  ["COMPLETED_AS_DECIDED", t("workspace.execCompleted")],
                  ["CHANGED_COURSE", t("workspace.execChangedCourse")],
                ].map(([value, label]) => (
                  <button
                    key={value}
                    className={styles.outcomeOption}
                    data-active={execStatus === value}
                    disabled={demo.enabled && value !== demoPreset?.outcome_action?.execution_status}
                    onClick={() => setExecStatus(value)}
                    type="button"
                  >
                    {label}
                  </button>
                ))}
              </div>
              {demo.enabled ? (
                <p className={styles.hintText}>{t("workspace.demoOutcomeExecutionNote")}</p>
              ) : (
                <>
                  <label className={styles.fieldLabel} htmlFor="exec-done">
                    {t("workspace.q2ActualWork")}{execStatus === "NOT_STARTED" ? t("workspace.q2NotStartedSuffix") : ""}
                  </label>
                  <textarea
                    id="exec-done"
                    className={styles.workspaceTextarea}
                    rows={2}
                    value={execDone}
                    onChange={(e) => setExecDone(e.target.value)}
                    placeholder={t("workspace.execPlaceholder")}
                  />
                </>
              )}
              <label className={styles.fieldLabel} htmlFor="outcome-happened">
                {t("workspace.q3Happened")}
              </label>
              <textarea
                id="outcome-happened"
                className={styles.workspaceTextarea}
                rows={2}
                value={outcomeHappened || demoPreset?.outcome || ""}
                readOnly={demoReadOnly}
                onChange={(e) => setOutcomeHappened(e.target.value)}
                placeholder={t("workspace.outcomePlaceholder")}
              />
              <label className={styles.fieldLabel} htmlFor="obs-stage">
                {t("workspace.q4Stage")}
              </label>
              <div className={styles.outcomePicker} id="obs-stage">
                {[["INTERIM", t("workspace.stageInterim")], ["FINAL", t("workspace.stageFinal")]].map(([value, label]) => (
                  <button
                    key={value}
                    className={styles.outcomeOption}
                    data-active={obsStage === value}
                    disabled={demo.enabled && value !== demoPreset?.outcome_action?.observation_stage}
                    onClick={() => setObsStage(value as "INTERIM" | "FINAL")}
                    type="button"
                  >
                    {label}
                  </button>
                ))}
              </div>
              {demo.enabled ? (
                <p className={styles.hintText}>{t("workspace.demoOutcomeEvaluationNote")}</p>
              ) : (
                <>
                  <label className={styles.fieldLabel} htmlFor="outcome-view">
                    {t("workspace.q5Evaluation")}
                  </label>
                  <textarea
                    id="outcome-view"
                    className={styles.workspaceTextarea}
                    rows={2}
                    value={userEval}
                    onChange={(e) => setUserEval(e.target.value)}
                    placeholder={t("workspace.evaluationPlaceholder")}
                  />
                </>
              )}
              <footer className={styles.workspaceFooter}>
                {demo.enabled && !demoPreset?.outcome ? (
                  <span className={styles.hintText}>{t("workspace.demoOutcomeUnavailable")}</span>
                ) : null}
                <button
                  className={styles.primaryBtn}
                  onClick={doRecordOutcome}
                  disabled={busy
                    || (demo.enabled
                      ? !(demoPreset?.outcome && demoPreset.outcome_action)
                      : (!execStatus || (!execDone.trim() && !outcomeHappened.trim())))}
                >
                  {t("workspace.recordOutcomeCta")}
                </button>
                <button
                  className={styles.ghostBtn}
                  onClick={() => setOutcomeOpen(false)}
                  disabled={busy}
                >
                  {t("workspace.cancelOrLaterCta")}
                </button>
              </footer>
            </>
          ) : (
            <>
              <p className={styles.sectionTitle}>{t("workspace.decidedTitle")}</p>
              {/* PX-2.1 waiting-outcome hierarchy: user context → the
                  labeled user decision → the historical AI judgment behind
                  the SAME collapsed disclosure as PX-2 → waiting guidance.
                  The snapshot is never expanded here. */}
              {contextTextOf(thread ?? {}) ? (
                <ContextAnchor
                  text={contextTextOf(thread ?? {})}
                  expanded={contextExpanded}
                  onToggle={() => setContextExpanded((v) => !v)}
                />
              ) : null}
              <div className={styles.endedStoryBlock}>
                <p className={styles.outcomeReviewTitle}>{t("workspace.youDecidedLabel")}</p>
                {thread?.final_decision ? (
                  <p className={styles.analysisTendency}>{thread.final_decision}</p>
                ) : (
                  <p className={styles.hintText}>{t("workspace.noDecisionFound")}</p>
                )}
                {thread?.decision_note ? (
                  <p className={styles.analysisReason}>{thread.decision_note}</p>
                ) : null}
              </div>
              {thread?.commitment?.recommendation_snapshot ? (
                <div className={styles.endedStoryBlock}>
                  <button
                    className={styles.linkBtn}
                    onClick={() => setPastAiOpen((v) => !v)}
                    aria-expanded={pastAiOpen}
                  >
                    {t("workspace.pastAiToggle")}
                  </button>
                  {pastAiOpen ? (
                    <>
                      <p className={styles.hintText}>{t("workspace.pastAiNote")}</p>
                      <p className={styles.analysisReason}>{thread.commitment.recommendation_snapshot}</p>
                    </>
                  ) : null}
                </div>
              ) : null}
              {thread?.previous_outcome ? (
                <>
                  <div className={styles.outcomeReview}>
                    <p className={styles.outcomeReviewTitle}>{t("workspace.previousOutcomeTitle")}</p>
                    <p className={styles.outcomeReviewLine}>{t("workspace.actualHappened", { fact: thread.previous_outcome.fact })}</p>
                    {thread.previous_outcome.comparison ? (
                      <p className={styles.outcomeReviewLine}>
                        {t("workspace.comparedWithJudgment")}
                        {thread.previous_outcome.comparison === "MATCHED"
                          ? t("workspace.comparisonMatched")
                          : thread.previous_outcome.comparison === "DIFFERENT"
                            ? t("workspace.comparisonDifferent")
                            : t("workspace.comparisonUnclear")}
                      </p>
                    ) : null}
                    {thread.previous_outcome.interpretation ? (
                      <p className={styles.outcomeReviewLine}>{thread.previous_outcome.interpretation}</p>
                    ) : null}
                    {thread.previous_outcome.review ? (() => {
                      const r = thread.previous_outcome!.review!;
                      return (
                        <div className={styles.outcomeReview}>
                          <p className={styles.outcomeReviewTitle}>{t("workspace.previousReviewTitle")}</p>
                          {r.summary ? <p className={styles.outcomeReviewLine}>{r.summary}</p> : null}
                          {r.verified?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewVerifiedTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.verified.map((item, i) => <li key={`v${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                          {r.differed?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewDifferedTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.differed.map((item, i) => <li key={`d${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                          {r.new_information?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewInfoTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.new_information.map((item, i) => <li key={`lni${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                          {r.new_choices?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewChoicesTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.new_choices.map((item, i) => <li key={`lnc${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                          {r.new_outcomes?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewNewOutcomesTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.new_outcomes.map((item, i) => <li key={`lno${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                          {r.future?.length ? (
                            <div className={styles.outcomeReviewBlock}>
                              <p className={styles.outcomeReviewSub}>{t("workspace.reviewFutureTitle")}</p>
                              <ul className={styles.analysisActionList}>
                                {r.future.map((item, i) => <li key={`f${i}-${item}`} className={styles.analysisReason}>{item}</li>)}
                              </ul>
                            </div>
                          ) : null}
                        </div>
                      );
                    })() : null}
                  </div>
                  <p className={styles.hintText}>{t("workspace.reviseKeepsOutcomeNote")}</p>
                  <footer className={styles.workspaceFooter}>
                    <button
                      className={styles.primaryBtn}
                      onClick={() => doOpenOutcome(thread.previous_outcome ?? undefined)}
                      disabled={busy || (demo.enabled && !(demoPreset?.outcome && demoPreset.outcome_action))}
                    >
                      {t("workspace.reviseOutcomeCta")}
                    </button>
                    <button className={styles.ghostBtn} onClick={() => doOpenOutcome()} disabled={busy || (demo.enabled && !(demoPreset?.outcome && demoPreset.outcome_action))}>
                      {t("workspace.newOutcomeCta")}
                    </button>
                  </footer>
                </>
              ) : (
                <>
                  <p className={styles.hintText}>{t("workspace.waitingHint1")}</p>
                  <p className={styles.hintText}>{t("workspace.waitingHint2")}</p>
                  <footer className={styles.workspaceFooter}>
                    <div className={styles.actionRow}>
                      <button className={styles.primaryBtn} onClick={() => doOpenOutcome()} disabled={busy || (demo.enabled && !(demoPreset?.outcome && demoPreset.outcome_action))}>
                        {t("workspace.recordNowCta")}
                      </button>
                      <button className={styles.ghostBtn} onClick={() => setFollowUpOpen((v) => !v)} disabled={busy}>
                        {t("workspace.laterAskCta")}
                      </button>
                    </div>
                    {followUpOpen ? (
                      <div className={styles.composerBox}>
                        <p className={styles.composerLabel}>
                          {t("workspace.followUpLabel")}
                        </p>
                        <div className={styles.actionRow}>
                          {[[t("workspace.followUpTomorrow"), 1], [t("workspace.followUp7d"), 7], [t("workspace.followUp30d"), 30]].map(([label, days]) => (
                            <button
                              key={label as string}
                              className={styles.aboutChip}
                              disabled={busy}
                              onClick={() => void doRescheduleFollowUp(days as number)}
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                        <p className={styles.hintText}>
                          {t("workspace.followUpNote")}
                        </p>
                      </div>
                    ) : null}
                  </footer>
                </>
              )}
              <p className={styles.hintText}>
                {t("workspace.observeNote")}
              </p>
            </>
          )}
          {!outcomeEnded ? (
            <>
          <footer className={styles.workspaceFooter}>
            <button
              className={styles.linkBtn}
              onClick={() => {
                if (reviseOpen) {
                  setReviseOpen(false);
                  setDecisionText("");
                  setDecisionNote("");
                } else {
                  setReviseOpen(true);
                  setDecisionText(thread?.final_decision ?? "");
                  setDecisionNote(thread?.decision_note ?? "");
                }
              }}
            >
              {reviseOpen ? t("workspace.reviseCollapse") : t("workspace.reviseToggle")}
            </button>
          </footer>
          {reviseOpen ? (
            <div className={styles.reviseBox}>
              <input
                className={styles.workspaceInput}
                value={decisionText}
                onChange={(e) => setDecisionText(e.target.value)}
                placeholder={t("workspace.newDecisionPlaceholder")}
              />
              <button
                className={styles.ghostBtn}
                onClick={async () => {
                  setBusy(true);
                  try {
                    await threadService.reviseDecision(threadId, { final_decision: decisionText });
                    analytics.track("decision_revised", { thread_id_hash: hashId(threadId) });
                    setDecisionText("");
                    setReviseOpen(false);
                    await refresh(false);
                  } finally {
                    setBusy(false);
                  }
                }}
                disabled={busy || !decisionText.trim()}
              >
                {t("workspace.saveRevisionCta")}
              </button>
              <button
                className={styles.ghostBtn}
                onClick={() => {
                  setReviseOpen(false);
                  setDecisionText("");
                  setDecisionNote("");
                }}
                disabled={busy}
              >
                {tc("cancel")}
              </button>
            </div>
          ) : null}
            </>
          ) : null}
        </section>
      ) : null}

      {phase === "paused" ? (
        <section className={styles.workspaceCard}>
          {contextTextOf(thread ?? {}) ? (
            <ContextAnchor
              text={contextTextOf(thread ?? {})}
              expanded={contextExpanded}
              onToggle={() => setContextExpanded((v) => !v)}
            />
          ) : null}
          <p className={styles.sectionTitle}>{t("workspace.resumeTitle")}</p>
          <p className={styles.hintText}>{t("workspace.statusText.pausedLine")}</p>
          <footer className={styles.workspaceFooter}>
            <button className={styles.primaryBtn} onClick={doResumeThread} disabled={busy}>
              {t("workspace.resumeCta")}
            </button>
          </footer>
        </section>
      ) : null}

      {reframeText ? (
        <section className={styles.workspaceCard}>
          <p className={styles.sectionTitle}>{t("workspace.reframeTitle")}</p>
          <p className={styles.hintText}>{t("workspace.reframeHint")}</p>
          <textarea
            className={styles.workspaceTextarea}
            rows={3}
            value={reframeText}
            onChange={(e) => setReframeText(e.target.value)}
          />
          <footer className={styles.workspaceFooter}>
            <button className={styles.primaryBtn} onClick={doReframe} disabled={busy || !reframeText.trim()}>
              {t("workspace.reframeAnalyzeCta")}
            </button>
            <button className={styles.ghostBtn} onClick={() => setReframeText("")} disabled={busy}>
              {tc("cancel")}
            </button>
          </footer>
        </section>
      ) : null}
    </div>
  );
}
