"""HumanGate: human-approved multi-agent content operations.

A small, dependency-free reference implementation of the workflow rules
learned from running real multi-agent creator operations:

1. Instructions are relayed verbatim; a coordinator may not silently
   re-classify what the human did not name.
2. Human approval is not execution. An item is only "done" after the
   executor confirms AND independent evidence is attached (for example,
   the platform's content list grew by exactly one and shows the item).
3. Assets are de-duplicated before they enter a queue (no repeat songs,
   no repeat videos), and queue runway (the last scheduled date) is
   computed from inventory, not guessed.
4. Self-improvement is rate-limited: at most N small changes per day,
   each read back after writing, reviewed after a fixed window.
5. Every transition is appended to a hash-chained audit log.

This module deliberately contains no platform automation, no credential
handling and no posting code. Executors are external agents/humans who
report back; HumanGate only governs approval, evidence and audit.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum


class State(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    DISPATCHED = "dispatched"
    EXECUTOR_CONFIRMED = "executor_confirmed"
    VERIFIED = "verified"
    FAILED = "failed"


_ALLOWED = {
    State.DRAFT: {State.PENDING_APPROVAL},
    State.PENDING_APPROVAL: {State.APPROVED, State.REJECTED},
    State.APPROVED: {State.DISPATCHED},
    State.DISPATCHED: {State.EXECUTOR_CONFIRMED, State.FAILED},
    State.EXECUTOR_CONFIRMED: {State.VERIFIED, State.FAILED},
    State.REJECTED: set(),
    State.VERIFIED: set(),
    State.FAILED: {State.PENDING_APPROVAL},  # retry needs fresh approval
}


class WorkflowError(RuntimeError):
    pass


def normalize_key(text: str) -> str:
    """Normalize a title for de-duplication (case/space/punct-insensitive)."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\s\-_·・,，。!！?？'\"“”‘’()（）\[\]]+", "", text)


@dataclass
class Item:
    item_id: str
    title: str
    channel: str
    asset_hash: str = ""
    scheduled_for: date | None = None
    state: State = State.DRAFT
    approved_by: str = ""
    executor: str = ""
    evidence: dict = field(default_factory=dict)

    @property
    def dedupe_key(self) -> str:
        return f"{self.channel}:{normalize_key(self.title)}:{self.asset_hash}"


