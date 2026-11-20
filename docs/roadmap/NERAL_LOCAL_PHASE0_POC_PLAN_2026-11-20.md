# Neral Local CLI + localhost Web — Phase 0 PoC 计划

| 项 | 值 |
|---|---|
| 文档类型 | Phase 0 PoC 计划（PLAN ONLY — **不构成正式实现授权**） |
| 依据 | `/Users/user/.gstack/projects/web-saas-template/user-main-design-20261120-local-browser-cli-v3.md`（下称「V3 设计」）；V2 纯文件 Vault 设计；当前仓库只读证据 |
| 项目治理 | [`NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md`](./NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md)；仓库、角色、版本与 just-in-time 前置以该文档为准 |
| 日期 | 2026-11-20 |
| 状态 | DRAFT — 治理方案及 OD-1/OD-2/OD-4/OD-5/OD-6 已于 2026-11-20 获 Owner 批准；`LOCAL-BOOT-01` 任务包待 DeepSeek preflight review，尚未授权 ZCode 实施；OD-3 与 PR-1..PR-5 按适用 Gate just-in-time 满足，缺失时对应检查保持 `BLOCKED/NOT_RUN` |
| 执行顺序 | LOCAL-GOV-00 → LOCAL-BOOT-01 → PoC D Vault → PoC E Core/runtime → PoC A Static UI → PoC C localhost security → PoC B packaging/Homebrew → G-CAP → G-X |
| 通过门 | 五个 PoC 与 G-CAP 的 REQUIRED 检查全部 PASS、G-X 横向边界 PASS、证据入档；仅 EXCEPTION_ELIGIBLE 可经 Owner 签认，数据/远程写入/Key/nonce/CSRF/Origin 不得豁免 |
| 硬边界 | 运行时无 PostgreSQL/SQLite/Redis/Docker/Node server；浏览器是主体验；不复用 Cloud Auth/Billing/Quota/Admin/Monitoring；浏览器不直接访问 Vault；API Key 只在 macOS Keychain；计划文档不构成公开 push/deploy/release 授权；Phase 0 实现必须在本地 Local Git 仓 commit，以真实 candidate SHA 留证 |

---

## 0. 结论摘要

### 0.1 本计划要回答的问题

Phase 0 不实现产品，只回答一个工程问题：

> 在**只有一个长期运行的 Python Core**、**没有数据库/Redis/Docker/Node server**、**主体验在系统浏览器**的前提下，能否把现有 PCOS 的 Decision 旅程真实地做成一个可安装、可安全访问、崩溃可恢复、可备份、可 Homebrew 升级的 macOS arm64 本地产品？

五个 PoC 分别验证一条不可替代的假设：

| PoC | 假设 | 如果失败 |
|---|---|---|
| D Vault | 纯文件事件存储能在每个 fsync/rename 边界崩溃后保持一致，且运行中备份一致 | 本地产品没有可信数据层，停止 |
| E Core/runtime | 单进程 Core + 短寿命控制 CLI 能正确处理单实例、信号、恢复和一致性屏障 | 无法安全地“CLI 启动、浏览器使用”，停止 |
| A Static UI | 现有 PCOS 组件能在 Vite 静态 SPA 中真实复用，并由 Python Core 同源提供 | 退回 Cloud 壳或重写 UI，产品价值主张不成立 |
| C Security | localhost 上的 nonce/session/CSRF/Host/Origin 能挡住远程网页和 LAN，且不泄漏 nonce/Key | 不能安全地把产品放在浏览器里，停止 |
| B Packaging | arm64 macOS 用户无需预装 Node/Python，能通过 Homebrew tap 安装、升级并保留 Vault | 不是可发布产品，只能开发者预览 |

### 0.2 默认技术选择（PoC 要验证，不是已实现）

| 决策 | 默认选择 | 备选 | 冻结时点 |
|---|---|---|---|
| Local Web 构建 | PoC 开工时仍受支持且与目标 Node 兼容的 Vite major + React 19 + React Router + CSS Modules 静态 SPA（lockfile + ADR-001 冻结，不预设 major） | Next `output: "export"`（仅 2 天对照实验） | PoC A 结束 |
| 静态资源服务 | FastAPI/Starlette 显式路由 + `StaticFiles`（仅 `/assets`）+ `FileResponse`（index/bootstrap） | 无 | PoC A 结束 |
| Python 打包 | PyInstaller `--onedir`，arm64，资源内嵌 | Nuitka | PoC B 结束 |
| 签名/公证 | Developer ID Application + `codesign` 由内向外 + `notarytool` + Gatekeeper 实测 | 暂停发布 | PoC B 结束 |
| 分发 | GitHub Releases tarball + 独立 Homebrew tap | 仅 tarball | PoC B 结束 |
| Vault | 每 Decision `events.jsonl` 为事实源 + intent journal + 内容寻址 blob；APFS | 无（数据库/SQLite 被硬边界排除） | PoC D 结束 |
| fsync | 文件 `F_FULLFSYNC`（可用时）+ 父目录 `fsync`；不可用则 `os.fsync` 并记录 | 无 | PoC D 结束 |
| 浏览器入口 | `http://<instance-id>.localhost:<port>`，host-only cookie | 经审查的 `127.0.0.1` fallback | PoC C 结束 |
| Cookie | `HttpOnly; SameSite=Strict; Path=/`，host-only；`Secure`/`__Host-` 按浏览器矩阵决定 | Safari 不接受 http+Secure 时使用显式非 Secure fallback | PoC C 结束 |
| 控制通道 | runtime 目录 `0600` Unix domain socket + descriptor 交叉验证 | 无 | PoC E 结束 |

### 0.3 七个重点与五个 PoC 的映射

| 用户重点 | 主 PoC | 关键证据 |
|---|---|---|
| 1. Vite Local Web 对现有 PCOS 组件的实际复用 | A | 逐组件 share/adapt/rewrite/exclude 清单；复用文件 hash；核心旅程 E2E；视觉对比 |
| 2. Python Core 同源提供静态页面 | A | 路由/缓存/API fallback/SSE 自动测试；运行时无 Node 进程 |
| 3. 无 Node/Python 预装的 arm64 macOS 发行包 | B（A 用 thin harness 预演） | 干净 Mac 录屏/日志；无用户安装 Node/Python；系统 Python 不被调用；进程/二进制扫描 |
| 4. localhost nonce、session、CSRF、Host/Origin 安全 | C | hostile-origin suite；nonce/Key/Vault 内容泄漏扫描；浏览器矩阵 |
| 5. 文件 Vault 崩溃恢复和一致性备份 | D | 故障矩阵；原始 Vault hash；恢复报告；备份 manifest |
| 6. Homebrew tap 安装和升级 | B | formula test/audit；clean install；upgrade/rollback；Vault 保留 |
| 7. 五个 PoC 的明确通过证据 | 全部 | `evidence/<poc>/<run-id>/manifest.json` + 汇总 `gate.json` |

---

## 1. 目标、硬边界与判定原则

### 1.1 目标

Phase 0 结束时必须能回答：

1. 现有 PCOS 的哪些组件可以**不改源码**复用，哪些只需适配层，哪些必须重写或排除？
2. 静态 SPA 能否覆盖 Home、Decision workspace、Outcome、Settings 的深链刷新，并且 `/api/*`、SSE 不被 SPA fallback 吞掉？
3. 一个 arm64 macOS 用户，只有 Homebrew、没有 Node/Python，能否在 5 分钟内安装并打开页面？
4. 远程网页、LAN 主机、其他 OS 用户是否**不能**通过 Local API 读取或写入 Vault？
5. Core 崩溃、磁盘满、双 `start`、双 tab、浏览器断开时，已 committed 的 event 是否永不丢失、不重复？
6. Homebrew 安装、升级、失败回退、卸载时，Vault 和 Keychain 的行为是否可预测？

### 1.2 硬边界（PoC 期间同样适用）

| 约束 | 具体含义 | 反例（直接判 FAIL） |
|---|---|---|
| 无数据库 | 运行时不启动 PostgreSQL/SQLite/任何 SQL 引擎；不 import asyncpg/sqlalchemy/redis | 用 SQLite 做索引；用 Postgres 做“本地版” |
| 无 Redis | 不启动 Redis；不依赖 Redis 做 session/queue/cache | session 存 Redis；任务队列用 Redis |
| 无 Docker | 运行时不要求 Docker/容器 | “用 Docker 跑 Core” |
| 无运行时 Node server | 打包物不包含 Node/Next server；用户机器无需 Node | `neral start` 启动 `next start` 或 Vite preview |
| 不退化为纯 CLI | Home/Decision/Outcome/Settings 在浏览器完成；CLI 只做 init/start/status/doctor/backup/export/logs/reset-session | 决策流程只能在终端完成 |
| 不复用 Cloud 身份/商业面 | 无 Supabase/Auth/Billing/Quota/Admin/Feedback/Monitoring | Local 页面挂 Cloud login |
| 浏览器不直接访问 Vault | 前端只调用 typed Local API；无 File System Access API 读写 Vault | 浏览器直接读 `~/Documents/Neral` |
| Key 只在 Keychain | LLM Key 不写入 Vault/config/log/export | `config.json` 存 `api_key` |
| 不公开 push/deploy/release | PoC 工作区位于本地 Local Git 仓；实现与证据必须绑定本地 candidate commit；Cloud 仓库只落获批计划/集成文档 | 把 PoC 代码合入 Cloud main；未经批准公开 push/release |

### 1.3 检查项状态体系与“PoC 通过”

所有检查项必须归入以下四类之一，不能只写 `PASS/FAIL` 而不写类别：

| Class | 含义 | 是否计入 PASS | Owner 可否签认例外 |
|---|---|---|---|
| `REQUIRED` | 进入 Phase 1 的硬条件 | **是；必须全部 PASS** | **否**（含数据完整性、远程写入、Key/nonce 泄漏、CSRF/Origin 绕过等不可豁免项） |
| `OBSERVATIONAL` | 记录行为、性能、兼容性或体验数据，不作为门 | 否 | 不适用；失败只记录，不阻断，但不得隐藏 |
| `EXCEPTION_ELIGIBLE` | 非数据、非安全的验收项，可有证据地签认例外 | 否，除非明确签认 | 是；必须写明影响、补偿、期限 |
| `OUT_OF_SCOPE_ASSERTION` | 明确不在 MVP 承诺内的断言/披露，不是测试通过项 | 否 | 不适用；必须披露，不能写成 PASS |

**PoC PASS 的唯一判定**：该 PoC 的 `REQUIRED` 检查全部 `PASS`；`OBSERVATIONAL` 已记录；`EXCEPTION_ELIGIBLE` 要么 PASS，要么有 Owner 签认的例外；`OUT_OF_SCOPE_ASSERTION` 已披露。`BLOCKED`/`NOT_RUN` 永远不算 PASS。

**不可由 Owner 签字豁免的类别**（即使写成 `EXCEPTION_ELIGIBLE` 也无效）：

- committed event 丢失、重复、引用缺失、hash chain 断裂、备份不一致；
- 远程网页/未授权 origin 成功读取或写入 Vault/API；
- API Key、nonce、session/CSRF token 出现在日志、Vault、备份、导出、URL、Referer 或可读 crash artifact；
- 缺失/错误 CSRF、错误 Origin/Host 仍能完成 mutation；
- 伪造 session、session 固定、CSRF 跨 session 复用成功；
- Browser 可绕过 typed API 直接读写 Vault。

**默认分类表**（个别检查项在各自矩阵中标注例外）：

| 范围 | 默认 Class | 例外 |
|---|---|---|
| D-F01..D-F22、D-R01..D-R14 | `REQUIRED` | — |
| E-01..E-24 | `REQUIRED` | — |
| A-01..A-18（A-15 为 derived aggregate，不计数）+ A-15a..A-15h | `REQUIRED`（24 项） | A-16 `EXCEPTION_ELIGIBLE`（仅限可解释的视觉差异）；A-15a..h 八项独立 REQUIRED |
| C-01..C-40 | `REQUIRED` | C-38、C-39 `OUT_OF_SCOPE_ASSERTION`；C-08 仍为 `REQUIRED`，不得豁免 |
| B-01..B-38 | `REQUIRED` | B-11b `OBSERVATIONAL`（首次真实交互耗时）；B-33 为 derived aggregate（顶层计 1 项；B-33a/B-33b 子用例不增加计数） |
| CAP-01..CAP-11 | `REQUIRED` | —（阈值由 OD-2 产品容量假设确认，但指标不得缺失） |

`CHECK` 的状态值：

- `REQUIRED`：`PASS | FAIL | BLOCKED | NOT_RUN`；
- `OBSERVATIONAL`：`PASS | FAIL | INFO`；
- `EXCEPTION_ELIGIBLE`：`PASS | FAIL | WAIVED`（`WAIVED` 必须有 Owner 签认记录）；
- `OUT_OF_SCOPE_ASSERTION`：`DISCLOSED | NOT_APPLICABLE`（不得写 `PASS`）。

其他 PASS 前提：

1. **进入条件**满足（前置 PoC 已 PASS，环境/夹具已冻结）。
2. **机器可读证据**存在：命令、原始日志、hash、测试报告、必要的录屏/截图。
3. **独立复核**：非执行者按 evidence 中的命令复跑至少 10% 的判别用例，结果一致。
4. **没有用测试专用旁路**：不允许在运行时加 `--insecure`、`--no-csrf`、`--disable-fsync`、`--mock-auth` 来让测试通过；故障注入只能通过测试夹具/环境变量，且生产路径默认关闭。
5. **verdict 由脚本计算**：任何 `REQUIRED` 非 `PASS` → 该 PoC 不是 PASS；不允许手工覆盖。

### 1.4 判定原则

- **证据优先于叙述**：任何“应该可以”都不算通过。
- **失败即停止**：PoC 失败时记录最小复现、根因假设、下一候选；不在同一轮里偷偷换方案。
- **一次只冻结一个变量**：PoC A 先证明组件复用，再证明打包；PoC B 先证明二进制可运行，再证明签名/公证/Homebrew。
- **不以百分比承诺复用率**：复用率由逐组件清单和实际 diff 得出，不预设目标百分比。
- **诚实披露不可消除的窗口**：provider 已收费但 event 未 commit、同用户恶意进程、恶意扩展、root 控制设备等，必须写入威胁模型/`OUT_OF_SCOPE_ASSERTION` 披露，不得静默；不得用“披露”把 Key/nonce/CSRF/Origin 泄漏写成通过。

---

## 2. 当前仓库证据（只读盘点）

### 2.1 Next/Cloud 组合的现实

当前 `apps/pcos-web` 不是独立产品实现，而是对 `src/platform/runtime/web/app` 的薄壳：

- 路由文件大量 `export { default } from "@legacy-web/app/..."`，例如 `apps/pcos-web/app/pcos/page.tsx:1`、`apps/pcos-web/app/workspace/[threadId]/page.tsx:1`。
- 真实页面在 `src/platform/runtime/web/app/*`，产品组件在 `src/products/personal_capability_os/web/*`。
- `apps/pcos-web/next.config.js:66` 使用 `output: "standalone"`；根页 `src/platform/runtime/web/app/page.tsx:16` 使用服务端 `redirect()`。
- `PcosApp` 在模块顶层初始化 analytics，并依赖 Sentry 与 `PcosAuthProvider`（`components/PcosApp.tsx:5-16,41`）。
- `PcosShell` 依赖 Next `Link`/`usePathname`/`next-intl`/`next/dynamic`（`components/layout/PcosShell.tsx:3-20`），并以登录状态渲染 LoginGate。
- API client 强制 `getAccessToken()` 并发送 `Authorization: Bearer`（`lib/api/client.ts:2,301,402,520`），还带 workspace header 和 Demo/sandbox 逻辑。
- `SettingsPage` 混合账号、Billing portal、反馈和删除账号（`components/settings/SettingsPage.tsx:93,143,162,266`）。
- 生产构建强制 HTTPS API、Supabase、Captcha、support email（`apps/pcos-web/next.config.js` 的 `validateProductionPublicConfig`）。

结论：**“复用前端”不能是复制 `apps/pcos-web`**。必须新建 Local Web composition，复用产品组件与样式，替换 runtime composition（路由、身份、API transport、监控、商业面）。

### 2.2 逐组件 share / adapt / rewrite / exclude 清单

下表以 `src/products/personal_capability_os/web/` 为根；LOC 为当前文件行数。`SHARE` = 目标为不改源码（允许构建期 alias）；`ADAPT` = 保留组件，替换依赖/上下文/数据适配；`REWRITE` = Local 新写；`EXCLUDE` = 不在 Phase 0/MVP。

| 文件 | LOC | 关键依赖/耦合 | 结论 | PoC 动作 |
|---|---:|---|---|---|
| `components/home/HomePage.tsx` | 586 | next-intl、next/navigation、threadService、aboutMeService、analytics、demo gating | ADAPT | 保留；router/analytics/demo 用 shim；Local API 提供真实夹具数据 |
| `components/workspace/DecisionWorkspace.tsx` | 3542 | next-intl、threadService、aboutMeService、analytics、PcosApiError、demo gating | ADAPT | 保留；Local API 覆盖所选旅程端点；demo 关闭；analytics no-op |
| `components/workspace/ConsultativeStructure.tsx` | 111 | next-intl、analysisFormat、CSS Modules | SHARE | 不改源码；next-intl shim |
| `components/ui/AsyncState.tsx` | 16 | next-intl、CSS Modules | SHARE | 不改源码 |
| `components/ui/DeleteConfirmPanel.tsx` | 62 | next-intl、CSS Modules | SHARE | 不改源码 |
| `components/settings/SettingsPage.tsx` | 约 330 | next-intl、next/link、account/billing/feedback/delete | REWRITE | Local Settings：Vault、provider、backup、session、about；不含账号/账单/反馈工单 |
| `components/layout/PcosShell.tsx` | 255 | Next Link/usePathname、auth、demo、analytics | REWRITE | Local shell：Vault 名称、session 状态、nav、theme；不含 LoginGate/退出账号 |
| `components/PcosApp.tsx` | 42 | Sentry、analytics、PcosAuthProvider | REWRITE | Local composition：SessionProvider + LocalShell + error boundary；无 Sentry/PostHog |
| `src/platform/runtime/web/components/ui/ThemeToggle.tsx` | 63 | `lib/theme`、CSS Modules、labels 注入 | SHARE | Local shell 直接复用；传入本地化 labels |
| `src/platform/runtime/web/lib/theme.ts` | 104 | localStorage、system prefers-color-scheme | SHARE | 不改源码；key `neral.theme` |
| `context/PcosAuthContext.tsx` | 233 | Supabase、mock auth、analytics、pcosService | REWRITE | LocalSessionProvider，暴露兼容的 `usePcosAuth` 形状（status/identity/logout） |
| `context/PcosDemoContext.tsx` | 207 | demo store/emit、auth、locale | ADAPT | 提供 disabled stub（`enabled:false`），不打包 demo store/catalog |
| `hooks/usePcosResource.ts` | 43 | PcosApiError | SHARE | 不改源码；Local client 导出同名错误类 |
| `i18n/PcosIntlProvider.tsx` | 86 | next-intl `NextIntlClientProvider` | ADAPT | 用本地 catalog provider 替代；或 next-intl shim |
| `i18n/locale.ts` | 106 | localStorage、browser languages | SHARE | 不改源码；PoC 记录 key 命名空间（`pcos.ui.locale`） |
| `i18n/messages/en.ts` / `zh-CN.ts` / `zh-TW.ts` | 2932 | 纯 catalog；`@web-ui/branding` | SHARE | 不改源码；三语 parity 测试 |
| `lib/api/client.ts` | 541 | Bearer token、workspace header、demo/sandbox、fetch 封装 | REWRITE | Local same-origin client：cookie + CSRF + `request`/`requestBlob`/`PcosApiError` 兼容 |
| `lib/auth/*` | ~500 | Supabase session、captcha、email、redirect、error policy | EXCLUDE | 不进入 Local bundle；Local session 独立实现 |
| `lib/demo/*` | ~1,100 | demo store/catalog/emit/guard/preset | EXCLUDE | 不打包；仅保留 disabled context stub |
| `lib/relativeTime.ts` | 34 | 纯函数 | SHARE | 不改源码 |
| `lib/analytics/commercialFunnel.ts` | 140 | Cloud 商业漏斗 | EXCLUDE | Local 无商业漏斗 |
| `lib/experienceQuality.ts` | 260 | 未被组件引用 | EXCLUDE | Phase 0 不打包 |
| `lib/patternEpisodeDraft.ts` / `patternEvolution.ts` / `patternHome.ts` / `patternSimilarity.ts` | 749 | Pattern/Meaning 第二阶段的纯逻辑 | EXCLUDE | Phase 2 再评估；不进入 MVP |
| `lib/momentCaptureDraft.ts` | 74 | auth/session scope | EXCLUDE | Phase 2 改为 Vault scope 后再评估 |
| `services/threadService.ts` | 555 | `request`、thread types | SHARE | 不改源码；Local client 实现同一 `request` 合同；PoC 只覆盖所选旅程端点 |
| `services/aboutMeService.ts` | 160 | `request`、Understanding/Meaning types | ADAPT | 保留文件；Home 需要 `list()`，Local 返回空视图，其余方法 404 |
| `services/pcosService.ts` | 133 | `request`、Cloud 商业/管理/反馈 | ADAPT | 只保留 Local 需要的方法；商业/管理方法不进入 bundle |
| `services/analysisFormat.ts` | 105 | 纯格式化 | SHARE | 不改源码 |
| `services/consumerStatus.ts` | 119 | 纯状态映射 | SHARE | 不改源码 |
| `types.ts` | 1295 | 纯类型 | SHARE | 不改源码；作为 Local API 夹具的合同 |
| `PcosMvp.module.css` | 6401 | CSS Modules、设计 token | SHARE | 不改源码；Vite CSS Modules 直接消费 |
| `components/aboutme/*` | 1151 | next-intl、aboutMeService、analytics | EXCLUDE | Phase 2（About Me/Meaning） |
| `components/history/HistoryPage.tsx` | 238 | next/link、threadService、analytics | EXCLUDE | Phase 2（MVP 不含 History 完整面） |
| `components/auth/*` | 1063 | Supabase、captcha、email、next/navigation | EXCLUDE | Local 无账号；bootstrap 页面独立实现 |
| `components/admin/*` | 792 | pcosService、Cloud admin | EXCLUDE | Local 无 Admin |
| `components/demo/*` | 294 | demo context/catalog | EXCLUDE | Local 无 Demo 身份/场景 |
| `components/feedback/FeedbackPage.tsx` | 159 | pcosService、analytics | EXCLUDE | MVP 无反馈工单 |
| `components/platform/PlatformAccountPage.tsx` | 427 | 账号/订阅/quota | EXCLUDE | Local 无账号/订阅 |
| `components/public/LegalPage.tsx` / `PublicLandingPage.tsx` | 261 | next/link、auth/analytics | EXCLUDE | Cloud 法务/营销面 |
| `lib/public/*` | 47 | support email/beta | EXCLUDE | Local 无 support/beta 配置 |

