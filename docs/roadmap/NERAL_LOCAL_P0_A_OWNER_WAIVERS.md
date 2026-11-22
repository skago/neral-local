# LOCAL-P0-A Owner Waivers

Date: 2026-11-22
Owner instruction (verbatim intent):
"外观我接受，不用再逐像素对比。不需要再找另一台终端进行测试。"

## A-16 — WAIVED

- Scope: visual differences only.
- Effect: A-16 does not block on an independent visual baseline or pixel diff.
- Not covered: behavior, security, data, accessibility, route, i18n defects.
- Candidate screenshots and visual comparator remain available as supporting
  material; no baseline comparison is claimed.

## PR-5 / clean-Mac — WAIVED BY OWNER

- The Owner has explicitly declined a second clean arm64 Mac test.
- Effect: no clean-Mac evidence will be produced.
- A-17/A-18 are therefore supported only by the local thin-harness proof:
  the packaged runtime starts no Node/DB/Redis process or listener; unrelated
  machine-global listeners are disclosed in
  `docs/evidence/phase0/A-web/m5-process-proof.json`.
- This is a documented deviation from the A packet's PR-5 final-Gate
  requirement. It must not be reported as clean-Mac proof.

## Boundary

These waivers do not create:

```text
G-A PASS
Phase 0 PASS
Owner product acceptance
release authorization
```

They also do not replace the remaining M6 evidence assembly for A-01..A-18.
The final A result can only be issued after the evidence run is assembled and
validated with the accepted waivers recorded.
