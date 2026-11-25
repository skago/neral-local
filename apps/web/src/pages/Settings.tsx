import { useEffect, useState } from "react";
import { localApi } from "../local-api";
import { useLocale, useSetLocale, useTranslations, type Locale } from "../i18n";
import { Shell, ErrorNote, WorkingLine } from "../shell";

type SettingsData = Awaited<ReturnType<typeof localApi.settings>>;

const LOCALES: { value: Locale; label: string }[] = [
  { value: "en", label: "English" },
  { value: "zh-CN", label: "简体中文" },
  { value: "zh-TW", label: "繁體中文" },
];

function LanguagePicker() {
  const t = useTranslations();
  const locale = useLocale();
  const setLocale = useSetLocale();
  return (
    <section className="settings-block" aria-labelledby="language-heading">
      <h2 id="language-heading">{t("settings.languageHeading")}</h2>
      <p className="muted">{t("settings.languageNote")}</p>
      <div className="language-picker" role="radiogroup" aria-label={t("settings.languageHeading")}>
        {LOCALES.map((item) => (
          <button
            key={item.value}
            type="button"
            role="radio"
            aria-checked={locale === item.value}
            className={locale === item.value ? "chip chip-active" : "chip"}
            onClick={() => setLocale(item.value)}
          >
            {item.label}
          </button>
        ))}
      </div>
    </section>
  );
}

export function Settings() {
  const t = useTranslations();
  const [data, setData] = useState<SettingsData | null>(null);
  const [error, setError] = useState("");
  const [loadFailed, setLoadFailed] = useState(false);

  const load = () => {
    setError("");
    setLoadFailed(false);
    localApi.settings().then(setData).catch((err) => {
      setError(err instanceof Error ? err.message : "Unable to load settings");
      setLoadFailed(true);
    });
  };
  useEffect(load, []);

  const doctor = data?.doctor;
  const statusLabel = !doctor
    ? t("common.loading")
    : doctor.healthy && doctor.provider.ready ? t("settings.statusReady")
    : !doctor.healthy ? t("settings.statusUnhealthy")
    : t("settings.statusActionNeeded");

  return (
    <Shell>
      <section className="panel">
        <p className="eyebrow">{t("settings.eyebrow")}</p>
        <h1>{t("settings.title")}</h1>
        {error ? <ErrorNote message={error} /> : null}
        {loadFailed ? <button type="button" onClick={load}>{t("common.retry")}</button> : null}

        {/* First screen: high-level health only (UI-PARITY-010). Paths,
            permissions, and endpoints live in Advanced details. */}
        <dl className="settings-highlevel">
          <dt>{t("settings.statusLabel")}</dt>
          <dd>
            <span className={`badge ${doctor && doctor.healthy && doctor.provider.ready ? "badge-ok" : "badge-warn"}`}>
              {statusLabel}
            </span>
          </dd>
          <dt>{t("settings.vaultHeading")}</dt>
          <dd>{doctor ? (doctor.healthy ? t("settings.vaultOk") : t("settings.vaultBad")) : t("common.loading")}</dd>
          <dt>{t("settings.providerHeading")}</dt>
          <dd>{doctor ? (doctor.provider.ready ? t("settings.providerOk") : t("settings.providerBad")) : t("common.loading")}</dd>
        </dl>

        {doctor?.hint ? <p className="hint" role="note">{doctor.hint}</p> : null}
        {!doctor && !error ? <WorkingLine label={t("common.loading")} /> : null}

        <LanguagePicker />

        {doctor ? (
          <details className="advanced-details">
            <summary>{t("settings.advancedSummary")}</summary>
            <p className="muted">{t("settings.advancedNote")}</p>
            <dl className="settings">
              <dt>{t("settings.advancedVaultPath")}</dt>
              <dd><code>{doctor.vault.root}</code></dd>
              <dt>{t("settings.advancedVaultIntegrity")}</dt>
              <dd>{doctor.vault.ok ? t("settings.vaultOk") : `${t("settings.vaultBad")} (${doctor.vault.detail})`}</dd>
              <dt>{t("settings.advancedPermissions")}</dt>
              <dd>
                vault {doctor.permissions.vault_root} · vault.json {doctor.permissions.vault_json}
                {" — "}
                {doctor.permissions.ok ? t("settings.advancedPermissionsOk")
                  : `${t("settings.advancedPermissionsBad")} ${doctor.permissions.baseline.vault_root}/${doctor.permissions.baseline.vault_json})`}
              </dd>
              {doctor.provider.configured ? (
                <>
                  <dt>{t("settings.advancedModel")}</dt>
                  <dd>{doctor.provider.model ?? "—"}</dd>
                  <dt>{t("settings.advancedEndpoint")}</dt>
                  <dd><code>{doctor.provider.base_url ?? "—"}</code></dd>
                </>
              ) : null}
              <dt>{t("settings.advancedKeyType")}</dt>
              <dd>{t("settings.advancedKeyValue")}</dd>
            </dl>
            {!doctor.provider.configured ? <p className="muted">{t("settings.providerNotConfigured")}</p> : null}
            {doctor.provider.configured && !doctor.provider.ready ? <p className="muted">{t("settings.providerKeyMissing")}</p> : null}
          </details>
        ) : null}
      </section>
    </Shell>
  );
}
