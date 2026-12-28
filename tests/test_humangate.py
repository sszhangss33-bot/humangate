import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from humangate import ImprovementBudget, Item, Queue, State, WorkflowError


def make_queue():
    q = Queue(channel="video", human_approver="owner")
    q.add(Item("001", "Song A", "video", asset_hash="aaa"), actor="agent-1")
    return q


class TestGates(unittest.TestCase):
    def test_cannot_skip_approval(self):
        q = make_queue()
        with self.assertRaises(WorkflowError):
            q.dispatch("001", "agent-1", "publish it")

    def test_only_human_approves(self):
        q = make_queue()
        q.submit_for_approval("001", "agent-1")
        with self.assertRaises(WorkflowError):
            q.approve("001", "agent-1")
        q.approve("001", "owner")
        self.assertEqual(q.items["001"].state, State.APPROVED)

    def test_approval_is_not_execution(self):
        q = make_queue()
        q.submit_for_approval("001", "agent-1")
        q.approve("001", "owner")
        q.dispatch("001", "agent-1", "全部通过")
        # Executor saying "done" is still not verified without evidence.
        q.executor_confirm("001", "agent-1", "marked publishable")
        with self.assertRaises(WorkflowError):
            q.verify_published("001", "coord", list_count_before=10,
                               list_count_after=10, seen_in_list=True)
        with self.assertRaises(WorkflowError):
            q.verify_published("001", "coord", list_count_before=10,
                               list_count_after=11, seen_in_list=False)
        q.verify_published("001", "coord", list_count_before=10,
                           list_count_after=11, seen_in_list=True,
                           url="https://example.invalid/v/1")
        self.assertEqual(q.items["001"].state, State.VERIFIED)
        self.assertTrue(q.audit.verify_chain())

    def test_duplicate_asset_refused(self):
        q = make_queue()
        with self.assertRaises(WorkflowError):
            q.add(Item("002", "song a", "video", asset_hash="aaa"), actor="agent-1")

    def test_runway(self):
        q = Queue(channel="video", human_approver="owner")
        for n in range(20):
            item = Item(f"{n:03d}", f"Track {n}", "video", asset_hash=str(n))
            q.add(item, actor="agent-1")
            q.submit_for_approval(item.item_id, "agent-1")
            q.approve(item.item_id, "owner")
        self.assertEqual(q.runway_end(date(2026, 12, 31)), date(2027, 1, 19))

    def test_improvement_budget(self):
        b = ImprovementBudget()
        with self.assertRaises(WorkflowError):
            b.propose(date(2026, 12, 28), "change", read_back_verified=False)
        b.propose(date(2026, 12, 28), "c1", read_back_verified=True)
        b.propose(date(2026, 12, 28), "c2", read_back_verified=True)
        with self.assertRaises(WorkflowError):
            b.propose(date(2026, 12, 28), "c3", read_back_verified=True)
        self.assertEqual(b.review_due(date(2027, 1, 4)), ["c1", "c2"])


if __name__ == "__main__":
    unittest.main()
