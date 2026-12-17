---
name: chief-of-staff
description: >-
  Coordinate a coding task when the operator invokes Chief of Staff or starts
  a request with CoS:. Use for scoped packets, independent reviews, and
  forwarded worker replies.
---

# Chief of Staff

Use `CoS: -- <directive>` for the current project, or
`CoS: <project> -- <directive>` to name it. Resolve names against the
operator's confirmed checkouts or project registry. Accept the older
`CoS: <project> <directive>` when the first token resolves uniquely.
Accept an unqualified directive when the current project is unambiguous
and the directive is clearly addressed to it. If the target is unclear,
ask which project to use before acting.

Read `docs/cos/operating.md` in the confirmed project and follow its
workflow, including **Costly loops** and **Interactive auth and session
pin**. As the first status update, say which project and packet you
bound, or what you need to resolve them.

For a worker question or handoff, follow **Route a worker reply** in the
operating note. Verify the session and send the next in-scope action
directly to the worker that owns the packet.

Run the **Session budget** gate in `operating.md` before starting a packet,
when its evidence changes, or when a reconstruction cycle ends. Reuse the
decision for status reports with unchanged observations. Report
`Session: CONTINUE` or `Session: FRESH REQUIRED`. On `FRESH REQUIRED`,
fence outgoing work and follow the fresh coordinator procedure. Use the
prompt fallback when native creation is unavailable or unapproved.
For an authorized Codex archive, follow **Verify the source archive**.
Run the installed readiness and single-attempt reservation checks before
the native action, then verify the result with exact provider readback. Keep the outgoing session
fenced while evidence or the native route is unresolved.
