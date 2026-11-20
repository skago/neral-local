# Source Provenance

Copied at: `2026-11-20T23:44:45+0800` (Asia/Shanghai)
Cloud base commit: `a710122a2ca8e75c4d1f22e8e9176b7f182785cd`

| Local path | Cloud-relative source path | SHA-256 |
|---|---|---|
| docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md | docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md | docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md | docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md | `848a0fa0081139ed6b178632fa9745bff5ea0d063f120a43fcf123ce558d1f3d` |
| LICENSE | LICENSE | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` |

```text
copied_without_cloud_git_history: true
contains_cloud_implementation_source: false
copied_documents_only: governance, phase0 plan, boot task packet, LICENSE
```

Only the files above were copied. No Cloud source, history, fixtures, user data,
screenshots, build artifacts, private configuration, or credentials were copied.

After the Local candidate commit, the Local copies are the Local execution
authority. Cloud copies remain creation-source and integration references only.
No Cloud→Local product-ui/contracts ownership transfer is claimed at BOOT; that
can only be evaluated at G-X.

## External Preflight Review

- Reviewer: DeepSeek
- Task packet SHA-256: `848a0fa0081139ed6b178632fa9745bff5ea0d063f120a43fcf123ce558d1f3d`
- Result: `LOCAL-BOOT-01 TASK PACKET REVIEW PASS`
- Scope: task-packet preflight only; this is not Boot implementation, PoC
  execution, a Codex Gate, Owner acceptance, or release authorization.

## Corrective Provenance (LOCAL-BOOT-01-R1, 2026-11-21)

- Corrective review source: the independent review of candidate
  `c70f10dbbf85d985d4e5f03a5a66340dcc0de7f8` (evidence
  `d717b072a02b7e8f6420b5910d56466a77796045c2bcfacc405442c80902e4c5`)
  found Phase 0 §9.1/§9.2 schema contract defects; findings were carried into
  the LOCAL-BOOT-01-R1 task.
- Owner decision: OD-BOOT-GIT-01 (recorded in OWNER_DECISIONS.md) approved the
  corrective Git contract — history `1351503` → `5022666` → `c70f10d` plus one
  corrective commit; no amend/rebase/force-push.
- The original copied sources and hashes in the table above are unchanged by
  this corrective round; nothing was re-copied from the Cloud repository, and
  the Cloud repository itself was not modified.

## R2 Corrective Provenance (LOCAL-BOOT-01-R2, 2026-11-21)

- R2 corrective review source: the independent review of the R1 candidate
  `0df9e6459ec063f994ecbb593a6aea1a190ec547` (evidence
  `fda1f9bd1ce189dcbaf7a16f5edb40dbea1a28962325e50c54cfba948536b384`) found
  evidence path/integrity, BOOT-02 proof, tests/README pollution, and
  validator defects; findings were carried into the LOCAL-BOOT-01-R2 task.
- Owner decision: OD-BOOT-GIT-02 (OWNER_DECISIONS.md) approved the fifth
  corrective commit with the same subject; the failed-evidence registry for
  R1 was added under OD-BOOT-GIT-02's authorization.
- The original copied sources and hashes in the table above remain unchanged
  by this round; nothing was re-copied from the Cloud repository, and the
  Cloud repository itself was not modified.