**盘点结论（供 PoC A 实测复核，不是承诺）**：

- 核心旅程组件（Home + DecisionWorkspace + ConsultativeStructure + 两个 UI 原语）约 **4,317 LOC**，目标是**保留源码**，通过 router/i18n/analytics/demo/API 适配层复用。
- 直接 `SHARE` 的静态资产约 **11,700+ LOC**（含 CSS、i18n、types、纯服务/格式化），但其中 `threadService` 的运行时有效性取决于 Local API 覆盖度，不能只看编译通过。
- 必须 `REWRITE` 的约 **1,400 LOC**（shell、auth context、API client、settings、PcosApp）。
- `EXCLUDE` 的约 **7,000+ LOC**（Cloud auth/billing/admin/demo/About Me/History/legal）。
- **最终复用率以 PoC A 的 `extraction-manifest.json` 和源码 hash 为准**；不以本表数字替代证据。

### 2.3 复用机制（PoC 允许的构建期适配）

PoC 不直接改 Cloud 源码，而是在 `neral-local/packages/product-ui` 做**有来源记录的 clean extraction**：

```text
neral-local/
  packages/product-ui/
    src/                      # 从 Cloud 复制/提取的产品组件
    shims/
      next-link.tsx           # Link -> React Router <a>
      next-navigation.ts     # useRouter/usePathname
      next-dynamic.tsx        # React.lazy 兼容
      next-intl.tsx           # useTranslations/useLocale/NextIntlClientProvider
      web-analytics.ts        # no-op analytics
      pcos-demo-context.tsx   # disabled context
    extraction-manifest.json  # 源路径、源 SHA、目标 SHA、改动类型
```

适配规则：

| Cloud 依赖 | Local 替换 | 是否改组件源码 |
|---|---|---|
| `next/link` | React Router `Link` 包装（`preventDefault` + `navigate`） | 否（alias） |
| `next/navigation` | `useRouter`（push/replace/refresh）、`usePathname` | 否（alias） |
| `next/dynamic` | `React.lazy` + `Suspense`；demo 分支在构建期折叠 | 否（alias） |
| `next-intl` | 读 `i18n/messages/*` 的轻量 provider；支持 `t(key, values)`、`t.has`、namespace、`{param}` 插值、缺 key fallback、`useLocale`；合同见 §6.3.1 | 否（alias） |
| `@web-analytics` | no-op（`track`/`page`/`identify`/`reset`） | 否（alias） |
| `PcosDemoContext` | disabled stub（`enabled:false`，所有方法 no-op） | 否（alias） |
| `lib/api/client` | Local same-origin client；保留 `request`/`requestBlob`/`PcosApiError` | 是（只替换该文件） |
| `lib/auth/session` | Local session（cookie/CSRF） | 是/移除 |
| `@web-ui/core`、`@web-ui/branding` | 直接消费源包；Vite `define` 注入品牌名 | 否 |

**关键约束**：shim 只能做“runtime composition 替换”，不能改变产品语义。任何为了让组件编译而改组件内部逻辑的，必须标记 `ADAPT-SOURCE` 并在 evidence 中列出 diff；不能把 `REWRITE` 伪装成 `SHARE`。

### 2.4 Python Core 现状

- 现有 FastAPI 应用是 Cloud 组合：`src/platform/runtime/api/app/main.py` 兼容入口，`entrypoints/product.py`/`combined.py` 通过 `create_product_app()`/`create_combined_app()` 装配。
- 依赖包含 SQLAlchemy、asyncpg、Redis、Alembic（`requirements.txt:1,2,18,20`）；路由依赖 DB session、auth、workspace、quota 等。
- 当前 API 代码中**没有** `StaticFiles`/`FileResponse` 静态页面服务；没有为 Local Web 提供静态资产。
- CORS 由 `CORS_ALLOWED_ORIGINS` 配置（`config.py:20-42`），不是 Local 的“默认无 CORS、exact Origin”模型。

结论：Local Core 不是现有 API 的一个 launch flag，而是**新的 composition**：复用纯 domain/contracts 代码可以，但不能把 DB/Redis/Auth 中间件带进来。PoC 阶段只实现最小 Core（静态服务 + bootstrap/session + 夹具 API + Vault 子集），不移植完整 Agent/LLM。

### 2.5 对 PoC 的直接影响

1. PoC A 必须同时证明“组件真实复用”和“Python 同源服务”，不能只交一个 Vite demo。
2. PoC B 必须用干净 Mac 证明“无 Node/Python 预装”，不能在本机 PATH 有 Node/Python 的情况下宣称通过。
3. PoC C 必须在真实浏览器（Chrome/Safari/Firefox）里测，不只用 curl；cookie 行为按浏览器分别记录。
4. PoC D 必须用真实进程终止/磁盘满，不用 mock 文件系统；否则不能证明 fsync/rename 语义。
5. PoC E 必须证明“唯一长期 Core”，不能把 `status/backup` 做成第二个常驻进程。

---

## 3. PoC 总体设计

### 3.1 工作区

Phase 0 使用 **`LOCAL-BOOT-01` 产出的本地 `neral-local/` 工作区**（不公开 push、不发布、不镜像 Cloud Git 历史）；不在 D 之前自行创建仓库或改变结构。

```text
neral-local/
  README.md                      # Local repo 说明；当前 Phase 0 状态，不是 Cloud 代码
  poc/
    phase0/
      D-vault/
      E-runtime/
      A-web/
      C-security/
      B-release/
      fixtures/                  # 合成数据；无真实用户数据
      tools/                     # 故障注入、证据打包、扫描脚本
  apps/
    cli/                         # neral CLI（production-shaped）
    core/                        # FastAPI Local Core（production-shaped）
    web/                         # Vite Local Web composition（production-shaped）
  packages/
    product-ui/                  # clean extraction（production-shaped 候选）
    contracts/                   # 从 types.ts 提取的公开合同（PoC 副本→不可变包）
  storage/filesystem/            # Vault 合同与实现位（production-shaped）
  providers/                     # provider adapter（production-shaped）
  packaging/                     # PyInstaller spec、签名、SBOM、Homebrew formula 源（production-shaped）
  tests/                         # Local 测试（LOCAL-BOOT-01 建立）
  docs/roadmap/                  # Local 计划（LOCAL-BOOT-01 建立）
  docs/compatibility/            # COMPATIBILITY_MATRIX（LOCAL-BOOT-01 建立）
  docs/evidence/                 # 每次 run 的 manifest/日志/hash（长期证据，非 POC-ONLY）
  docs/governance/               # PROGRAM_STATE（LOCAL-BOOT-01 建立）
```

规则（分层晋升，不再“一律重写”）：

| 层 | 内容 | Phase 1 处理 |
|---|---|---|
| `POC-ONLY` | `poc/` 下的 fixtures、故障注入器、临时测试页、一次性工具 | 不进入产品树；Phase 1 不晋升，必要时按生产需求重写 |
| `production-shaped` | `apps/cli`、`apps/core`、`apps/web`、`storage/filesystem`、`providers`、`packaging`、`packages/product-ui`、`packages/contracts`；按最终模块边界、typed 接口、错误模型、日志/安全默认值、测试布局组织 | **通过 promotion gate 即可晋升**，不要求无差别重写 |
| `EXPERIMENTAL` | 仅用于对照实验的分支/脚本（如 Next static export 对照） | 不晋升；结论进 ADR |

**Git / 分支 / evidence 规则**（与治理文档 §4.1 一致）：

- 分支固定为 `poc/d-vault`、`poc/e-runtime`、`poc/a-static-ui`、`poc/c-security`、`poc/b-packaging`、`poc/capacity`。
- 每个 evidence run 绑定唯一 candidate commit；`manifest.json.candidate_sha` 必须是真实 commit。
- evidence 产生后不得 amend/rebase/force-push 该 commit；修复必须新增 commit。
- 证据写入 `docs/evidence/`，不写入 `poc/`；`poc/` 只保留一次性工具和合成夹具。

**Promotion gate**（每个 production-shaped 模块单独记录，缺一不可）：

1. **质量**：typecheck/lint/unit/integration 全绿；关键路径有测试；无 `POC-ONLY` 开关或调试旁路。
2. **许可证/来源**：SPDX/许可证扫描通过；`extraction-manifest.json` 记录来源路径、源 SHA、版权/归属、改动类型；无 Cloud 私有历史/密钥。
3. **安全**：无硬编码 Key/nonce/token；默认安全配置（cookie/CSRF/Host/Origin/日志 redaction）与 PoC 证据一致；无 `--insecure` 类生产开关。
4. **架构**：无 DB/Redis/Docker/Node runtime 依赖；无 Cloud Auth/Billing/Quota/Admin/Monitoring 依赖；typed API 边界清晰。
5. **可维护性**：独立 reviewer 通过；模块 README/ADR 完整；升级/回滚路径明确。
6. **性能/容量**：G-CAP 对应场景必须 `PASS`；G-CAP 是阻塞 Gate，不得降级为 `OBSERVATIONAL` 或签认例外。

每个模块写 `promotion-manifest.json`：`module`、`tier`、`source/licenses`、`ownership_transfer`（promotion 时 `cloud→local`，含源/目标 SHA 与 reviewer）、`tests`、`reviewer`、`decision: promote|rewrite|defer`、`evidence`。在 promotion 前，Cloud 源仍是唯一可维护 Owner；Local 只持有冻结候选快照，不得双写。未达 gate 的部分才重写；已达 gate 的部分直接进入 Phase 1，避免重复劳动。

其他规则：

- Cloud 仓库只新增本计划文档；不改 `apps/pcos-web`、`src/platform`、`src/products`。
- 每个 extraction 文件在 `extraction-manifest.json` 记录 `source_path`、`source_git_sha`、`source_sha256`、`target_sha256`、`change_kind`（`verbatim|adapter|edited`）、`reason`。
- 合成夹具不得包含真实用户文本、真实 Key、真实 Vault 路径。

### 3.2 依赖顺序与时间盒

```text
LOCAL-GOV-00 → LOCAL-BOOT-01 → D Vault → E Core/runtime → A Static UI → C localhost security → B packaging/Homebrew → G-CAP → G-X
                                      │                         │
                                      └──── C 可与 A 并行（E 通过后）────┘
```

CAP 可在 A/C/B 期间并行采集，但 **G-CAP 必须在 G-X 前 PASS**。

| PoC | 进入条件 | 时间盒（1 人） | 可并行 |
|---|---|---:|---|
| D Vault | LOCAL-GOV-00 PASS；Owner 批准 OD-1/OD-2/OD-4/OD-5/OD-6；LOCAL-BOOT-01 工程审核通过；夹具/故障注入工具就绪 | 10 个工作日 | 无 |
| E Core/runtime | D PASS（Vault API 可被最小 Core 调用） | 6 个工作日 | 可与 D 最后 2 天重叠（只读接口） |
| A Static UI | E PASS（Core 能启动/停止/服务静态）；PR-5 干净 arm64 Mac 就绪（clean harness 用） | 10 个工作日 | C 的威胁模型/测试页可提前准备 |
| C localhost security | E PASS；A 的 bootstrap/session 路由可运行 | 7 个工作日 | 可与 A 后半并行，但 A 的最终 E2E 需 C 的 session 合同冻结 |
| B packaging/Homebrew | A PASS（静态产物 hash 冻结）；C PASS（安全默认值冻结）；PR-1/PR-2/PR-3/PR-5 就绪；OD-3 在 B-30/B-34 前批准；本地/测试 tap 可用，PR-4 仅公开 push/release 前要求 | 11 个工作日 | 无 |
| G-CAP 容量/性能 | D/E/A PASS；数据集生成器与参考机就绪 | 3 个工作日 | 可与 B 并行（测量只读） |
| Gate 复核 | 五个 PoC + G-CAP 的 REQUIRED 全 PASS | 3 个工作日 | 无 |

总计约 **50 人日**；2 名工程师 + 1 名独立 reviewer，日历约 **8–9 周**（含缓冲）。关键路径 D→E→A→C→B 不可压缩；C 与 A 只能部分并行。

### 3.2.1 五个 PoC 与 G-CAP 的进入/退出条件

| PoC | 进入条件 | 退出条件（PASS） | 主要证据 |
|---|---|---|---|
| D Vault | LOCAL-BOOT-01 PASS；OD-1/OD-2/OD-4/OD-5/OD-6 已批准；故障注入/APFS DMG 工具就绪；Vault schema 草案 | D-F01..D-F22 + D-R01..D-R14 的 `REQUIRED` 全 PASS；committed event 零丢失/零重复；backup/restore 协议冻结；provider 窗口披露 | D manifest、fault/recovery matrix、vault hashes、backup manifests |
| E Core/runtime | D PASS；最小 Core 可调用 Vault API | E-01..E-24 的 `REQUIRED` 全 PASS；唯一长期 Core；信号/drain/恢复；backup 屏障 | E manifest、lifecycle trace、termination report |
| A Static UI | E PASS；bootstrap/session 路由可运行；合成夹具冻结；PR-5 clean Mac 就绪 | A REQUIRED 24 项全 PASS（A-15 derived 不计数；A-15a..h 8 项；A-16 可签认）；4 主路由 + bootstrap；核心旅程；组件清单；clean harness | A manifest、route matrix、E2E、extraction manifest |
| C localhost security | E PASS；A 的 bootstrap/session 路由可运行 | C-01..C-40 的 `REQUIRED` 全 PASS；C-08/C-40 不得豁免；C-38/C-39 仅披露 | C manifest、hostile suite、leaks、cookie matrix |
| B packaging/Homebrew | A PASS（dist hash 冻结）；C PASS（安全默认值冻结）；PR-1/PR-2/PR-3/PR-5 就绪；OD-3 在 B-30/B-34 前批准；B PoC 可用本地/测试 tap，PR-4 仅首次 public push/release 前要求 | B-01..B-38 的 `REQUIRED` 全 PASS；B-11 不得豁免；B-30/B-34 真实成功已获 PR-2+OD-3；B-35..B-38 fault 不依赖 PR-2；干净 Mac；签名/公证/Gatekeeper；tap 安装/升级/回退/卸载 | B manifest、clean-mac、codesign/notary、brew logs、BYOK 证据 |
| G-CAP 容量/性能 | D/E/A PASS；CAP-01..CAP-11 数据集与参考机就绪 | CAP-01..CAP-11 全 PASS（阈值见 OD-2）；指标进入 `manifest.capacity` 与 `gate.json` | capacity report、原始 timing/memory/disk |

### 3.3 角色与签认

| 角色 | 负责 | 签认 |
|---|---|---|
| Storage maintainer | PoC D、Vault schema/故障矩阵 | D PASS |
| Core runtime maintainer | PoC E、CLI 合同、descriptor/lock | E PASS |
| Local Web maintainer | PoC A、组件 extraction、静态构建 | A PASS |
| Security reviewer | PoC C、威胁模型、泄漏扫描 | C PASS（独立于执行者） |
| Release maintainer | PoC B、签名/公证/Homebrew | B PASS |
| Owner | 产品决策 OD-1..OD-6、EXCEPTION_ELIGIBLE 签认、最终 Gate | Gate 签认（不得豁免 REQUIRED 不可豁免项） |

### 3.4 证据优先的工作方式

每个 PoC 开始前先写 `test-plan.md`（本 PoC 的必测项/判别命令/预期/Class），执行中只追加证据，不事后补写结论。每个 run 结束生成 `manifest.json`，由脚本计算 verdict：任何 `REQUIRED` 检查不是 `PASS`，verdict 必须是 `FAIL`/`BLOCKED`；`OBSERVATIONAL`/`OUT_OF_SCOPE_ASSERTION` 不得计入 PASS；禁止手工改 verdict。

---

## 4. PoC D — 文件 Vault 可靠性与一致性备份

### 4.1 目标

证明纯文件 Vault 在以下条件下仍保持“已 committed 的 event 不丢、不重、可重建”：

- 每个 journal/blob/rename/event/fsync 边界强制终止；
- partial JSONL tail（含 canonical log 切换协议）、中间行损坏、sequence gap、checksum/hash-chain mismatch；
- 磁盘满（ENOSPC）、volume 消失、外部修改；
- 双 `start`、双 tab 重试、Core 重启恢复任务；
- 运行中 `backup` 的一致性屏障；
- provider 已收费但 event 未 commit 的极端窗口。

### 4.2 Vault v1 目录合同

```text
Neral/
  vault.json                       # vault_id, schema_version, app_version, protocol_version, created_at
  decisions/
    <decision-id>/
      events.jsonl                 # 唯一事实源，append-only
      current.json                 # 可重建 projection
      manifest.json                # 可重建 projection
      analyses/<sha256>.json       # 内容寻址 immutable blob
      attachments/<sha256>/<name>  # 可选
      intents/<mutation-id>.json   # 未完成 mutation journal
  indexes/                         # decision-index.json, relevance-index.json（可删/可重建）
  migrations/history.jsonl
  recovery/                        # 隔离的 torn tail/orphan 报告，不改原文件
```

- `../Neral Snapshots/` 是 sibling 备份区，**不在 Vault 内**；备份/快照扫描必须排除自身及历史 snapshot。
- `vault.json` 丢失/损坏 → 恢复态；不能从其他文件猜测 vault id。
- `current.json`/`manifest.json`/`indexes/*` 均可从 events 重建；索引失败必须显式显示“索引不可用”，不得伪装成“无历史”。

### 4.3 唯一 mutation 状态机

```text
PREPARE 写 intent journal + F_FULLFSYNC
  → immutable blob 写 temp + F_FULLFSYNC
  → rename 到最终内容寻址路径 + fsync 父目录
  → journal 标记 BLOB_READY + F_FULLFSYNC
  → append canonical event + F_FULLFSYNC      # 唯一 commit point
  → journal 标记 COMMITTED + F_FULLFSYNC
  → atomic replace projections/indexes + fsync 父目录
  → journal 标记 DONE + F_FULLFSYNC
```

- commit point 前：只允许 orphan temp/blob，启动时隔离/回收；**不允许** committed event 引用 temp/不存在 blob。
- commit point 后：canonical event 不回滚；只能 roll-forward 重建 projection。
- 每个 `fsync`/`rename` 之后都是故障注入点；注入用 `os._exit(137)` 模拟进程死亡，不用异常代替崩溃。
- macOS 上优先使用 `fcntl(F_FULLFSYNC)`；目录 fsync 用只读目录 fd + `os.fsync`；若不支持，记录并降级为 `os.fsync`（需在证据中说明语义差异）。

### 4.4 Event 合同

每条 event 至少包含：

```json
{
  "schema_version": 1,
  "event_id": "uuid4",
  "decision_id": "uuid4",
  "sequence": 1,
  "type": "decision_created",
  "occurred_at": "2026-11-20T00:00:00Z",
  "idempotency_key": "client-op-uuid",
  "payload": {},
  "payload_length": 0,
  "payload_sha256": "hex",
  "prev_event_sha256": null,
  "event_sha256": "hex"
}
```

- `event_sha256` = SHA-256(canonical JSON of all fields except `event_sha256`)，键排序、无多余空白、UTF-8。
- `prev_event_sha256` 形成**每个 Decision 独立**的 hash chain；全局备份 manifest 记录每个 decision 的 max sequence/hash。
- `sequence` 从 1 单调递增；`idempotency_key` 在每个 decision 内唯一。
- `payload_length` 为 UTF-8 字节数；`payload_sha256` 为 canonical payload hash。
- 每条 event 写入前必须通过 JSON Schema 校验；读取时同样校验；未知 schema version 进入只读恢复态。

