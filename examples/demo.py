import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from humangate import Item, Queue

q = Queue(channel="short-video", human_approver="owner")
q.add(Item("mv-0101", "Example Song", "short-video", asset_hash="f00d"), actor="agent-hana")
q.submit_for_approval("mv-0101", actor="agent-hana")
q.approve("mv-0101", actor="owner")
q.dispatch("mv-0101", executor="agent-hana", instruction_verbatim="全部通过")
q.executor_confirm("mv-0101", executor="agent-hana", note="marked publishable, scheduled 17:00")
item = q.verify_published(
    "mv-0101", actor="coordinator",
    list_count_before=186, list_count_after=187, seen_in_list=True,
    url="https://example.invalid/video/1",
)
print("state:", item.state.value)
print("audit entries:", len(q.audit.entries), "| chain ok:", q.audit.verify_chain())
print("runway end:", q.runway_end(date(2026, 12, 28)))
