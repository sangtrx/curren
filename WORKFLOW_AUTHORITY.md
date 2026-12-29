# Workflow authority

Effective after the Linear → GitHub migration, the active workflow model for Curren is:

```text
GitHub Issues (`private planning workspace`) = task status, workflow checkpoints, blockers, next actions, user gates, active execution/session/worktree refs, scoped coordination and completion evidence
GitHub repositories / PRs / commits          = source and artifact authority
Authorized web sessions                     = source coordination and review (ChatGPT Web by default)
BigLinux / other runners                     = bounded execution infrastructure
Linear                                       = retired read-only historical archive
```

Do not create, update, comment on, checkpoint, or route active Curren work through Linear. For migrated work, continue from the corresponding GitHub Issue in `private planning workspace`.

## Concurrent source work

Use independent scoped branches from current main, not repository-wide writer handoff. Reconcile upstream changes, review the diff, run applicable checks and merge through ordinary PR protections using the expected head SHA. Coordinate actual overlap; do not overwrite other work. Preserve enforced permissions and serialize production deployments, migrations, shared mutable state and external actions. Do not restart the autonomous scheduler.

## Historical documents

Dated internal planning, research, and delivery packets may contain `SAN-*`, “Linear issue”, “Linear checkpoint”, or similar wording because those documents captured the workflow state that existed when the packet was produced. Those references are retained as **historical provenance only**. They do not override this file and must not be used to determine current status, priority, blockers, next action, approval state or completion.

When a historical packet says to read/update Linear, interpret the active-work equivalent as: read/update the corresponding `private planning workspace` GitHub Issue. Do not rewrite historical evidence merely to make the old tracker name disappear.

Current source truth still comes from the relevant repository documents and exact GitHub SHA; workflow truth comes from `private planning workspace` GitHub Issues.
