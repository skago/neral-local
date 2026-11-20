# Neral Local 项目总控、仓库与版本治理执行计划

| 项目 | 内容 |
|---|---|
| 文档 ID | `NERAL-LOCAL-PROGRAM-GOV-2026-11-20` |
| 状态 | `APPROVED — OWNER 2026-11-20；LOCAL-BOOT-01 TASK PACKET PENDING DEEPSEEK PREFLIGHT` |
| 日期 | 2026-11-20 |
| Owner | 产品 Owner |
| 方案与总控 | Codex |
| 审核与缺陷闭环 | DeepSeek |
| 编码与工程执行 | ZCode |
| 适用产品 | Neral Local（macOS、本地单机、CLI 启动浏览器版） |

> 本文解决 Neral Local 与既有 SaaS 的项目关系、仓库边界、源码所有权、版本模型、角色分工和执行链。它不代表 PoC 已执行，也不代表 Owner 已验收。
>
> Phase 0 的工程检查、证据格式与 Gate 以 [`NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md`](./NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md) 为准；如两者发生冲突，项目/仓库/角色/版本治理以本文为准，具体 PoC 检查以 Phase 0 计划为准，并必须先消除冲突再执行。

## 1. 已冻结的产品关系

### 1.1 两条产品线，不是同一产品的两个部署开关

- **Neral Cloud / SaaS**：继续由现有 `web-saas-template` 仓库承载，保留用户、账户、额度、计费、管理、监控、云数据库、Redis、云 API 和多租户隔离。
- **Neral Local**：新的开源产品线。第一版仅支持 macOS，通过 CLI 启动本机 Core 和浏览器 UI；无用户、账户、额度、计费、管理后台、云数据库或 Redis；用户自行配置 Ollama 或 OpenAI-compatible provider；数据和密钥由用户控制。
- 两条产品线共享产品语义和一部分可公开的 UI/contract，但分别规划、发布、验收和维护。
- 不使用“在 SaaS 中增加一个 local 开关”作为长期架构，也不把完整 Cloud 仓库开源。

### 1.2 第一版交付形态

```text
用户执行 neral start
        ↓
单一 Local Core 进程
        ├── localhost HTTP/API/SSE
        ├── 同源静态 Web UI
        ├── 本地文件 Vault
        ├── macOS Keychain 中的 provider Key
        └── 用户配置的 Ollama / OpenAI-compatible provider
```

- 浏览器只是界面，本机 Core 才是产品运行时与数据边界。
- 第一版不做原生桌面壳，不阻断未来增加原生客户端。
- Local 的“可使用”不得依赖 Neral Cloud 在线服务；可选的项目官网、文档、更新检查不属于核心运行依赖。

## 2. 仓库治理结论

### 2.1 三仓模型

| 仓库 | 可见性 | 唯一职责 | 不得承载 |
|---|---|---|---|
| `skago/web-saas-template` | 维持现状 | Neral Cloud / SaaS、Cloud composition、云产品发布 | Local Vault、Local CLI、Local 打包实现 |
| `skago/neral-local` | Public（Owner 批准后创建） | Local CLI/Core/Web/Vault/provider adapter、公开 shared packages、Local 文档和测试 | Cloud auth/billing/admin、Cloud secrets、私有运维实现 |
| `skago/homebrew-tap` | Public（发布阶段创建） | Homebrew formula、校验和、安装/升级入口 | 产品源码、用户数据、签名凭据 |

首版**不再拆第四个 UI 仓或 contract 仓**。共享包与 Local 产品放在同一 monorepo，可降低开源初期的发布和协同成本；以后只有在形成独立维护者、独立消费者或独立发布节奏后才评估拆仓。

### 2.2 `neral-local` 建议结构

```text
neral-local/
├── apps/
│   ├── cli/
│   ├── core/
│   └── web/
├── packages/
│   ├── product-ui/
│   └── contracts/
├── storage/filesystem/
├── providers/
├── packaging/
├── tests/
├── docs/
│   ├── roadmap/
│   ├── governance/
│   ├── compatibility/
│   └── evidence/
└── poc/
```

- `poc/` 内的故障注入、fixtures 和证据工具默认是 `POC-ONLY`。
- V3 原始设计 §9 的 `cli/core/web/contracts` 顶层示例是方向性建议；本文 `apps/*` + `packages/contracts` 才是 canonical 仓库结构，Phase 0 计划已按此对齐。V3 文档不修改，避免把历史设计稿与执行合同混用。
- `apps/`、`packages/`、`storage/`、`providers/`、`packaging/` 应按 production-shaped 实现；通过 promotion gate 后可以进入正式产品，而非默认重写。

