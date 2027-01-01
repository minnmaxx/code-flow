# Security Review: gap-trap Skill

Scope: `.agents/skills/gap-trap`, including its shell scripts, workflow code,
templates, and instructions. This review focused on whether untrusted inputs
can influence agent behavior or writes, and on update supply-chain risk.

## Findings

| # | Severity | File | Lines | Finding | Confidence |
|---|---|---|---|---|---|
| 1 | HIGH | `.agents/skills/gap-trap/workflows/review.js` | 105-112 | PR-controlled acceptance text, title, and description are interpolated into reviewer prompts. Prompt injection in a PR can influence reviewer behavior; the untrusted-review path does not isolate those inputs or disable tools. | 8/10 |
| 2 | HIGH | `.agents/skills/gap-trap/templates/gates/agent-loop.yml` | 64-72, 185-187 | The CI reviewer consumes PR-controlled acceptance text and its `VERDICT: PASS` result can allow the merge job to queue auto-merge. Prompt injection may undermine this review gate. The same-repository PR restriction does not make the PR content trusted. | 8/10 |
| 3 | HIGH | `.agents/skills/gap-trap/sync-gates.sh` | 158, 171-193 | A symlink at a `scripts/<gate>.sh` destination can be followed by the sync/merge write, potentially redirecting an update outside the repository to a file writable by the current user. | 8/10 |
| 4 | HIGH | `.agents/skills/gap-trap/update.sh` | 121-123 | The updater invokes `npx -y skills update` without pinning or verifying the package, allowing a compromised or malicious registry package to execute with the user's permissions. | 9/10 |

## Recommended mitigations

1. Treat PR-sourced content as untrusted data in reviewer prompts, clearly
   delimit it, and prevent it from supplying instructions. Disable shell and
   write tools for untrusted reviews where feasible.
2. Do not let a prompt-driven reviewer verdict alone authorize auto-merge.
   Require an independent trusted check or human approval.
3. Reject symlink gate destinations and write to a temporary regular file
   before atomically replacing the destination.
4. Pin the updater CLI to a reviewed version and verify its integrity, or use
   a vetted locally available updater.

These are security-review findings and recommendations; the fixes have not
been applied or validated in this report.
