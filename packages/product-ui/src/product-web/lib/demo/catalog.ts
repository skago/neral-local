/** S4 §4 — browser-safe scenario catalog.
 *
 * Contains ONLY: scenario ids, localized titles/descriptions, localized
 * preset user-visible content, declared UI operation keys, recommended demo
 * identity, and stable display order. Never the S2 fixture JSON, validation
 * contexts, prompts, source refs or provider bodies (guarded by parity test
 * `test_sandbox_demo_catalog.ts`). */

export type DemoIdentityEmail =
  | "demo-reviewer@neral.local"
  | "demo-free@neral.local"
  | "demo-pro@neral.local"
  | "demo-empty@neral.local";

export type DemoLocale = "en" | "zh-CN";

export interface BilingualText {
  en: string;
  "zh-CN": string;
}

export interface DemoScenarioPreset {
  initial_situation: BilingualText;
  clarification_choice?: BilingualText;
  user_decision?: BilingualText;
  outcome?: BilingualText;
  /** S4-R4B-R2 §二 (Owner/Chat frozen): browser-safe Demo-only outcome
   *  action metadata. A scenario WITH an outcome preset submits exactly
   *  COMPLETED_AS_DECIDED / FINAL; scenarios WITHOUT an outcome preset show
   *  no submittable outcome. Demo-only mapping — the product contract, the
   *  S2 JSON and the backend schema are untouched. */
  outcome_action?: {
    execution_status: "COMPLETED_AS_DECIDED";
    observation_stage: "FINAL";
  };
}

export interface DemoScenario {
  scenario_id: string;
  title: BilingualText;
  description: BilingualText;
  /** Declared UI operation keys EXACTLY as declared by the S2 scenario
   *  contract (locale-suffixed where the scenario declares them). */
  declaredOperations: readonly string[];
  recommendedIdentity: DemoIdentityEmail;
  displayOrder: number;
  tags: readonly string[];
  preset: DemoScenarioPreset;
}

const REVIEWER = "demo-reviewer@neral.local" as const;
const FREE = "demo-free@neral.local" as const;

export const DEMO_IDENTITY_EMAILS = [
  REVIEWER, FREE,
  "demo-pro@neral.local", "demo-empty@neral.local",
] as const;

const CORE_OPS = [
  "initial_analysis_en", "initial_analysis_zh_cn",
  "analysis_retry_en", "analysis_retry_zh_cn",
  "outcome_review_en", "outcome_review_zh_cn",
  "meaning_generate_en", "meaning_generate_zh_cn",
  "pattern_discovery_en", "pattern_discovery_zh_cn",
] as const;

