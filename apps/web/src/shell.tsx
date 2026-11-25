import { linkHandler, navigate } from "./app-navigation";
import { useTranslations } from "./i18n";

// Shared shell: semantic navigation links (not buttons), skip link, and
// one <main> landmark (UI-PARITY-009).
export function Shell({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  return (
    <div className="shell">
      <a className="skip-link" href="#main">{t("app.skipToMain")}</a>
      <header className="topbar">
        <a
          className="brand"
          href="/"
          aria-label={t("app.brandAria")}
          onClick={(event) => linkHandler(event, "/")}
        >
          Neral <span>Local</span>
        </a>
        <nav aria-label={t("app.navAria")}>
          <a href="/" onClick={(event) => linkHandler(event, "/")}>{t("app.home")}</a>
          <a href="/settings" onClick={(event) => linkHandler(event, "/settings")}>{t("app.settings")}</a>
        </nav>
      </header>
      <main id="main">{children}</main>
    </div>
  );
}

export function ErrorNote({ message }: { message: string }) {
  return <p className="error" role="alert">{message}</p>;
}

// Semantic progress for async work (UI-PARITY-009): an indeterminate
// <progress> plus a visible status line, both announced to AT.
export function WorkingLine({ label }: { label: string }) {
  return (
    <p className="working" role="status" aria-busy="true">
      <progress aria-hidden="true" /> {label}
    </p>
  );
}

export function NotFound() {
  const t = useTranslations();
  return (
    <Shell>
      <section className="panel">
        <p className="eyebrow">404</p>
        <h1>{t("common.notFoundTitle")}</h1>
        <p className="muted">{t("common.notFoundBody")}</p>
        <a className="primary button-link" href="/" onClick={(event) => linkHandler(event, "/")}>
          {t("common.backHome")}
        </a>
      </section>
    </Shell>
  );
}

export { navigate };