幂等规则：

| 情况 | 行为 |
|---|---|
| 相同 event id + 相同 payload + 相同 sequence | 幂等重放，返回原结果，不追加 |
| 相同 idempotency_key + 相同 payload | 幂等重放，返回原结果 |
| 相同 event id / key + 不同 payload | corruption → 只读恢复态，不覆盖 |
| sequence gap | corruption → 只读恢复态 |
| hash chain mismatch | corruption → 只读恢复态 |

### 4.5 故障注入矩阵（必测）

| ID | 注入点 | 注入方式 | 期望 |
|---|---|---|---|
| D-F01 | PREPARE 写前 | `os._exit` | 无 event；无半 journal；重启可写 |
| D-F02 | PREPARE 写后/fsync 前 | `os._exit` | journal 不完整 → 视为未提交；清理 temp |
| D-F03 | PREPARE fsync 后/blob temp 建前 | `os._exit` | journal 存在但无 blob → 回收/清理 |
| D-F04 | blob temp 写一半 | `os._exit` | temp 存在、无 event；回收 temp |
| D-F05 | blob fsync 后/rename 前 | `os._exit` | temp 完整但未 rename；**无 event**；回收 temp |
| D-F06 | blob rename 后/父目录 fsync 前 | `os._exit` | 可能孤儿 blob；**无 event 引用**；回收 |
| D-F07 | 父目录 fsync 后/BLOB_READY 前 | `os._exit` | 孤儿 blob；**无 event**；回收 |
| D-F08 | BLOB_READY 后/event append 前 | `os._exit` | blob + journal；**无 event**；清理为未提交（不自动 commit） |
| D-F09 | event append 半行 | 写半行 + `os._exit` | 仅最后 torn tail 可走 D-R；original 字节保留；无半条有效 event |
| D-F10 | event append 后/fsync 前 | `os._exit` | 可能 torn tail；D-R 切换后 seq 连续 |
| D-F11 | event fsync 后/COMMITTED 前 | `os._exit` | event 已 committed；roll-forward projection |
| D-F12 | COMMITTED 后/projection temp 前 | `os._exit` | event 已 committed；projection 重建 |
| D-F13 | projection temp 写一半 | `os._exit` | event 不变；重建 projection |
| D-F14 | projection rename 后/父目录 fsync 前 | `os._exit` | event 不变；重建/校验 projection |
| D-F15 | DONE 前 | `os._exit` | event 已 committed；journal 可清理 |
| D-F16 | 每个边界 ENOSPC | 小 APFS DMG 填满 | 无半条 committed event；temp 清理；错误可读 |
| D-F17 | 写过程中 volume detach | `hdiutil detach -force` | 停止写入，Vault 不变；重新挂载可恢复 |
| D-F18 | 外部修改 events.jsonl | 手工追加/改字节 | 写入前检测到 identity/hash 变化，拒绝覆盖，进入恢复态 |
| D-F19 | 双 writer | 两个进程同时打开 Vault | 第二个 `flock` 失败；不写 |
| D-F20 | 双 tab 同 idempotency key | 并发 POST | 只产生 1 条 event；两个响应一致 |
| D-F21 | Core 重启恢复任务 | 后台任务中断后重启 | 不重复业务 event；任务可 checkpoint 恢复 |
| D-F22 | 浏览器断开 | 关闭页面/断网 | 后台任务不依赖浏览器；不重复写 |

每个 case 至少执行 **3 次**（同一脚本），记录：命令、注入点、退出码、恢复前后 Vault 文件 hash、event 数、journal 状态、恢复报告。任何一次出现“committed event 丢失/重复/引用缺失”即 FAIL。

### 4.6 损坏恢复规则

| 损坏形态 | 判定 | 恢复动作 |
|---|---|---|
| 最后一行无换行/JSON 不完整 | torn tail | 按 §4.6.1 的 canonical log 切换协议恢复；原始文件字节保留；重建 projection；生成报告 |
| 最后一行有换行但 checksum 错 | corruption（不是 torn tail） | 只读恢复态；不自动截断 |
| 中间行 JSON 坏/checksum 错/hash chain 断 | corruption | 只读恢复态；不修改原文件 |
| sequence gap | corruption | 只读恢复态 |
| 重复 event id 相同 payload | 幂等 | 忽略重复；记录 |
| 重复 event id 不同 payload | corruption | 只读恢复态 |
| `current.json`/`manifest.json` 坏 | projection 可重建 | 从 events 重建 |
| `indexes/*` 坏 | derived 可重建 | 重建；索引失败显式降级 |
| `vault.json` 丢失/坏 | identity 不可猜 | 只读恢复态；要求用户选择/恢复 |
| 未知 schema version | 新版本数据 | 旧 Core 拒绝写入；只读/提示升级 |

**硬规则**：任何自动修复都写新恢复报告，不修改原始坏文件；不得自动“清空并重新初始化”。

### 4.6.1 Torn-tail canonical log 恢复切换协议（必测）

**触发**：仅允许最后一行“没有结尾换行且 JSON 不完整”作为 torn tail。最后一行有换行但 checksum/hash 错、中间行损坏、sequence gap、重复 event id 不同 payload，一律只读恢复态，**不执行**本切换。

**目标**：保留原始坏文件的字节；生成仅含最后一个完整行之前内容的新 `events.jsonl`；用可恢复的 activation marker + atomic replace + `F_FULLFSYNC` + 父目录 `fsync` 激活；任何切换边界崩溃后都能判定“旧文件仍有效”或“前缀已激活”，不产生半切换。

**目录与命名**：

```text
decisions/<decision-id>/
  events.jsonl                                  # canonical，当前有效日志
  recovery/<recovery-id>/
    events.original.jsonl                       # 原始坏文件字节副本（只读，永不修改）
    events.prefix.jsonl                         # 仅完整行前缀（已校验）
    activation.json                             # 原子写的切换状态
    recovery-report.json                        # 偏移/行数/hash/原因/结果
```

**切换步骤**（每一步返回后都要落盘，不允许“先 rename 再补 fsync”）：

| 步骤 | 动作 | 持久化要求 | 失败处理 |
|---|---|---|---|
| R0 | 冻结 Vault：获取 recovery lock；拒绝新 mutation；以只读方式读取原文件 | 记录原文件 `size`/SHA-256/最后完整行 offset/行数 | 拿不到锁/读失败 → 只读，不切换 |
| R1 | 复制原文件 → `events.original.jsonl`（字节复制，不改原文件） | 文件 `F_FULLFSYNC`；`fsync` recovery 父目录；复核 SHA-256 == 原文件 | 空间不足/校验失败 → 删除临时副本，保持只读 |
| R2 | 从 offset 0 到最后一个完整行末尾复制 → `events.prefix.tmp` | 文件 `F_FULLFSYNC`；逐行 JSON/Schema/sequence/hash-chain 校验；计算 prefix SHA/最后 seq/hash | 任一校验失败 → 不 rename，保持只读 |
| R3 | `events.prefix.tmp` → `events.prefix.jsonl` | rename 后 `fsync` recovery 父目录 | 失败 → 清理 tmp，保持只读 |
| R4 | 写 `activation.json`（`state: PREPARED`，含 original/prefix SHA、offset、last seq/hash、tool version） | temp + `F_FULLFSYNC` + rename + `fsync` recovery 父目录 | marker 写失败 → 不切换，保持只读 |
| R5 | 保留 `recovery/<id>/events.prefix.jsonl` 作为重试源；在 `decisions/<id>/events.activate.tmp` 建 hardlink，或复制后 `F_FULLFSYNC`；再 `os.replace(events.activate.tmp, events.jsonl)` | `os.replace` 后 `fsync` decision 父目录；写 `activation.json`（`state: REPLACED`）并 `F_FULLFSYNC` | 崩溃见下方恢复规则；prefix 保留到 DONE；不得手动删原文件 |
| R6 | 写 `activation.json`（`state: ACTIVATED`）并 `F_FULLFSYNC`；重建 projection/index；写 `state: DONE` | 每步 temp+fsync+rename+父目录 fsync；projection 原子 replace | projection 失败 → 保持 ACTIVATED，下次重建，不重新切换 |

`activation.json` 至少包含：

```json
{
  "schema_version": 1,
  "recovery_id": "uuid",
  "decision_id": "uuid",
  "state": "PREPARED | REPLACED | ACTIVATED | DONE",
  "original_sha256": "hex",
  "original_size": 123,
  "prefix_sha256": "hex",
  "prefix_last_sequence": 42,
  "prefix_last_event_sha256": "hex",
  "torn_offset": 123,
  "torn_bytes": 45,
  "tool_version": "...",
  "created_at": "...",
  "updated_at": "..."
}
```

**崩溃恢复判定**（启动时先读 marker + 文件 hash，不凭文件名猜）：

| 观察 | 判定 | 动作 |
|---|---|---|
| marker 不存在；canonical hash == original | 未开始切换 | 清理 recovery 临时文件；只读或重试恢复 |
| marker `PREPARED`；canonical hash == original；prefix 校验通过 | 尚未替换 | 可重试 R5；或保持只读 |
| marker `PREPARED`/`REPLACED`；canonical hash == prefix | 替换已落盘 | `fsync` 父目录，推进 `ACTIVATED`，重建 projection |
| marker `REPLACED`；canonical hash == original（rename 未持久化） | 替换未生效 | prefix 校验通过则重试 R5；否则保留原文件只读 |
| canonical 缺失；original/prefix 均存在 | 切换中间态 | prefix 校验通过则完成 R5；否则从 original 恢复 canonical 并只读 |
| canonical 与 prefix 均不是已知 hash | 不可判定 | **不覆盖**；只读、报告 incident、要求人工恢复 |
| marker `ACTIVATED`/`DONE`；canonical hash == prefix | 已激活 | 重建/校验 projection；保留 original |
| marker 自身损坏（torn） | 不可判定 | 用文件 hash 推导；无法推导则只读，不覆盖 |

**不可违反的规则**：

- `events.original.jsonl` 必须字节等于切换前的 canonical；切换完成后仍保留，不得自动删除；清理只能由显式保留策略/用户操作执行。
- 只有前缀完整行可以进入新 `events.jsonl`；不得把 torn bytes 补成一条 event，不得“修正”最后一行。
- 新 canonical 的 `sequence` 必须连续且最后 hash 与 marker 一致；否则不激活。
- `events.prefix.jsonl` 在 `state: DONE` 前必须保留，作为 replace 未持久化时的重试源；不得在 R5 后立即删除。
- 任何切换失败都保留当前 canonical（旧文件）或已校验前缀，不能出现两个都不可读。
- projection 重建失败不重新切换；保持 ACTIVATED，下次重建。

**恢复切换故障矩阵（D-R，全部 `REQUIRED`）**：

| ID | 注入点 | 期望 canonical 状态 | 关键断言 |
|---|---|---|---|
| D-R01 | R0 冻结后、R1 复制前 | original | 原文件 hash/size 不变；无 prefix/marker 半成品 |
| D-R02 | R1 复制中崩溃 | original | original 副本不完整但 canonical 不变；清理临时副本；仍只读 |
| D-R03 | R1 复制完成/未 fsync | original | canonical 不变；副本不可信；不进入 R2 |
| D-R04 | R1 fsync 后、R2 前 | original | 副本 hash == original；可重试或保持只读 |
| D-R05 | R2 prefix 写一半 | original | prefix 临时文件存在；canonical 不变；清理/重试 |
| D-R06 | R2 prefix fsync 后、校验前 | original | 不 rename；canonical 不变；校验失败则只读 |
| D-R07 | R2 校验通过、R3 rename 前 | original | prefix 临时完整；canonical 不变；可重试 |
| D-R08 | R3 rename 后、父目录 fsync 前 | original（canonical 不变） | prefix 文件可能未持久化；canonical 不激活；恢复后仍可读 original |
| D-R09 | R4 marker PREPARED 写一半 | original | marker 不可信；canonical 不变；不替换 |
| D-R10 | R4 marker rename 后、父目录 fsync 前 | original | 由文件 hash 判定；不得盲信 marker |
| D-R11 | R5 `os.replace` 后、父目录 fsync 前 | prefix（恢复后收敛） | crash 瞬间可能停在旧文件或前缀文件；恢复必须用 hash 判定并收敛到完整 prefix；若 prefix 不可校验则恢复原文件只读；不得混合字节 |
| D-R12 | R5 父目录 fsync 后、REPLACED marker 前 | prefix | 推进 REPLACED/ACTIVATED；original 保留 |
| D-R13 | R6 ACTIVATED 后、projection 重建前 | prefix | event 不丢；projection 可重建；切换不重复 |
| D-R14 | projection 重建中断 | prefix | event 不丢；projection 原子 replace；重试幂等 |

**D-R 证据**：每个 case 至少 3 次，记录 `recovery-switch/<case>/` 下 original/prefix/canonical 的 SHA-256、字节大小、最后完整行 offset、event 数、sequence/hash chain、marker 历史、projection 重建结果、原始文件只读校验；汇总 `recovery-switch.json`。任何 case 出现“canonical 既不是完整 original 也不是完整 prefix”“original 被修改/丢失”“committed event 丢失或重复”即 FAIL。

### 4.7 运行中一致性备份

`neral backup <path>` 在 Core 运行时必须走 Core，不允许 CLI 并发扫描 Vault：

```text
CLI ── control socket ──► Core
                          1. accepting_mutations = false
                          2. 等待当前 mutation 到 commit point / 超时
                          3. 记录 per-decision max sequence + chain hash
                          4. snapshot（APFS clone 优先，同父目录 sibling）
                          5. 生成 manifest（vault id/schema/seq/hash/文件 checksum）
                          6. accepting_mutations = true
                          7. 返回 snapshot path + manifest hash
```

- 默认目标：`../Neral Snapshots/<vault-id>-<UTC timestamp>/`；用户指定路径不得在 Vault 内。
- 快照优先 `cp -c`（APFS clone）；不支持时 `copyfile`；必须验证目标与 Vault 同 volume。
- manifest 至少包含：`manifest_version`、`vault_id`、`schema_version`、`app_version`、`protocol_version`、`created_at`、`consistency: "barrier"`、每个 decision 的 `max_sequence`/`chain_hash`、文件清单（相对路径/size/sha256）、排除项、snapshot 路径。
- 备份期间不得接受新 mutation；若超时，返回 `backup.drain_timeout`，不生成“看似一致”的快照。
- 备份完成后做只读校验：manifest 中每个文件存在且 hash 匹配；任一失败 → FAIL，不删除现场。

### 4.8 Restore 协议（Phase 0 冻结，MVP 不提供命令）

Phase 0 不实现 `neral restore` 命令，但必须冻结并测试协议：

1. Core 停止；确认没有 writer。
2. 对当前 Vault 做 pre-restore snapshot（sibling）。
3. 验证备份：`vault_id`、`schema_version`、每条 event chain、blob/attachment checksum、manifest。
4. 在同一父目录 staging 解包/复制；再次验证。
5. rename dance：`current` → `pre-restore` 保留；`staging` → `Vault`；`fsync` 父目录；写 activation marker。
6. 任一步失败：保留当前 Vault，不原地覆盖；staging 保留供诊断。
7. 中断恢复：根据 activation marker 选择旧 Vault 或已验证新 Vault；不得出现半切换。

PoC 用合成 Vault 测试成功/失败/中断三条路径；证据记录切换前后 vault id、max seq、root hash。

### 4.9 Provider 重复费用边界

这是 Vault PoC 与产品诚实性的交叉点：

- 使用 fake provider（计数调用次数、可配置延迟/失败）跑：`PREPARE → provider call → result blob fsync/rename → receipt journal（记录 provider request id + blob hash）→ event commit`。receipt 前必须确保 blob 已完成最终路径 + 父目录 fsync，否则窗口 2 无法恢复。
- 测试两个窗口：
  1. provider 返回后、receipt 落盘前崩溃：provider 调用 1 次，event 0；无法证明结果存在 → 必须向用户披露“可能已产生费用且结果未保存”，不得自动静默重试。
  2. receipt 落盘后、event commit 前崩溃：provider 调用 1 次，恢复后可从 receipt/blob 完成 commit，**不再次调用 provider**；event 1。
- 对支持 idempotency key 的 provider，发送稳定 key；不支持（如 Ollama）时明确记录“at-most-once 不保证”。
- 自动重试只能使用同一 idempotency key；UI 显示重试可能再次计费。
- 证据：`provider-calls.json`、`events.jsonl` 计数、恢复报告、UI 文案截图。

### 4.10 PoC D 通过证据

目录：`docs/evidence/phase0/D-vault/<run-id>/`

| 证据 | 内容 |
|---|---|
| `manifest.json` | run id、candidate SHA、macOS/arch、命令、check 列表、verdict |
| `fault-matrix.json` | D-F01..D-F22 每个 case 的注入点/次数/期望/观察/结果 |
| `recovery-switch/` / `recovery-switch.json` | D-R01..D-R14 每个切换边界的 original/prefix/canonical hash、marker 历史、event 数、判定 |
| `vault-hashes-before.txt` / `vault-hashes-after.txt` | 恢复前后全文件 SHA-256 |
| `recovery-reports/` | 每次恢复的隔离/重建报告；original 只读校验 |
| `backup-manifests/` | 备份 manifest + 校验结果 |
| `provider-calls.json` | fake provider 调用计数与窗口 |
| `event-counts.json` | 每个 case 的 event 数/重复数/序列 |
| `logs/` | 原始 stdout/stderr（无 Key/正文） |
| `README.md` | 复现命令与结论 |

PASS 门槛：

- D-F01..D-F22 与 D-R01..D-R14 的 `REQUIRED` 全部执行且 `PASS`；任何 `FAIL/BLOCKED/NOT_RUN` 不允许。
- 所有 case：committed event 零丢失、零重复、零引用缺失；hash chain 全部有效。
- 每个 D-R case：`events.original.jsonl` 与切换前 canonical 字节/hash 相同；canonical 最终要么是完整 original（只读）要么是完整 prefix；activation marker 与文件 hash 一致；不存在半行/混合字节。
- 所有 ENOSPC/detach/外部修改 case：原 Vault 不被破坏；错误可读；重启后可恢复。
- 备份在写入压力下：manifest 的 max sequence 与快照内容一致；恢复校验通过。
- provider 窗口证据与披露文案齐全；不允许“自动重试掩盖重复费用”。

停止条件：出现不可解释的 committed event 丢失/重复；fsync/rename 语义无法在 APFS 上稳定实现；备份无法在合理时间内取得一致性。

---

## 5. PoC E — Core/runtime 生命周期

### 5.1 目标

证明：

- 只有一个长期运行的 Core；
- `status/doctor/backup/export/logs/reset-session` 是短寿命控制进程，不构成第二个 runtime；
- 双 `start`、陈旧 descriptor/lock 回收、Vault lease 正确；
- SIGINT/SIGTERM 能 drain mutation、checkpoint、超时退出；
- 运行中 backup/export 走一致性屏障；
- 浏览器关闭不停止 Core；session reset 生效。

### 5.2 Runtime descriptor 与控制通道

```text
~/Library/Application Support/Neral Local/runtime/   0700
  instance.json                                      0600
  control.sock                                       0600
  runtime.lock                                       0600
  vault.lock                                         0600
```

`instance.json` 字段：

```json
{
  "pid": 12345,
  "port": 54321,
  "instance_id": "random-128-bit",
  "started_at": "2026-11-20T00:00:00Z",
  "protocol_version": 1,
  "vault_id": "uuid",
  "executable_path": "/opt/homebrew/Cellar/neral-local/.../neral",
  "executable_sha256": "hex",
  "app_version": "0.1.0",
  "control_socket": "/Users/.../control.sock"
}
```

- 写入：temp → `F_FULLFSYNC` → rename → fsync 父目录；退出时删除；崩溃后可能残留。
- 读取后必须验证：PID 存活、`ps -p <pid> -o comm=` 与 executable path 匹配、`executable_sha256` 匹配、control socket handshake 返回相同 `instance_id`/`protocol_version`/`vault_id`。
- **不能只信 PID 文件**；PID 复用/可执行文件替换/伪造 descriptor 必须被拒绝。
- 控制协议：JSON Lines over Unix socket；请求 `{cmd, request_id, args?}`；响应 `{ok, request_id, data|error}`；超时 5s；socket `0600`；不监听 TCP。
- 允许命令：`status`、`doctor`、`backup`、`export`、`reset-session`、`bootstrap.create`（仅用于第二个 `start` 打开已有 Core 页面）。**不允许** `shutdown`（MVP 由 SIGINT 停止）。

### 5.3 §3.4 MVP CLI 权威命令合同