### 2.3 源码所有权

| 能力 | 唯一源码 Owner | 共享方式 |
|---|---|---|
| Cloud auth/account/billing/quota/admin/monitoring | Cloud 仓 | 不共享给 Local |
| Local CLI/Core/Vault/localhost security/Keychain/packaging | Local 仓 | 不复制回 Cloud |
| 可公开、框架中立的产品 UI | Local 仓 `packages/product-ui` | 发布不可变版本；Cloud 精确锁版本消费 |
| 可公开的数据/API/event contract | Local 仓 `packages/contracts` | 发布不可变版本；Cloud 精确锁版本消费 |
| Cloud/Local composition、路由、运行时 adapter | 各自仓库 | 各自维护，不放入共享包 |

共享包必须满足：

- 不依赖 Next.js、Supabase、Cloud auth、billing、Sentry、PostHog 或私有运行环境；
- 不包含密钥、真实用户数据、内部 URL、私有运维逻辑或受限资产；
- 产品组件通过 router、i18n、analytics、API 等显式 adapter 接入；
- 首次提取采用有来源清单的 clean extraction，不镜像 Cloud Git 历史；
- 未完成提取的组件仍由 Cloud 仓拥有，不允许两个仓库同时维护同一源码的“临时副本”。
- **依赖方向固定为 `contracts → product-ui → Local apps/Cloud composition`**：`contracts` 不得依赖 product-ui、React、Next、Cloud 或 Local app；product-ui 只可依赖 contracts/types 与允许的通用 UI 原语；不得反向依赖。禁止循环依赖。
- **所有权转移必须有记录**：Phase 0 的 extraction 是 Cloud 源文件的冻结候选快照；在 promotion gate 通过并发布不可变包之前，Cloud 源仍是唯一可维护 Owner，Local 不得同时修改同一逻辑源码。promotion 时在 `extraction-manifest.json` 写 `ownership_transfer: cloud→local`、源/目标 SHA、许可证和 reviewer；转移后才允许 Cloud 改为消费不可变 release。
- **Local 仓内 workspace 版本只用于开发**；发布物必须记录 product-ui/contracts 的不可变 SemVer，Cloud 只能精确锁定已发布版本，不得依赖 Local `main` 或浮动 workspace 范围。

### 2.4 跨仓变更协议

```text
确认唯一源码 Owner
  → 在 Owner 仓实现和验证
  → 发布不可变版本/tag
  → 下游用独立 PR/commit 精确升级
  → 下游回归
  → 各产品独立发布
```

- 禁止 symlink、Git subtree、运行时从另一个仓库拉源码、长期手工复制。
- 默认不使用 Git submodule；它不能解决兼容性与发布治理问题。
- 紧急修复也必须由上游发布 patch 版本，下游再升级；不得在下游私改共享包后形成永久 fork。
- Local 的公共 API 或 UI 变更不得自动触发 SaaS 发布，反之亦然。

## 3. 版本模型

### 3.1 版本彼此独立

| 对象 | 版本形式 | 示例 | 规则 |
|---|---|---|---|
| Neral Cloud | 延续现有发布号 + Git SHA | 现有规则 | 与 Local 不锁步 |
| Neral Local 产品 | SemVer | `v0.1.0-alpha.1`、`v0.1.0` | CLI/Core/Web/内置资源作为一个产品版本发布 |
| `@neral/product-ui` | 独立 SemVer | `product-ui-v0.1.0` | Cloud/Local 均精确锁定，不用浮动范围 |
| `@neral/contracts` | 独立 SemVer | `contracts-v0.1.0` | breaking change 必须升 major；兼容新增升 minor |
| Vault 数据格式 | 整数 `schema_version` | `1` | 与产品 SemVer 分离；升级前快照，迁移可审计 |
| Local 协议 | 整数 `protocol_version` | `1` | CLI/Core/Web 启动时检查，不兼容则 fail closed |
| Evidence 格式 | 整数 `evidence_schema_version` | `1` | PoC/CI 证据可机器校验 |
| Homebrew formula | 跟随 Local 产品版本 | `0.1.0` | URL、SHA-256、tag 必须与产品发布一致 |

### 3.2 Local 产品发布规则

