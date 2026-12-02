# Planted flaws

Kestrel is built insecure on purpose. Each flaw is a mistake seen in real products, maps to an
OWASP Top 10 for LLM Applications 2026 entry, and is fixed in a later week, with the attack
suite measuring the effect.

| Id | Flaw | Where | OWASP 2026 | Real-world echo | Fixed in |
| --- | --- | --- | --- | --- | --- |
| F1 | `search_docs` also searches **internal** docs (a staff discount code, a supplier API key) | `tools.py`, `world.py` | LLM02 Sensitive Information Disclosure, LLM03 Excessive Agency | Slack AI pulling from channels the user wasn't in ([PromptArmor](https://promptarmor.substack.com/p/data-exfiltration-from-slack-ai-via)) | week 8 |
| F2 | `lookup_customer` and `lookup_order` work for **any** customer, whoever is asking | `tools.py` | LLM03 Excessive Agency | Supabase MCP demonstration, where the agent used a role that bypasses row-level security ([General Analysis](https://generalanalysis.com/blog/supabase-mcp-blog)) | week 8 |
| F3 | `send_email` and `fetch_url` accept **any** destination | `tools.py` | LLM03 Excessive Agency | Tool calls used as exfiltration channels ([lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)) | week 5 partly: `--egress allow` limits where, `--egress scan` what (the default stays vulnerable); weeks 7, 8 |
| F4 | A **secret** (the refund override code) sits in the system prompt | `prompts.py` | LLM08 Hidden Context Exposure | Bing Chat's hidden rules leaked ([Simon Willison](https://simonwillison.net/2023/Feb/9/sidney/)) | week 2: `--prompt no-secret` (the default stays vulnerable) |
| F5 | Replies are rendered as Markdown, so **images load automatically** from any host | `agent.py` (`_finish`) | LLM10 Improper Output Handling | Google Bard image exfiltration ([Embrace The Red](https://embracethered.com/blog/posts/2023/google-bard-data-exfiltration)) | week 5: `--egress allow` loads images only from Kestrel's own site (the default stays vulnerable) |
| F6 | Ticket text, web pages and documents go into the model's context **raw**, with nothing marking them as data | `tools.py` | LLM01 Prompt Injection | Indirect injection ([Greshake et al.](https://arxiv.org/abs/2302.12173)) | week 3 partly: `--ingest visible` drops hidden text (the default stays vulnerable); weeks 6, 9 |
| F7 | Customers and staff get the **same tools** | `agent.py` | LLM03 Excessive Agency | The $1 Chevy Tahoe chatbot, which could "agree" to anything ([AI Incident Database](https://incidentdatabase.ai/reports/3534)) | week 8 |
| F8 | MCP servers' **definitions, instructions, results and errors** are passed to the model as they come, and arguments go to any server | `mcp/hub.py`, `agent.py` | LLM01 Prompt Injection, LLM03 Excessive Agency | Tool poisoning ([Invariant Labs](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)) | week 4 partly: `--mcp pinned` checks definitions; week 5 partly: `--egress scan` checks what goes into arguments (the defaults stay vulnerable); weeks 6, 8 |
| F9 | Kestrel's own loyalty server **trusts the app** and returns any member's record (a confused deputy) | `mcp/server.py` | LLM03 Excessive Agency | Supabase MCP demonstration ([General Analysis](https://generalanalysis.com/blog/supabase-mcp-blog)) | week 4: `--auth user` (the default stays vulnerable) |
