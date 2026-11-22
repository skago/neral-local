import { useTranslations } from "next-intl";
import styles from "../../PcosMvp.module.css";

export function LoadingState({ label }: { label?: string }) {
  const t = useTranslations("common");
  return <div className={styles.state} role="status" aria-live="polite"><span className={styles.spinner} aria-hidden="true" />{label ?? t("loading")}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const t = useTranslations("common");
  return <div className={styles.error} role="alert"><strong>{t("errorTitle")}</strong><span>{message}</span>{onRetry ? <button className={styles.secondaryButton} onClick={onRetry}>{t("retry")}</button> : null}</div>;
}

export function EmptyState({ title, detail, action }: { title: string; detail: string; action?: React.ReactNode }) {
  return <div className={styles.empty}><h2>{title}</h2><p>{detail}</p>{action}</div>;
}