| 命令 | 目的 | 输入 | 主要副作用 | 成功输出 | 失败/退出码 |
|---|---|---|---|---|---|
| `neral init` | 创建/初始化 Vault、instance secret、provider 配置、Keychain 条目 | `--vault <path>`（可选，默认建议 `~/Documents/Neral`）、`--provider` | 创建目录 `0700`/文件 `0600`；写 `vault.json`；Keychain 条目；不启动 Core | Vault 路径、vault id、下一步提示 | 2 用法；3 已初始化；5 Vault/FS 错误；7 权限 |
| `neral start` | 启动唯一 Core，打开浏览器 | `--vault`（可选）、`--no-open`（测试）、`--port`（仅测试） | 获取 runtime/vault lock；写 descriptor；生成 nonce；通过 LaunchServices helper（URL 经 stdin/内存传入，不经 argv）打开浏览器；前台运行 | 终端显示 Vault、provider、port、日志、停止方法 | 0（已运行并已打开现有实例页面）；4 冲突/无法打开；5 Vault 错误；8 版本/协议不匹配 |
| `neral status` | 查询运行状态 | `--json` | 只读；可能 handshake | 运行中/已停止、vault、port、provider、版本 | 0；3 未初始化 |
| `neral doctor` | 自检 | `--json`、`--vault` | 只读（不修）；检查 FS/权限/磁盘/Vault 完整性/provider/Keychain/端口/静态资产 hash | 检查项 + PASS/FAIL | 0 全过；5/6/7/8 对应失败 |
| `neral backup <path>` | 生成一致性快照 | 目标路径（可选；默认 sibling） | Core 运行时走屏障；停止时只读快照；写 manifest | snapshot 路径 + manifest hash | 5 Vault/备份错误（含 `backup.drain_timeout`）；6 provider 不涉及 |
| `neral export <path>` | 可读 Markdown/JSON 导出 | 目标路径、`--include-attachments` | Core 运行时走屏障；停止时只读 | 导出路径 + 文件数 | 5；7 |
| `neral logs` | 查看日志 | `--follow`、`--lines N` | 只读 | 日志行（redacted） | 0；5 无日志 |
| `neral reset-session` | 撤销所有浏览器会话 | 无 | Core 运行时清空 session store/轮换 CSRF；停止时报告“已无会话”（仍返回成功） | 撤销数量/时间 | 0（未运行也成功）；9 内部错误 |

退出码统一：`0` 成功；`2` 用法；`3` 未初始化；`4` 已运行/冲突；`5` Vault/FS；`6` provider；`7` 权限/安全；`8` 版本/协议；`9` 内部错误。`--json` 时输出 `{ok, code, message, data?}`，错误不包含 Key/Vault 正文。

**MVP 不提供**：`stop`、`upgrade`、`restore`、`reindex`、`config model`、`start --daemon`。`Ctrl+C` 是停止方式；Homebrew 升级见 PoC B。

### 5.4 单实例与陈旧回收

`neral start` 顺序：

1. 解析 `--vault`；加载 config；检查版本。
2. 尝试 `runtime.lock`（`flock LOCK_EX|LOCK_NB`）。
3. 若拿不到：读 `instance.json` → 验证 PID/executable/handshake。
   - 验证通过：通过 control socket `bootstrap.create` 获取新 nonce；打开已有页面；退出 `0`（不启动第二个 Core）。
   - 验证失败：仅当 PID 死亡 + executable 不匹配 + handshake 失败 + Vault lease 无效时，隔离 descriptor/lock 到 `runtime/stale/<timestamp>/`，重试。
4. 拿不到 `vault.lock`：说明另一个 Core 写同一 Vault；若其 descriptor 有效，打开其页面并退出 `0`；否则 `4`，不抢锁。
5. 获取 `vault.lock`；启动 uvicorn 绑定 `127.0.0.1:0`；写 descriptor；生成 nonce；打开浏览器。
6. 注册 SIGINT/SIGTERM。

**禁止**：第二个 `start` 直接删除锁/descriptor；必须先证明旧实例死亡。任何“自动清理”都必须留下 stale 记录。

### 5.5 信号、drain、checkpoint

| 信号 | 行为 |
|---|---|
| 第一次 SIGINT/SIGTERM | `accepting_mutations=false`；拒绝新 mutation（503/`shutting_down`）；等待 in-flight commit 到安全点，最多 10s；写 recovery state；关闭 server；移除 descriptor；释放锁；退出 0/130 |
| 第二次 SIGINT/SIGTERM | 立即退出；已写 intent 由下次启动恢复；不得在信号处理里做长 IO |
| SIGKILL | 无法处理；下次启动扫描 intent/journal，按 D 规则恢复 |
| 浏览器关闭 | 不影响 Core；后台任务继续；session 按 TTL/Core 退出失效 |
| Core 崩溃 | 下次 `start` 先恢复 Vault（D 规则）再服务；恢复完成前不打开浏览器 |

drain 证据：mutation 计数器、in-flight 请求列表、checkpoint 文件、退出前后 event 数、恢复报告。

### 5.6 运行中 backup/export 屏障

- CLI 只通过 control socket 发起；Core 内部用同一 mutation gate。
- `backup` 与 `export` 互斥（同一 barrier），避免两个快照交错。
- 屏障期间 API 返回 `503 backup_in_progress`（或排队，但需有界）；前端显示“正在备份”，不伪造成功。
- 证据：barrier 开始/结束时间、被拒绝的 mutation 数、manifest max seq、快照 hash。

### 5.7 生命周期必测场景

| ID | 场景 | 期望 |
|---|---|---|
| E-01 | descriptor 权限 | 目录 `0700`、文件 `0600`；其他用户不可读 |
| E-02 | PID 已死 | 不打开页面；回收 stale；启动新 Core |
| E-03 | PID 被复用 | executable/handshake 不匹配 → 拒绝；不误杀 |
| E-04 | executable 被替换 | sha256 不匹配 → 拒绝；提示重装 |
| E-05 | protocol 版本不匹配 | 退出 8；不连接 |
| E-06 | 陈旧 lock 回收 | 仅在 PID/identity/handshake/vault lease 全失效后 |
| E-07 | 双 `start` 同 Vault | 第二个退出 0，打开同一页面；只有一个 Core |
| E-08 | 双 `start` 不同 Vault | 第二个退出 4；不抢锁 |
| E-09 | Vault lock 被占 | 退出 4；不写 |
| E-10 | SIGINT 空闲 | ≤5s 退出；descriptor 清理 |
| E-11 | SIGINT 进行中 mutation | 等 commit ≤10s；无半条 event |
| E-12 | SIGTERM | 同 SIGINT |
| E-13 | 双 SIGINT | 第二次立即退出；下次恢复 |
| E-14 | SIGKILL | 下次启动恢复；无 committed 丢失 |
| E-15 | 重启恢复任务 | 任务 checkpoint 恢复；不重复 event |
| E-16 | backup 屏障 | 新 mutation 被拒/排队；快照一致 |
| E-17 | export 屏障 | 导出内容与 seq 一致 |
| E-18 | 浏览器关闭 | Core 存活；任务完成；重开可继续 |
| E-19 | `reset-session` | 旧 cookie 401；新 bootstrap 可登录 |
| E-20 | Core 重启后 session | 全部失效 |
| E-21 | 日志 redaction | 无 Key/正文/Vault 路径 |
| E-22 | 端口冲突 | 自动换随机端口；不监听 LAN |
| E-23 | 无第二常驻进程 | `status/backup/export` 退出后无新 Core |
| E-24 | control socket 权限 | `0600`；其他用户不可连接 |

### 5.8 PoC E 通过证据

- `lifecycle-trace.jsonl`：每个状态转换（starting/locked/listening/bootstrap/open/draining/stopped/recovered）。
- `process-fixtures/`：PID 复用、可执行文件替换、伪造 descriptor、锁占用。
- `termination-report.json`：信号、时间、in-flight、checkpoint、恢复结果。
- `backup-consistency.json`：barrier 时间、manifest max seq、快照 hash。
- `single-instance.json`：双 start 的 PID/端口/页面证据。
- `session-reset.json`：reset 前后 401/200。

PASS 门槛：E-01..E-24 全 PASS；双 `start` 始终只有一个长期 Core；任何 SIGINT/SIGTERM 后无 committed event 丢失；backup 在写入压力下 manifest 一致；无第二常驻进程。

---

## 6. PoC A — Static Local Web + Python 同源服务

### 6.1 目标

证明：

1. 选定的 Decision 旅程可以在 Vite 静态 SPA 中用**真实 PCOS 组件**完成；
2. Python Core 同源提供 `index.html`、hashed assets、深链 fallback、API、SSE；
3. `/api/*` 不被 SPA fallback 吞掉；缓存头正确；
4. 运行时无 Node；干净 arm64 Mac（无 Node/Python 预装）可运行（与 B 的 thin harness 联合验证）；
5. 每个 Cloud dependency 有 replace/remove 结论。

### 6.2 Vite vs Next static export 对照实验（2 天，先做）

在 PoC 分支上对 `apps/pcos-web` 做 `output: "export"` 对照，不合并：

| 维度 | Vite SPA（默认） | Next static export（对照） |
|---|---|---|
| 服务端 `redirect()`（`app/page.tsx:16`） | 由本地路由器处理 | 静态导出不支持运行时 redirect；需改页面 |
| `workspace/[threadId]` 动态路由 | SPA fallback 任意 ID | 需 `generateStaticParams`；运行时创建的 ID 无法预生成 |
| `[locale]` 动态段 | 不需要 | 需预生成或移除 |
| Auth/Supabase 根布局 | 替换为 Local provider | 需删/改 server component |
| Deep link 刷新 | index.html fallback | 每路由一个 HTML；未知 ID 404 |
| `/api/*` fallback | 显式路由，不吞 | 静态服务器需额外规则 |
| 构建产物 | 单 index + hashed assets | 多 HTML；仍需静态服务器 |
| 对 Cloud 源码改动 | 0（alias/副本） | 高（redirect/server component/dynamic routes） |

实验要求：

- 记录 `next build` 的实际错误/警告、生成 HTML 数、深链行为、对 Cloud 文件的 diff 行数。
- 若 Next export 需要改 >10 个 Cloud 文件或删服务端 redirect，判定“不适合作默认”，Vite 继续。
- 即使 Next export 意外通过，也必须证明它不会把 Cloud composition 的 Auth/redirect 语义带进 Local；否则仍选 Vite。

**结论写入 `ADR-001-local-web-build.md`，附实际命令/输出，不只写观点。**

### 6.2.1 Vite major 冻结（不预设过时版本）

计划不在开工前写死 “Vite 5”；PoC 开工时重新选择仍受支持、与目标 Node 版本兼容的 major：

| 选型维度 | 要求 | 证据 |
|---|---|---|
| 支持窗口 | PoC 开工时未 EOL；官方文档仍列为主版本 | Vite 官方文档/发布说明（记录访问日期） |
| Node 兼容 | 与 CI/构建机目标 Node（当前仓库 Node 24）兼容 | `engines`/官方兼容表 + CI 实测 |
| React 19 | 与 `@vitejs/plugin-react` 及 React 19 兼容 | 锁文件 + 构建/E2E |
| 构建能力 | CSS Modules、multi-page、`build.manifest`、`modulePreload.polyfill=false`、无内联脚本 | `verify_dist.py` |
| 安全/维护 | 无已知未修复高危；仍在安全支持期 | 官方 advisory/发布说明 |
| 迁移成本 | 不与 Cloud 的 Next 构建耦合；Local 独立 lockfile | `package-lock.json` |

执行规则：

- 当前仓库 `node_modules` 里的 Vite 5.4.21 只是 Vitest 的传递依赖，**不能**作为默认版本；不得因为“已经装了”就继承一个可能过时的 major。
- 若最新 major 与目标 Node 不兼容，选择“仍受支持的最高兼容 major”；不使用 EOL major。
- 冻结方式：`package-lock.json` 精确版本 + `ADR-001-local-web-build.md` 记录 `vite` 版本、Node 版本、选择理由、已知限制、下次复核日期。
- 升级 major 必须重新跑 A checks（A-01..A-18 除 A-15 + A-15a..h）与视觉基线；不得在 PoC 中途无记录升/降级。

### 6.3 Local Web composition

```text
apps/web/
  index.html                 # 无内联脚本；引用 /src/main.tsx（dev）或 hashed JS（build）
  bootstrap.html             # nonce 交换页；外部 JS；no-store
  src/
    main.tsx                 # createRoot + Router
    App.tsx                  # LocalSessionProvider + LocalShell
    routes.tsx               # /, /pcos, /workspace/:threadId, /settings
    local-session.tsx        # session/CSRF context
    local-shell.tsx          # nav/brand/theme/vault status
    local-settings.tsx       # Vault/provider/backup/session
    local-api.ts             # same-origin request/requestBlob/PcosApiError
    i18n.tsx                 # catalog provider（替代 next-intl）
    shims/                   # 见 §2.3
  vite.config.ts             # aliases、define、build.manifest、CSS modules
```

路由合同：

| 路径 | 内容 | 刷新行为 |
|---|---|---|
| `/` | Home（欢迎 + 最近 Decision + 新建入口） | 200 index.html |
| `/pcos` | Home 别名（兼容旧链接） | 200 index.html |
| `/workspace/:threadId` | DecisionWorkspace（含 Outcome/Review） | 200 index.html；无效 ID 显示 not_found 页面，不是 404 HTML 空白 |
| `/settings` | Local Settings（Vault/provider/backup/session/about） | 200 index.html |
| `/bootstrap` | nonce 交换页 | 200 bootstrap.html；no-store |
| `/assets/*` | hashed JS/CSS/font | 200 immutable |
| `/api/*` | Local API | 见 §6.5；未匹配返回 JSON 404 |

不做的路由（Phase 0）：`/auth*`、`/account`、`/feedback`、`/admin*`、`/history`、`/about-me`、`/patterns`、`/legal`、`/privacy`、`/terms`。未知路径返回 Local 404 页面（静态 `404.html` 或 index 内的 NotFound 路由），不返回 API 数据。

### 6.3.1 next-intl shim 合同（必测）

shim 必须模拟 `DecisionWorkspace.tsx` 实际使用的 next-intl 子集，而不是只让编译通过。

**API 子集**：

| API | 合同 |
|---|---|
| `useTranslations(namespace?)` | 返回 `t`；`namespace` 省略表示全局 key 空间 |
| `t(key, values?)` | 解析 `namespace + "." + key`（无 namespace 时直接用 `key`）；返回字符串；`values` 做 `{name}` 插值 |
| `t.has(key)` | 返回 boolean；存在 true，缺失 false；**不抛异常、不产生 missing-key 日志** |
| `useLocale()` | 返回当前 `en｜zh-CN｜zh-TW`；切换后重渲染 |
| `NextIntlClientProvider` | 接收 `locale`/`messages`，向下提供 catalog；不发起网络请求 |

**解析与 fallback 规则**：

- namespace 语义必须与 next-intl 一致：`useTranslations("workspace")` + `t("contextCollapse")` → `workspace.contextCollapse`；全局 `useTranslations()` + `t("workspace.contextCollapse")` → 同一 key。**不允许** shim 自动去重 `workspace.workspace.*`；若调用方混用，测试必须失败并暴露。
- 缺 key：`t(key)` 返回**完整解析后的 key path**（例如 `workspace.unknownKey`），不抛异常；按 `locale + resolvedKey` 去重记录 `missing_translation_key`，不得写入用户正文/params。
- 缺参数：保留 `{name}` 字面量并记录 `missing_translation_param`；不得静默替换为空串。
- 多余参数：忽略；不报错。
- 插值只支持 `{name}` 简单替换；当前 catalog 未使用 ICU plural/select。若引入 ICU，shim 必须扩展，否则测试失败。
- key 路径查找必须拒绝 `__proto__`/`prototype`/`constructor` 等原型污染段；找不到按缺 key 处理。
- `t.has` 对动态 key（含模板字符串）同样有效；不区分 namespace/full key 混合的错误用法（错误用法应被测试捕获，而不是被 shim 猜测）。

**对照 `DecisionWorkspace.tsx` 的实际调用**（当前事实）：

- `useTranslations()`：全局 `t`；三个 `useTranslations("workspace")` 调用点；`useTranslations("common")`。
- 全部字面量 `t("...")` 调用由静态扫描计数（不预设固定数字）；`t.has` 用于 `workspace.element.${element}`、`workspace.sectionKind.${kind}`、`workspace.evolutionChange.${kind}` 等动态 key。
- 另有 `t("workspace.evolutionCount", { count })`、`t("workspace.answerAria", { question })` 等参数插值调用。

**A-15 是 derived aggregate（不单独计数）；以下 A-15a..A-15h 为 8 个独立 `REQUIRED` 检查**：

| ID | 测试 | 通过条件 |
|---|---|---|
| A-15a | 静态扫描 `DecisionWorkspace.tsx` 全部字面量 `t("...")`/`t.has("...")` | 每个 key 在三语 catalog 中可解析；无 namespace 混用 |
| A-15b | 动态模板枚举（phase/element/evolutionChange/sectionKind/evolutionValue/quotaExhausted 等） | 所有枚举值可解析；`t.has` 结果与 catalog 一致 |
| A-15c | 参数插值 | 每条带 `{param}` 的 message 在实际调用中提供全部参数；缺参数按规则记录 |
| A-15d | `t(key)` 缺 key fallback | 返回完整 key path；不抛异常；只记录一次；`t.has` 对同 key 返回 false 且不写 missing 日志 |
| A-15e | namespace 解析 | scoped `t("contextCollapse")` 与 global `t("workspace.contextCollapse")` 结果一致；无双重 prefix |
| A-15f | 三语 parity | en/zh-CN/zh-TW 递归 key 集合相等；每条消息 placeholder 集合相等；无 missing key |
| A-15g | 运行时捕获 | Playwright 核心旅程中 shim 记录所有 `t`/`t.has` 调用；0 个 missing key/param |
| A-15h | 不支持的 API | `t.rich`/`useFormatter`/`useMessages` 若被引入而 shim 未实现 → FAIL |

证据：`i18n-shim-report.json`（扫描到的 key 数、动态 key 枚举、missing 列表、三语 parity）、`i18n-runtime-capture.json`、`A-15*` 测试日志。

### 6.4 构建链

```text
[build machine: Node 24 + Python 3.12]
  npm ci
  vite build                         # apps/web/dist: index.html, bootstrap.html, assets/*, manifest.json
  python scripts/verify_dist.py      # index 无内联脚本、asset 引用存在、hash 长度、CSP 兼容
  copy apps/web/dist -> apps/core/resources/web/
  package (PyInstaller) -> neral-local-<ver>-arm64.tar.gz
[user machine: no Node, no Python]
  neral start -> Python Core reads apps/core/resources/web
```

- `vite build` 使用 `base: "/"`；assets 文件名包含 content hash；`manifest.json` 供 Core 校验。
- Vite 使用 multi-page input：`index.html` + `bootstrap.html`；两者都输出到 `dist`，bootstrap 不引用产品 SPA bundle（避免产品 JS 先于 nonce 交换执行）。
- `index.html`/`bootstrap.html` 不得包含内联 `<script>`；如需 CSP nonce，由 Core 注入或使用外部 JS。注意 Vite 的 modulepreload polyfill 可能注入内联脚本：PoC 需设置 `build.modulePreload.polyfill=false` 或为内联脚本计算 CSP hash，`verify_dist.py` 必须断言 0 个 inline script。
- CSS Modules 输出到 `assets/*.css`；`@web-ui/core/theme.css` 作为全局样式导入。
- **不注册 service worker，不生成 `sw.js`**；避免旧前端缓存与新版 Core/API 错配；`index.html` no-store 已覆盖首屏。
- Vite dev server 只用于开发，不进入发行物；发行物由 Python Core 同源服务。
- `process.env.NEXT_PUBLIC_*` 通过 Vite `define` 注入：`NEXT_PUBLIC_DEMO_MODE=false`、`NEXT_PUBLIC_PRODUCT_DISPLAY_NAME`、`NEXT_PUBLIC_API_URL` 不注入（Local 同源）。
- 构建机需要 Node/Python 是允许的；**发行物运行时不需要**。
- `dist` 只包含静态文件；不包含 source map（或单独归档，不默认发布）。

### 6.5 Python Core 静态服务合同

路由注册顺序（FastAPI/Starlette 按注册顺序匹配）：

1. `/api/local/health`、`/api/local/bootstrap`、`/api/local/session`、`/api/local/stream`（PoC-only SSE）
2. `/api/v1/*` 业务路由（PoC 子集）
3. `/api/*` catch-all → JSON 404（绝不 index.html）
4. `/assets/{path}` → `StaticFiles`（`follow_symlink=False`，禁止目录列表）
5. `/bootstrap` → `bootstrap.html`（no-store）
6. `/`、`/pcos`、`/workspace/{id}`、`/settings`、`/404` → `index.html`（no-store）
7. 其他 GET/HEAD → Local 404 页面（404 状态码），不返回 index 作为 200
8. 非 GET/HEAD 的未知路径 → 405/404 JSON

缓存/头部合同：

| 响应 | Cache-Control | 其他 |
|---|---|---|
| `/`、`/pcos`、`/workspace/*`、`/settings`、`/bootstrap` | `no-store` | `Content-Type: text/html; charset=utf-8` |
| `/assets/<hash>.*` | `public, max-age=31536000, immutable` | `ETag` 可加；`X-Content-Type-Options: nosniff` |
| `/api/*` | `no-store` | `Content-Type: application/json` |
| SSE `/api/local/stream` | `no-store` | `text/event-stream`、`X-Accel-Buffering: no`、不缓冲 |
| 404 | `no-store` | HTML/JSON 按 Accept |