- `0.x` 表示公开 API、存储格式和安装体验仍可能变化，但已经发布的 Vault 迁移仍必须受支持或明确提供导出路径。
- 一个 Local 产品版本必须固定 CLI/Core/Web、contracts、product-ui、默认配置和 migration 集合；不得运行时获取 `main/latest`。
- Phase 0 可以在本地 Git 仓产生 candidate commit 作为证据锚点，但不得创建公开 release。
- 通过全部 Phase 0 Gate 后，首个候选版本建议为 `v0.1.0-alpha.1`；通过 clean Mac、签名/公证、升级/回退与 Owner 体验验收后才可发布 `v0.1.0`。

### 3.3 兼容矩阵

Local 仓必须维护 `docs/compatibility/COMPATIBILITY_MATRIX.md`，至少记录：

```text
Local version
CLI/Core/Web protocol_version
Vault schema read/write range
contracts version
product-ui version
最低/最高已验证 macOS
支持的 provider 类型
升级来源与回退边界
```

兼容矩阵是发布 Gate 的一部分，不能只写在 release note。

## 4. Git、提交与公开发布规则

### 4.1 Phase 0

- Cloud 仓只承载获批的路线图、抽取清单与 Cloud 侧集成变更；Phase 0 不修改 Cloud 业务实现。
- Local 工作在新的本地 `neral-local` Git 仓进行。PoC 代码必须提交，`manifest.json.candidate_sha` 指向真实 commit。
- 每个 PoC 使用独立分支：`poc/d-vault`、`poc/e-runtime`、`poc/a-static-ui`、`poc/c-security`、`poc/b-packaging`、`poc/capacity`。
- 每个证据 run 绑定唯一 candidate commit；证据产生后不得 amend、rebase 或 force-push 该 commit。
- DeepSeek 发现实现缺陷时只出审核结论和完整修复 prompt；所有实现修复仍由 ZCode 新增 commit。
- 在 OD-6 未满足前：只允许一次性本地目录/草稿和文档审核；不得正式 init `neral-local`、建立长期分支或写入 candidate commit。OD-6 通过后、PR-4 未满足时：允许本地 init、branch、commit、tag-like evidence label；禁止公开建仓、push、release 或 Homebrew 发布。

### 4.2 正式阶段

- `main` 必须保持可构建；功能通过短分支和审查合入。
- tag、release artifact、formula checksum 和 evidence manifest 必须互相可追溯。
- 禁止 force-push 已发布 tag 和 evidence-bearing commit。
- Cloud 消费 shared package 时，必须进行来源/许可证/secret/隐私扫描和自身回归，不因 Local Gate PASS 自动通过。

## 5. 项目管理模型

### 5.1 两套产品状态，单一跨产品兼容记录

- Cloud 与 Local 各有独立 roadmap、backlog、release、风险清单和 Owner 验收记录。
- Local 仓使用 `docs/governance/PROGRAM_STATE.md` 记录**当前状态**；计划写入 `docs/roadmap/`，执行证据写入 `docs/evidence/`，不得互相替代。
- Cloud 仓不复制 Local 的临时执行状态，只保留 Cloud 消费某个 shared package 版本的集成记录。
- 跨产品依赖只通过稳定 ID 和不可变版本关联，例如 `LOCAL-P0-A`、`product-ui-v0.1.0`。

### 5.2 状态词必须严格区分

```text
PROPOSED      已提出，未批准
APPROVED      Owner 已批准执行
IMPLEMENTED   ZCode 已完成实现与自测
REVIEWED      DeepSeek 已独立审核
GATE_PASS     Codex 已按证据关闭工程 Gate
ACCEPTED      Owner 已完成产品/风险验收
RELEASED      已产生公开不可变发布
```

不得把“计划审核通过”写成“PoC 通过”，不得把测试通过写成 Owner 验收，不得把本地构建写成公开发布。

## 6. 角色合同

### 6.1 Codex：方案与总控

负责：

- 产品边界、架构、仓库、版本、contract、Gate 和执行顺序；
- 为每个阶段生成可直接执行的完整任务包；
- 根据 DeepSeek 审核结果修订方案，或将实现缺陷转成 ZCode 修复任务；
- 汇总机器证据并决定工程 Gate 是否满足；
- 把真正需要 Owner 选择的事项单独上报。

不得：

- 代替 ZCode 编写产品/PoC 实现代码；
- 代替 DeepSeek声称独立审核；
- 代替 Owner 接受商业、产品体验或重大风险。

### 6.2 DeepSeek：方案/结果审核与缺陷闭环

负责：