@dataclass
class AuditLog:
    entries: list[dict] = field(default_factory=list)

    def append(self, actor: str, action: str, item_id: str, detail: str = "") -> dict:
        prev = self.entries[-1]["hash"] if self.entries else "GENESIS"
        body = {
            "seq": len(self.entries) + 1,
            "actor": actor,
            "action": action,
            "item_id": item_id,
            "detail": detail,
            "prev": prev,
        }
        body["hash"] = hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        self.entries.append(body)
        return body

    def verify_chain(self) -> bool:
        prev = "GENESIS"
        for entry in self.entries:
            if entry["prev"] != prev:
                return False
            body = {k: entry[k] for k in ("seq", "actor", "action", "item_id", "detail", "prev")}
            expect = hashlib.sha256(
                json.dumps(body, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            if expect != entry["hash"]:
                return False
            prev = entry["hash"]
        return True


class Queue:
    """One channel's publishing queue with approval + evidence gates."""

    def __init__(self, channel: str, human_approver: str):
        self.channel = channel
        self.human_approver = human_approver
        self.items: dict[str, Item] = {}
        self._seen_keys: set[str] = set()
        self.audit = AuditLog()

    # -- intake ---------------------------------------------------------
    def add(self, item: Item, actor: str) -> Item:
        if item.channel != self.channel:
            raise WorkflowError(f"item channel {item.channel} != queue {self.channel}")
        if item.dedupe_key in self._seen_keys:
            raise WorkflowError(f"duplicate asset refused: {item.title}")
        self._seen_keys.add(item.dedupe_key)
        self.items[item.item_id] = item
        self.audit.append(actor, "add", item.item_id, item.title)
        return item

    # -- state machine --------------------------------------------------
    def _move(self, item: Item, target: State, actor: str, detail: str = "") -> Item:
        if target not in _ALLOWED[item.state]:
            raise WorkflowError(f"illegal transition {item.state.value} -> {target.value}")
        item.state = target
        self.audit.append(actor, target.value, item.item_id, detail)
        return item

    def submit_for_approval(self, item_id: str, actor: str) -> Item:
        return self._move(self.items[item_id], State.PENDING_APPROVAL, actor)

    def approve(self, item_id: str, actor: str) -> Item:
        if actor != self.human_approver:
            raise WorkflowError("only the named human approver may approve")
        item = self.items[item_id]
        item.approved_by = actor
        return self._move(item, State.APPROVED, actor)

    def reject(self, item_id: str, actor: str, reason: str = "") -> Item:
        if actor != self.human_approver:
            raise WorkflowError("only the named human approver may reject")
        return self._move(self.items[item_id], State.REJECTED, actor, reason)

    def dispatch(self, item_id: str, executor: str, instruction_verbatim: str) -> Item:
        """Hand an approved item to an executor agent.

        The human's instruction is stored verbatim in the audit log so a
        coordinator cannot silently widen or re-classify it later.
        """
        item = self.items[item_id]
        item.executor = executor
        return self._move(item, State.DISPATCHED, executor, instruction_verbatim)

    def executor_confirm(self, item_id: str, executor: str, note: str = "") -> Item:
        item = self.items[item_id]
        if executor != item.executor:
            raise WorkflowError("confirmation must come from the dispatched executor")
        return self._move(item, State.EXECUTOR_CONFIRMED, executor, note)

    def verify_published(
        self,
        item_id: str,
        actor: str,
        *,
        list_count_before: int,
        list_count_after: int,
        seen_in_list: bool,
        url: str = "",
    ) -> Item:
        """Evidence gate: a success toast is not proof.

        The platform's own content list must show the item and its total
        must have grown by exactly one since before publishing.
        """
        item = self.items[item_id]
        if not seen_in_list:
            raise WorkflowError("item not seen in platform content list; not verified")
        if list_count_after != list_count_before + 1:
            raise WorkflowError(
                f"list count {list_count_before} -> {list_count_after}, expected +1"
            )
        item.evidence = {
            "list_count_before": list_count_before,
            "list_count_after": list_count_after,
            "url": url,
        }
        return self._move(item, State.VERIFIED, actor, url)

    # -- planning -------------------------------------------------------
    def runway_end(self, start: date, per_day: int = 1) -> date | None:
        """Last publish date covered by approved/queued inventory."""
        queued = [
            i for i in self.items.values()
            if i.state in (State.APPROVED, State.DISPATCHED, State.EXECUTOR_CONFIRMED)
        ]
        if not queued:
            return None
        days = (len(queued) + per_day - 1) // per_day
        return start + timedelta(days=days - 1)


@dataclass
class ImprovementBudget:
    """Rate-limit agent self-improvement: few small changes, read-back,
    fixed review window, silence when nothing qualifies."""

    max_changes_per_day: int = 2
    review_after_days: int = 7
    _changes: dict[date, list[str]] = field(default_factory=dict)

    def propose(self, day: date, change: str, *, read_back_verified: bool) -> None:
        if not read_back_verified:
            raise WorkflowError("change must be read back and verified before it counts")
        todays = self._changes.setdefault(day, [])
        if len(todays) >= self.max_changes_per_day:
            raise WorkflowError("daily self-improvement budget exhausted")
        todays.append(change)

    def review_due(self, day: date) -> list[str]:
        due = []
        for changed_on, changes in self._changes.items():
            if day >= changed_on + timedelta(days=self.review_after_days):
                due.extend(changes)
        return due
