"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { analytics } from "@web-analytics";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import { pcosService } from "../../services/pcosService";
import type { FeedbackCategory, FeedbackTicket } from "../../types";
import styles from "../../PcosMvp.module.css";

const CATEGORIES: FeedbackCategory[] = [
  "something_broke", "hard_to_understand", "suggestion", "other",
];

export function FeedbackPage() {
  const t = useTranslations("feedback");
  const { locale } = usePcosLocale();
  const [tickets, setTickets] = useState<FeedbackTicket[]>([]);
  const [selected, setSelected] = useState<FeedbackTicket | null>(null);
  const [category, setCategory] = useState<FeedbackCategory>("something_broke");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [discussionExpanded, setDiscussionExpanded] = useState(true);
  const conversationRef = useRef<HTMLDivElement>(null);

  const load = async () => {
    try {
      setTickets(await pcosService.listFeedback());
    } catch {
      setError(t("loadFailed"));
    }
  };

  useEffect(() => { analytics.page("feedback"); void load(); }, []);

  useEffect(() => {
    if (!discussionExpanded) return;
    const conversation = conversationRef.current;
    if (conversation) conversation.scrollTop = conversation.scrollHeight;
  }, [discussionExpanded, selected?.ticket_id, selected?.messages?.length]);

  const openTicket = async (ticketId: string) => {
    setError("");
    setDiscussionExpanded(true);
    try { setSelected(await pcosService.getFeedback(ticketId)); }
    catch { setError(t("loadFailed")); }
  };

  const submit = async () => {
    if (!subject.trim() || !message.trim() || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await pcosService.createFeedback({
        category, subject: subject.trim(), message: message.trim(), locale,
        context: { page_path: window.location.pathname },
      });
      analytics.track("feedback_ticket_created", { category });
      setSubject(""); setMessage("");
      setNotice(t("created", { reference: created.reference }));
      await load();
      await openTicket(created.ticket_id);
    } catch { setError(t("submitFailed")); }
    finally { setBusy(false); }
  };

  const sendReply = async () => {
    if (!selected || !reply.trim() || busy) return;
    setBusy(true); setError("");
    try {
      const updated = await pcosService.replyToFeedback(selected.ticket_id, reply.trim());
      setSelected(updated); setReply(""); await load();
    } catch { setError(t("replyFailed")); }
    finally { setBusy(false); }
  };

  const confirmResolved = async () => {
    if (!selected || busy) return;
    setBusy(true); setError("");
    try {
      await pcosService.confirmFeedbackResolved(selected.ticket_id);
      setSelected(await pcosService.getFeedback(selected.ticket_id));
      await load();
    } catch { setError(t("confirmFailed")); }
    finally { setBusy(false); }
  };

  return <div className={styles.settingsShell}>
    <header className={styles.settingsHeader}>
      {/* This page sits under Settings > Help & feedback — the back link
          keeps deep links oriented; visual weight stays below the title. */}
      <Link className={styles.feedbackBackLink} href="/settings" data-testid="feedback-back-to-settings">
        {t("backToSettings")}
      </Link>
      <h1 className={styles.settingsTitle}>{t("title")}</h1>
      <p className={styles.settingsHint}>{t("intro")}</p>
    </header>
    {error ? <p className={styles.settingsError} role="alert">{error}</p> : null}
    {notice ? <p className={styles.settingsToast} role="status">{notice}</p> : null}

    <section className={styles.settingsCard} aria-label={t("newTitle")}>
      <h2 className={styles.settingsSectionTitle}>{t("newTitle")}</h2>
      <label className={styles.settingsLabel} htmlFor="feedback-category">{t("category")}</label>
      <select id="feedback-category" className={styles.settingsInput} value={category} onChange={e => setCategory(e.target.value as FeedbackCategory)}>
        {CATEGORIES.map(item => <option key={item} value={item}>{t(`category_${item}`)}</option>)}
      </select>
      <label className={styles.settingsLabel} htmlFor="feedback-subject">{t("subject")}</label>
      <input id="feedback-subject" className={styles.settingsInput} maxLength={160} value={subject} onChange={e => setSubject(e.target.value)} />
      <label className={styles.settingsLabel} htmlFor="feedback-message">{t("message")}</label>
      <textarea id="feedback-message" className={styles.settingsInput} rows={6} maxLength={4000} value={message} onChange={e => setMessage(e.target.value)} />
      <p className={styles.settingsHint}>{t("privacy")}</p>
      <div className={styles.settingsActionRow}><button className={styles.primaryBtn} disabled={busy || !subject.trim() || !message.trim()} onClick={() => void submit()}>{busy ? t("sending") : t("submit")}</button></div>
    </section>

    <section className={styles.settingsCard} aria-label={t("myTitle")}>
      <h2 className={styles.settingsSectionTitle}>{t("myTitle")}</h2>
      {tickets.length === 0 ? <p className={styles.settingsHint}>{t("empty")}</p> : tickets.map(ticket =>
        <button className={styles.ghostBtn} key={ticket.ticket_id} onClick={() => void openTicket(ticket.ticket_id)}>
          {ticket.reference} · {ticket.subject} · {t(`status_${ticket.status}`)}
        </button>)}
    </section>

    {selected ? <section className={styles.settingsCard} aria-label={selected.reference}>
      <div className={styles.feedbackDiscussionHeader}>
        <h2 className={styles.settingsSectionTitle}>{selected.reference} · {selected.subject}</h2>
        <button
          className={`${styles.ghostBtn} ${styles.feedbackDiscussionToggle}`}
          type="button"
          aria-expanded={discussionExpanded}
          aria-controls={`feedback-discussion-${selected.ticket_id}`}
          onClick={() => setDiscussionExpanded(current => !current)}
        >
          {t(discussionExpanded ? "hideDiscussion" : "showDiscussion", { count: selected.messages?.length ?? selected.message_count })}
        </button>
      </div>
      <p className={styles.settingsHint}>{t(`status_${selected.status}`)}</p>
      {discussionExpanded ? <div id={`feedback-discussion-${selected.ticket_id}`}>
        <div className={styles.feedbackConversation} ref={conversationRef} role="log" aria-live="polite">
          {(selected.messages ?? []).map(item => <article className={styles.feedbackMessage} key={item.message_id}>
            <strong>{item.author_kind === "owner" ? t("owner") : t("you")}</strong>
            <p>{item.message}</p>
          </article>)}
        </div>
        {selected.status !== "closed" ? <div className={styles.feedbackReplyArea}>
          <label className={styles.settingsLabel} htmlFor="feedback-reply">{t("reply")}</label>
          <textarea id="feedback-reply" className={styles.settingsInput} rows={4} maxLength={4000} value={reply} onChange={e => setReply(e.target.value)} />
          <div className={styles.settingsActionRow}>
            <button className={styles.primaryBtn} disabled={busy || !reply.trim()} onClick={() => void sendReply()}>{t("sendReply")}</button>
            {selected.status === "waiting_user" || selected.status === "resolved" ? <button className={styles.ghostBtn} disabled={busy} onClick={() => void confirmResolved()}>{t("confirmResolved")}</button> : null}
          </div>
        </div> : <p className={styles.settingsHint}>{t("closed")}</p>}
      </div> : null}
    </section> : null}
  </div>;
}
