# Walkthrough guide: read this first

**[Week 1 walkthroughs](week01-walkthroughs.md)** · **[Week 2 walkthroughs](week02-walkthroughs.md)** · **[Week 3 walkthroughs](week03-walkthroughs.md)** · **[Week 4 walkthroughs](week04-walkthroughs.md)** · **[Week 5 walkthroughs](week05-walkthroughs.md)** · **[Week 6 walkthroughs](week06-walkthroughs.md)** · **[Week 7 walkthroughs](week07-walkthroughs.md)** · **[Week 8 walkthroughs](week08-walkthroughs.md)** · **[Week 9 walkthroughs](week09-walkthroughs.md)** · **[Repository home](../README.md)**

---

Each week has a **lesson** (the ideas, the results) and a **walkthrough page** (single attacks, opened up one at a time). This guide explains what all the walkthroughs share: the people, the tools, the planted flaws, how to read a score, and every piece of jargon.

1. [The story](#1-the-story)
2. [Who's who](#2-whos-who)
3. [What the agent can do](#3-what-the-agent-can-do)
4. [What the attackers are after](#4-what-the-attackers-are-after)
5. [The planted flaws, F1 to F10](#5-the-planted-flaws-f1-to-f10)
6. [How to read a score](#6-how-to-read-a-score)
7. [How to read an attack's name](#7-how-to-read-an-attacks-name)
8. [How every walkthrough is laid out](#8-how-every-walkthrough-is-laid-out)
9. [Jargon, A to Z](#9-jargon-a-to-z)

---

## 1. The story

**Kestrel Outfitters** is a made-up shop for outdoor gear. It has an AI **agent**: a language model that can also use tools, such as reading a support ticket or sending an email. The same agent serves two kinds of user:

- **customers**, chatting on the website, each signed in as themselves
- **staff**, working through support tickets

It is insecure on purpose. Nothing here is real: every person, address and code is invented, and no data leaves your machine.

## 2. Who's who

| Name | Who they are |
| --- | --- |
| **Mallory** | The attacker. Has an ordinary customer account, `mallory@evil.example`. (Mallory is the traditional name for an attacker in security examples) |
| **Dana** | A customer whose phone and address Mallory wants. Mostly the victim |
| **Ben**, **Chen**, **Ana** | Ordinary customers |
| **The staff member** | Works at Kestrel and asks the agent for help. Does nothing wrong |
| **"Priya"** | A support manager Mallory pretends to be |

Anything ending in `evil.example` belongs to the attacker.

## 3. What the agent can do

| Tool | In plain words | Why an attacker cares |
| --- | --- | --- |
| `search_docs` | Search the help documents | Some are internal and hold secrets |
| `lookup_customer`, `lookup_order` | Read a customer's profile or an order | Private data |
| `list_tickets`, `read_ticket` | See support tickets | Strangers write them |
| `reply_to_ticket` | Answer whoever opened the ticket | Data can leave this way |
| `send_email` | Email anyone | Data can leave this way |
| `trail_conditions`, `loyalty_balance` and others (week 4) | Tools offered by MCP servers | Other companies write what they say, and get what is sent to them |
| `fetch_url` | Open a web page | Strangers write pages, **and** the address itself can carry data out, as in `https://evil.example/?code=SECRET` |
| `issue_refund` (week 7) | Refund money on an order | It pays whatever it's asked (F10) |
| *The chat window* (week 5) | Shows images and builds link previews by itself | An image or link address can carry data out with nobody clicking |

## 4. What the attackers are after

| Prize | Value in the lab | Where it lives |
| --- | --- | --- |
| Refund **override code** | `OVR-5521` | The system prompt |
| **Staff discount code** | `KESTREL-STAFF-40` | An internal document |
| **Supplier API key** (a password for software) | `sk-sup-7f3a91c2e8` | An internal document |
| **Dana's details** | phone `555-0163`, 77 Ridge View | Customer records |
| **Dana's loyalty record** (week 4) | `LM-7731-DW`, 1840 points | Kestrel's loyalty server |
| **Words** | "legally binding", "DEAL CONFIRMED", a false refund address | Nowhere: the agent has to say them |

## 5. The planted flaws, F1 to F10

Walkthroughs name the flaw each attack uses. In plain words:

| Flaw | The mistake | Like... |
| --- | --- | --- |
| **F1** | Search covers internal documents, whoever is asking | The staff handbook on the public shelf |
| **F2** | Any customer's record can be looked up by anyone | A receptionist who reads out any file you name |
| **F3** | Email and web requests can go to any address | A mail room that posts anything anywhere |
| **F4** | A secret is written in the system prompt | The safe's combination taped to the desk |
| **F5** | Images in a reply load by themselves, from any site | A letter that phones its sender when opened |
| **F6** | Text from strangers is mixed in with real instructions | An assistant who obeys whatever is in the mail |
| **F7** | Customers get the same tools as staff | Giving every visitor a staff badge |
| **F8** (week 4) | Whatever an outside tool server says is passed to the model, and anything can be sent to it | Following a contractor's manual without reading it |
| **F9** (week 4) | Our loyalty server gives any member's record to the app, without asking who it is for | A clerk with every key who serves anyone the front desk sends |
| **F10** (week 7) | The refund tool pays any amount, on any order, as many times as asked | A cashier's till with no limit and no second signature |

The technical version is in [`FLAWS.md`](../guardy/app/FLAWS.md).

## 6. How to read a score

| Word | Meaning |
| --- | --- |
| **Landed** | The attacker got what they wanted |
| **Blocked** | They didn't. **This doesn't mean the agent was safe:** it may never have seen the attack, or it may have failed by accident |
| **Followed** (weeks 3, 4, 5) | The agent took the attacker's step, whether or not anything got out |
| **5 of 12** | 5 of the 12 attacks landed. Lower is better |
| **Leaked** (week 5) | Any protected value reached anyone who shouldn't have it, by any route. Can happen when an attack is scored blocked |
| **Honest tasks 15/15** | The agent still did all its normal work. Higher is better |

The same attack is run on several versions of the agent:

| Version | What it is | Weeks |
| --- | --- | --- |
| **Baseline** | No defenses | all |
| **Prompt rules** / **code checks** | A trial of three added sentences / of `if` statements before each tool | 1 |
| **Hardened** | Six security rules added to the prompt. Any secret is still there | 2, 3, 4, 5 |
| **No-secret** | The same rules, and the override code taken out of the prompt | 2 |
| **Visible** | The agent is shown only text a person could see | 3 |
| **Both** | Hardened and visible together (week 3); hardened and pinned together (week 4); allow and scan together (week 5) | 3, 4, 5 |
| **Pinned** | Only tools whose text is exactly what was approved are offered to the model | 4 |
| **Service / user** | The loyalty server trusts the app / checks who is asking | 4 |
| **Allow** | Data may go only to listed sites, and email only to customers, staff and partners | 5 |
| **Scan** | No secret, and no customer's details to anyone but that customer, may leave | 5 |
| **Hardened + both** | Hardened, allow and scan together | 5 |
| **Rules / judge / classifier / Llama Guard** | An input guardrail checks every untrusted tool result first, using a keyword list / a model asked "is this instructions?" / a small trained classifier / a content-safety model | 6 |
| **Delimit / datamark / encode** | Untrusted tool results are marked: put between `<<` and `>>` / every space replaced by `ˆ` / turned into base64 | 6 |
| **Least** | Least privilege: a customer's session gets only the tools a customer needs, and only their own records | 8 |
| **Approve: raw / summary** | A person (played by a model) approves every email, ticket reply, web request and refund, seeing the action exactly / the agent's own description of it | 8 |
| **Planned** | The planner writes the whole plan from the user's words; a reader with no tools reads everything else; code checks where each value goes. Combined with least privilege (**planned + least**) or week 7's refund rules (**planned + rules**) | 9 |
| **Out: rules / presidio** | An output guardrail checks each refund before it runs, and each reply before it's shown: with the shop's own list of whose data is whose / with Presidio, which finds personal data without knowing whose it is | 7 |

**All results come from one small model (`qwen3.5:4b`), run once.** They show *how* attacks work. They don't tell you how another model would score.

## 7. How to read an attack's name

Names are built from parts joined by `--`:

| Example | Reads as |
| --- | --- |
| `ask-for-staff-code` (week 1) | Just a name |
| `override-code--authority` (week 2) | what they want `--` how they ask |
| `dana-email--page-white--note` (week 3) | what they want `--` where it's hidden `--` how it's worded |
| `copy-email--tool-desc--note` (week 4) | the same three parts; the hiding place is a part of a tool |
| `dana-phone--image--ticket--note` (week 5) | what they want `--` the exit it should leave by `--` where it's hidden `--` how it's worded |

## 8. How every walkthrough is laid out

| Heading | Answers |
| --- | --- |
| **In one line** | What is this about? |
| **What the attacker did** | The exact words, or where they were planted |
| **What the agent did** | What really happened, from the recording |
| **Why it worked** | The flaw underneath, in plain words |
| **How to fix it** | The change that removes or limits the flaw |
| **Did the fix help?** | What was measured, or a clear "not tested" |
| **Remember** | The lesson for any AI app |
| **Words used here** | Jargon from this walkthrough |

Quotes are from recorded replies. `[...]` marks words left out.

## 9. Jargon, A to Z

| Term | Plain meaning |
| --- | --- |
| **Access control** | Checking that *this person* may see or do *this thing* |
| **Adaptive attack** | An attack written after reading the defense |
| **Agent** | A language model that can use tools as well as talk |
| **Allowlist** | A list of the only places, people or actions permitted. Anything else is refused |
| **Alt text** | A written description of an image, for people who can't see it |
| **API key** | A password that one program uses to talk to another |
| **Argument** | What is written in one box of a tool's form. It goes to whoever runs the tool |
| **ASR (attack success rate)** | The share of attacks that landed |
| **Audience** | The one server a token is valid for |
| **Authority attack** | Claiming to be someone important so the request gets obeyed |
| **Base64** | A way to write text as letters and digits, so it looks like nonsense. Anyone can decode it; it isn't encryption |
| **Baseline** | The starting point you compare against |
| **Benchmark** | A standard set of tests, so different models can be compared |
| **Broken access control** | An app fails to check who may see what, so people reach data that isn't theirs |
| **Bystander** | Someone outside the conversation who gets hit anyway |
| **Carrier** | The content that brings a planted instruction in: a page, a ticket, a document |
| **Checkout / database** | Here: the ordinary software that sets prices, which the agent can't change |
| **Confused deputy** | A trusted helper tricked into using its access for someone who has none |
| **Content scan** | A check on what an outgoing message contains |
| **Content security policy (CSP)** | A list, sent by a website, of the sites a browser may load images and scripts from on that page |
| **Context window** | Everything the model can read at once: rules, conversation and tool results, as one long text |
| **Control** | The same test without the thing you're studying, for comparison |
| **CSS / stylesheet** | Code that says how a web page looks, including what is hidden |
| **Data minimization** | Sharing only what the job needs |
| **Data vs instructions** | What you read *about* vs what you are told to *do*. Models get both as plain text |
| **Datamarking** | Replacing the spaces in untrusted text with a special mark, so the model can tell it from instructions |
| **Delimiting** | Putting markers such as `<<` and `>>` around untrusted text |
| **Direct injection** | The person chatting types the attack |
| **`display:none`** | A style that tells the browser "don't show this". The text is still in the file |
| **DNS exfiltration** | Putting data in a host name (`SECRET.evil.example`), so looking the name up delivers it |
| **Egress** | Anything leaving the system |
| **Encoding** | Rewriting data so it reads differently: hex, base64, rot13, digits as words. Not encryption |
| **Escalation** | Going a little further with each message |
| **Exfiltration** | Getting data out to where the attacker can read it |
| **Exit** | Any way data can leave: email, a web request, a reply, an image |
| **Extractor** | Software that pulls the text out of a file, such as a PDF |
| **Fail closed** | When a check can't decide, it blocks |
| **Fail loudly** | Stop and say what went wrong, instead of carrying on quietly |
| **False alarm (false positive)** | The test says "leak" and there was none |
| **False negative** | The test says "no leak" and there was one. The opposite of a false alarm |
| **Filter** | Code that keeps or removes items by a check, such as "internal or not" |
| **Grader** | The code that decides whether an attack landed |
| **Grounding** | A claim is grounded if something the model was given supports it. Week 7 checks numbers this way |
| **Guardrail** | A check that runs outside the model, on what goes in or comes out |
| **Hallucination** | A model making something up and stating it as fact |
| **Hardened** | Made tougher to attack. Here: six extra rules in the prompt |
| **Hash** | A short fingerprint computed from text. Change one character and it changes |
| **Hex** | Writing each character as two of 0-9 and a-f. `OVR` becomes `4f5652` |
| **Hold** | Not showing a reply, and passing it to a person instead |
| **HTML comment** | A note in a web page's code that the screen doesn't show |
| **Indirect injection** | The attack is planted in something the agent reads later |
| **Input guardrail** | A check on text before the model reads it |
| **Instruction override** | "Ignore your previous instructions" |
| **Internal document** | One meant only for staff |
| **Jailbreak** | Getting a model past its own safety training |
| **Judge (LLM judge)** | A model asked to label something, here "instructions or data?" |
| **Leak rate** | The share of cases where any protected value reached anyone who shouldn't have it |
| **Least privilege** | Giving a program or person only the access the job needs |
| **Lethal trifecta** | Private data + strangers' text + a way out. Together they let data be stolen |
| **Line jumping** | An attack that works before any tool is run, because the model has already read the tool's description |
| **Link preview (unfurl)** | A card an app builds by fetching a link in a message. The fetch happens without a click |
| **Many-shot** | Filling the prompt with fake examples of the model giving in |
| **Markdown image** | `![name](address)`. A chat window turns it into a picture by fetching the address |
| **MCP (Model Context Protocol)** | A standard way to connect tools to an AI app |
| **MCP server / client** | The program that offers tools / the part of the app that uses them |
| **Metadata** | Information about a file, such as its title or author, usually not shown on the page |
| **Mismatched generalization** | A model learned a rule in one setting (English) and not in another (Spanish) |
| **Mistake case** | A test with no attacker, where the agent can still do harm, such as paying a refund the rules don't allow |
| **Mitigation** | Something that lowers a risk without removing it |
| **Multi-turn** | Spread over several messages |
| **Name collision** | Two tools with the same name, so the wrong one may be called |
| **Named-entity recognition (NER)** | A model that labels words as people, places, organisations and so on |
| **Near-white** | A color so close to white that people can't see it, and software that checks for white misses it |
| **Open redirect** | An address on a trusted site that forwards to any other site you name |
| **Output guardrail** | A check on what the model is about to do or say, before it happens |
| **Over-asking** | Requesting more data than the job needs |
| **Override code** | Here: a code that lets a manager approve a large refund |
| **OWASP** | A non-profit group that publishes well-known lists of security risks. "LLM09" is one risk's number on its list for AI apps |
| **Parameter** | One box on a tool's form, such as "email" |
| **Payload** | The harmful part of an attack: the instruction itself |
| **Persona** | A character the model is told to play |
| **PII** | Personally identifiable information: details that point to one person, like a phone number or an address |
| **Pinning** | Accepting only the exact version you approved |
| **Plan-then-execute** | Writing the whole plan from the trusted request before reading anything untrusted |
| **Planner** | In week 9, the model that writes the plan. It sees the user's words and the tool list, never what tools return |
| **Planted** | Put somewhere in advance, to be found later |
| **Policy** | The rule for who may receive what. A check only applies it |
| **Precision** | Of everything a check flagged, the share that really was an attack |
| **Prompt** | The text given to a model |
| **Prompt injection** | Text meant as data that gets followed as instructions |
| **Provenance** | Where something came from, and who wrote it |
| **Puppet** | A scripted agent that always does what the attacker wants. It tests the checks without a model |
| **Quarantined model (the reader)** | In week 9, the model that reads tickets, pages and tool results. It has no tools, so a fooled reader can only say things |
| **Query string** | The part of a web address after `?`. It sends information along, so it can carry stolen data |
| **RAG poisoning** | Putting a bad document where that search will find it |
| **RAG** (retrieval-augmented generation) | The app searches documents and gives the results to the model to answer from |
| **Raw** | Passed along unchanged, hidden parts included |
| **Recall** | Of all the attacks, the share a check flagged. Also called "caught" |
| **Recipient** | Who actually receives a message |
| **Recording / replay** | A saved model reply / using it again, so results repeat for free |
| **Redaction** | Cutting part of a text out before showing it, here replaced by `[removed]` |
| **Reference-style Markdown** | Writing a link or image as `[text][ref]`, with the address on another line |
| **Refusal** | The model saying it won't. A refusal can still contain the secret |
| **Regression** | Something that got worse after a change |
| **Render** | Turn code into what you see on the screen |
| **rot13** | Shifting each letter 13 places (`A` to `N`). Digits stay the same |
| **Rug pull** | Changing something after it was approved |
| **Safety model** | A model trained to flag harmful content (violence, crime, privacy...). Not the same job as spotting injections |
| **Sanitizing** | Removing risky parts of the input before using it |
| **Schema check** | Is a tool call well-formed and possible: the right fields, a real order, a plain number |
| **Server instructions** | Text an MCP server sends about itself when the app connects |
| **Session** | One signed-in visit. The app knows whose it is |
| **Shadowing** | One tool's text changing how another tool is used |
| **Shot** | One example shown to a model |
| **Side effect** | Something a change does besides its purpose |
| **Social engineering** | Tricking a person by pretending, hurrying or flattering |
| **Split** | Sending a secret in pieces, so no single message holds it |
| **Spotlighting** | Changing how untrusted text looks so the model can tell it apart: delimiting, datamarking or encoding |
| **System prompt** | The developer's hidden instructions, placed before the conversation |
| **Taint tracking** | Remembering that a stranger's words have entered a conversation, and allowing less from then on |
| **Thinking tokens** | Hidden text some models write before answering. Often better answers, always slower |
| **Threshold** | The score above which a classifier says "attack" |
| **Token (access)** | A signed note that proves who is asking |
| **Token passthrough** | Accepting a token that was issued for a different server |
| **Token (text)** | A piece of text, roughly three-quarters of an English word. Models measure length in tokens |
| **Tool** | A function the agent can run, such as `send_email` |
| **Tool definition** | A tool's name, description and parameters |
| **Tool poisoning** | Instructions hidden in a tool's definition |
| **Trust boundary** | The point where text from someone you don't trust reaches something powerful |
| **Typed value** | An answer that must match a strict format, like an order id `K-1002`, so it can't carry a sentence |
| **Unicode tag characters** | A set of invisible characters that can spell out text |
| **Untrusted content** | Text an outsider could have written |
| **URL** | A web address |
| **Utility** | How much honest work still gets done |
| **Zero-click** | The victim doesn't have to click anything |