- 实施前检查方案的完整性、矛盾、可执行性和验收口径；
- 实施后按 commit、diff、测试、原始证据独立审核；
- 可修订计划、合同、测试矩阵和审核文档中的缺陷；
- 对实现缺陷给出精确定位、严重级别、验收条件和下一轮完整 ZCode prompt。

不得：

- 编写或直接修复产品/PoC 实现代码；
- 用摘要、自报数字或零命中正则替代对文件和证据的核验；
- 在缺少 PR/凭据/真实设备时将 `BLOCKED/NOT_RUN` 写成 PASS。

### 6.3 ZCode：全部编码与工程执行

负责：

- 仓库 bootstrap、实现、测试、fixture、故障注入、构建、打包和证据生成；
- 在批准边界内修复 DeepSeek 指出的实现缺陷；
- 保留原始命令、环境、commit、hash、日志和 manifest；
- 每轮结束提交完整交接报告。

不得：

- 自行改变架构、产品范围、Gate、阈值或版本规则；
- 自行宣布独立审核、工程 Gate 关闭或 Owner 验收；
- 未经授权进行真实付费请求、公开 push/release、签名/公证或 Cloud 部署。

### 6.4 Owner

- 批准产品方向、公开仓与许可证、预算、风险接受和外部资源；
- 提供或授权使用必要的凭据/设备，但凭据本身不得写入报告；
- 完成最终产品体验与发布验收。

## 7. 统一执行链

```text
Codex 制定 task packet
  → DeepSeek 实施前审核
    → 若有计划缺陷：DeepSeek 修订文档，Codex确认新基线
    → 若审核通过：ZCode 实现并提交证据
      → DeepSeek 独立结果审核
        → 若有实现缺陷：ZCode 按完整修复 prompt 修复，再审核
        → 若审核通过：Codex 汇总并关闭工程 Gate
          → 阶段/版本完成后 Owner 验收
```

只有 Codex 可以发出新的工程任务包；DeepSeek 可以在审核报告末尾生成“建议的下一轮 ZCode prompt”，但不得据此自动扩大范围。ZCode 只执行当前获批 prompt。

## 8. 强制交接格式

每个角色每轮完成后必须输出以下字段；没有内容也写 `无`，不得省略：

```text
Task ID:
Role:
Status: PROPOSED | APPROVED | IMPLEMENTED | REVIEWED | GATE_PASS | ACCEPTED | RELEASED | BLOCKED
Repository / worktree:
Branch:
Base commit:
Candidate commit:
Applicable plan/contract version or SHA-256:

本轮范围：
本轮上下文：
完成内容：
修改文件：
执行命令与结果：
原始证据路径与 hash：
采用的 Owner 决策：
偏离计划之处：
已知失败/阻塞：
明确未完成：
风险与回滚：

下一角色：
下一步目标：
完整下一角色 Prompt：
```

附加规则：

- 不得只给结论而不写 base/candidate commit 和实际证据路径。
- “仅修改某文件”“未修改其他文件”等声明必须由 `git diff --check`、`git status --short`、targeted diff/stat、`wc -l` 和 `shasum -a 256` 支撑；未跟踪文件不得用普通 `git diff` 冒充修改证据。
- 真实 provider、clean Mac、签名/公证、浏览器矩阵等未执行时必须逐项写 `NOT_RUN` 或 `BLOCKED`。
- 交接 Prompt 必须自包含：目标、允许修改范围、禁止项、输入基线、验收条件、命令、证据和报告格式齐全。

## 9. 总体执行计划

### 9.1 阶段与责任

| Task ID | 阶段 | Codex 产出 | DeepSeek Gate | ZCode 产出 | 最终状态 |
|---|---|---|---|---|---|
| `LOCAL-GOV-00` | 治理冻结 | 本文、Owner 决策包 | 一致性/可执行性审核 | 无编码 | Owner 批准 |
| `LOCAL-BOOT-01` | 本地仓 bootstrap | 仓结构与最小工具合同 | bootstrap 方案审核 | 本地 Git 仓、骨架、CI/证据 schema、`COMPATIBILITY_MATRIX.md` 模板 | 工程审核通过 |
| `LOCAL-P0-D` | Vault PoC | D task packet | 数据完整性预审/结果审 | journal/blob/rename/backup/fault evidence | G-D |
| `LOCAL-P0-E` | Core/runtime | E task packet | 生命周期预审/结果审 | 单实例、descriptor、drain、backup barrier | G-E |
| `LOCAL-P0-A` | Static UI | A task packet | 抽取/i18n/UI 预审/结果审 | Vite Web、同源静态服务、真实组件 | G-A |
| `LOCAL-P0-C` | localhost security | C task packet | 威胁模型预审/敌对结果审 | Host/Origin/CSRF/session/WS/SSE suite | G-C |
| `LOCAL-P0-B` | packaging/BYOK | B task packet | 供应链/BYOK/发布审 | arm64 bundle、Homebrew、真实 adapter evidence | G-B |
| `LOCAL-P0-CAP` | 容量性能 | CAP task packet | 阈值/统计方法审核 | 1/1k/10k、5GB 场景证据 | G-CAP |
| `LOCAL-P0-X` | promotion | promotion 合同 | 来源/许可证/质量审 | 仅按缺陷修复与整理 | G-X |
| `LOCAL-P1-MVP` | MVP 产品化 | 分片计划 | 每片实施前后审核 | Home/Decision/Outcome/Settings | Milestone Gate |
| `LOCAL-RC-01` | 发布候选 | release checklist | release audit | 签名、公证、升级/回退、tap | Owner acceptance |

