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

// LOCAL-P1-KEYSET-01: the provider API key is configured HERE, in the
// product — no terminal, no Keychain Access app, no password dialogs on
// reload. Saving re-stores the key under the current binary's Keychain
// identity, which is what stops the recurring macOS authorization
// prompt after a rebuild. The key never comes back from the server.
function ProviderForm({ doctor, onSaved }: { doctor: NonNullable<SettingsData["doctor"]> | null; onSaved: () => void }) {
  const t = useTranslations();
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // prefill from the stored entry once; typed user edits are kept
    if (!doctor?.provider || baseUrl || model) return;
    setBaseUrl(doctor.provider.base_url ?? "");
    setModel(doctor.provider.model ?? "");
  }, [doctor, baseUrl, model]);

  const provider = doctor?.provider ?? null;
  const configured = provider?.configured ?? false;

  const save = async () => {
    setError("");
    setSaved(false);
    setSaving(true);
    try {
      await localApi.saveProvider({
        base_url: baseUrl.trim(),
        model: model.trim(),
        ...(key ? { key } : {}),
      });
      setSaved(true);
      setKey("");
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save the provider");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="settings-block" aria-labelledby="provider-form-heading">
      <h2 id="provider-form-heading">{t("settings.providerFormHeading")}</h2>
      <p className="muted">{t("settings.providerFormNote")}</p>
      {configured ? (
        <p className="muted">
          {provider?.model ?? "—"} · <code>{provider?.base_url ?? "—"}</code>
          {" — "}
          {provider?.key_present
            ? t("settings.keyStatusPresent")
            : provider?.key_error
              ? `${t("settings.keyStatusError")} (${provider.key_error})`
              : t("settings.keyStatusMissing")}
        </p>
      ) : (
        <p className="muted">{t("settings.providerFormEmpty")}</p>
      )}
      <form
        className="create-form"
        onSubmit={(e) => { e.preventDefault(); void save(); }}
      >
        <label htmlFor="provider-base-url">{t("settings.providerUrlLabel")}</label>
        <input
          id="provider-base-url"
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
          autoComplete="off"
          spellCheck={false}
        />
        <label htmlFor="provider-model">{t("settings.providerModelLabel")}</label>
        <input
          id="provider-model"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          autoComplete="off"
          spellCheck={false}
        />
        <label htmlFor="provider-key">{t("settings.providerKeyLabel")}</label>
        <input
          id="provider-key"
          type="password"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder={configured && provider?.key_present
            ? t("settings.keyPlaceholderKeep")
            : t("settings.keyPlaceholderNew")}
          autoComplete="off"
        />
        <button type="submit" disabled={saving || !baseUrl.trim() || !model.trim()}>
          {saving ? t("settings.savingProvider") : t("settings.saveProviderCta")}
        </button>
        {saved ? <p className="done" role="status">{t("settings.providerSaved")}</p> : null}
        {error ? <ErrorNote message={error} /> : null}
      </form>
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

        <ProviderForm doctor={doctor ?? null} onSaved={load} />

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