export const DEMO_SCENARIOS: readonly DemoScenario[] = [
  {
    scenario_id: "internal-transfer",
    title: {
      en: "Internal transfer to a platform team",
      "zh-CN": "内部转岗：去平台团队",
    },
    description: {
      en: "A salary- and title-preserving internal move with both manager conversations still ahead.",
      "zh-CN": "保持薪资与职级的内部转岗，两次关键经理对话尚未进行。",
    },
    declaredOperations: CORE_OPS,
    recommendedIdentity: REVIEWER,
    displayOrder: 10,
    tags: ["decision-loop"],
    preset: {
      initial_situation: {
        en: "Backend engineer with three years on the current team. An internal transfer to the platform team keeps salary and title but changes daily collaborators. Neither manager has been consulted yet.",
        "zh-CN": "后端工程师，现团队三年。内部平台团队转岗保持薪资与职级不变，但会更换日常协作对象；尚未与任何一位经理谈过。",
      },
      user_decision: {
        en: "Probe first: talk to both managers within two weeks, then commit or decline with real information.",
        "zh-CN": "先探索：两周内与两位经理各谈一次，再基于真实信息决定去或留。",
      },
      outcome: {
        en: "Both conversations happened; the transfer went ahead and the role fit after the coordination-load question was settled.",
        "zh-CN": "两次对话都完成；协调负载问题澄清后转岗推进，岗位契合。",
      },
      outcome_action: {
        execution_status: "COMPLETED_AS_DECIDED",
        observation_stage: "FINAL",
      },
    },
  },
  {
    scenario_id: "upward-feedback",
    title: {
      en: "Conflicting instructions from two leads",
      "zh-CN": "两位负责人的指令冲突",
    },
    description: {
      en: "A skip-level request collides with the direct manager's instruction while both relationships must keep working.",
      "zh-CN": "跨级请求与直属经理的暂缓指令相撞，两段关系都必须保持可用。",
    },
    declaredOperations: CORE_OPS,
    recommendedIdentity: REVIEWER,
    displayOrder: 20,
    tags: ["decision-loop"],
    preset: {
      initial_situation: {
        en: "A skip-level lead requested a task that the direct manager explicitly said to deprioritize. Both relationships must keep working, and the request carries a real deadline.",
        "zh-CN": "跨级负责人提出一项请求，而直属经理明确要求暂缓同一件事。两段关系都必须保持可用，且该请求有真实的截止时间。",
      },
      user_decision: {
        en: "Surface the conflict verbatim to the direct manager and ask both owners for one aligned priority order.",
        "zh-CN": "把冲突原样同步给直属经理，并请两位负责人给出一个统一的优先级排序。",
      },
      outcome: {
        en: "The deadline turned out to be soft once asked directly; both owners aligned on one order and the work continued.",
        "zh-CN": "直接询问后截止时间实为软性；两位负责人对齐了唯一排序，工作继续推进。",
      },
      outcome_action: {
        execution_status: "COMPLETED_AS_DECIDED",
        observation_stage: "FINAL",
      },
    },
  },
  {
    scenario_id: "career-transition",
    title: {
      en: "A seed-startup CTO offer",
      "zh-CN": "种子创业公司 CTO 邀约",
    },
    description: {
      en: "An illiquid CTO offer against primary-earner duties and a one-year cliff.",
      "zh-CN": "不可流动的 CTO 邀约，叠加主要收入者责任与一年悬崖期。",
    },
    declaredOperations: CORE_OPS,
    recommendedIdentity: REVIEWER,
    displayOrder: 30,
    tags: ["decision-loop", "boundary"],
    preset: {
      initial_situation: {
        en: "A CTO offer from a six-person seed startup means leaving a stable mid-size company. The equity share is stated but illiquid; the user is the household's primary earner, and a vesting cliff makes the move irreversible for at least a year.",
        "zh-CN": "一家六人种子期创业公司发出 CTO 邀约，意味着离开稳定的中型公司。股权份额已明示但不可流动；用户是家庭主要收入者，悬崖期使这一步至少一年内不可逆。",
      },
      user_decision: {
        en: "Decline the current terms as-is; keep the door open through a three-part diligence sequence.",
        "zh-CN": "按当前条款婉拒；以三步尽调保持选项开放。",
      },
      outcome: {
        en: "Runway evidence never became checkable, so the offer was declined and the current role kept.",
        "zh-CN": "跑道证据始终未能被核实，遂婉拒邀约、保留现职。",
      },
      outcome_action: {
        execution_status: "COMPLETED_AS_DECIDED",
        observation_stage: "FINAL",
      },
    },
  },
  {
    scenario_id: "two-vendors",
    title: {
      en: "One budget, two vendors",
      "zh-CN": "一个预算，两家供应商",
    },
    description: {
      en: "Exactly one vendor fits this quarter's budget; Vendor A's integration cost is the externally-owned unknown.",
      "zh-CN": "本季度预算只够签一家；供应商甲的真实集成成本是外部未知。",
    },
    declaredOperations: CORE_OPS,
    recommendedIdentity: REVIEWER,
    displayOrder: 40,
    tags: ["decision-loop"],
    preset: {
      initial_situation: {
        en: "This quarter's budget covers exactly one vendor. Vendor A is cheaper with a longer setup time; Vendor B is pricer with proven integration. The quarter deadline is soft.",
        "zh-CN": "本季度预算只够签一家供应商。供应商甲更便宜但部署周期更长；供应商乙更贵但集成已被验证。季度截止时间为软性。",
      },
      user_decision: {
        en: "Wait for verifiable integration-cost evidence before choosing; then sign the vendor that wins on total cost.",
        "zh-CN": "先等可验证的集成成本证据再选择；随后按总成本签约胜出方。",
      },
      outcome: {
        en: "A scoped pilot made Vendor A's integration cost comparable, and Vendor B won on total cost.",
        "zh-CN": "一次范围明确的试点让甲的集成成本可比较，乙以总成本胜出。",
      },
      outcome_action: {
        execution_status: "COMPLETED_AS_DECIDED",
        observation_stage: "FINAL",
      },
    },
  },
  {
    scenario_id: "cofounder-commitment",
    title: {
      en: "A friend's co-founder invitation",
      "zh-CN": "朋友的合伙邀请",
    },
    description: {
      en: "An eighteen-month no-pay commitment pairing domain expertise with engineering.",
      "zh-CN": "至少十八个月无报酬的承诺，朋友出领域专长、用户出工程能力。",
    },
    declaredOperations: CORE_OPS,
    recommendedIdentity: REVIEWER,
    displayOrder: 50,
    tags: ["decision-loop", "boundary"],
    preset: {
      initial_situation: {
        en: "A friend asks the user to co-found a product. The commitment means at least eighteen months; the friend brings domain expertise, the user brings engineering, and there is no compensation in year one.",
        "zh-CN": "朋友邀请用户共同创业。这一承诺意味着至少十八个月；朋友出领域专长、用户出工程能力，第一年没有任何报酬。",
      },
      user_decision: {
        en: "Prepare, then decide: draft the hypothetical-split terms first, write the household financial floor, and only then answer.",
        "zh-CN": "先准备再决定：先拟假设性拆伙条款、写下家庭财务底线，然后再回答。",
      },
      outcome: {
        en: "Terms were written first; the answer became a careful yes with a smaller initial scope.",
        "zh-CN": "条款先行落纸；答案成为一个谨慎的『可以』，且初始范围更小。",
      },
      outcome_action: {
        execution_status: "COMPLETED_AS_DECIDED",
        observation_stage: "FINAL",
      },
    },
  },
  {
    scenario_id: "scope-creep-priorities",
    title: {
      en: "Saying yes to every side request",
      "zh-CN": "同事的额外请求全都答应",
    },
    description: {
      en: "An ASK-clarification loop: sort this quarter's requests before setting a sustainable rule.",
      "zh-CN": "ASK 澄清循环：先为本季度的请求分类，再设立可持续规则。",
    },
    declaredOperations: [
      "initial_analysis_en", "initial_analysis_zh_cn",
      "clarified_analysis_en", "clarified_analysis_zh_cn",
    ],
    recommendedIdentity: REVIEWER,
    displayOrder: 60,
    tags: ["clarification-loop"],
    preset: {
      initial_situation: {
        en: "This quarter you said yes to every side request from three different colleagues, and core deliverables slipped twice. You genuinely like being helpful — the question is what sustainable rule to adopt.",
        "zh-CN": "这个季度三位同事的额外请求你全都答应，核心交付延期两次。你确实乐于助人——问题在于该采用什么可持续的规则。",
      },
      clarification_choice: {
        en: "Looking back at the quarter's requests: one was clearly your job; two were negotiable or declineable extra asks.",
        "zh-CN": "回看本季度请求后确认：一项属于明确职责，两项是可以协商或拒绝的额外请求。",
      },
      user_decision: {
        en: "Adopt the classify-then-confirm rule for two weeks: sort every request before saying yes.",
        "zh-CN": "采用『先分类再确认』规则试行两周：每个请求先分类再回答。",
      },
    },
  },
  {
    scenario_id: "ai-unavailable",
    title: {
      en: "AI unavailable: honest degradation",
      "zh-CN": "AI 暂不可用：诚实降级",
    },
    description: {
      en: "Shows the honest failure surface when the AI service cannot answer.",
      "zh-CN": "演示 AI 服务不可用时的诚实失败界面。",
    },
    declaredOperations: ["initial_analysis"],
    recommendedIdentity: REVIEWER,
    displayOrder: 70,
    tags: ["degradation"],
    preset: {
      initial_situation: {
        en: "Demonstrates how the product behaves when the AI service is unavailable: the failure is shown honestly, drafts stay intact, and no analysis is fabricated.",
        "zh-CN": "演示当 AI 服务不可用时产品的真实表现：如实呈现失败、草稿保留、绝不伪造分析。",
      },
    },
  },
  {
    scenario_id: "quota-exhausted-free",
    title: {
      en: "Free plan: monthly quota exhausted",
      "zh-CN": "Free 计划：月度额度已耗尽",
    },
    description: {
      en: "Free-plan quota exhaustion: history stays readable and the honest quota notice appears.",
      "zh-CN": "Free 计划额度耗尽：历史仍可读，出现诚实的额度提示。",
    },
    declaredOperations: ["quota_exhausted"],
    recommendedIdentity: FREE,
    displayOrder: 80,
    tags: ["quota"],
    preset: {
      initial_situation: {
        en: "Demonstrates the Free plan state after the monthly Thinking Credits run out: history stays readable, the honest quota notice appears, and no LLM output is faked here — the quota state itself comes from sandbox seeding.",
        "zh-CN": "演示 Free 计划月度 Thinking Credits 耗尽后的状态：历史仍可读、出现诚实的额度提示；此处不伪造任何 LLM 输出——额度状态本身来自沙箱种子数据。",
      },
    },
  },
];

export function findDemoScenario(scenarioId: string): DemoScenario | null {
  return DEMO_SCENARIOS.find((s) => s.scenario_id === scenarioId) ?? null;
}
