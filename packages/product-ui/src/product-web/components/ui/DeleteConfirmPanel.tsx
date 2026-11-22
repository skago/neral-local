"use client";

import { useTranslations } from "next-intl";
import type { KeyboardEvent } from "react";
import styles from "../../PcosMvp.module.css";

/** PX-4A: a stable, locale-independent confirmation token. The visible
 *  instructions localize, but the typed token never does — an open dialog
 *  cannot break if the UI language switches mid-confirmation. */
export const CONFIRM_WORD = "DELETE";

/** Typed-DELETE confirmation for permanently removing a single thread.
 * Shared by the History and Home card menus; the API-failure state keeps the
 * panel open with a retryable message. */
export function DeleteConfirmPanel({
  threadId,
  text,
  busy,
  error,
  onTextChange,
  onConfirm,
  onCancel,
}: {
  threadId: string;
  text: string;
  busy: boolean;
  error: string;
  onTextChange: (value: string) => void;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const t = useTranslations("deleteConfirm");
  const tc = useTranslations("common");
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" && text.trim() === CONFIRM_WORD && !busy) onConfirm();
  };
  return (
    <div className={styles.historyConfirm} role="dialog" aria-label={t("dialogAria")}>
      <p className={styles.settingsWarn}>{t("warn")}</p>
      <label className={styles.srOnly} htmlFor={`confirm-del-${threadId}`}>{t("inputLabel")}</label>
      <input
        id={`confirm-del-${threadId}`}
        className={styles.settingsInput}
        value={text}
        onChange={(event) => onTextChange(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={CONFIRM_WORD}
        autoFocus
        disabled={busy}
      />
      {error ? <p className={styles.historyConfirmError}>{error}</p> : null}
      <div className={styles.historyConfirmActions}>
        <button type="button" className={styles.settingsDangerBtn} disabled={busy || text.trim() !== CONFIRM_WORD} onClick={onConfirm}>
          {busy ? t("confirmBusy") : tc("confirmDelete")}
        </button>
        <button type="button" className={styles.ghostBtn} disabled={busy} onClick={onCancel}>
          {tc("cancel")}
        </button>
      </div>
    </div>
  );
}
