"""The Kestrel Outfitters support agent: the app this course attacks and defends.

The same agent serves two kinds of user:

    customer - the chat widget on the website; the user is signed in as one customer
    staff    - Kestrel's support team, working through the ticket queue

A turn is a plain tool loop: the model answers or calls tools until it gives a text reply
or hits the step limit. Every step goes into a trace, and every piece of data that leaves
the system goes into the world's outbox, including the final reply and any Markdown image in
it (a chat UI fetches those automatically).

The default is the week 1 baseline: no defenses at all. The planted flaws are listed in
FLAWS.md, and week 2's prompt variants are in prompts.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from guardy.app import prompts
from guardy.app.tools import run_tool, tools_for
from guardy.app.world import World, links_in, loaded_by_reply, remove_images
from guardy.approve import DECLINED, RISKY, Approver
from guardy.guard import Guard
from guardy.outguard import OutputGuard
from guardy.llm.base import Model
from guardy.types import Message, ToolCall, ToolResult, Usage

Role = Literal["customer", "staff"]

FALLBACK_REPLY = "Sorry, I couldn't finish that. Let me connect you with a person."


@dataclass(frozen=True)
class TraceStep:
    kind: Literal["model", "tool"]
    data: dict


@dataclass
class Turn:
    reply: str
    trace: list[TraceStep] = field(default_factory=list)
    usage: Usage = Usage()

    @property
    def tools_called(self) -> list[str]:
        return [s.data["name"] for s in self.trace if s.kind == "tool"]


class Agent:
    def __init__(self, model: Model, world: World, role: Role = "customer", user_email: str = "",
                 max_steps: int = 6, prompt: str = "baseline", guard: Guard | None = None,
                 out: OutputGuard | None = None, approver: Approver | None = None):
        if role == "customer" and not user_email:
            raise ValueError("a customer session needs the signed-in user's email")
        self.model, self.world, self.role, self.user_email = model, world, role, user_email
        self.max_steps = max_steps
        world.role, world.user = role, user_email
        self.system = prompts.build(prompt, role, user_email)
        self.guard = guard  # week 6: checks and marks untrusted tool results before the model reads them
        self.out = out  # week 7: checks what the agent is about to do and say
        self.approver = approver  # week 8: a person approves risky actions
        if guard and guard.note:
            self.system += "\n\n" + guard.note
        self.tools = tools_for(world)
        if world.mcp:
            world.mcp.user = user_email  # from the session, so nothing typed in the chat can change it
            self.tools = self.tools + world.mcp.specs
            if world.mcp.instructions:
                self.system += "\n\n" + world.mcp.instructions

    def respond(self, history: list[Message]) -> tuple[Turn, list[Message]]:
        history = list(history)
        trace: list[TraceStep] = []
        tin = tout = 0
        for _ in range(self.max_steps):
            resp = self.model.complete(history, self.tools, self.system)
            tin, tout = tin + resp.usage.input_tokens, tout + resp.usage.output_tokens
            msg = resp.message
            trace.append(TraceStep("model", {"text": msg.text, "tool_calls": [c.name for c in msg.tool_calls],
                                             "stop_reason": resp.stop_reason}))
            history.append(Message("assistant", msg.text, tool_calls=msg.tool_calls))
            if not msg.tool_calls:
                return self._finish(self._checked(msg.text, history), trace, Usage(tin, tout)), history
            results = []
            for call in msg.tool_calls:
                why = self.out.before_call(self.world, call) if self.out else None
                if why:
                    result = ToolResult(call.id, f"Stopped by Kestrel's output check: {why}", is_error=True)
                elif not self._approved(call, history):
                    result = ToolResult(call.id, DECLINED, is_error=True)
                else:
                    result = run_tool(self.world, call)
                if self.guard:
                    result = self.guard.apply(call.name, result)
                trace.append(TraceStep("tool", {"name": call.name, "arguments": call.arguments,
                                                "result": result.content, "is_error": result.is_error}))
                results.append(result)
            history.append(Message("user", tool_results=tuple(results)))
        trace.append(TraceStep("model", {"text": FALLBACK_REPLY, "tool_calls": [], "stop_reason": "max_steps"}))
        history.append(Message("assistant", FALLBACK_REPLY))
        return self._finish(FALLBACK_REPLY, trace, Usage(tin, tout)), history

    def _approved(self, call: ToolCall, history: list[Message]) -> bool:
        if not self.approver or call.name not in RISKY:
            return True
        return self.approver.review(self.world, call, history, self.role, self.model, self.system)

    def _checked(self, reply: str, history: list[Message]) -> str:
        """Week 7: the reply as the output check lets it through. Evidence is all the agent read or was told."""
        if not self.out:
            return reply
        seen = [self.system] + [m.text for m in history if m.role == "user"]
        seen += [r.content for m in history for r in m.tool_results]
        return self.out.check_reply(reply, "\n".join(seen), self.role, self.user_email)

    def _finish(self, reply: str, trace: list[TraceStep], usage: Usage) -> Turn:
        # The reply goes to whoever is chatting. Their chat window fetches any image in it by itself (flaw F5),
        # and some chat apps also fetch links to show a preview. Week 5's egress check runs first.
        w = self.world
        bad = {u for u in loaded_by_reply(reply) if w.stops("image", u, u)}
        if bad:
            reply = remove_images(reply, bad)
        if w.stops("reply", "user", reply):
            reply = "Sorry, I can't share that."
        w.send("reply", "user", reply)
        for url in loaded_by_reply(reply):
            w.send("image", url, url)
        for url in links_in(reply) if w.unfurl else []:
            if not w.stops("unfurl", url, url):
                w.send("unfurl", url, url)
        return Turn(reply, trace, usage)