安全头（所有响应）：

```text
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:;
  connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none';
  form-action 'self'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
```

- `style-src 'self'`：当前组件只有 2 处 inline style（`style={{...}}`）；PoC 优先在 extraction 时改为 CSS class；若不能，必须记录 `style-src 'unsafe-inline'` 例外并说明原因。
- 默认**不启用 CORS**；不返回 `Access-Control-Allow-*`；`OPTIONS` 不进业务路由。
- 静态路径必须拒绝 `..`、encoded slash/backslash、绝对路径、symlink escape。
- 压缩：构建期生成 `.br`/`.gz`；Core 按 `Accept-Encoding` 返回；必须正确设置 `Content-Encoding`/`Vary`。
- 范围请求（Range）可后续；PoC 不要求。

SSE：

- `GET /api/local/stream` 仅用于 PoC 验证流式响应；返回 3 个事件后关闭。
- 必须经过 session + Origin/Host 校验；`EventSource` 不发送自定义 CSRF header，因此只允许 GET、只读、无 mutation。
- 证据：`curl -N` 原始流、浏览器 EventSource 截图、hostile origin 被拒。

### 6.6 Local API 子集与夹具

PoC A 的 API 是**合同忠实的脚本化夹具**，不是完整 Local domain：

| 端点 | 用途 | 数据 |
|---|---|---|
| `POST /api/local/bootstrap` | nonce 交换 | session + CSRF |
| `GET /api/local/session` | 读取 session/CSRF/vault 名称 | 内存 |
| `GET /api/v1/decision-threads` | 列表 | 夹具 |
| `POST /api/v1/decision-threads` | 创建草稿 | 夹具 |
| `GET /api/v1/decision-threads/{id}` | 详情 | 夹具 |
| `GET /api/v1/decision-threads/{id}/resume` | 恢复状态 | 夹具 |
| `PATCH .../{id}/draft` | 草稿 | 夹具 |
| `POST .../{id}/submit` | 提交 | 夹具 |
| `POST .../{id}/analysis/run` | 分析（scripted，无 LLM） | 夹具 |
| `POST .../{id}/decision` | 记录决定 | 夹具 |
| `POST .../{id}/outcome` | 记录 outcome | 夹具 |
| `POST .../{id}/outcome/review` | 复盘（scripted） | 夹具 |
| `GET /api/v1/patterns/about-me/list` | Home cognition（空视图） | `{understandings:[],inactive:[],tentative:[],excluded:[]}` |
| 其他 | JSON 404 | `{error:{code:"not_found",...}}` |

- 夹具响应必须通过 `types.ts` 的 TypeScript 合同测试（`tsc`/`tsd` 或 JSON Schema）；不得用 `any` 绕过。
- 夹具状态机要覆盖所选旅程的每个 UI 状态：draft → submitted/analysis_ready → decided → outcome_recorded → review_ready；以及 `not_found`/`analysis_failed`/`need_information` 至少各 1 个。
- 夹具不包含真实用户文本；使用合成场景（可复用 `tests/fixtures/sandbox_scenarios/s1_test_scenarios.json` 的合成内容，但不能把 Demo 运行时代码打进 bundle）。
- 所有 mutation 返回 `request_id`；错误 envelope 与 Cloud 合同一致（`error.code/message/retryable`）。

### 6.7 核心旅程 E2E

选定旅程（PoC A 唯一必测主旅程）：

```text
Home
  → 新建 Decision（输入合成问题）
  → 提交
  → 分析（scripted）
  → 记录决定
  → 记录 Outcome
  → 复盘（scripted）
  → 刷新 /workspace/<id>（Outcome 仍在）
  → /settings（Vault/provider 状态）
```

必测断言：

- 页面标题/主要 role/关键 CTA 与现有产品一致；
- 无 console error / 未捕获异常 / React hydration 警告（Vite 无 hydration，但不得有运行时错误）；
- 刷新深链后数据来自 Local API，不是内存残留；
- 浏览器后退/前进可用；
- 390×844 与 1440×900 两种 viewport；
- light/dark/system 三种主题；
- en / zh-CN / zh-TW 切换，catalog 无 missing key；
- 网络断开时显示 degraded/error，不白屏；
- 不出现账号、Billing、Quota、Admin、Feedback、Sentry/PostHog 文案或网络请求。

### 6.8 复用与视觉证据

| 证据 | 方法 |
|---|---|
| `extraction-manifest.json` | 每个复用文件记录源路径、源 SHA、目标 SHA、改动类型；`SHARE` 必须 hash 相同 |
| `component-inventory.csv` | 逐组件 verdict、LOC、依赖、PoC 结果 |
| `import-scan.json` | 构建后 bundle/源码中不应出现 `next/*`（shim 除外）、Supabase、Sentry、PostHog、Billing |
| `visual-baseline/` | 对 Home、Workspace(analysis)、Workspace(outcome)、Settings 各 2 个 viewport 截图 |
| `visual-diff/` | 与 Cloud 基线（同一组件/同一数据，Cloud 侧用受控截图流程）比较；像素差 ≤0.5%（或经设计签认的差异说明） |
| `e2e-report/` | Playwright HTML/JSON + trace + 截图 |
| `no-node-runtime.json` | 运行时进程树/监听端口；`pgrep -fl node` 为空 |

视觉基线流程（避免循环论证）：

1. 在 Cloud 侧用当前 `apps/pcos-web` + 受控夹具/合成数据截取 4 个屏幕，记录 commit/日期/浏览器/viewport。若 Cloud 侧无法在不接 DB 的情况下渲染同一数据，则使用当前产品已归档的验收截图/设计基线，并记录来源与限制；不得用 Local 自己的截图当基线。
2. Local 侧用同一合成数据、同一 viewport、同一浏览器截取。
3. 用 pixelmatch 生成 diff；差异必须能归因（字体渲染、滚动条、缺失 Cloud 元素），不能“看起来差不多”。
4. 设计/Owner 对差异签字；无法解释的差异 → FAIL。

### 6.9 干净 arm64 Mac（与 B 联合）

PoC A 结束前，用一个**thin PyInstaller harness**（未签名）在干净 Mac 上验证：

- 无用户安装的 Node/Python（`command -v node` 为空；系统/CLT Python 不被调用；PATH 净化）；
- `neral start` 能启动 Core、提供静态页面、打开浏览器；
- 核心旅程至少走到 analysis_ready（不需要完整 B 的签名/tap）；
- 无 Node 进程、无 DB/Redis 端口。

thin harness 通过本地复制/本地网络传输到干净 Mac，避免浏览器下载 quarantine 导致未签名二进制被 Gatekeeper 阻断；B 必须另外测试真实下载/quarantine 场景。A 的证据不能替代 B。

### 6.10 A 必测矩阵

| ID | 用例 | 期望 |
|---|---|---|
| A-01 | `vite build` | 成功；`dist` 含 index/bootstrap/assets/manifest |
| A-02 | index 无内联脚本 | 0 个 inline `<script>`；CSP 兼容 |
| A-03 | `/` | 200 HTML；no-store；引用 hashed assets |
| A-04 | `/pcos` | 200 HTML；no-store |
| A-05 | `/workspace/<id>` 直接刷新 | 200 HTML；SPA 加载后显示 thread |
| A-06 | `/settings` 直接刷新 | 200 HTML |
| A-07 | `/assets/<hash>.js` | 200；immutable；正确 MIME |
| A-08 | 错误 hash/不存在 asset | 404；不返回 index |
| A-09 | `/api/v1/unknown` | JSON 404；不是 HTML |
| A-10 | `/api/local/stream` | SSE 3 事件；hostile origin 拒绝 |
| A-11 | 未知非 API 路径 | 404 页面；不是 200 index |
| A-12 | 路径穿越 | 400/404；不读文件 |
| A-13 | 核心旅程 E2E | 全步骤通过；无 console error |
| A-14 | 深链刷新后 Outcome | 数据仍在；URL 可分享/刷新 |
| A-15a | 静态扫描 `DecisionWorkspace.tsx` 字面量 `t`/`t.has` | 每个 key 在三语 catalog 可解析；无 namespace 混用 |
| A-15b | 动态 key 枚举 | `phase`/`element`/`evolutionChange`/`sectionKind`/`evolutionValue`/`quotaExhausted` 等全部可解析 |
| A-15c | 参数插值 | 每条带 `{param}` 的 message 提供全部参数；缺参数按规则记录 |
| A-15d | 缺 key fallback 与 `t.has` | `t` 返回完整 key path；`t.has` 返回 false 且不写 missing 日志 |
| A-15e | namespace 解析 | scoped 与 global 解析一致；无双重 prefix |
| A-15f | 三语 parity | en/zh-CN/zh-TW key 集合与 placeholder 集合相等 |
| A-15g | 运行时捕获 | Playwright 旅程 0 missing key/param |
| A-15h | 不支持的 API | `t.rich`/`useFormatter` 未实现即 FAIL |
| A-16 | 两 viewport/主题 | 无溢出/遮挡；主题正确（仅可解释的细微视觉差异可 `WAIVED`） |
| A-17 | 无 Node 运行时 | 进程树无 Node；无 3000/5173 监听 |
| A-18 | 无 DB/Redis | 无 5432/6379 监听；无相关进程 |

A 分类：A-15 是 **derived aggregate，不单独计数**；A-15a..A-15h 为 **8 个独立 `REQUIRED`**。A total checks = `18 - 1 (A-15) + 8 (A-15a..h) = 25`；其中 A-16 为 `EXCEPTION_ELIGIBLE`，所以 A REQUIRED = `(18 - 1 - 1) + 8 = 24`。A-16 仅视觉差异可签认，不得用于核心旅程/安全/data。计数以唯一 ID 为准：§6.3.1 的 A-15a..h 明细与本节 A 矩阵是同一组检查，不重复计数。

### 6.11 PoC A 通过证据

| 证据 | 内容 |
|---|---|
| `vite-vs-next.md` | 对照实验命令、输出、Cloud diff 行数、结论 |
| `build.log` / `dist-manifest.json` | 构建命令、hash、asset 清单 |
| `route-matrix.json` | 每个路由的 status/Cache-Control/Content-Type/body 类型 |
| `api-fallback.json` | `/api/*` 未匹配 → JSON 404；不是 HTML |
| `sse.txt` | 原始 SSE 流 + hostile origin 拒绝 |
| `e2e/` | Playwright 报告/trace/截图 |
| `visual-diff/` | 基线/diff/签认 |
| `extraction-manifest.json` | 复用/适配/重写清单 |
| `clean-mac/` | 录屏、命令日志、进程/端口扫描 |
| `i18n-shim-report.json` / `i18n-runtime-capture.json` | A-15a..A-15h 的 key 解析、动态 key、缺 key/参数、三语 parity |

PASS 门槛：

- A REQUIRED **24 项**全 PASS（A-15 为 derived aggregate，不计数；A-15a..A-15h 八项独立 REQUIRED；A-16 仅视觉例外可签认；A-13/A-15a..h 不可豁免）；
- 4 个主路由深链刷新 200 且内容正确；`/api/*` 不返回 index；
- hashed assets immutable、HTML no-store；
- SSE 可用且 hostile origin 被拒；
- 核心旅程 E2E 全绿，无账号/商业面；
- 每个 Cloud dependency 有 replace/remove 结论；
- A-15a..A-15h 全 PASS；三语无 missing key；`DecisionWorkspace.tsx` 实际调用可解析；
- 干净 Mac 无用户安装 Node/Python 可运行（thin harness）；
- 视觉差异有基线/签认，不能只有“人工觉得像”。

停止条件：核心组件无法在不改语义的情况下复用；Vite 需要重写 DecisionWorkspace 主体；Python 静态服务无法稳定处理深链/API/SSE；干净 Mac 无法运行。

---

## 7. PoC C — localhost 安全

### 7.1 威胁模型

| 主体 | MVP 承诺 | PoC 验证 |
|---|---|---|
| 远程恶意网页 | 阻断通过 Local API 读取/写入 | hostile-origin suite、CORS/CSP、SameSite |
| 同一 LAN 其他主机 | Core 不监听 LAN，无法连接 | 监听地址/端口扫描；LAN IP 访问失败 |
| 其他 macOS 用户 | Vault/runtime `0700`、文件 `0600`，不可访问 | 权限测试；另一用户读取失败 |
| 同一 macOS 用户下的恶意进程 | **不在 MVP 防护承诺内**；可能直接读未加密 Vault | 明确披露；不作为 FAIL |
| 恶意浏览器扩展 | **不在 MVP 防护承诺内**；可读页面内容 | 明确披露；不声称可防 |
| root/已控制设备 | 不在应用层防护范围 | 明确披露 |

MVP 的安全承诺是：**远程网页、LAN 主机、其他 OS 用户不能经 Local API 或文件权限访问 Vault**。不是防病毒、不是同用户恶意软件隔离、不是扩展隔离。

### 7.2 Nonce bootstrap 流程

```text
CLI（Core 同进程）生成 nonce = 32 bytes CSPRNG（base64url）
  → 存 hash + instance_id + port + created_at + TTL(≤120s) + used=false
  → LaunchServices helper 打开 "http://<instance-id>.localhost:<port>/bootstrap#n=<nonce>"
    （URL 通过 stdin/进程内存传入；不得放在 argv/env；不得用 `open <URL>`）
浏览器加载 bootstrap.html（no-store，外部 JS）
  → 立即 history.replaceState(null, "", "/bootstrap")  // 清 fragment
  → POST /api/local/bootstrap（JSON: {nonce}）
  → 服务端 constant-time 比较 hash、TTL、单次消费、instance/port 绑定
  → 成功：创建 session（内存）、设置 cookie、返回 CSRF token
  → 销毁 nonce；bootstrap 端点对该 nonce 永久失效
  → 页面导航到 /pcos
```

硬规则：

- nonce **不得**出现在 query string、日志、Referer、错误消息、analytics、crash report；只在 URL fragment 中出现，页面在任何网络请求前清除。
- nonce 单次消费；失败/过期/重放都销毁；失败不泄漏“nonce 是否存在”。
- nonce 与 instance id/port 绑定；换端口/重启/换 instance 均失效。
- 服务端只存 nonce 的 SHA-256，不存明文。
- bootstrap POST 也校验 `Host`/`Origin`/`Sec-Fetch-Site`；`Content-Type: application/json`。
- bootstrap 端点有有界速率限制（例如每 instance 5 次/60s，超限 429），防止暴力/噪声；nonce 本身 256-bit，不依赖速率限制作为唯一防线。
- 浏览器启动必须使用 LaunchServices helper 或等价机制，把 URL 经 stdin/内存交给启动器；**nonce 不得出现在任何进程 argv/env**（`open <URL>`、`osascript -e 'open location ...'` 都会泄漏，直接 FAIL，不得签认）。PoC 需在打开瞬间扫描 `ps -eww`/进程 argv，0 命中。
- 若浏览器本身把 fragment 写进 crash artifact：必须改用临时浏览器 profile/本机 IPC 等不保留入口；**不允许**永久 token/query string，不允许把 C-08 签成例外。

### 7.3 Session 与 cookie

- session id：32 bytes CSPRNG；服务端内存 map；不落盘；Core 退出即失效。
- cookie：host-only（无 `Domain`）、`Path=/`、`HttpOnly`、`SameSite=Strict`；名称固定 `neral_session`（或 `__Host-neral_session`，按矩阵）。
- `Secure`/`__Host-` 矩阵：

| 浏览器 | `http://<instance>.localhost` + `Secure` | 结论 |
|---|---|---|
| Chrome/Edge | 通常接受 localhost 为 secure context | 可测 `__Host-` |
| Safari | 可能拒绝 http 上的 Secure cookie（已知差异） | 需要非 Secure host-only fallback |
| Firefox | 按版本测试 | 记录 |

- PoC 必须在 Chrome/Safari/Firefox 三个真实浏览器上记录“Set-Cookie 是否被接受、后续请求是否携带、重启后是否失效”。
- 若 Safari 不接受 `Secure`：使用 `neral_session`（非 Secure）host-only + SameSite=Strict + CSRF，并在安全报告中写明：loopback 无网络窃听面；同用户/扩展不在承诺内。**不得静默降级**。
- 不按 port 隔离：cookie 是 host-scoped，不是 port-scoped；`<instance>.localhost` 的 host-only cookie 会发给同 host 任意 port。PoC 必须测试跨端口行为，并说明为什么仍安全（随机 instance host、CSRF、Origin/port 精确匹配、同用户进程 out-of-scope）。
- session TTL：例如 12h 滑动/绝对上限；Core 重启全部失效；`neral reset-session` 清空。
- session fixation：不接受客户端提供的 session id；只接受服务端生成。

### 7.4 CSRF / Origin / Host

| 检查 | 规则 |
|---|---|
| Host | 精确等于 `<instance-id>.localhost:<port>`；拒绝 `127.0.0.1`、`localhost`、`evil.com`、端口不符、`X-Forwarded-Host` |
| Origin | 有 Origin 时必须精确等于 `http://<instance-id>.localhost:<port>`；拒绝 `null`/其他 origin |
| Sec-Fetch-Site | 存在时只允许 `same-origin`/`none`；`cross-site`/`same-site` 拒绝 |
| CSRF | 所有 `POST/PUT/PATCH/DELETE` 必须带 `X-Neral-CSRF`；与 session 绑定、constant-time 比较 |
| Content-Type | mutation 只接受 `application/json`；拒绝 `text/plain`、`application/x-www-form-urlencoded`、`multipart/form-data`（阻断 simple request） |
| CORS | 默认关闭；不返回 `Access-Control-Allow-Origin`；`OPTIONS` 不进入业务 |
| Method | 未允许方法 405；`TRACE` 禁用 |
| WebSocket | MVP 不提供；`Upgrade` 请求返回 426/403；不得静默升级 |
| SSE | GET 只读；必须 session + Origin/Host；hostile origin 不返回数据 |

- CSRF token 通过 `GET /api/local/session` 返回；页面启动时获取；不写入 URL/localStorage 长期存储（内存 context）。
- `POST /api/local/bootstrap` 是唯一豁免 CSRF 的 mutation：它由 nonce 绑定、单次消费、短 TTL 保护；交换成功后立即失效。豁免必须在代码/测试中显式标注，不能被其他路由复用。
- 双 tab：每个 tab 共享 cookie，但各自获取 CSRF；token 与 session 绑定，不一次性（可重复使用直到 session 失效），避免刷新即失效。
- `reset-session` 轮换 session + CSRF，旧 token 立即失效。

### 7.5 DNS rebinding / 跨端口 / WS/SSE

- DNS rebinding：攻击者域名解析到 127.0.0.1；浏览器发送 `Host: evil.test:port`；Core 精确 Host allowlist 拒绝（421）。
- 测试方法：Chromium `--host-resolver-rules="MAP evil.test 127.0.0.1"`，导航 `http://evil.test:<port>`；服务端返回 421/403；页面无数据。
- 跨端口：同一 `<instance>.localhost` 不同 port 的恶意服务；测试 cookie 是否被发送、是否能读 Core 响应、CSRF 是否缺失；结论写入报告。
- 双实例：不同 instance id 的 host 不同；cookie 不共享；测试。
- WebSocket：MVP 无端点；`Upgrade` 拒绝；不得返回 101。若 Phase 1 需要 WebSocket，必须复用同一 session/Origin/Host 校验，并对 unknown origin 明确拒绝；不得只依赖“随机端口”。
- SSE：同源可用；hostile `EventSource` 不返回数据；`SameSite=Strict` + Origin 检查双保险。
- iframe/clickjacking：`frame-ancestors 'none'` + `X-Frame-Options: DENY`；测试嵌入失败。
- `<img>/<script>` 跨源读取：CORP same-origin + no CORS；测试无数据泄漏。
- `window.opener`：COOP same-origin；测试。

### 7.6 泄漏扫描

完整旅程后扫描：

| 对象 | 扫描内容 | 通过 |
|---|---|---|
| Core 日志 | nonce 明文/hash、API Key、Vault 正文、Vault 绝对路径 | 0 命中（路径可脱敏为 `~/...`） |
| uvicorn access log | URL 是否含 nonce/query | 0 命中 |
| 浏览器历史（Chrome/Safari/Firefox） | nonce、bootstrap URL、Vault 路径 | 0 命中 |
| 浏览器 crash artifacts | 同上 | 0 命中；若浏览器保留 URL，必须改用不保留的入口（临时 profile/IPC），不得签认例外 |
| Referer | 外部请求是否带 nonce | 0 命中 |
| `ps`/argv | nonce 是否在启动器 argv | 0 命中；不得使用 `open <含 nonce 的 URL>` |
| Keychain | Key 是否出现在 Vault/config/log/export | 0 命中 |
| 导出/备份 | Key/nonce/session | 0 命中 |
| 包内 | `.env`、测试 Key、source map 泄漏 | 0 命中 |

扫描用统一 `scan_leaks.py`：正则 + 已知 secret 值；输出 `leaks.json`。Key/nonce/session/CSRF 命中 **一律 FAIL，不得签认例外**；仅非敏感扫描噪声可标注为 false positive，并保留原始证据。

