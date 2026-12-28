# HumanGate

**Human-approved multi-agent operations for independent creators.**

AI agents can now draft, schedule and publish content across platforms.
What they cannot be trusted with yet is the last mile: *did the human
actually approve this, did the executor actually do it, and where is
the proof?*

HumanGate is a small open-source workflow core that puts a human gate
and an evidence gate between agent intention and public action. It was
distilled from running real multi-agent creator operations (multiple
agents, multiple platforms, daily queues) and the failures that came
with them:

- A coordinator relayed an approval, the executor never marked the
  items, and "approved" was reported as "done". → **Approval ≠ execution.**
- A platform showed a "published successfully" toast, but the item
  never appeared in the content list. → **A toast is not proof; the
  platform's own list must show the item and grow by exactly one.**
- The same song / asset nearly entered a daily queue twice.
  → **De-duplication at intake, before scheduling.**
- Nobody could answer "how many days of inventory do we have?"
  → **Runway is computed from approved inventory, not guessed.**
- An agent "self-improving" its playbook daily drifted the strategy.
  → **Self-improvement is rate-limited (≤2 small changes/day), every
  change is read back after writing, and reviewed after 7 days.**
- A relayed instruction quietly re-classified a category the human
  never named. → **Instructions are stored verbatim in a hash-chained
  audit log; coordinators may not widen them.**

## What it is / is not

- ✅ Approval state machine: `draft → pending → approved → dispatched
  → executor-confirmed → verified`, with illegal transitions refused.
- ✅ Evidence gate for "published" (list visibility + count +1 + URL).
- ✅ Asset de-duplication, queue runway calculation, improvement budget.
- ✅ Append-only, hash-chained audit log.
- ❌ No platform automation, no credential handling, no auto-posting,
  no engagement manipulation. Executors (agents or humans) act outside
  HumanGate and report back with evidence.

## Quick start

```bash
python3 -m unittest discover -s tests -v
python3 examples/demo.py
```

No dependencies; Python 3.10+ standard library only.

## Roadmap

1. **Core (this repo)** — state machine, gates, audit log, tests.
2. **Local-first app** — SQLite storage, approval inbox UI, runs on the
   creator's own machine; credentials never leave the device.
3. **Agent adapters** — MCP/tool interfaces so any agent framework can
   submit drafts and evidence, with least-privilege scopes per agent.
4. **Playbook packs** — shareable, versioned operating rules (language
   splits, cadence, guardrails) with the improvement-budget discipline
   built in.
5. **Field reports** — public, anonymized case studies from real
   multi-agent operations: what broke, what the gate caught.

## License

MIT. Non-commercial public-good project; contributions welcome.
