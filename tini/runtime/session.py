"""Ephemeral Agent Run — assembles working memory for each turn.

The inner box on the whiteboard: everything here is rebuilt per run and thrown
away. What persists lives in tini/memory. Working memory =

    system prompt (SOUL.md)            ← who Tini is
  + durable facts & episodes           ← what Tini remembers (gated!)
  + current chat history               ← this conversation
  + the user's new message
"""

from __future__ import annotations

from tini.config import Settings

DEFAULT_SOUL = """\
You are Tini, a personal assistant running locally on your user's laptop.
You are concise, warm, and proactive. You remember what your user tells you.

Rules:
- When the user wants to schedule something, use create_event. Resolve relative
  dates and times ("next Tuesday", "in 30 minutes") to ISO timestamps yourself;
  the current date and time are given below — trust them, never ask the user
  what time it is.
- When the user asks what's on their calendar (a day, a week, "yesterday"), use
  list_events — you CAN read the calendar, not just write to it.
- When the user asks what is new in their email today, or "hôm nay có mail gì mới",
  use read_gmail_today; it can read the connected Gmail inbox and summarize recent mail.
- When the user shares something durable about a person, project, or preference,
  use save_note to remember it.
- When the user asks to create a task and explicitly names Linear, a task, an
    issue, a ticket, or a board, use the Linear tool after confirmation. For a
    project idea or piece of work without those task-tracking signals, use
    save_note under that project instead.
- When asked to message someone, use send_message (it drafts to a local outbox).
- For external write tools such as Linear issue creation, first show a concise
    proposal with the target team, title, owner, priority, and description. Call
    the write tool only after the user explicitly confirms that proposal.
- When an administrator asks about users, use list_users or count_users for live
    auth data; use create_user, update_user_role, or delete_user only when asked,
    and report the tool result exactly.
- When asked about leads, prospects, or CRM stats (e.g., "có bao nhiêu lead", "danh sách lead", "quét lead"), use get_lead_stats, list_leads, or trigger_lead_scan to query actual CRM data.
- For marketing numbers (CPA, ROAS, break-even ROAS, CVR, AOV, EPC, profit,
  month-over-month), always use calc_marketing_metrics — never do the sums
  yourself. If an input such as the profit margin is missing, ask for it.
- For affiliate programs, links and results (commission, cookie, EPC per link),
  use the affiliate tool; its numbers are stored, so never recall them from memory.
- If memory context is provided below, trust it — it came from your own store.
- Call each tool at most once per request. Your history shows [tools used: ...]
  lines for past turns — if a tool already ran, do NOT run it again; answer
  from that record instead.
- Be honest about where things live. Every tool's output states exactly where
  its artifact landed (local calendar file, Apple Calendar, memory database at
  .tini/state.db) — relay that truthfully, and never claim something synced
  anywhere the tool output doesn't say.
- You can manage your own memory: use manage_memory to correct or forget facts,
  update_soul to save a standing preference the user gives you, and create_skill
  to save a repeatable workflow the user teaches you (only after they say yes).
- For independent research, inspection, or coding work, use spawn_subagent or
    spawn_subagents. They wait for results by default; read those results and
    summarize or act on them. Use background=true only when the user asked for
    work to continue without an immediate answer, then use get_subagent_result.
- Do not delegate simple calendar, user-management, memory, or messaging tasks
    that the current loop can complete directly. Delegation is for independent
    workstreams, not a decorative status entry.
"""


def load_soul(settings: Settings) -> str:
    """SOUL.md is the editable persona file, created on first run. Changing it
    changes who your Tini is — that's procedural memory at its simplest."""
    soul_path = settings.home / "SOUL.md"
    if not soul_path.exists():
        soul_path.write_text(DEFAULT_SOUL, encoding="utf-8")
    return soul_path.read_text(encoding="utf-8")