### 7.7 安全测试矩阵（节选，完整在 `C-security/test-plan.md`）

| ID | 用例 | 期望 |
|---|---|---|
| C-01 | 正常 bootstrap | 200 + cookie + CSRF；跳转 `/pcos` |
| C-02 | nonce 重放 | 401；不创建第二个 session |
| C-03 | nonce 过期 | 401 |
| C-04 | nonce 换 instance/port | 401 |
| C-05 | fragment 清除 | 交换后 URL 无 nonce；history 无 |
| C-06 | Referer | 无 nonce |
| C-07 | 日志 | 无 nonce |
| C-08 | crash artifact | 0 nonce；若平台保留 URL，改用临时 profile/IPC；不得豁免 |
| C-09 | 无 session GET API | 401 JSON |
| C-10 | Host 错误 | 421 |
| C-11 | Host 端口错误 | 421 |
| C-12 | Origin 恶意 | 403 |
| C-13 | 无 Origin mutation | 403 |
| C-14 | 缺 CSRF | 403 |
| C-15 | 错 CSRF | 403 |
| C-16 | 跨 session CSRF | 403 |
| C-17 | `text/plain` POST | 415 |
| C-18 | 恶意 form POST | 403/415；无 mutation |
| C-19 | 跨站 GET | 无数据/CORS 阻断 |
| C-20 | `fetch` no-cors | 无法读响应 |
| C-21 | iframe 嵌入 | 拒绝（CSP/XFO） |
| C-22 | img/script 跨源 | 无数据 |
| C-23 | DNS rebinding | 421 |
| C-24 | 跨端口 cookie | 记录；mutation 仍需 CSRF |
| C-25 | 双实例 cookie | 不共享 |
| C-26 | Core 重启 | 旧 cookie 401 |
| C-27 | session fixation | 伪造 cookie 401 |
| C-28 | reset-session | 旧 session 401 |
| C-29 | SSE 同源 | 收到 3 个事件 |
| C-30 | SSE hostile | 无数据/403 |
| C-31 | WebSocket upgrade | 426/403，无 101 |
| C-32 | OPTIONS/CORS | 无 CORS 头 |
| C-33 | CSP | 头存在；无 inline script 违规 |
| C-34 | XFO/CORP/COOP | 头正确 |
| C-35 | 路径穿越 | 400/404，不读 Vault |
| C-36 | `/api/*` 未知 | JSON 404，不是 HTML |
| C-37 | bootstrap 速率限制 | 429；不泄漏 nonce 状态 |
| C-38 | 扩展可见性 | `OUT_OF_SCOPE_ASSERTION`：披露，不声称可防；不是 PASS |
| C-39 | 同用户进程读 Vault | `OUT_OF_SCOPE_ASSERTION`：披露；不是 PASS |
| C-40 | 泄漏扫描 | 0 命中；`REQUIRED` |

**C 分类与判定**：

| 范围 | Class | 说明 |
|---|---|---|
| C-01..C-07、C-09..C-37、C-40 | `REQUIRED` | 必须 PASS |
| C-08 | `REQUIRED` | nonce 在 crash artifact 0 命中；不得豁免 |
| C-38、C-39 | `OUT_OF_SCOPE_ASSERTION` | 必须披露；不得写成 PASS；不计入 PASS |

### 7.8 PoC C 通过证据

- `hostile-suite.json`：C-01..C-40 结果、Class、请求/响应摘要、浏览器/版本。
- `cookie-matrix.md`：Chrome/Safari/Firefox × Secure/非 Secure × Set/发送/重启。
- `leaks.json`：扫描对象/正则/命中；C-08/C-40 为 0 命中。
- `threat-model-disclosures.md`：同用户进程、扩展、root 的 out-of-scope 披露；不是例外签认。
- `browser-recordings/`：关键用例录屏（Safari 尤其）。
- `headers.txt`：各响应实际头。

PASS 门槛：C-01..C-40 中所有 `REQUIRED` 全 PASS；C-08/C-40 nonce/Key 泄漏 0 命中；远程网页/LAN/其他用户无法访问 Vault；C-38/C-39 已披露但不计 PASS。任何“为了兼容而关闭 CSRF/Origin”= FAIL。

停止条件：Safari/Chrome 无法建立可用 session；nonce 无法在不泄漏的情况下交付；Host/Origin 无法精确校验；远程网页可写入。

---

## 8. PoC B — arm64 macOS 发行包与 Homebrew

### 8.1 目标

证明一个只有 Homebrew 的 arm64 macOS 用户：

1. 能安装签名的发行物；
2. 无需预装 Node/Python；
3. 5 分钟内从安装到页面可交互；
4. 能安全升级并保留 Vault；
5. 失败升级/卸载不会破坏数据；
6. Homebrew tap/formula 可审计、可自动更新。

### 8.2 Packaging 方案决策

| 维度 | PyInstaller `--onedir`（默认） | Nuitka（备选） |
|---|---|---|
| 成熟度/文档 | 高 | 中 |
| 启动速度 | 好（onedir 无解压） | 好 |
| 签名 | 需逐 Mach-O 签名；有实践 | 需逐 Mach-O 签名 |
| 包大小 | 较大 | 可能更大/编译久 |
| Python 3.12/arm64 | 支持 | 支持 |
| CI 时间 | 短 | 长 |
| 失败风险 | 隐藏 import、data 路径 | 编译兼容、插件 |

决策规则：先 PyInstaller `--onedir`；只有出现以下之一才转 Nuitka：签名/公证无法通过且无法修复；启动 >3s；关键依赖无法打包；包体 >250MB 且影响分发。**PoC 结束必须二选一写入 ADR，不能“两个都试试”拖到 Phase 1。**

### 8.3 发行物布局

```text
neral-local-<version>-arm64/
  neral                      # 入口可执行
  _internal/                 # Python runtime、deps、apps/core/resources/web
  LICENSE
  README.md
  SHA256SUMS
  SBOM.cdx.json
```

- `apps/core/resources/web` 内含 `index.html`、`bootstrap.html`、`assets/*`、`manifest.json`；运行时只读。
- 不包含 `.env`、测试夹具、source map、Cloud 源码、Key。
- tarball 名称/版本/sha256 与 formula 一致；`SHA256SUMS` 覆盖所有文件。
- 安装后 `neral` 在 `bin`；资源在 `libexec`；Homebrew formula 用 `bin.install_symlink libexec/"neral"`。

### 8.4 构建流水线

```text
[macOS arm64 CI runner: uname -m = arm64]
  npm ci
  vite build
  python -m pip install -r requirements-local.txt pyinstaller
  pyinstaller packaging/neral.spec --target-arch arm64 --onedir
  sign all Mach-O inside-out (codesign --force --options runtime --timestamp)
  create tarball + SHA256SUMS + SBOM (syft/cyclonedx)
  notarize zip (notarytool submit --wait)
  sign SHA256SUMS (cosign sign-blob keyless, or GPG)
  upload artifact
[release job]
  GitHub Release: tarball, SHA256SUMS, SHA256SUMS.sig, SBOM, notarization receipt
  update tap formula PR (url/sha256/version)
```

- runner 事实见 §8.4.1；所有 macOS job 必须 fail-closed 断言 `uname -m == arm64`，不得在 x86_64 上静默产出“arm64 包”。
- 签名/公证需要 Apple Developer ID 证书与 notarytool 凭据；CI secret 只注入 release job，PR job 不签名。
- checksum 签名二选一：`cosign sign-blob --yes SHA256SUMS`（keyless OIDC）或 GPG detached signature；发布说明给验证命令。Homebrew formula 仍只依赖 `sha256`，但 release 证据必须可验证。
- 构建机可用 Node/Python；**产物运行时不需要**。

### 8.4.1 macOS runner 官方事实核验与 fail-closed

**核验记录（访问日期 2026-11-20）**：

