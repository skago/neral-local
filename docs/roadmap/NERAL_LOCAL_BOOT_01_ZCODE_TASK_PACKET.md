# LOCAL-BOOT-01 — ZCode 本地仓 Bootstrap 任务包

| 项目 | 内容 |
|---|---|
| Task ID | `LOCAL-BOOT-01` |
| 文档状态 | `PROPOSED — PENDING DEEPSEEK PREFLIGHT REVIEW` |
| 编制角色 | Codex |
| 编制日期 | 2026-11-20 |
| 实施角色 | ZCode（唯一编码执行者） |
| 实施前 Gate | DeepSeek task-packet preflight review PASS |
| Owner 授权 | OD-1/OD-2/OD-4/OD-5/OD-6 于 2026-11-20 批准；OD-3 延后；PR-1..PR-5 just-in-time；本任务包获准进入 DeepSeek preflight。`LOCAL-GOV-00` 已由治理文档状态 `APPROVED — OWNER 2026-11-20` 记录；ZCode 仍须核验该文档 SHA 与状态。 |
| Cloud 基线 | `/Users/user/www.github.com/web-saas-template` @ `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |
| 目标本地仓 | `/Users/user/www.github.com/neral-local` |
| 公开远端 | 本任务禁止创建或连接；PR-4 尚未满足 |

> 本任务只建立 Neral Local 的本地 Git 仓、空产品边界、治理文件、开发工具合同、证据 schema、CI 骨架和可重复验证命令。它不实现任何产品能力，不执行 Phase 0 D/E/A/C/B/CAP，不产生公开仓或 release。

## 1. 权威输入与已批准决策

### 1.1 输入基线

ZCode 开始前必须核验以下文件内容与 SHA-256；任一不一致立即 `BLOCKED`，不得自行采用“最新内容”：

| 文件 | 预期 SHA-256 |
|---|---|
| `docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md` | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| `docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md` | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |

输入仓根规则：

- `/Users/user/www.github.com/web-saas-template/AGENTS.md`
- `/Users/user/www.github.com/web-saas-template/docs/factory/governance/AGENT_EXECUTION_CONTEXT.md`
- `/Users/user/www.github.com/web-saas-template/docs/factory/governance/PROJECT_STATE.md` 仅 Runtime State block

除上述权威输入及现有 Apache-2.0 `LICENSE` 外，不得从 Cloud 仓复制源码、配置、历史、测试 fixture、构建产物、密钥或用户数据。

### 1.2 Owner 已批准

| ID | 批准内容 | BOOT 影响 |
|---|---|---|
| OD-1 | 安装到页面可交互目标 300 秒，不含 Ollama 模型下载 | 记录到兼容/目标模板；BOOT 不测量 |
| OD-2 | 10,000 Decisions、50,000 events、5GB Vault，采用 CAP-A1..A6 | 记录到 PROGRAM_STATE；BOOT 不生成容量数据 |
| OD-4 | 同用户恶意进程、浏览器扩展、root 为 MVP OOS；Safari fallback 须由 PoC 证据支持并披露 | 记录威胁边界；BOOT 不实现 cookie/session |
| OD-5 | 首次选择 Vault，默认建议 `~/Documents/Neral`；MVP=Home/Decision/Outcome/Settings | 记录产品范围；BOOT 不创建真实 Vault |
| OD-6 | `skago/neral-local`、`skago/homebrew-tap`、Apache-2.0 | 允许正式初始化本地仓；仍不允许公开建仓/push |
| LOCAL-GOV-00 | 治理文档状态 `APPROVED — OWNER 2026-11-20` | BOOT 开始前核验治理文档 SHA 与 `APPROVED` 状态；不一致则 `BLOCKED` |

尚未批准/尚未提供：

- OD-3：延后至 PoC B 的真实付费 BYOK 用例前；本任务不得调用 provider。
- PR-1..PR-5：just-in-time；均不得写成 PASS。
- PR-4 不阻塞本地 `git init`、branch、commit 和离线验证，但阻止创建远端、push、release 和 Homebrew 发布。

## 2. 目标与完成定义

`LOCAL-BOOT-01` 只有同时满足以下条件才可由 ZCode 报告 `IMPLEMENTED`：

1. 在精确路径 `/Users/user/www.github.com/neral-local` 创建全新的本地 Git 仓，默认分支 `main`，无 remote。
2. 建立本文规定的 canonical 目录、最小文档和工具合同。
3. 把三份 roadmap（治理、Phase 0、本任务包）按输入/审核后 hash 原样复制进 Local 仓，并记录来源；不得修改其内容。
4. 建立 `evidence_schema_version = 1` 的机器可验证 schema、正负 fixtures 和验证命令。
5. 建立不发布、不部署、不读取 secret 的 CI 骨架；CI 实际运行状态必须为 `NOT_RUN`。
6. 建立结构、边界、schema、secret 和许可证检查；`make check` 本地通过。
7. 在 `poc/bootstrap` 形成一个 base commit 与一个 candidate commit，并生成绑定 candidate SHA 的本地 BOOT 证据。
8. 无 Cloud 实现源码、真实用户数据、密钥、数据库/Redis/Docker runtime、Node runtime server 或产品功能。
9. 提交完整交接报告，供 DeepSeek 独立结果审核；ZCode 不得自行宣布 `LOCAL-BOOT-01 PASS`。

## 3. 允许范围

### 3.1 允许创建的目标仓结构

```text
/Users/user/www.github.com/neral-local/
├── .github/
│   └── workflows/
│       └── ci.yml
├── apps/
│   ├── cli/README.md
│   ├── core/README.md
│   └── web/README.md
├── packages/
│   ├── product-ui/README.md
│   └── contracts/
│       ├── README.md
│       └── schemas/
│           ├── evidence-envelope.schema.json
│           ├── phase0-manifest.schema.json
│           └── phase0-gate.schema.json
├── storage/
│   └── filesystem/README.md
├── providers/README.md
├── packaging/README.md
├── tests/
│   ├── fixtures/evidence/
│   └── governance/
├── tools/governance/
├── poc/
│   ├── README.md
│   └── phase0/
│       ├── D-vault/
│       ├── E-runtime/
│       ├── A-web/
│       ├── C-security/
│       ├── B-release/
│       ├── fixtures/
│       └── tools/
├── docs/
│   ├── roadmap/
│   │   ├── NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md
│   │   ├── NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md
│   │   └── NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md
│   ├── governance/
│   │   ├── PROGRAM_STATE.md
│   │   ├── OWNER_DECISIONS.md
│   │   └── SOURCE_PROVENANCE.md
│   ├── compatibility/
│   │   └── COMPATIBILITY_MATRIX.md
│   └── evidence/
│       ├── README.md
│       └── runs/                  # gitignored raw runs
├── AGENTS.md
├── LICENSE
├── Makefile
├── README.md
├── SECURITY.md
├── CONTRIBUTING.md
├── pyproject.toml
├── uv.lock
├── package.json
├── package-lock.json
└── .gitignore
```

目录如果尚无实现文件，用范围明确的 `README.md` 保留；不得用空的伪实现、`pass` 函数或假健康端点填充。

### 3.2 允许编写的内容

- 仓库级说明、贡献规则、安全披露和 Agent 持久规则。
- 治理状态、Owner 决策记录、来源清单和兼容矩阵模板。
- JSON Schema、完全合成的正负 fixture、结构/边界/schema/secret 检查工具及其测试。
- `Makefile`、`pyproject.toml`、root `package.json`、lockfiles 和非发布 CI 骨架。
- BOOT 本地原始证据和交接报告。

所有检查工具属于 governance/bootstrap 工具，不得夹带产品业务逻辑。

## 4. 明确禁止

- 不得修改 `/Users/user/www.github.com/web-saas-template` 中的任何文件；它在本任务中只读。
- 不得创建 GitHub 仓库、remote、PR、issue、tag、release、Homebrew tap 或公开 URL。
- 不得 commit/push/deploy Cloud 仓；不得在 Local 仓 push。
- 不得实现 CLI 命令、FastAPI Core、Vault、event journal、静态 Web、React 组件、provider adapter、Keychain、session、security 或 packaging。
- 不得复制 Cloud 产品源码、Git 历史、私有配置、`.env`、fixture、截图、构建产物或 node_modules。
- 不得安装/启动 PostgreSQL、SQLite、Redis、Docker、Node server 或后台服务。
- 不得调用 Ollama、OpenAI-compatible provider、真实网络 API 或产生费用。
- 不得创建 `~/Documents/Neral` 或任何真实 Vault；测试 fixture 只能位于新仓内且完全合成。
- 不得把 PR-1..PR-5、CI、clean Mac、签名、公证、浏览器测试或任一 PoC 写成 PASS。
- 不得自行改变目录、版本模型、角色边界、检查数量或 Gate。

遇到需要越界的情况，停止并报告 `BLOCKED`，由 Codex重新制定任务。

## 5. 开发工具合同

### 5.1 构建与运行边界

| 层 | BOOT 默认 | 说明 |
|---|---|---|
| Python build/dev | CPython 3.12 + `uv` + `pyproject.toml`/`uv.lock` | 只用于开发/构建；用户发行物不得要求 Python |
| JavaScript build/dev | Node 24 + npm workspaces + `package-lock.json` | 只用于构建；BOOT 不引入 Vite/React，PoC A 再冻结版本 |
| Runtime | 本任务无 runtime | 不得启动任何长期进程 |
| Schema | JSON Schema Draft 2020-12 | `evidence_schema_version=1` |
| Automation | `make` 作为稳定入口 | 具体实现可调用锁定的 Python dev 工具 |

`pyproject.toml`：

- `requires-python = ">=3.12,<3.13"`；
- BOOT 不声明产品 runtime dependency；
- dev dependency 只允许 schema 验证和测试所需的最小集合，例如 `jsonschema`、`pytest`、`ruff`；
- 生成并提交 `uv.lock`，不得使用未锁版本完成证据 run。

`package.json`：

- `private: true`；
- 配置 `apps/*`、`packages/*` workspaces；
- `engines.node` 约束 Node 24；
- BOOT 不添加 React、Vite、Next、Supabase、analytics 或产品 runtime dependency；
- 生成并提交 `package-lock.json`，即使当前 workspace 只有元数据。

如果主机缺少 Python 3.12、uv、Node 24 或 npm：

- 只报告缺失和建议安装命令；
- 未经另行授权不得使用 Homebrew 安装或更改全局工具；
- 无法完成锁文件或检查时报告 `BLOCKED`，不能伪造结果。

### 5.2 Make 合同

`make help` 必须列出并解释：

```text
make check
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
```

`make check` 必须按固定顺序调用其余五项，并在任一失败时非零退出。所有命令必须可以从全新 checkout 在安装锁定 dev dependencies 后重复执行；不得依赖 Cloud 仓、用户 Vault、网络 provider 或环境 secret。

## 6. 文档与权威转移

### 6.1 三份 roadmap

ZCode 将以下三份文档复制到 Local 仓 `docs/roadmap/`：

1. 治理方案：保持 §1.1 记录的完整输入 SHA。
2. Phase 0 计划：保持 §1.1 记录的完整输入 SHA。
3. 本任务包：保持 DeepSeek preflight review 后的最终 SHA；不得使用 pre-review 草稿。

复制后在 `SOURCE_PROVENANCE.md` 记录：

- Cloud 仓内相对路径（不得写 `/Users/...` 等主机绝对路径）；
- Cloud base commit；
- 复制时间；
- 完整 SHA-256；
- `copied_without_cloud_git_history: true`；
- `contains_cloud_implementation_source: false`；
- 从本地仓 candidate commit 起，Local 副本为后续 Local 执行权威；Cloud 副本只作为创建来源/集成参考。

### 6.2 PROGRAM_STATE 初始内容

必须只记录当前状态：

```text
LOCAL-GOV-00: APPROVED — per governance document status OWNER 2026-11-20
LOCAL-BOOT-01: IMPLEMENTING（candidate 生成后为 IMPLEMENTED_PENDING_REVIEW）
LOCAL-P0-D/E/A/C/B/CAP/X: NOT_STARTED
LOCAL-P1-MVP: NOT_STARTED
LOCAL-RC-01: NOT_STARTED
OD-1/2/4/5/6: APPROVED
OD-3: DEFERRED_TO_P0_B
PR-1..PR-5: NOT_PROVIDED / JUST_IN_TIME
public_remote: NOT_CREATED
public_release: NOT_CREATED
```

不得复制 Cloud 的 PROJECT_STATE 历史。

### 6.3 OWNER_DECISIONS

逐项记录 Owner 于 2026-11-20 批准的 OD-1/2/4/5/6 原意，明确 OD-3 延后、PR just-in-time。不得写入聊天系统内部标识或任何凭据。

### 6.4 COMPATIBILITY_MATRIX 模板

建立机器可读值清晰的 Markdown 表：

| 字段 | BOOT 值 |
|---|---|
| Local version | `UNRELEASED` |
| protocol_version | `NOT_FROZEN — LOCAL-P0-E` |
| Vault schema read/write | `NOT_FROZEN — LOCAL-P0-D` |
| contracts version | `NOT_RELEASED` |
| product-ui version | `NOT_RELEASED` |
| minimum/maximum verified macOS | `NOT_VERIFIED — LOCAL-P0-B` |
| provider types | `NOT_VERIFIED — LOCAL-P0-B` |
| upgrade/rollback | `NOT_VERIFIED — LOCAL-P0-B` |
| evidence_schema_version | `1` |

禁止用 `0.0.0`、`1` 或其他看似已冻结的假版本代替 `NOT_FROZEN/NOT_RELEASED`。

## 7. Evidence Schema 合同

### 7.1 Common evidence envelope

`evidence-envelope.schema.json` 使用 Draft 2020-12，至少要求：

```text
evidence_schema_version = 1
task_id
run_id
started_at
finished_at
repository
branch
base_sha
candidate_sha
environment { os, os_version, architecture, python, node, npm, uv }
commands[] { command, exit_code, stdout_path, stderr_path, started_at, finished_at }
artifacts[] { path, sha256, size_bytes }
checks[] { id, class, status, evidence[] }
status = PASS | FAIL | BLOCKED | NOT_RUN
```

约束：

- SHA 必须是 40 位小写 Git SHA；artifact SHA-256 必须为 64 位小写十六进制；
- 时间必须是带时区 RFC 3339；`finished_at >= started_at` 由验证工具补充检查；
- `class` 只能是 `REQUIRED/OBSERVATIONAL/EXCEPTION_ELIGIBLE/OUT_OF_SCOPE_ASSERTION`；
- `checks[].status` 必须按 class 校验：REQUIRED=`PASS|FAIL|BLOCKED|NOT_RUN`；OBSERVATIONAL=`PASS|FAIL|INFO`；EXCEPTION_ELIGIBLE=`PASS|FAIL|WAIVED`；OUT_OF_SCOPE_ASSERTION=`DISCLOSED|NOT_APPLICABLE`；
- 只要任一 REQUIRED 不是 PASS，envelope 顶层不得为 PASS；
- 路径必须相对证据 run 根，禁止绝对路径和 `..`；
- secret、环境变量值和命令完整环境不得进入 envelope。

### 7.2 Phase 0 manifest schema

`phase0-manifest.schema.json` 必须忠实实现 Phase 0 计划 §9.1 的 manifest 合同与条件 `capacity` schema：

- `manifest_schema_version = 1`；
- `evidence_schema_version = 1`；
- `poc` 只允许 `D/E/A/C/B/CAP`；
- D/A/B 的 capacity 可选但若存在必须为 full；
- E/C 的 capacity 若存在只能为 `NOT_APPLICABLE`；
- CAP 必须具有 full capacity；
- 不得把 BOOT envelope 伪装成某个 PoC manifest。

如果计划 Markdown 的示例与可执行 JSON Schema之间存在无法无歧义转换的冲突，停止并报告 Codex；不得擅自改合同。

### 7.3 Phase 0 gate schema

`phase0-gate.schema.json` 必须忠实实现 Phase 0 计划 §9.2 的 `gate.json` 合同，至少固定：

- `evidence_schema_version = 1`；
- `blocking_gates` 精确为 `G-D/G-E/G-A/G-C/G-B/G-CAP/G-X`；
- `required_checks.total = 171`；
- `all_checks.total = 175` 及四类计数；
- capacity 始终存在并由 CAP run 汇总；
- 任一 REQUIRED 为 `failed/blocked/not_run > 0` 时，最终 Gate 不得为 PASS。

`required_checks.total=171` 属于 gate 汇总，不得错误塞入单次 PoC manifest schema。

### 7.4 Fixtures 和测试

至少建立：

- 一个合法 BOOT evidence envelope；
- 一个非法 `evidence_schema_version`；
- 一个非法 SHA；
- 一个绝对路径/`..` 路径攻击；
- 一个 REQUIRED FAIL 但顶层 PASS；
- 一个 OBSERVATIONAL=INFO 的 envelope（不得使顶层变 FAIL）；
- D 的合法最小 manifest；
- CAP 缺失 capacity；
- E 携带 full capacity；
- CAP 的合法 full capacity；
- 一个合法的初始 `gate.json`（全部 `not_run`，最终状态不是 PASS）；
- 一个非法的 `required_checks.total != 171`；
- 一个存在 blocked/not_run 却宣称 Gate PASS。

测试必须证明正例通过、每个负例因预期规则失败；不得只证明 JSON 可以解析。

## 8. 边界、secret 与结构检查

### 8.1 `validate-structure`

- 精确检查 §3.1 所有要求路径；
- 检查三份 roadmap 和 provenance hash；
- 检查无 Git remote；
- 检查默认分支/当前分支符合 §10；
- 检查 raw evidence runs 被 gitignore，但 `docs/evidence/README.md` 被跟踪。
- `.gitignore` 必须至少忽略 `node_modules/`、`.venv/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`dist/`、`.DS_Store` 和 `docs/evidence/runs/`；`make check` 后不得因工具缓存产生未跟踪变更。

### 8.2 `lint-boundaries`

机器检查至少覆盖：

- 不存在 `Dockerfile`、`docker-compose*`、`.env*`、数据库文件、Redis 配置；
- Python product runtime dependencies 为空；
- JS product dependencies 不含 Next/Supabase/Auth/Billing/Sentry/PostHog/analytics；
- 不存在 Cloud 源路径镜像或 symlink/submodule/subtree；
- 不存在启动 Node server、DB、Redis 或 Docker 的脚本；
- `apps/*` 只有 README，尚无产品实现；
- Local 仓 Git 历史只有本仓 bootstrap commits，不含 Cloud history。

文档中描述禁用技术的文字不能造成误报；检查必须针对文件类型、依赖清单和可执行脚本。

### 8.3 `scan-secrets`

至少扫描：

- PEM/private key headers；
- 常见 provider/API token 前缀；
- AWS/GitHub/OpenAI-compatible secret 形态；
- `.env`、credentials、keychain dump、authorization/cookie 值；
- URL query 中的 `key/token/nonce`。

测试 fixture 只能使用明确无效的 sentinel，例如 `TEST_ONLY_NOT_A_REAL_KEY`，且 secret scanner 对 sentinel 的处理必须有注释和测试，不能全局关闭规则。
文档中的防御性字段名/示例（如 `nonce`、`authorization` 说明）不能被简单文本扫描误报；scanner 必须区分代码/配置/fixture 与文档，并保留逐路径 allowlist 和证据；任何真实 secret 形态仍必须失败。

### 8.4 许可证和来源

- `LICENSE` 必须与 Cloud 仓现有 Apache-2.0 license 字节一致，或使用标准 Apache-2.0 完整文本并记录来源/hash；
- `SOURCE_PROVENANCE.md` 必须证明仅复制三份文档和 license；
- 不得声称 product-ui/contracts 已完成 Cloud→Local 所有权转移；BOOT 时二者只是空边界，实际转移只能在 G-X。

## 9. CI 骨架

`.github/workflows/ci.yml` 只建立未来验证骨架：

- `permissions: contents: read`；
- 禁止 `pull_request_target`、deployment、release、package publish、secret context；
- arm64 macOS job 使用计划指定候选 label，并将 `test "$(uname -m)" = arm64` 作为第一条业务检查；
- 安装 Node 24、Python 3.12、uv 和锁定 dev dependencies 后运行 `make check`；
- action 版本/runner 可用性在注释和 PROGRAM_STATE 中标记 `PROVISIONAL/NOT_RUN`；
- 本任务不创建 remote，所以不得声称 workflow 已运行。

如果无法在不查询外部状态的情况下冻结 action commit SHA，可在 BOOT 使用明确标记的 major tag 骨架，并在 `LOCAL-P0-B` 供应链 Gate 前要求 pin 到审核过的不可变 SHA；不得写成供应链已通过。

## 10. Git 与证据步骤

### 10.1 前置安全检查

ZCode 必须先：

1. 核验目标路径不存在。
2. 如果目标路径已存在，无论是否为空，立即 `BLOCKED`；不得删除、覆盖、移动或复用。
3. 核验治理文档 SHA 与状态 `APPROVED — OWNER 2026-11-20`；缺失或不一致则 `BLOCKED`，不得创建目录。
4. 核验 Cloud 输入 hash 和 base commit。
5. 记录 `uname -m`、`sw_vers`、Python/uv/Node/npm/make/git 版本；缺失工具按 §5 处理。

### 10.2 本地 Git 流程

```text
mkdir /Users/user/www.github.com/neral-local
git init -b main
git commit --allow-empty -m "chore: initialize neral-local repository"
git switch -c poc/bootstrap
完成所有 BOOT 文件与验证
git add 精确文件
git commit -m "chore: bootstrap neral-local governance and tooling"
```

- 不得设置 remote；`git remote -v` 必须为空。
- 不得修改 global Git config；若缺少 author identity，报告 `BLOCKED`，不虚构身份。
- 第一条空 commit 是 `base_sha`；第二条是 `candidate_sha`。
- candidate commit 后不得 amend/rebase/force-push。
- 证据 run 在 candidate commit 后生成到 `docs/evidence/runs/LOCAL-BOOT-01/<run_id>/`；该目录被 gitignore，不改变 candidate。
- 接受后的证据封存属于后续任务，本轮不得创建第三个“修饰性” commit 隐藏 dirty/evidence 状态。

## 11. 验证与证据

### 11.1 必跑命令

ZCode 必须从 Local 仓根运行并保存原始 stdout/stderr/exit code：

```text
git status --short
git branch --show-current
git log --oneline --decorate --all
git remote -v
git submodule status
uname -m
sw_vers
python3.12 --version
uv --version
node --version
npm --version
make help
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
git diff --check HEAD^ HEAD
git status --short --untracked-files=all
```

补充取证：

```text
find . -type l -print
find . -type f -not -path './.git/*' -not -path './docs/evidence/runs/*' -print | LC_ALL=C sort
git ls-files
git grep -nE 'postgres|sqlite|redis|docker|next|supabase|billing|sentry|posthog' -- ':!*.md' || test $? -eq 1
git grep -nE 'BEGIN .*PRIVATE KEY|api[_-]?key[[:space:]]*[:=]|authorization[[:space:]]*[:=]|cookie[[:space:]]*[:=]' || test $? -eq 1
shasum -a 256 docs/roadmap/*.md LICENSE
```

对文档内合理提及的禁用技术只作人工分类，不得用“零命中”伪装边界审查。`git grep` 的 exit 1 表示无匹配；exit 2（搜索错误、路径错误等）必须失败，不能被 `|| true` 吞掉。

### 11.2 BOOT checks

BOOT evidence envelope 至少包含：

| ID | Class | PASS 条件 |
|---|---|---|
| BOOT-01 | REQUIRED | 目标是全新本地仓；Cloud repo 未修改 |
| BOOT-02 | REQUIRED | main base + `poc/bootstrap` candidate；无 remote |
| BOOT-03 | REQUIRED | canonical 目录/文件全部存在 |
| BOOT-04 | REQUIRED | 三份 roadmap 来源和 hash 正确 |
| BOOT-05 | REQUIRED | PROGRAM_STATE/OWNER_DECISIONS/compatibility 内容正确 |
| BOOT-06 | REQUIRED | evidence envelope schema 正负测试通过 |
| BOOT-07 | REQUIRED | Phase 0 manifest/gate schema 正负测试通过 |
| BOOT-08 | REQUIRED | `make check` 通过且可重复运行 |
| BOOT-09 | REQUIRED | 无 Cloud 源码/历史/symlink/submodule |
| BOOT-10 | REQUIRED | 无 DB/Redis/Docker/Node runtime/产品实现 |
| BOOT-11 | REQUIRED | secret scan 通过；无真实数据/凭据 |
| BOOT-12 | REQUIRED | Apache-2.0 与 provenance 正确 |
| BOOT-13 | REQUIRED | CI 骨架 fail-closed 且无写权限/发布路径 |
| BOOT-14 | REQUIRED | raw evidence 路径/hashes/envelope 可复核 |
| BOOT-15 | REQUIRED | PR/PoC/CI/发布状态诚实为 NOT_RUN/BLOCKED |

任何 REQUIRED 不是 PASS，ZCode 顶层状态必须是 `BLOCKED`，不得报 `IMPLEMENTED`；失败项必须逐项列入报告，不能自定义“部分完成”状态。

### 11.3 必须明确为 NOT_RUN/BLOCKED

- GitHub-hosted CI：`NOT_RUN — no remote`。
- PR-1 Apple signing/notary：`NOT_RUN`。
- PR-2 real provider account/Key：`NOT_PROVIDED`。
- PR-3 arm64 CI entitlement：`NOT_VERIFIED`。
- PR-4 remote/release permission：`NOT_PROVIDED`。
- PR-5 clean arm64 Macs：`NOT_PROVIDED`。
- D/E/A/C/B/CAP/X：全部 `NOT_STARTED`。
- 真实 provider/费用：`NOT_RUN / ZERO CALLS / ZERO COST`。
- public repo/tap/release/deploy：`NOT_CREATED`。

## 12. ZCode 实施报告合同

ZCode 结束时必须按以下格式报告；没有内容写 `无`：

```text
Task ID: LOCAL-BOOT-01
Role: ZCode
Status: IMPLEMENTED | BLOCKED
Repository / worktree:
Branch:
Base commit:
Candidate commit:
Applicable plan/contract SHA-256:

本轮范围：
本轮上下文：
完成内容：
修改/创建文件：
执行命令与逐项结果：
原始证据路径与 SHA-256：
BOOT-01..BOOT-15 结果：
采用的 Owner 决策：
PR-1..PR-5 状态：
偏离计划之处：
已知失败/阻塞：
明确未完成：
风险与回滚：

下一角色：DeepSeek
下一步目标：独立审核 LOCAL-BOOT-01 candidate 与原始证据
完整下一角色 Prompt：
```

报告还必须包含：

- Cloud 仓执行前后 `git status --short` 的目标文件对比，证明未修改；
- Local 完整 tracked file inventory 和未跟踪/ignored evidence 说明；
- `git remote -v` 原始空输出；
- candidate SHA、所有 artifact SHA、任务包 SHA；
- 工具缺失、网络访问或与计划不一致的任何事实；
- 不得把 ZCode 自测写成 DeepSeek review、Codex Gate 或 Owner acceptance。

## 13. 回滚

- 本任务只新建精确目标 `/Users/user/www.github.com/neral-local`，不修改 Cloud/生产/用户数据。
- ZCode 不得自行执行删除回滚。若任务失败，保留目录和证据，报告准确路径，由 Owner/Codex决定是否归档或删除。
- 不得使用 `rm -rf`、`git reset --hard`、force-push 或覆盖既有目录。

## 14. Gate 与后续角色

1. 本任务包先由 DeepSeek进行 preflight review。
2. DeepSeek可修本文计划/合同缺陷，但不得创建 Local 仓或写实现代码。
3. 只有 `LOCAL-BOOT-01 TASK PACKET REVIEW PASS` 后，Codex 才把审核后的完整任务包交给 ZCode。
4. ZCode完成后，DeepSeek独立审核 candidate/diff/evidence。
5. DeepSeek结果审核通过后，Codex才能把 `LOCAL-BOOT-01` 记为工程审核通过并制定 `LOCAL-P0-D`。

当前禁止直接启动 ZCode。

## Appendix A — DeepSeek Preflight Review Prompt

```text
你是 DeepSeek，承担 Neral Local 的计划/合同审核角色。本轮任务是 LOCAL-BOOT-01 task packet 实施前审核。只审核并在必要时修复任务包，不创建 Local 仓、不写实现代码、不启动 ZCode。

工作区：/Users/user/www.github.com/web-saas-template
Cloud base：a710122a2ca8e75c4d1f22e8e9176b7f182785cd
主审文件：docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md

权威输入：
1. 根 AGENTS.md。
2. docs/factory/governance/PROJECT_STATE.md 的 Runtime State block。
3. docs/factory/governance/AGENT_EXECUTION_CONTEXT.md。
4. docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md，预期 SHA-256 c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa。
5. docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md，预期 SHA-256 以本任务包 §1.1 为准。
6. Owner 2026-11-20 明确批准 OD-1/OD-2/OD-4/OD-5/OD-6；OD-3 延后到 B；PR-1..PR-5 just-in-time；批准制定任务包但必须先经 DeepSeek 审核。

审核目标：
- 判断任务包是否能让 ZCode 建立一个最小、可审计、无产品实现的本地 neral-local 仓。
- 检查目录、工具合同、schema、fixtures、CI 骨架、Git base/candidate/evidence 流、边界扫描、secret 扫描、来源/许可证、状态文档和交接合同是否完整且相互一致。
- 检查 BOOT 没有提前实现 D/E/A/C/B/CAP/X，没有要求 public remote/真实 provider/签名/clean Mac，也没有把未运行项目写成 PASS。
- 检查不修改 Cloud 仓、目标路径已存在时 fail closed、工具缺失时不擅自安装、失败时不自行删除等安全边界。
- 检查 ZCode 是唯一实施者；DeepSeek只修任务包，Codex仍是 Gate 总控。

重点核验：
1. 输入 SHA、Owner 决策与当前文件是否一致。
2. canonical 仓结构是否与治理和 Phase 0 §3.1 一致。
3. Node 24/Python 3.12/uv/npm 是否只属于 build/dev，BOOT 是否错误引入产品 runtime dependency。
4. evidence envelope 与 Phase 0 manifest schema 是否被混淆；171 REQUIRED 是 Phase 0 总数，不是 BOOT check 数。
5. base empty commit → poc/bootstrap candidate → gitignored raw evidence 是否避免 candidate SHA 循环，同时仍可复核。
6. 三份 roadmap 的复制、hash 与 Local 权威转移是否明确，不复制 Cloud Git 历史/源码。
7. CI 无写权限、无发布、无 secret、未实际运行；runner/action 未验证状态是否诚实。
8. `git diff --check HEAD^ HEAD`、secret grep、boundary scan 等命令是否安全、可执行且不会把文档合理文本误判为实现。
9. 目标路径 `/Users/user/www.github.com/neral-local` 已存在时是否停止，绝不覆盖或删除。
10. ZCode 报告是否包含完整上下文、commands、hash、BOOT-01..15、PR 状态与下一角色完整 Prompt。

修改权限：
- 只允许修改 docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md。
- 若任务包与已批准治理/Phase 0 存在明确冲突，报告冲突；不得修改两份已批准权威文档。
- 禁止修改实现、AGENTS.md、PROJECT_STATE.md 或其他文件。
- 禁止创建 /Users/user/www.github.com/neral-local。
- 禁止 commit/push/deploy/release、真实 provider、付费调用或全局工具安装。

审核方法与证据：
- 直接核验文件，不只复述 Codex 摘要。
- Findings 按严重级排序，给出精确行号、影响和修复。
- 无争议的任务包缺陷可直接最小修复，再重新核验。
- 运行 git diff --check、git status --short、wc -l、shasum -a 256，并报告主审文件修改前后状态；未跟踪文件不能用空的 git diff 冒充证据。
- 确认治理/Phase 0 两个权威输入 hash 未变化。

通过条件：
- OPEN finding = 0；
- ZCode 可按单一解释执行；
- 所有越界、 destructive、公开发布和未满足前置均 fail closed；
- 明确结论为 LOCAL-BOOT-01 TASK PACKET REVIEW PASS。

PASS 只表示任务包可交给 ZCode，不表示 BOOT 已实现、PoC 已执行、工程 Gate 已关闭或 Owner 已验收。

输出必须使用：
Task ID / Role / Status / Repository / Branch / Base commit / Candidate commit / Applicable plan SHA；
本轮范围 / 本轮上下文 / Findings / 完成修复 / 修改文件 / 命令结果 / hash / Owner 决策 / 偏离 / 阻塞 / 未完成 / 风险回滚；
下一角色必须为 Codex，由 Codex 核验审核结果后再交付 ZCode；附完整下一角色 Prompt。
```