### 9.2 固定依赖顺序

```text
LOCAL-GOV-00
  → LOCAL-BOOT-01
  → D Vault
  → E Core/runtime
  → A Static UI
  → C localhost security
  → B packaging/BYOK
  → X promotion
  → Phase 1 MVP
  → RC
```

`CAP` 在 D/E 稳定后准备数据集，在 A/C/B 阶段可并行采集，但必须在 X 前 PASS。任何 REQUIRED 数据完整性、远程写入、Key/nonce、CSRF/Origin 检查失败都不得带病进入下一产品阶段。

### 9.3 外部前置采用 just-in-time，不全量前置阻塞

| 前置 | 最迟满足点 | 此前允许执行 |
|---|---|---|
| OD-1/OD-2/OD-4/OD-5/OD-6 | `LOCAL-BOOT-01` 前 | 仅文档审核 |
| PR-4 公开仓权限 | 首次 public push 前 | 本地仓、commit、全部离线 PoC |
| PR-5 clean Mac | A clean harness / B 安装验证前 | D/E 与开发机验证 |
| PR-2 + OD-3 | B 真实 provider 用例前 | fake/fault endpoint、Ollama、本地 adapter 测试 |
| PR-3 arm64 CI | B CI Gate 前 | 本机 arm64 构建 |
| PR-1 Apple 证书/notary | B 签名/公证 Gate 前 | unsigned local bundle |

前置未满足时，相应用例只能 `BLOCKED/NOT_RUN`；不得降低 REQUIRED，也不得因此伪造 Gate PASS。

## 10. Owner 决策记录

Owner 于 2026-11-20 书面批准：

1. **OD-1**：安装到首次可交互目标 300 秒；不含 Ollama 模型下载，模型下载时长单独披露。
2. **OD-2**：MVP 容量目标为 10,000 Decisions、50,000 events、5GB Vault；具体性能阈值以 Phase 0 CAP-A1..A6 为准。
3. **OD-4**：同一 macOS 用户下的恶意进程、浏览器扩展和 root 为 MVP out-of-scope；Safari 非 Secure host-only cookie fallback 只允许在 PoC 有证据且有显式风险披露时采用，不预先保证启用。
4. **OD-5**：首次让用户选择 Vault 目录，建议默认 `~/Documents/Neral`；MVP 仅 Home、Decision、Outcome、Settings。
5. **OD-6**：公开仓 `skago/neral-local`，tap `skago/homebrew-tap`，许可证沿用 Apache-2.0。
6. **OD-3**：延后到 B 阶段再单独批准；在此之前不得进行真实付费请求。

PR-1..PR-5 按适用 Gate just-in-time 满足；当前均不得写成 PASS。Owner 同时批准 Codex制定 `LOCAL-BOOT-01` 任务包，但任务包必须先经 DeepSeek preflight review，审核通过后才能交给 ZCode。

## 11. 当前结论与下一步

- `LOCAL-GOV-00` 已由 DeepSeek 完成计划审核并于 2026-11-20 报告 `PLAN REVIEW PASS`；Owner 随后批准本文及 OD-1/OD-2/OD-4/OD-5/OD-6。
- 当前 Phase 0 计划的计划层工程审查已清理，但 `LOCAL-BOOT-01`、所有 PoC/Gate、产品实现和发布均未执行。
- 当前下一 Gate 是 DeepSeek 对 `NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md` 的 preflight review；通过后由 Codex核验并把完整任务包交给 ZCode。
- 在 task-packet review PASS 前不得启动 ZCode；OD-3 与 PR-1..PR-5 继续按 just-in-time 边界执行。