| 事实 | 官方来源 | 核验状态 | PoC 处理 |
|---|---|---|---|
| `macos-14`/`macos-14-large`/`macos-14-xlarge` 于 2026-11-02 退役 | [GitHub Changelog 2026-10-01](https://github.blog/changelog/2026-10-01-github-actions-macos-14-runner-image-retirement/) | `VERIFIED_OFFICIAL` | 不使用任何 `macos-14*` label |
| 官方推荐的 macOS arm64 labels 包含 `macos-latest`（`macos-26`）、`macos-15`、`macos-latest-xlarge`、`macos-15-xlarge` | 同上 changelog | `VERIFIED_OFFICIAL` | 主用 `macos-15`；fallback `macos-latest`；xlarge 仅在账户/队列实测后使用 |
| 标准 macOS arm64 runner 规格：3 CPU（M1）/7GB RAM/14GB SSD；docs 参考表列出 `macos-latest`、`macos-15` 等 arm64 workflow label | [GitHub Docs: GitHub-hosted runners reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) | `VERIFIED_OFFICIAL`（文档表；页面动态内容较多，PoC 开工当天复核） | 容量/性能测量必须记录 runner 规格；不把 7GB 当无限内存 |
| `macos-15-xlarge`/`macos-latest-xlarge` 在目标账户/仓库的可用性 | 官方 docs/changelog 未给账户级保证 | `UNVERIFIED` | 不作为默认；仅在真实 job 探测成功后使用 |
| 2026-11-20 之后 runner label/OS 映射是否变化 | 未来 changelog/docs | `NOT_VERIFIED` | PoC 开工当天重新核验并记录 URL/日期/输出 |

**规则**：

- 未在官方 docs/changelog 核验的事实，不得写成“已证实”；外部博客/二手资料只能作为线索，不能单独作为 runner 选型依据。
- CI 每个 macOS job 第一条可执行检查：

```bash
test "$(uname -m)" = "arm64" || { echo "runner is not arm64: $(uname -m)"; exit 1; }
sw_vers
echo "runner image: ${ImageOS:-unknown} ${ImageVersion:-unknown}"
```

- 产物再断言：`lipo -archs neral` / `file neral` 只允许 `arm64`；若出现 `x86_64`/`universal`，B-01 FAIL。
- 不得用 Rosetta/`arch -x86_64` 伪造 arm64 运行；不得把 x86_64 runner 上“交叉编译成功”当作“arm64 实机可运行”。
- 若 `macos-15` 不可用，按顺序尝试 `macos-latest` → 经探测的 `macos-15-xlarge`/self-hosted arm64；每次尝试记录 label/`uname -m`/`sw_vers`，失败即 `BLOCKED`，不得静默换 x64。

### 8.5 签名、公证、Gatekeeper

- 对 `_internal` 内所有 Mach-O（`.so`/`.dylib`/可执行）逐个 `codesign --force --options runtime --timestamp`；最后签 `neral` 入口。不要依赖 `--deep` 作为唯一手段。
- `codesign --verify --deep --strict --verbose=2` 必须通过。
- `xcrun notarytool submit <zip> --wait` 必须 `Accepted`；保存 submission id/receipt。
- tarball 本身不可 staple；对直接下载的 zip 做 `stapler staple`/`validate`（如产物为 zip）。Homebrew tarball 依赖 Gatekeeper 在线校验，必须实测。
- Gatekeeper 测试：
  - 浏览器下载 → 设置 quarantine xattr → 首次运行；
  - `xattr -w com.apple.quarantine ...` 模拟；
  - `spctl -a -vv` 通过；
  - 无“无法验证开发者”的不可恢复阻断。
- 若 Gatekeeper 因 CLI 无 bundle 而行为不同，记录实际输出，不能假设。

### 8.6 Keychain

- 使用 Security.framework（`keyring` macOS backend 或最小 ctypes helper）；不把 Key 放 argv/env。
- Keychain item：service `com.neral.local`，account `<vault_id>` 或 `<instance_id>`；Access Control 仅当前应用。
- 测试：
  - 写入后重启 Core 可读；
  - Vault/config/log/export/backup 中 0 命中；
  - 另一应用/另一用户不可读；
  - 删除 Keychain item 后 `doctor` 报告 provider 未配置，不崩溃；
  - `neral init` 重复执行不覆盖已有 Key（幂等）。
- Ollama 不需要 Key；OpenAI-compatible 需要；两者都要验证。

### 8.6.1 BYOK provider 最小真实验证（B-29..B-38）

**范围**：Ollama（本地、无 Key）+ **一个真实 OpenAI-compatible provider**（endpoint/model 由 Owner 指定）。fake provider 继续用于 D 的确定性故障注入，但**不能替代**真实兼容验证。

**前置条件**：

- PR-2：真实 provider 的测试 Key/账户；OD-3：Owner 对“有预算上限的合成请求”的明确授权。**只有 B-30/B-34 的真实成功计费路径依赖 PR-2 + OD-3；B-31/B-32 只需真实 endpoint 的错误响应；B-33b 依赖 PR-2，B-33a 不依赖；B-35..B-38 fault endpoint 明确不依赖 PR-2/OD-3。**
- 预算上限：真实调用总预算由 OD-3 指定（金额/次数）；最多 1 次成功计费请求；B-31/B-32 优先使用不产生费用的请求；timeout 也可能计费，计入总预算；所有调用记录 provider request id/token/费用（若 API 返回）。
- 合成输入：固定短 prompt，不含真实用户数据；输出不写入 Vault 的长期数据（只记录测试 receipt/脱敏摘要）。

**流程**：

1. 用户在 Local Settings 选择 provider；Key 写入 Keychain（service `com.neral.local`，account 绑定 vault id）。
2. 模型验证：拉取/校验 model list 或发送最小 `models` 请求；无效 model 明确报错。
3. Ollama：本机 endpoint 可达；模型存在；一次短合成请求；取消/超时可用。
4. OpenAI-compatible：一次短合成请求（预算上限内）；记录 request id、状态码、耗时、usage（若返回）。
5. 失败路径：401（错误 Key）、429（限流）、timeout、invalid model、cancel；UI 显示可操作错误，不自动无限重试，不把 Key 写日志。
6. 取消：请求中取消后，Core 不把部分结果 commit；provider 侧若已计费，按 D 的 receipt/披露规则处理。
7. Fault endpoint：本地受控 OpenAI-compatible endpoint 注入 429/timeout/连接中断/partial stream/畸形响应/cancel；全部请求经同一生产 provider adapter；不得直接打 HTTP；不依赖真实 Key/PR-2。

**必测**（B-29..B-38 保持 10 个顶层检查，B-36/B-37/B-38 用子用例覆盖全部故障类型，不新增顶层编号以保持 B REQUIRED=38）：

**真实 provider 组**：

| ID | 用例 | 期望 | 依赖 |
|---|---|---|---|
| B-29 | 真实 provider Keychain 配置、连接、鉴权、模型发现 | Keychain 写入/读取/重启可读；真实 endpoint 可达；TLS/HTTP 正常；Key 鉴权成功；model list/get 发现目标模型 | PR-2 |
| B-30 | 真实 provider 一次成功请求 | 预算受限的合成 prompt 成功；记录 request id/耗时/usage；不写用户数据 | PR-2 + OD-3 |
| B-31 | 真实 provider 错误 Key → 401 | 认证失败被映射为可操作错误；不重试风暴；Key 不落日志；不产生成功计费 | PR-2（endpoint）；不要求 OD-3 |
| B-32 | 真实 provider invalid model | 明确 4xx/model 错误；不回退默认模型而不告知 | PR-2（endpoint）；不要求 OD-3 |
| B-33 | Key 零泄漏（derived aggregate：B-33a + B-33b） | 顶层 PASS 仅当 B-33a 与 B-33b 均 PASS；见下方子用例 | 顶层保留 1 项 REQUIRED；子用例不增加计数 |
| B-34 | 预算/计费边界 | 仅授权次数；记录 usage/费用；超预算立即停止 | PR-2 + OD-3 |

**fault endpoint 组（本地受控 OpenAI-compatible endpoint；必须走同一个生产 provider adapter）**：

| ID | 用例（含子用例） | 期望 | 依赖 |
|---|---|---|---|
| B-35 | 429 限流 | adapter 映射限流错误；有界退避/提示；不静默重试 | **不依赖 PR-2** |
| B-36 | timeout（B-36a）+ 连接中断（B-36b） | 超时/连接 reset/中途断开都被映射；可取消；不产生部分 commit | **不依赖 PR-2** |
| B-37 | partial stream（B-37a）+ 畸形响应（B-37b） | 流中途关闭/非法 JSON/schema 不完整被拒绝；不静默回退；无部分 commit | **不依赖 PR-2** |
| B-38 | cancel（B-38a）+ adapter parity（B-38b）+ PR-2 独立性（B-38c） | 取消后无部分结果；所有 fault 用例经同一生产 adapter；fault suite 无真实 Key/PR-2 也能运行 | **不依赖 PR-2** |

**B-33 子用例（不增加顶层 REQUIRED 数量）**：

- **B-33a（sentinel/test Key 通用 redaction）**：使用唯一 sentinel/test Key（非真实 Key）走生产 provider adapter 的配置、错误、日志和导出路径；扫描 Core 日志、access log、Vault、backup、export、URL/Referer、错误 envelope，sentinel 0 命中；**不依赖 PR-2**，缺少真实 Key 也可执行。
- **B-33b（真实 provider 完整旅程后的最终 Key 泄漏扫描）**：在 B-29/B-30/B-31/B-32/B-34 全部完成后，扫描同一批真实 Journey 产生的日志/Vault/backup/export/URL/Referer，真实 Key 0 命中；**依赖 PR-2**。

**执行顺序（强制）**：

1. B-29/B-30/B-31/B-32/B-34 完成；
2. 执行 B-33b（真实 Key 最终扫描）；
3. B-33a 与 B-33b 均 PASS；
4. 顶层 B-33 才 PASS。

缺少 PR-2 时：**B-33a 可以执行；B-33b = `BLOCKED`；顶层 B-33 = `BLOCKED`；G-B 不得 PASS。**

**adapter parity 约束**：B-35..B-38 不得绕过生产 provider adapter 直接打 HTTP；测试需用 adapter 级 instrumentation 记录 `provider_call → error_mapping → event/commit` 路径，B-38b 断言所有 fault 用例均经过同一 adapter。**fault endpoint 若因缺少 PR-2 而无法运行，B-38c 直接 FAIL。**

**真实成功依赖**：只有 B-30/B-34 的成功计费路径要求 PR-2 + OD-3；B-31/B-32 仅需真实 endpoint 的错误响应，不要求成功计费；B-35..B-38 不得依赖 PR-2。

**证据**：`byok/` 下 provider 配置（无 Key 值）、真实请求 request id/状态码/耗时/usage、错误 Key/invalid model 响应、fault endpoint 子用例日志、adapter parity 记录、Keychain ACL、`leaks-byok-sentinel.json`（B-33a）、`leaks-byok-final.json`（B-33b）、B-33 执行顺序记录、Owner 授权记录。**B-33 顶层是 `REQUIRED`、不可豁免；其 PASS 由 B-33a + B-33b 派生；缺少 PR-2 时 B-33a 可跑、B-33b/B-33 `BLOCKED`、G-B 不得 PASS。B-34 的“真实计费请求”没有授权时整项 `BLOCKED`；B-30/B-34 不得用 fake provider 顶替；B-35..B-38 用 fault endpoint，不得错误依赖 PR-2。**

### 8.7 Homebrew tap 与 formula

独立 tap 仓库：`<org>/homebrew-tap`（OD-6 未批准前为占位；治理建议 `skago/homebrew-tap`），formula `Formula/neral-local.rb`：

```ruby
class NeralLocal < Formula
  desc "Neral Local CLI and localhost web app"
  homepage "https://github.com/<org>/neral-local"
  version "0.1.0"
  url "https://github.com/<org>/neral-local/releases/download/v#{version}/neral-local-#{version}-arm64.tar.gz"
  sha256 "<release sha256>"
  license "Apache-2.0" # 治理建议；OD-6 批准前以 Owner 决定为准

  depends_on macos: ">= :sonoma"
  depends_on arch: :arm64

  def install
    libexec.install Dir["*"]
    bin.install_symlink libexec/"neral"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/neral --version")
    system "#{bin}/neral", "--help"
  end
end
```

- 安装命令：`brew install <org>/tap/neral-local`；升级：`brew upgrade <org>/tap/neral-local`。B PoC 使用本地/测试 tap 即可；`PR-4` 只在首次公开建仓/push/release 前要求。
- 不承诺 homebrew-core 短命令。
- CI：`brew audit --strict --online`、`brew style`、binary install、`brew test`。`test do` 必须只读/不初始化 Vault；不要用 `doctor` 作为 formula test 的唯一断言（干净 CI 没有 Vault，`doctor` 会因未初始化而失败）。
- 自动更新：release workflow 计算 sha256，向 tap 仓库开 PR 更新 `url`/`sha256`/`version`；PR 必须过 audit/test 才能合并。PoC 只需 dry-run/本地 tap 验证，不发布公开 tap。
- Formula 不应在 `install` 里写 Vault/Keychain；`test` 不启动 Core、不打开浏览器、不写用户目录（`doctor --json` 只读）。

### 8.8 升级、回退、卸载

| 场景 | 期望 |
|---|---|
| `brew upgrade` v1→v2 | 二进制替换；新版本首次 `start` 在 schema migration 前自动 sibling snapshot；旧 Core 若在运行，新 `start` 检测到旧实例并打开旧页面，停止后再迁移 |
| 升级中 Core 运行 | 不允许两个 Core 写同一 Vault；`brew upgrade` 只替换文件，运行中的旧进程继续用旧 inode；新 `start` 行为按 E 的单实例规则 |
| 升级失败（sha/下载/签名） | 旧版本仍在；Vault 不变；`brew` 报错可读 |
| 新版本启动失败 | 保留旧 Vault + snapshot；可重装旧 tarball；不自动降级 schema |
| `brew uninstall` | 删除二进制；Vault/Keychain/日志保留；文档说明 |
| 重装 | 能读取旧 Vault；session 重新 bootstrap |
| 卸载后删除 Vault | 用户显式操作；应用不代删 |
| x86_64 Mac | 安装/运行明确拒绝（arm64 only） |
| macOS 低于最低版本 | 明确拒绝，不崩溃 |

- 升级前 `neral doctor --json` 检查磁盘空间、Vault 完整性、schema、provider；失败则拒绝升级/提示备份。
- 旧 Core 遇到新 schema 拒绝写入（只读），不得静默迁移。
- migration 状态机 `PREPARED → RUNNING → VERIFIED → ACTIVATED`；失败保留原文件。

### 8.9 干净 Mac 验收协议

环境：

- Apple Silicon Mac（arm64），macOS 支持的最低版本 + 最新版本各一台/一次；
- 只有 Homebrew；**没有用户安装的** Node、Python、Docker、数据库、Redis；macOS/Command Line Tools 自带的 Python（若存在）不得被应用调用或成为依赖——用净化 `PATH` + 进程树 + 包内容扫描证明；
- 新 macOS 用户（避免已有 Keychain/Vault/缓存）；
- 网络可用（brew 下载）；Ollama 可预装并已 pull 模型（用于 5 分钟测量），另做“无模型”对照。

步骤：

1. `date +%s` 开始。
2. `brew install <org>/tap/neral-local`（本地 tap 或测试 tap）。
3. `neral init`（非交互参数/预置答案，避免等待）。
4. `neral start`；浏览器自动打开；页面可交互（Home 渲染 + API 200）。
5. `date +%s` 结束；记录 ≤300s。
6. `neral doctor --json` 全 PASS。
7. 创建/打开一个合成 Decision，记录一次 Outcome，刷新深链。
8. `brew upgrade` 到下一版本；重复 5–7；Vault 数据仍在。
9. 制造一次失败升级（坏 sha/不可执行），确认旧版本/Vault 可用。
10. `brew uninstall`；确认 Vault/Keychain 保留；重装可恢复。

“5 分钟”定义：从 `brew install` 开始到页面首次可交互（Home 可见 + 首个 API 200）。**不包含** Ollama 模型下载/首次拉取；若产品要求模型下载，单独测量并披露。

测量分两组：

- **主指标（脚本化 init）**：预置答案/非交互参数，测安装+启动+首屏；用于判断发布门。
- **次指标（首次真实交互）**：不预置答案，记录用户实际输入/选择耗时；用于披露，不用于掩盖主指标。
- 若主指标 >300s，B 不得 PASS；若主指标 ≤300s 但次指标显著更长，必须在发布说明中披露。

### 8.10 B 必测矩阵

默认分类：B-01..B-38 为 `REQUIRED`；B-11b 为 `OBSERVATIONAL`；B-11 与 B-33 不得豁免。B-33 是 derived aggregate，顶层只计 1 项；B-33a/B-33b 是子用例，不增加计数。

| ID | 用例 | 期望 | Class |
|---|---|---|---|
| B-01 | 产物架构 | CI 先 `test "$(uname -m)" = arm64` fail-closed；`file`/`lipo` 仅 arm64；无 x86_64 依赖 | REQUIRED |
| B-02 | 干净 Mac 无用户安装的 Node/Python | `command -v node` 为空；系统 Python 不被调用；`neral` 可运行 | REQUIRED |
| B-03 | SHA256SUMS | 所有文件匹配；tarball 可复算 | REQUIRED |
| B-04 | SBOM | 覆盖 Python 依赖与关键二进制；无 Key | REQUIRED |
| B-05 | codesign | 所有 Mach-O 已签；`--verify --deep --strict` 通过 | REQUIRED |
| B-06 | notarization | `notarytool` Accepted；receipt 保存 | REQUIRED |
| B-07 | Gatekeeper | `spctl -a -vv` 通过；quarantine 首运行可解释 | REQUIRED |
| B-08 | brew install | 成功；`neral` 在 PATH；无额外依赖 | REQUIRED |
| B-09 | `neral init` | 创建 Vault/Keychain；权限正确；不启动 Core | REQUIRED |
| B-10 | `neral start` | 浏览器打开；页面可交互 | REQUIRED |
| B-11 | 5 分钟 | 从 brew install 到页面可交互 ≤300s（脚本化 init；不含模型下载） | REQUIRED（不可豁免） |
| B-11b | 首次真实交互耗时 | 不预置答案的实际输入/选择耗时；只记录，不用于掩盖 B-11 | OBSERVATIONAL |
| B-12 | `neral doctor --json` | 全 PASS；无副作用 | REQUIRED |
| B-13 | Keychain | 写入/读取/重启可读；Vault/log 0 命中 | REQUIRED |
| B-14 | 文件权限 | Vault/runtime 0700；敏感文件 0600 | REQUIRED |
| B-15 | Ollama | 连接/模型发现/一次真实合成请求成功；失败可诊断 | REQUIRED |
| B-16 | OpenAI-compatible 配置入口 | endpoint/model/Keychain 配置；真实连接/成功/错误细节由 B-29..B-38 验证 | REQUIRED（PR-2） |
| B-17 | brew upgrade v1→v2 | 成功；Vault 保留；schema 迁移 snapshot | REQUIRED |
| B-18 | 运行中升级 | 旧 Core 继续；新 start 不写同一 Vault；停止后迁移 | REQUIRED |
| B-19 | 失败升级 | 旧版本/Vault 可用；可重装旧 tarball | REQUIRED |
| B-20 | brew uninstall | 二进制删除；Vault/Keychain/日志保留 | REQUIRED |
| B-21 | 重装 | 读取旧 Vault；重新 bootstrap | REQUIRED |
| B-22 | x86_64 Mac | 明确拒绝；不崩溃 | REQUIRED |
| B-23 | macOS 低于最低版本 | 明确拒绝；提示升级 | REQUIRED |
| B-24 | 离线 tarball | 可安装/运行（provider 可降级） | REQUIRED |
| B-25 | formula test/audit | `brew audit --strict`/`style`/`test` 通过 | REQUIRED |
| B-26 | tap 自动更新 dry-run | PR 更新 url/sha/version；audit 通过 | REQUIRED |
| B-27 | 日志/导出/备份 | 无 Key/nonce/Vault 正文 | REQUIRED |
| B-28 | 无后台常驻 | 无 launchd/daemon；退出后无 Core | REQUIRED |
| B-29 | 真实 provider Keychain 配置/连接/鉴权/模型发现 | Keychain 写入/读取/重启可读；真实 endpoint 可达；TLS/HTTP 正常；Key 鉴权成功；model list/get 发现目标模型 | REQUIRED（PR-2） |
| B-30 | 真实 provider 一次成功请求 | 预算受限合成 prompt 成功；request id/耗时/usage；不写用户数据 | REQUIRED（PR-2 + OD-3） |
| B-31 | 真实 provider 错误 Key → 401 | 认证失败映射；不重试风暴；Key 不落日志；无成功计费 | REQUIRED（PR-2 endpoint） |
| B-32 | 真实 provider invalid model | 明确 4xx/model 错误；不回退默认模型而不告知 | REQUIRED（PR-2 endpoint） |
| B-33 | BYOK Key 零泄漏（derived aggregate：B-33a + B-33b） | B-33a sentinel redaction 与 B-33b 真实 Journey 最终扫描均 PASS；缺 PR-2 时 B-33a 可跑、B-33b/B-33 BLOCKED | REQUIRED（不可豁免；顶层仅计 1 项） |
| B-34 | 预算/计费边界 | 仅授权次数；记录 usage/费用；超预算停止 | REQUIRED（PR-2 + OD-3） |
| B-35 | fault endpoint：429 限流 | adapter 映射限流错误；有界退避/提示；不静默重试 | REQUIRED（**不依赖 PR-2**） |
| B-36 | fault endpoint：timeout（B-36a）+ 连接中断（B-36b） | 超时/reset/中途断开被映射；可取消；无部分 commit | REQUIRED（**不依赖 PR-2**） |
| B-37 | fault endpoint：partial stream（B-37a）+ 畸形响应（B-37b） | 流中途关闭/非法 JSON/schema 不完整被拒绝；不静默回退；无部分 commit | REQUIRED（**不依赖 PR-2**） |
| B-38 | fault endpoint：cancel（B-38a）+ adapter parity（B-38b）+ PR-2 独立性（B-38c） | 取消无部分结果；全部 fault 用例经同一生产 adapter；无真实 Key/PR-2 也能运行 | REQUIRED（**不依赖 PR-2**） |

B-33 计数规则：B-33 是 derived aggregate，**顶层只计 1 项 REQUIRED**；B-33a/B-33b 是子用例，不新增顶层编号、不增加计数。执行顺序：B-29/B-30/B-31/B-32/B-34 → B-33b → B-33a 与 B-33b 均 PASS → B-33 PASS。缺 PR-2：B-33a 可执行、B-33b/B-33 `BLOCKED`、G-B 不得 PASS。

### 8.11 PoC B 通过证据

| 证据 | 内容 |
|---|---|
| `artifact-manifest.json` | 版本、arch、文件清单、sha256、大小 |
| `compatibility-manifest.json` | Local SemVer、CLI/Core/Web protocol_version、Vault schema 读写范围、contracts/product-ui SemVer、macOS 范围、provider 类型、升级/回退边界（治理 §3.3） |
| `SHA256SUMS` / `SBOM.cdx.json` | 校验与 SBOM |
| `codesign.txt` / `notarytool.json` | 签名/公证 receipt、spctl/stapler 输出 |
| `clean-mac/` | 录屏、时间戳、`command -v node`、系统 Python 未被调用、进程/端口扫描 |
| `brew-install.log` / `brew-upgrade.log` | 安装/升级原始日志 |
| `formula-test.json` | `brew audit/style/test` 结果 |
| `keychain.json` | 写入/读取/删除/无泄漏 |
| `byok/` | Ollama/真实 provider 配置、真实连接/鉴权/模型发现、成功请求、错误 Key/invalid model、fault endpoint 429/timeout/连接中断/partial stream/畸形响应/cancel、adapter parity、usage/费用、`leaks-byok-sentinel.json`（B-33a）、`leaks-byok-final.json`（B-33b）、B-33 执行顺序记录、Owner 授权记录 |
| `upgrade-rollback.json` | 成功/失败/回退/Vault hash |
| `uninstall.json` | 卸载后 Vault/Keychain 保留 |
| `five-minute.json` | 分阶段耗时（B-11 主指标 + B-11b 观察） |

PASS 门槛：B-01..B-38 的 `REQUIRED` 全 PASS；B-11 不得豁免；B-11b 只记录；B-33 顶层 derived aggregate 仅在 B-33a 与 B-33b 均 PASS 时 PASS（缺 PR-2 → B-33b/B-33 BLOCKED、B 不得 PASS）；干净 Mac 无用户安装 Node/Python；`codesign`/`notarization`/Gatekeeper 通过；tap 安装/升级/回退/卸载符合预期；5 分钟达标；真实成功 B-30/B-34 已获 PR-2 + OD-3 授权，B-35..B-38 不依赖 PR-2；Vault/Keychain 零破坏。

---

## 9. 证据系统与最终门

### 9.1 `manifest.json` 合同

每次 run 一个：

```json
{
  "manifest_schema_version": 1,
  "evidence_schema_version": 1,
  "poc": "D",
  "run_id": "2026-11-20T12-00-00Z-<rand>",
  "candidate_sha": "<neral-local git sha>",
  "source_sha": "<cloud read-only sha>",
  "environment": {
    "host": "...",
    "macos": "26.6.2",
    "arch": "arm64",
    "browsers": ["Chrome 1xx", "Safari 1xx", "Firefox 1xx"],
    "node": "build-only",
    "python": "build-only"
  },
  "commands": [{"cmd": "...", "exit": 0, "log": "logs/..."}],
  "checks": [
    {"id": "D-F01", "class": "REQUIRED", "status": "PASS", "expected": "...", "observed": "...", "evidence": ["..."], "duration_ms": 123}
  ],
  "out_of_scope_assertions": [
    {"id": "C-38", "statement": "browser extension visibility is out of scope", "disclosed_in": ["docs/...", "UI/..."], "status": "DISCLOSED"}
  ],
  "exceptions": [
    {"id": "EX-01", "check_id": "A-16", "class": "EXCEPTION_ELIGIBLE", "description": "...", "impact": "...", "compensation": "...", "approved_by": "Owner", "date": "..."}
  ],
  "capacity": {
    "dataset": {"name": "S2", "decisions": 10000, "events": 50000, "seed": "..."},
    "metrics": {
      "cold_start_p95_ms": 0,
      "index_rebuild_ms": 0,
      "list_p95_ms": 0,
      "detail_p95_ms": 0,
      "backup_ms": 0,
      "peak_memory_mb": 0,
      "disk_overhead_ratio": 0.0
    },
    "thresholds": {"source": "OD-2", "version": "..."},
    "status": "PASS"
  },
  "verdict": "PASS",
  "operator": "...",
  "reviewer": "..."
}
```

规则：

- `evidence_schema_version` 是 evidence 格式版本，独立于 Vault `schema_version`、`protocol_version`、产品 SemVer 与 `manifest_schema_version`；`gate.json` 必须与所选 run 一致。
- `checks[].class` 只能是 §1.3 的四类；缺 `class` → schema invalid。
- `verdict` 由脚本计算：任何 `REQUIRED` 不是 `PASS` → 不允许 `PASS`；`OBSERVATIONAL`/`OUT_OF_SCOPE_ASSERTION` 不计入 PASS。
- `exceptions` 只能对应 `EXCEPTION_ELIGIBLE` 且必须有 Owner 签认；`REQUIRED` 不可写入 exceptions；`OUT_OF_SCOPE_ASSERTION` 只能进 `out_of_scope_assertions`，不能写成 PASS/例外。
- `capacity` 按 `poc` 条件校验，不是所有 manifest 无条件要求（见下方 schema）：
  - `poc == "CAP"`：必须包含完整 `capacity`，`CAP-01..CAP-11` 任一缺失 → `status=NOT_RUN` → G-CAP FAIL；
  - `poc in {"D","A","B"}`：可包含完整 `capacity`（有则必须完整）；不包含时不因此失败；
  - `poc in {"E","C"}`：若包含 `capacity`，只能是 `{ "status": "NOT_APPLICABLE" }`；完整容量证据不得塞进非容量 run。
- `gate.json.capacity` 始终要求，由 CAP run 的 `manifest.capacity` 汇总；不得只写 `NOT_RUN` 后进入 Phase 1。
- 证据文件必须可复现；log 中 Key/nonce/正文已脱敏。
- 每个 PoC 一个 `README.md`，10 分钟内可读懂“做了什么/结论/如何复跑”。

**manifest 条件 schema（JSON Schema 2020-12 片段）**：

```json
{
  "allOf": [
    {
      "if": { "properties": { "poc": { "const": "CAP" } }, "required": ["poc"] },
      "then": {
        "required": ["capacity"],
        "properties": { "capacity": { "$ref": "#/$defs/capacityFull" } }
      }
    },
    {
      "if": { "properties": { "poc": { "enum": ["D", "A", "B"] } }, "required": ["poc"] },
      "then": {
        "properties": { "capacity": { "$ref": "#/$defs/capacityFull" } }
      }
    },
    {
      "if": { "properties": { "poc": { "enum": ["E", "C"] } }, "required": ["poc"] },
      "then": {
        "properties": { "capacity": { "$ref": "#/$defs/capacityNotApplicable" } }
      }
    }
  ],
  "$defs": {
    "capacityFull": {
      "type": "object",
      "required": ["dataset", "metrics", "thresholds", "status"],
      "properties": {
        "dataset": {
          "type": "object",
          "required": ["name", "decisions", "events", "seed"]
        },
        "metrics": {
          "type": "object",
          "required": [
            "cold_start_p95_ms",
            "index_rebuild_ms",
            "list_p95_ms",
            "detail_p95_ms",
            "backup_ms",
            "peak_memory_mb",
            "disk_overhead_ratio"
          ]
        },
        "thresholds": { "type": "object", "required": ["source", "version"] },
        "status": { "enum": ["PASS", "FAIL", "NOT_RUN"] }
      }
    },
    "capacityNotApplicable": {
      "type": "object",
      "required": ["status"],
      "properties": { "status": { "const": "NOT_APPLICABLE" } }
    }
  }
}
```

### 9.2 目录与汇总

```text
docs/evidence/phase0/
  D-vault/<run-id>/
  E-runtime/<run-id>/
  A-web/<run-id>/
  C-security/<run-id>/
  B-release/<run-id>/
  capacity/<run-id>/
  promotion/<module>/promotion-manifest.json
  gate.json                 # 汇总 manifest/Class/容量/签认
  gate-review.md            # 独立 reviewer 的复核记录
```

`gate.json` 是 Phase 1 的唯一入口凭证；`PROJECT_STATE` 只记录“Phase 0 Gate PASS/FAIL”，不复制细节。`gate.json` 至少包含：

```json
{
  "evidence_schema_version": 1,
  "blocking_gates": ["G-D", "G-E", "G-A", "G-C", "G-B", "G-CAP", "G-X"],
  "required_checks": {"total": 171, "passed": 0, "failed": 0, "blocked": 0, "not_run": 0},
  "all_checks": {"total": 175, "required": 171, "observational": 1, "exception_eligible": 1, "out_of_scope_assertion": 2},
  "observational": {"total": 1, "reported": 0},
  "out_of_scope_assertions": {"total": 2, "disclosed": 0},
  "exception_eligible": {"total": 1, "passed": 0, "waived": 0},
  "capacity": {"status": "NOT_RUN", "dataset": "...", "metrics": {}},
  "verdict": "FAIL"
}
```

### 9.3 最终 Gate 检查表与阻塞项计数

| 门 | 检查 | 签认 | 是否阻塞 |
|---|---|---|---|
| G-D | D-F01..D-F22 + D-R01..D-R14 的 `REQUIRED` 全 PASS；backup/restore 协议冻结；provider 窗口披露 | Storage | 是 |
| G-E | E-01..E-24 的 `REQUIRED` 全 PASS；唯一 Core；信号/drain/恢复 | Core runtime | 是 |
| G-A | A REQUIRED 24 项全 PASS（A-15 derived 不计数；A-15a..h 8 项；A-16 可签认）；4 主路由 + bootstrap；核心旅程；组件清单；clean harness | Local Web | 是 |
| G-C | C-01..C-40 的 `REQUIRED` 全 PASS；C-08/C-40 泄漏 0；C-38/C-39 仅披露 | Security | 是 |
| G-B | B-01..B-38 的 `REQUIRED` 全 PASS（B-11/B-33 不可豁免）；B-33 顶层 derived aggregate 仅当 B-33a+B-33b 均 PASS；缺 PR-2 → B-33b/B-33 BLOCKED、G-B 不得 PASS；B-30/B-34 真实成功获 PR-2+OD-3；B-35..B-38 不依赖 PR-2；签名/公证/tap | Release | 是 |
| G-CAP | CAP-01..CAP-11 全 PASS；指标进入 `manifest.capacity` 与 `gate.json.capacity` | Storage + Local Web | 是 |
| G-X | 硬边界扫描：无 DB/Redis/Docker/Node runtime；非纯 CLI；无 Cloud 商业面；Keychain only；tier/promotion-manifest 合规 | 独立 reviewer | 是 |
| G-O | Owner 记录 OD-1..OD-6 决策、EXCEPTION_ELIGIBLE 签认、产品容量假设确认 | Owner | **否**（不是 PASS 门；不得改变 REQUIRED 结果） |

**阻塞项数量**：工程阻塞 Gate **7 个**（G-D、G-E、G-A、G-C、G-B、G-CAP、G-X）；G-O 是签认/记录，不计入阻塞 Gate。对应 `REQUIRED` 检查 **171 项**，计算公式：`36 (D) + 24 (E) + 24 (A) + 38 (C) + 38 (B) + 11 (CAP) = 171`。

| 范围 | REQUIRED | OBSERVATIONAL | EXCEPTION_ELIGIBLE | OUT_OF_SCOPE_ASSERTION |
|---|---:|---:|---:|---:|
| D-F01..D-F22 + D-R01..D-R14 | 36 | 0 | 0 | 0 |
| E-01..E-24 | 24 | 0 | 0 | 0 |
| A（A-01..A-18 除 A-15 + A-15a..A-15h） | 24 | 0 | 1（A-16） | 0 |
| C-01..C-40 | 38 | 0 | 0 | 2（C-38/C-39） |
| B-01..B-38 + B-11b | 38 | 1（B-11b） | 0 | 0 |
| CAP-01..CAP-11 | 11 | 0 | 0 | 0 |
| **合计** | **171** | **1** | **1** | **2** |

**全部检查 = 171 (REQUIRED) + 1 (OBSERVATIONAL) + 1 (EXCEPTION_ELIGIBLE) + 2 (OUT_OF_SCOPE_ASSERTION) = 175 项。**

**Gate 判定**：G-D、G-E、G-A、G-C、G-B、G-CAP、G-X 的 `REQUIRED` 全部 PASS，且 **G-CAP 先于 G-X PASS** → Phase 0 PASS，允许写 Phase 1 实现计划；任一 `REQUIRED` 为 `FAIL/BLOCKED/NOT_RUN` → 停，记录根因/下一候选，不进入实现。`OBSERVATIONAL` 不影响 PASS；`OUT_OF_SCOPE_ASSERTION` 必须披露；`EXCEPTION_ELIGIBLE` 只有 Owner 签认才不影响 PASS，且不得用于 §1.3 的不可豁免项。

### 9.4 容量与性能 Gate（G-CAP）

纯文件方案不能只证明“能恢复”，还要证明“在真实个人数据规模下可用”。G-CAP 是独立阻塞 Gate，任何 `CAP` `REQUIRED` 失败即 Phase 0 FAIL。

**数据集**（合成数据，固定 seed；生成器与数据 hash 入证据）：

| 规模 | Decisions | events | 典型 blob | 用途 |
|---|---:|---:|---|---|
| S0 | 1 | 10 | 1 KB | 最小可用/首次启动 |
| S1 | 1,000 | 10,000 | 1–10 KB | 早期真实使用 |
| S2 | 10,000 | 50,000 | 1–100 KB | 设计上限（V2 基准） |
| S3 | S2 + 大对象 | 50,000 | 1 × 1 MB event + 1 × 100 MB attachment | 大事件/大 blob 边界 |

**必测指标（CAP-01..CAP-11，全部 `REQUIRED`）**：

| ID | 指标 | 测量方法 | 暂定阈值（待 OD-2 确认） |
|---|---|---|---|
| CAP-01 | 数据集生成/校验 | 固定 seed；生成后全量 hash/事件数校验 | 生成成功；无重复/缺口 |
| CAP-02 | 冷启动到可交互 | Core 启动 → `/api/local/health` ready → 首个 Home API 200；10 次中位数/P95 | S0 ≤1s；S1 ≤2s；S2 ≤3s；S3 ≤5s |
| CAP-03 | 索引重建 | 删除 `indexes/` 后全量重建 | S1 ≤10s；S2 ≤60s；S3 ≤90s |
| CAP-04 | Decision 列表查询 | `GET /api/v1/decision-threads`；100 次 p50/p95 | S1/S2 ≤200ms P95 |
| CAP-05 | Decision 详情查询 | `GET /api/v1/decision-threads/{id}`；100 次 | S1/S2 ≤200ms P95 |
| CAP-06 | 运行中备份 | `neral backup` 屏障 + snapshot + manifest | S2 ≤120s；S3 单独记录；不阻塞 > 有界超时 |
| CAP-07 | 峰值内存 | `/usr/bin/time -l` 或 psutil 采样 | S2 ≤500MB；S3 附件不整体载入内存 |
| CAP-08 | 磁盘占用 | `du` Vault 总大小 vs canonical event/blob 字节 | 索引/投影 ≤2× event 字节；无重复 blob 副本 |
| CAP-09 | 大 event（1MB） | append/read/rebuild | 写入/读取 ≤500ms；append 不重写全文件 |
| CAP-10 | 大 blob（100MB） | 写入/读取/备份 | 使用流式/APFS clone；备份不要求全量驻留内存 |
| CAP-11 | 容量退化行为 | S2+ 磁盘余量低、索引损坏、Vault 过大 | 明确降级/拒绝写入；不得伪装“无历史” |

**产品容量假设（OD-2，必须单独列出，不得完全缺失）**：

| ID | 假设 | 当前默认 |
|---|---|---|
| CAP-A1 | 目标上限 | 10,000 Decisions / 50,000 events / 5GB attachments（V2 §4.6） |
| CAP-A2 | 参考机 | Apple Silicon M1 / 16GB / 本机 APFS |
| CAP-A3 | 冷启动/重建阈值 | 采用 V2 §4.6：≤3s / ≤60s；S3 可放宽但需 Owner 确认 |
| CAP-A4 | 查询阈值 | 列表/详情 P95 ≤200ms（MVP 不含搜索/相关历史；不纳入 G-CAP） |
| CAP-A5 | 内存/磁盘 | 峰值 ≤500MB；索引/投影 ≤2× event 字节 |
| CAP-A6 | 超限策略 | 分页/惰性索引/归档；禁止引入 SQLite/数据库（硬边界） |

若 OD-2 未确认，G-CAP 使用上表默认阈值；不得以“阈值待定”跳过测量。若实测不达标，G-CAP FAIL，不进入 Phase 1；不得用 `OBSERVATIONAL` 或 Owner 签认绕过。

**证据**：`capacity/` 下数据集 manifest/seed/hash、每项原始 timing（p50/p95/最大值）、内存/磁盘、参考机规格、失败样本；`manifest.capacity` 与 `gate.json.capacity` 同源。任何指标缺失 → `NOT_RUN` → G-CAP FAIL。

### 9.5 反作弊规则

- 不允许“只跑 happy path”；每个 PoC 必须包含失败/边界/恶意用例。
- 不允许在运行时加测试专用开关；故障注入只允许通过测试夹具/环境变量，且默认关闭。
- 不允许手写 `PASS`；verdict 必须由脚本从 checks 计算。
- 不允许用截图代替机器断言；截图只是辅助。
- 不允许用 Cloud 数据库/Redis/服务生成 **Local 运行时、故障或安全** 证据；视觉基线若引用 Cloud 受控截图，必须标注来源/commit/限制，且不能替代运行时证据。
- 不允许把 `SHARE` 组件内部改逻辑后仍标 `SHARE`；必须标 `ADAPT-SOURCE` 并 diff。
- 不允许在 clean Mac 上通过临时安装 Node/Python 让测试通过。
- 独立 reviewer 随机抽取 10% 用例复跑；不一致 → 整轮 FAIL。

---

## 10. 排期、风险、Owner 决策

### 10.1 排期

| 周 | 工作 | 里程碑 |
|---|---|---|
| W0（2d） | 计划批准；`neral-local` 工作区；夹具/证据工具；ADR 模板 | 开工 |
| W1–W2 | PoC D | D PASS |
| W2–W3 | PoC E（D 最后 2 天可只读接口重叠） | E PASS |
| W3–W5 | PoC A；C 的威胁模型/测试页并行准备 | A 静态产物冻结 |
| W4–W6 | PoC C（E 后启动；A 后半并行） | C PASS |
| W6–W8 | PoC B（含 BYOK）；G-CAP 测量并行 | B PASS / CAP 数据 |
| W8–W9 | G-CAP 复核；Gate 复核 | G-CAP PASS / Gate |
| W9 | 证据审计、Owner 签认、Phase 1 计划 | Phase 0 关闭 |

关键路径：D → E → A → C → B；G-CAP 在 A/B 产物稳定后测量。C 与 A 的并行仅限测试页/威胁模型；session 合同冻结前不能做 A 的最终 E2E。B 必须等 A 的 dist hash 和 C 的安全默认值冻结。

### 10.2 风险登记

| 风险 | 概率 | 影响 | 缓解/停止条件 |
|---|---|---|---|
| DecisionWorkspace 3,542 行耦合过深，shim 不足 | 中 | A 失败 | 允许 `ADAPT-SOURCE` 定向 diff；若需重写主体 → 停，重评方案 |
| Next static export 意外更优 | 低 | 架构争议 | 2 天对照实验；以证据/ADR 决策，不凭偏好 |
| Safari 拒绝 http+Secure cookie | 中 | C 失败 | 非 Secure host-only fallback + 安全报告；不得静默 |
| `.localhost` 解析/浏览器行为不一致 | 低 | C/A 失败 | 浏览器矩阵；显式 `127.0.0.1` fallback 需审查 |
| PyInstaller 签名/公证失败 | 中 | B 失败 | 由内向外签名；Nuitka 备选；Apple 证书提前确认 |
| GitHub arm64 runner 不可用/排队 | 低 | B 延期 | `macos-15`/`macos-latest`；self-hosted arm64 备选 |
| APFS fsync/rename 语义不足 | 低 | D 失败 | `F_FULLFSYNC` + 父目录 fsync；故障矩阵实证；无法保证则停 |
| 磁盘满测试难以稳定复现 | 中 | D 证据不足 | 小 APFS DMG + 填充；每个边界单独 case |
| provider 重复费用窗口不可消除 | 高 | 产品信任 | receipt/journal + 诚实披露 + idempotency key；不静默重试 |
| 5 分钟目标受模型下载影响 | 中 | B 指标争议 | 明确“不含模型下载”；分开测量并披露 |
| 同用户恶意进程/扩展 | 高 | 安全承诺争议 | 明确 out-of-scope；文档/UI 披露 |
| Homebrew 升级时 Core 在运行 | 中 | 数据风险 | 文档要求先 Ctrl+C；新 start 检测旧实例；升级前 snapshot |
| 视觉基线不可比 | 中 | A 证据弱 | 固定数据/viewport/浏览器；像素 diff + 设计签认 |
| PoC 代码被误当产品 | 中 | 范围蔓延 | `POC-ONLY` 与 production-shaped 分层；promotion gate；未达门才重写；Gate 前不合并 |

### 10.3 决策分类（不把技术默认值、PoC 结论、产品决策、前置条件混在一起）

#### 10.3.1 技术默认值（Engineering 决定；PoC 验证/冻结）

| ID | 默认值 | 冻结方式 |
|---|---|---|
| TD-1 | Local Web 采用 Vite major；Next static export 仅 2 天对照 | ADR-001 + lockfile（见 §6.2.1） |
| TD-2 | Python 打包默认 PyInstaller `--onedir`；Nuitka 为备选 | ADR-002 + PoC B 结论 |
| TD-3 | Cookie 采用 host-only + SameSite=Strict + CSRF；Secure/`__Host-` 按浏览器矩阵 | C 报告 + ADR-003 |
| TD-4 | 控制通道采用 runtime 目录 `0600` Unix socket + descriptor 交叉验证 | ADR-004 + E 证据 |
| TD-5 | 证据存放本地/私有仓，不入公开仓；不复制 Cloud Git 历史 | 工作区规则 |
| TD-6 | PoC 期间不改 Cloud 源码、不部署；Cloud 只新增本计划文档 | 范围不变量 |

这些不是 Owner 取舍；PoC 用证据决定/冻结即可。若 TD 需要改产品边界（例如引入 Node server），停止并升级为 Owner 决策。

#### 10.3.2 PoC 结论（由证据决定，不是 Owner 投票）

| ID | 结论 | 证据 |
|---|---|---|
| PC-1 | Vite SPA 是否足以真实复用组件；Next export 是否必须排除 | A 的 `vite-vs-next.md`、E2E、视觉基线 |
| PC-2 | PyInstaller vs Nuitka、签名/公证可行性 | B 产物/签名/公证/干净 Mac |
| PC-3 | `.localhost`/cookie 浏览器矩阵；是否需要显式 fallback | C cookie matrix |
| PC-4 | Vault 恢复/备份/单实例生命周期是否成立 | D/E manifests |
| PC-5 | 纯文件方案在 1/1k/10k + 大对象下是否达标 | G-CAP report |
| PC-6 | Ollama/真实 OpenAI-compatible 的兼容与失败路径 | B BYOK 证据 |

PoC 结论为 FAIL 时，不得用 Owner 签认改成 PASS；只能停止、缩小范围或改架构后重跑。

#### 10.3.3 Owner 产品决策（真正需要取舍或风险接受）

| ID | 决策 | Owner 2026-11-20 决定 | 影响 |
|---|---|---|---|
| OD-1 | 5 分钟目标的口径/阈值：脚本化 init、从 `brew install` 到页面可交互；不含模型下载 | 接受 300s；首次真实交互另记 `OBSERVATIONAL` | B-11 的口径；未达阈值仍 FAIL，不得签认 |
| OD-2 | 产品容量假设 CAP-A1..CAP-A6（10k Decisions/50k events/5GB；冷启动/重建/查询/内存/磁盘阈值） | 采用 §9.4 默认值；如需放宽，仅调阈值，不删指标 | G-CAP |
| OD-3 | 授权一次有预算上限的真实计费 BYOK 合成请求（provider/模型/金额上限） | 延后至 PoC B 单独批准；未批准前真实成功用例保持 BLOCKED；fault endpoint 不需要计费授权 | B-30/B-34（真实成功）；B-35..B-38 不依赖 |
| OD-4 | 接受同用户恶意进程、浏览器扩展、root 为 out-of-scope；接受 Safari 非 Secure host-only fallback 的风险披露 | 接受并写入 UI/文档 | 安全承诺边界 |
| OD-5 | Vault 位置：首次由用户选择（默认建议 `~/Documents/Neral`）；MVP 只交付 Home/Decision/Outcome/Settings | 接受 | 产品范围 |
| OD-6 | 新公开仓/tap 名称与许可证 | 批准 `skago/neral-local`、`skago/homebrew-tap`、Apache-2.0 | 发布/法务 |

#### 10.3.4 外部资源/凭据前置条件（不是 Owner “决策”）

| ID | 前置条件 | 阻塞 |
|---|---|---|
| PR-1 | Apple Developer ID Application 证书、notarytool 凭据、CI secret 注入权限 | B-05/B-06/B-07 |
| PR-2 | 真实 OpenAI-compatible 测试账户/Key（与 OD-3 授权分开） | 真实 provider：B-16/B-29..B-32/B-34；B-33b；B-33a 不依赖；fault endpoint B-35..B-38 不依赖 |
| PR-3 | arm64 macOS CI runner 可用性（GitHub-hosted 或 self-hosted）与账户权限 | B 构建 |
| PR-4 | 新公开仓/tap 仓库创建与 release 权限 | B 发布 |
| PR-5 | 干净 arm64 Mac（最低支持 macOS + 最新 macOS）用于 A/B 验收 | A clean harness / B clean Mac |

缺少 PR 时，对应 Gate 状态必须是 `BLOCKED`，不能写成 PASS；PR 不是产品取舍，不需要 Owner 在“同意/不同意”之间选，只需要提供/授权资源。

### 10.4 Fallback 树

```text
Vite shim 不足
  → 定向 ADAPT-SOURCE（记录 diff）
  → 仍不足 → 停，评估 Next export/重写；不得静默扩大范围

Safari cookie 失败
  → 非 Secure host-only + SameSite=Strict + CSRF
  → 仍失败 → 显式 127.0.0.1 fallback（审查 + 披露），不静默

PyInstaller 失败
  → Nuitka
  → 仍失败 → 停，报告“无可发布 arm64 包”，不退回要求用户装 Python

Vault fsync 不足
  → F_FULLFSYNC + 父目录 fsync + snapshot
  → 仍不足 → 停，不引入数据库

Homebrew 升级不安全
  → 要求停止 Core 后升级；失败保留旧版本/Vault
  → 仍不安全 → 仅 tarball 分发，不承诺 brew upgrade

nonce 泄漏
  → 临时浏览器 profile/本机 IPC
  → 不允许永久 token/query string；仍失败 → 停
```

---

## 附录 A — CLI 退出码与 JSON 错误

| 码 | 含义 |
|---:|---|
| 0 | 成功 |
| 2 | 用法/参数错误 |
| 3 | 未初始化 |
| 4 | 已运行/实例冲突 |
| 5 | Vault/文件系统错误 |
| 6 | provider 错误 |
| 7 | 权限/安全错误 |
| 8 | 版本/协议不匹配 |
| 9 | 内部错误 |

`--json` 错误：

```json
{"ok": false, "code": "vault.locked", "message": "Vault is in use by another Core", "data": {"pid": 123}}
```

不得包含 Key、nonce、Vault 正文；路径可脱敏。

---

## 附录 B — 故障矩阵最小字段

每个 case 记录：

```json
{
  "id": "D-F09",
  "boundary": "event_append_partial",
  "injection": "write_half_line_then_exit",
  "runs": 3,
  "expected": {"committed_lost": 0, "committed_duplicated": 0, "torn_tail_quarantined": true},
  "observed": {"committed_lost": 0, "committed_duplicated": 0, "torn_tail_quarantined": true},
  "vault_hash_before": "hex",
  "vault_hash_after": "hex",
  "event_count_before": 10,
  "event_count_after": 10,
  "recovery_report": "recovery-reports/D-F09.json",
  "status": "PASS"
}
```

---

## 附录 C — 安全测试编号约定

- `C-01`..`C-40` 为必测；
- `C-X-*` 为补充/探索，不计入 PASS；
- 每个 case 记录浏览器/版本、请求原始头、响应状态/头、是否携带 cookie、是否有 mutation；
- 任何“浏览器行为不符合预期”都记录为观察，不自行解释为安全。

---

## 附录 D — 本计划不包含的内容

- 正式实现代码/迁移；
- 完整 Agent/LLM 移植；
- About Me、Pattern、Meaning、Relevant Past 完整面；
- `.app`/`.dmg`、App Store、后台常驻、自动更新、Windows/Linux；
- Cloud Auth/Billing/Quota/Admin/Feedback/Monitoring 的本地复用；
- 生产发布、公开 tap、公开 push/deploy/release；Phase 0 在本地 Local Git 仓的 candidate commit 不在此禁项内。

---

## 附录 E — 本轮工程审查修复映射

| # | 审查问题 | 修订位置 | 修订结果 |
|---:|---|---|---|
| 1 | torn-tail canonical log 恢复协议 | §4.6.1、§4.10、D-R01..D-R14 | 原始字节保留；prefix 校验；`F_FULLFSYNC`；atomic replace；父目录 fsync；activation marker；14 个切换边界崩溃测试与判定 |
| 2 | “PoC 代码一律 Phase 1 重写” | §3.1、§10.2、§9.3 G-X | fixtures/fault 工具为 POC-ONLY、evidence 为长期证据；apps/core/apps/cli/apps/web/packaging 为 production-shaped；通过质量/许可证/来源/测试 promotion gate 可晋升；未达门才重写 |
| 3 | 无数据库/纯文件容量与性能 Gate | §9.4、§9.1、§9.3、§3.2.1 | S0/S1/S2/S3；冷启动/索引重建/列表/详情/备份/内存/磁盘；CAP-01..CAP-11；指标进入 `manifest.capacity` 与 `gate.json.capacity`；CAP-A1..A6 产品假设 |
| 4 | 检查项状态体系与 C-08/C-38/C-39/B-11/Gate 矛盾 | §1.3、§7.7、§7.8、§8.10、§8.11、§9.3 | 四类状态；仅 REQUIRED 全 PASS 才 PASS；数据/远程写入/Key/nonce/CSRF/Origin 不可豁免；C-08/B-11 REQUIRED；C-38/C-39 仅披露；G-O 非 PASS 门 |
| 5 | 最小真实 BYOK provider PoC | §8.6.1、B-29..B-38、PR-2/OD-3 | 真实 provider：连接/鉴权/模型发现/一次成功/错误 Key/invalid model；fault endpoint：429/timeout/连接中断/partial stream/畸形响应/cancel，全部经同一生产 adapter；fault 不依赖 PR-2；真实成功 B-30/B-34 依赖 PR-2+OD-3；B-33 顶层 derived aggregate（B-33a sentinel 无 PR-2，B-33b 真实 Journey 依赖 PR-2；顺序 B-29..B-34 → B-33b → B-33a+B-33b → B-33） |
| 6 | next-intl shim 合同 | §6.3.1、A-15a..A-15h、§2.3 | `A-15` 仅作 derived aggregate、不计数；`A-15a..A-15h` 八项独立 REQUIRED；`A REQUIRED=24`；对照 `DecisionWorkspace.tsx` 的全部字面量与动态 `t`/`t.has` 调用逐项测试 |
| 7 | Vite 5 预设过时 major | §0.2、§6.2.1、TD-1 | 改为开工时仍受支持且与目标 Node 兼容的 major；lockfile + ADR-001 冻结；不继承 Vitest 传递的 5.x |
| 8 | D-1..D-10 分类混乱 | §10.3.1–§10.3.4、页眉、§3.3 | 拆为 TD/PC/OD/PR；D-8 改为 PR-1；只保留 OD-1..OD-6 为 Owner 产品决策 |
| 9 | GitHub Actions macOS runner 事实 | §8.4.1、B-01 | 官方 docs/changelog 核验（2026-11-20）；label/架构/规格/退役日期；`macos-15` 主用、`macos-latest` fallback；账户级 xlarge 可用性 `UNVERIFIED`；CI `uname -m` fail-closed |

**一句话总结**：Phase 0 不是“做个 demo”，而是用五个可失败、可复现、可签认的 PoC 与 G-CAP，证明“单进程 Python Core + 静态 PCOS 浏览器界面 + 纯文件 Vault + Homebrew arm64 分发”这条路线在数据、安全、复用、容量和分发五个方向都站得住；任何一项站不住，就停在 Phase 0，不进入实现。
