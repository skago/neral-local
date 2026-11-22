"use client";

/** S4 §7.3 — bilingual scenario selector backed by the safe catalog.
 *  Preset-only interaction: the selected scenario's preset content populates
 *  the journey; participating text controls are read-only/disabled. */

import { usePcosDemo } from "../../context/PcosDemoContext";
import { useTranslations } from "next-intl";
import styles from "./DemoScenarioSelector.module.css";

export function DemoScenarioSelector() {
  const { enabled, identityEmail, scenarioId, locale, selectScenario } = usePcosDemo();
  const t = useTranslations("demo");
  if (!enabled || !identityEmail) return null;
  return (
    <section className={styles.panel} aria-label={t("scenarioPanelLabel")} data-testid="demo-scenario-panel">
      <h2 className={styles.heading}>{t("scenarioPanelLabel")}</h2>
      <ul className={styles.list}>
        {[...DEMO_SCENARIOS_SORTED()].map((entry) => {
          const selected = scenarioId === entry.scenario_id;
          return (
            <li key={entry.scenario_id}>
              <button
                type="button"
                className={selected ? `${styles.item} ${styles.itemSelected}` : styles.item}
                aria-pressed={selected}
                onClick={() => selectScenario(entry.scenario_id)}
                data-testid={`demo-scenario-${entry.scenario_id}`}
              >
                <span className={styles.itemTitle}>
                  {locale === "zh-CN" ? entry.title["zh-CN"] : entry.title.en}
                </span>
                <span className={styles.itemDesc}>
                  {locale === "zh-CN" ? entry.description["zh-CN"] : entry.description.en}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

import { DEMO_SCENARIOS } from "../../lib/demo/catalog";

function DEMO_SCENARIOS_SORTED() {
  return [...DEMO_SCENARIOS].sort((a, b) => a.displayOrder - b.displayOrder);
}
