# Flight Recorder for AI sales assistants

**A black box for an AI agent: every request, every refusal and every human "yes" or "no", written down in a log that proves whether anyone changed it afterwards.**

## The problem

A sales assistant that can read accounts, give discounts and send emails will be tricked by someone sooner or later. When it happens, the question is not only "was the data safe?" but "can we prove what the assistant did, who approved it and what it refused?" A plain log file cannot answer that, because anyone with access can edit it.

## Who it is for

- **Teams that put an AI agent in front of customers** and must show a manager, a customer or an auditor what it did.
- **Security and compliance leads** who need evidence, not a promise, that a human approved every risky action.
- **Consultancies that audit AI agents** and want a report they can hand to a client.

## What it does today (this prototype)

- Records each request, each question put to a human approver and each action, as done or blocked, with the reason.
- Chains the entries with SHA-256 hashes. If one entry is edited, removed or reordered, `verify()` names the first entry that no longer fits.
- Never copies a stranger's Contact-sales note into the log. It stores a fingerprint only.
- Renders one self-contained web page: chain status, totals, and every entry grouped by scenario. Everything a stranger wrote is escaped.
- Runs on the real assistant code in this repository with no extra installs, and the 9 tests still pass.

## What it is worth

- **Trust you can show:** "a person rejected the 40% discount" becomes a fact you can prove, not a claim.
- **Faster incident review:** after an attack attempt, one page shows what was asked, what was blocked and why.
- **Cheaper audits:** the evidence is already in a form an auditor can check.

## Honest limits

- It is a prototype. The scenarios use invented companies and a stand-in model that obeys every instruction, which is the worst case on purpose.
- The hash chain proves a log was changed, but it does not stop someone from replacing the whole file. A real product would also sign entries or store them somewhere the assistant's operators cannot rewrite.
- No pricing, customers or market numbers are claimed here, because none have been measured.

## Try it

```
.venv/bin/python flight_demo.py            # the real log, opens in your browser
.venv/bin/python flight_demo.py --tamper   # an insider flips one decision; the page shows exactly where
```