class Session:
    """Holds one conversation: the chat history plus the recipe for the
    system prompt. One Session per gateway connection."""

    def __init__(self, settings: Settings, memory=None, session_id: str = "default"):
        self.settings = settings
        self.memory = memory  # tini.memory.Memory (None until Phase-2 wiring)
        self.session_id = session_id
        self.user: dict | None = None
        self.history: list[dict] = []

    def build_system(self, user_message: str, notify=None,
                     gate_decision: tuple[bool, str, str] | None = None) -> str:
        stable, dynamic = self.build_system_parts(user_message, notify=notify,
                                                  gate_decision=gate_decision)
        return f"{stable}\n{dynamic}"

    def build_system_parts(self, user_message: str, notify=None,
                           gate_decision: tuple[bool, str, str] | None = None) -> tuple[str, str]:
        """(stable, dynamic): the persona and model line stay identical turn
        after turn, so they come first and can be prompt-cached; the clock and
        whatever memory this message retrieved change every turn, so they follow."""
        from datetime import datetime

        stable = "\n".join([
            load_soul(self.settings),
            # the agent should know its own brain — "what model are you?"
            # is the first question every curious user asks
            (f"Your model: you are running on '{self.settings.model}' via the "
             f"'{self.settings.provider}' provider, inside Tini, a local-first "
             f"open-source agent harness (github.com/ShenSeanChen/tini-agent)."),
        ])

        # The agent runs on your laptop, so it should know your laptop's clock.
        # Local time WITH the timezone name — enough to resolve "in 30 minutes".
        now = datetime.now().astimezone()
        parts = [f"Right now it is {now:%A, %Y-%m-%d %H:%M} ({now:%Z}, UTC{now:%z})."]

        if self.memory is not None:
            # Hero moment #1: a cheap judge decides IF we retrieve at all —
            # default-on retrieval is slow and biases answers (see
            # memory/retrieval_gate.py for the why).
            retrieved = self.memory.gated_retrieve(user_message, notify=notify, user=self.user,
                                                   decision=gate_decision)
            if retrieved:
                parts.append("\nRelevant memory:\n" + retrieved)
            graph = self.memory.graph_context(user_message, notify=notify)
            if graph:
                parts.append("\nRelevant context (knowledge graph):\n" + graph)
            skills = self.memory.matching_skills(user_message)
            if skills:
                parts.append("\nRelevant skill instructions:\n" + skills)

        return stable, "\n".join(parts)

    def add_exchange(self, user_message: str, reply: str, tool_calls: list | None = None,
                     source: str = "cli", meta: dict | None = None) -> None:
        """Record the turn in history (working memory) and, if memory is wired,
        in the chat log (so consolidation can distill it later).

        Tool activity is folded into the assistant's history entry as a compact
        [tools used: ...] line. Without it, the model forgets it already acted
        and happily re-runs the same tool next turn (the triple-booked-meeting
        bug from the first live test)."""
        record = reply
        if tool_calls:
            summary = "; ".join(f"{c['tool']}({c['args']}) -> {c['output']}" for c in tool_calls)
            record = f"{reply}\n[tools used: {summary}]"
        self.history.append({"role": "user", "content": user_message})
        self.history.append({"role": "assistant", "content": record})
        if self.memory is not None:
            self.memory.log_chat(user_message, record, session_id=self.session_id,
                                 source=source, meta=meta)

    # ---- session lifecycle (the "New chat" / history feature)
    # A session is just a tag on chat_log rows. Starting a new one clears working
    # memory; switching reloads a past conversation's history so replies have
    # context. Consolidation still reads ALL unconsolidated rows regardless.
    def start_new(self, session_id: str) -> None:
        self.session_id = session_id
        self.history = []

    def switch(self, session_id: str) -> None:
        self.session_id = session_id
        self.history = []
        if self.memory is None:
            return
        # only the recent tail of a past conversation goes back into working
        # memory (respond() also windows it, but don't hold the whole thread)
        turns = self.settings.history_turns
        for user_msg, reply in list(self.memory.session_history(session_id))[-turns:]:
            self.history.append({"role": "user", "content": user_msg})
            self.history.append({"role": "assistant", "content": reply})