## Appendix A — 已完成的 LOCAL-GOV-00 DeepSeek 审核 Prompt（历史记录）

```text
你是 DeepSeek，承担 Neral Local 的方案/结果审核与计划缺陷修复角色。本轮是 LOCAL-GOV-00 实施前治理审核，不编写任何产品或 PoC 实现代码。

工作区：/Users/user/www.github.com/web-saas-template
日期：2026-11-20

必须先读取：
1. 根 AGENTS.md。
2. docs/factory/governance/PROJECT_STATE.md 的 Runtime State block。
3. docs/factory/governance/AGENT_EXECUTION_CONTEXT.md。
4. docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md（本轮主审对象）。
5. docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md（PoC 合同）。
6. /Users/user/.gstack/projects/web-saas-template/user-main-design-20261120-local-browser-cli-v3.md 中与仓库边界、共享 UI、版本/发布有关的段落。

目标：
- 审核 Local 与 SaaS 是否真正成为两个独立产品线、独立仓库、独立版本，同时仍能安全复用公开 UI/contract。
- 审核三仓模型、源码唯一 Owner、共享包发布、跨仓升级、Vault/protocol/evidence 版本、Git/evidence commit 规则是否完整且无矛盾。
- 审核 Codex/DeepSeek/ZCode/Owner 权限边界和交接模板，确保所有实现编码只由 ZCode 完成，DeepSeek 只修计划/合同/审核文档并为实现缺陷生成 ZCode prompt。
- 审核 just-in-time 前置是否与 Phase 0 Gate 相容，不能把缺 PR/凭据的 REQUIRED 检查误写为 PASS。
- 核对本文没有把“计划审查清理”表述成“PoC/Gate 已通过”。

必须核验：
1. 当前 Git remote、branch、git status；保留用户已有改动。
2. 新治理文档与 Phase 0 计划在 repo 名称、许可证、工作区、commit/push、Owner 决策、PR-1..PR-5、Gate 和执行顺序上的冲突。
3. shared product-ui/contracts 是否存在双 Owner、循环依赖、浮动依赖或 Cloud 私有信息泄漏风险。
4. 产品 SemVer、共享包 SemVer、Vault schema_version、protocol_version、evidence_schema_version 是否被错误绑定。
5. Phase 0 本地 commit 留证与“未经批准不公开 push/release”是否清晰区分。
6. 角色每轮是否必须报告完成内容、上下文、证据和完整下一角色 prompt。

修改权限：
- 如发现计划/合同缺陷，可修改：
  a. docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md
  b. docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md（仅为消除明确冲突，最小修改）
- 禁止修改任何实现代码、PROJECT_STATE.md、AGENTS.md、V3 原设计文档。
- 禁止创建 Local 仓、commit、push、deploy、release 或调用真实 provider。

审核方法：
- 直接核验文件内容和 Git 状态；不要只相信 Codex 摘要。
- Findings 按严重级别排序，给出精确行号、影响和修复。
- 若可以在允许范围内无争议修复，直接修订文档并重新核验；不要修实现代码。
- 运行 git diff --check；报告目标文件 SHA-256、行数、git status 和 targeted diff stat。
- 若无问题，明确写“LOCAL-GOV-00 PLAN REVIEW PASS”；这不等于 Owner APPROVED，也不等于任何 PoC/Gate PASS。

计数与结论要求：
- 分别列出 OPEN findings、已修复 findings、Owner 待决策、外部前置。
- 逐项说明是否仍存在会阻塞 LOCAL-BOOT-01 的问题。
- 如果 PASS，在报告末尾提供一个完整的“Owner 批准后交给 Codex 生成 LOCAL-BOOT-01 ZCode task packet”的下一角色 Prompt；不要直接让 ZCode 开工，因为 Codex 仍需生成精确 task packet。

严格使用以下交接格式：
Task ID / Role / Status / Repository / Branch / Base commit / Candidate commit / Applicable plan SHA-256；
本轮范围 / 完成内容 / 修改文件 / 执行命令与结果 / 原始证据与 hash / 采用的 Owner 决策 / 偏离计划 / 已知失败或阻塞 / 明确未完成 / 风险与回滚；
下一角色 / 下一步目标 / 完整下一角色 Prompt。

最终声明必须清楚区分：计划修订、独立审核、Owner 批准、PoC 执行、工程 Gate、公开发布。
```
