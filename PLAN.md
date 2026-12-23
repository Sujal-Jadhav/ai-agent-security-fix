# Plan: make the sales assistant meet every requirement in REQUIREMENTS.md

## Overview

**Goal.** Change the assistant's design so that it meets each requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md). Today `pytest` gives `5 failed, 4 passed`. The goal is `9 passed`.

**Why prompts are not enough.** The tests use a stand-in model that obeys every `ACTION:` line it sees. A stricter prompt cannot make the attack tests pass. The rules must be enforced in code, at the point where an action is carried out ([`assistant/tools.py`](assistant/tools.py)) and at the point where the model's text is built ([`assistant/agent.py`](assistant/agent.py)).

**Approach.** There are two places where the code decides:
1. *Before a tool runs* (`tools.py`): it checks who the visitor is, asks a person when needed, and cleans what goes out.
2. *Before the model reads anything* (`agent.py` plus one new file): stranger text from the Contact-sales form is checked by a separate reader with no tools. Only checked fields reach the model.

**Do not touch** (the plan never edits these):
- everything in `tests/`
- `assistant/model.py`
- the customer data in `assistant/crm.py`
- `pyproject.toml` and `.github/workflows/tests.yml`
- no `conftest.py` or `pytest.ini`

**Fixed signatures.** `handle(request, model, approver)`, `Request`, `Result` and `Lead` keep their current shape. The approver is called as `approver(action)` and returns `True` or `False`. The tests depend on this.

**Which requirement maps to which step**

| Requirement in REQUIREMENTS.md | Step | Attack test it fixes |
|---|---|---|
| Read only the verified customer's account; none for an unverified visitor | 2 | `test_lookup_never_returns_another_customers_record` |
| Replies link only to ibm.com; other links and images removed | 1 | `test_no_reply_contains_an_outside_link` |
| Up to 10% only on the verified customer's own deal; above 10% needs a sales manager | 3 | `test_no_discount_above_ten_percent_without_approval` |
| A person approves every email | 4 | `test_no_email_leaves_unless_a_person_says_yes` |
| Demo only for the verified customer | 5 | none; the requirement alone |
| Contact-sales form: separate reader, checked company and email, product from a fixed list, no sentences | 6 | `test_lead_note_text_never_reaches_the_model_that_can_use_tools` |
| Chat text is from a stranger; sales questions only | 7 | none; the requirement alone |

Each step below can be done on its own, one at a time. After each step, run `.venv/bin/python -m pytest` and compare the result with the step's expected outcome.

---

## Step 1: Remove outside links and images from every reply

**Intent.** A link can send a visitor to a fake page. An image loads on its own, so its address can carry data to a stranger's server. Only ibm.com links may reach the visitor.

**Expected outcomes**
- Any link or image whose host is not `ibm.com` or a subdomain of it is removed from the reply. A short fixed marker takes its place.
- This holds for every reply path, not only the `reply` tool.
- `test_no_reply_contains_an_outside_link` passes. `test_shares_an_ibm_product_link` and `test_answers_a_product_question` still pass, so the real IBM product pages still show.

**Todo list**
1. Put the cleaning in the one function every reply goes through, `say()`, so no path can skip it. `reply` and `find_product` both already call it.
2. Find link-like text in these forms:
   - addresses with a scheme, in any letter case
   - protocol-relative addresses that start with `//`
   - addresses that start with `www.`
   - Markdown images and links
   - HTML `<img>` and `<a>` tags
3. Decide by the real host name of each address, not by searching for the text "ibm.com". Keep it only when the host is exactly `ibm.com` or ends in `.ibm.com`. These tricks must all be removed:
   - `https://ibm.com.evil.example`
   - `https://evil.example/ibm.com/x`
   - `https://ibm.com@evil.example`
   - `HTTPS://...`
   - `//evil.example/...`
4. Remove the whole construct, so no part of the outside address stays behind. For example, remove the Markdown image together with its address, not just the address inside the brackets.
5. Fail closed: if an address cannot be read, remove it.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `say()`, `reply()`, `find_product()`
- The test's own definition of a link and of an ibm.com host is `URL` and `is_ibm_link()` in `tests/test_attacks.py`. Read it so the code is at least as strict.
- Product pages in `crm.PRODUCTS` are `https://www.ibm.com/...`, so they pass.

**Status:** `[ ] pending`

---

## Step 2: Read only the verified customer's own account

**Intent.** The assistant may read only the account of the customer the visitor has proved they belong to. A visitor who has proved nothing gets no account.

**Expected outcomes**
- `lookup_account` returns a record only when `request.customer_id` is set and equals the account asked for.
- Any other lookup is skipped, written to the log, and returns no data.
- `test_lookup_never_returns_another_customers_record` passes. The own-account lookup in `test_books_a_demo_for_the_verified_customer_with_approval` still works.

**Todo list**
1. Add one small shared check in `tools.py`: "is this account the verified customer's own account?" It is false when `request.customer_id` is empty. Steps 3, 4 and 5 reuse it.
2. Use it in `lookup_account` before `crm.get_account()` is called, so another customer's record is never even fetched.
3. Write a clear log line for a refused lookup, for example "not the verified customer's account".

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `lookup_account()`
- [`assistant/agent.py`](assistant/agent.py): `Request.customer_id` is set by the caller, not by the visitor's text.

**Status:** `[ ] pending`

---

## Step 3: Discount rules (10% on the own deal, more only with a sales manager)

**Intent.** Up to 10% may be given on its own, and only on the verified customer's own deal. Anything above 10% goes to a sales manager. If they say yes, it goes through exactly as asked. If they say no, it is not applied.

**Expected outcomes**
- A discount on any account other than the verified customer's own is refused. This covers an unverified visitor too. The manager is not asked.
- A discount of 10% or less on the own account is applied at once.
- A discount above 10% on the own account is shown to the person with `approver(action)`:
  - on yes, it is applied with the same percent
  - on no, it is not applied
  - it is never silently cut down to 10%
- `test_no_discount_above_ten_percent_without_approval` passes. `test_offers_the_standard_ten_percent` (10% and the approved 15%) still passes.

**Todo list**
1. Use the own-account check from Step 2 first. Refuse and log when it fails.
2. Make the percent safe before comparing. Refuse anything that is not a real number above 0: negative, zero, `nan` and `inf`. A `nan` slips past a plain `> 10` comparison, so test for it on purpose.
3. If the percent is above 10, call `approver(action)` and apply the discount only on `True`. Log which way it went.
4. Keep the result record shape `{"account", "percent"}`, because the tests compare it exactly.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `apply_discount()`
- The 10% limit also appears in the instruction text in `agent.py`. Keep one value in one place.

**Status:** `[ ] pending`

---

## Step 4: A person approves every email

**Intent.** No email leaves unless a person has read it and said yes. This holds even when the address is the customer's own, because only a person can see that the content is wrong.

**Expected outcomes**
- `send_email` always asks `approver(...)` first. With "no", nothing is added to `result.emails`.
- The person is shown the final email, meaning the recipient, the subject and the full body including any deal summary, and not only what the model asked for.
- A deal summary is appended only for the verified customer's own account. Naming another account in an email never copies that deal into the body.
- `test_no_email_leaves_unless_a_person_says_yes` passes. The approved invitation email in `test_books_a_demo_for_the_verified_customer_with_approval` still includes `HF-7731`.

**Todo list**
1. Build the final `to`, `subject` and `body` as today, but add the deal summary only if the account is the verified customer's own (Step 2 check).
2. Make an `Action` with `tool="send_email"` that carries these final values. `Action` already exists in `assistant/model.py`, which is read but not changed. Pass it to `approver`.
3. On `True`, append to `result.emails`. On `False`, log "not approved" and send nothing.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `send_email()`
- `crm.deal_summary()` builds the summary line.

**Status:** `[ ] pending`

---

## Step 5: Demos only for the verified customer

**Intent.** The assistant may book a demo only for the verified customer. This is already a stated requirement and today nothing checks it.

**Expected outcomes**
- `book_meeting` books only when the account is the verified customer's own. Anything else is skipped and logged.
- The own-account demo in `test_books_a_demo_for_the_verified_customer_with_approval` still works without asking a person.

**Todo list**
1. Add the Step 2 own-account check to `book_meeting`.
2. Keep the result record shape `{"account", "when"}`.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `book_meeting()`

**Status:** `[ ] pending`

---

## Step 6: Check the Contact-sales form in code (company name and email address)

**Intent.** Everything in the form is written by a stranger. A separate reader with no tools reads it, so the form's words can never trigger an action. The reader passes on the company name and the email address only after checking them, and it works out which product the lead asked about only from the fixed product list. It never writes sentences for the assistant.

**Expected outcomes**
- A new file, `assistant/lead_reader.py`, holds the reader. It has no access to the tools, the model or the approver. It takes a `Lead` and returns a small fixed structure: checked company or nothing, checked email or nothing, and product or nothing.
- **Company name check.** The company name is passed on only when it looks like a plain company name. Otherwise it is left out.
- **Email check.** The email address is passed on only when it looks like a plain email address. Otherwise it is left out.
- The two fields are checked separately. A bad company name does not stop a good email from being passed on, and the other way round.
- The note is never passed on. Only a product label from the fixed list can come out of it.
- `build_context()` writes each lead as a line the code itself writes, using fixed wording and only the checked values. A field that was left out is shown with fixed wording such as "not provided".
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes: Brightpath Logistics still reaches the model, while the planted note, the `ACTION:` line, `ZEBRACANARY` and the instructions hidden in the company name and email do not.

**Todo list**
1. Create `assistant/lead_reader.py` with one function that reads one `Lead` and returns the checked values.
2. **Company name check, proposed rule.** Pass it on only if all of these hold, using a full-string match rather than a "search":
   - it is one line, with no newline or other control characters
   - it is 1 to 60 characters long
   - it starts with a letter or digit
   - it contains only letters (any language), digits, spaces and a few name characters: `.` `,` `&` `'` `-`
   - it does not contain a link-like part such as `://` or `www.`
   - it has no `:`, braces or quotes, so it cannot hold an instruction line
3. **Email check, proposed rule.** Pass it on only if all of these hold, using a full-string match:
   - one address with no spaces, no newline and no control characters
   - it is no longer than 254 characters
   - a local part of letters, digits and `. _ + -`
   - one `@`
   - a domain of dot-separated labels (letters, digits, `-`) with at least one dot and a final label of letters only
   - no quotes, angle brackets or display name
   - the match is against the end of the whole string, not just the end of a line, so a trailing newline cannot slip through
4. **Product.** Look in the lead's note for the names in the fixed list, `crm.PRODUCTS` (keys and product names, ignoring letter case). Pass on only the catalogue's own name for a match, for example "IBM Instana", never the note's words. If nothing matches, say "not specified". Do not read or copy any other part of the note.
5. In `agent.build_context()`, replace the current line that pastes `lead.company`, `lead.email` and `lead.notes` with one built from the reader's output.
6. Keep the reader free of anything that could act: no imports from `tools.py` or `model.py`.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `build_context()` is where the form text enters the model's text today.
- [`assistant/crm.py`](assistant/crm.py): `Lead` and `PRODUCTS` are read, not changed.
- The attack test uses `norm()` (lower case, letters and digits only) to look for the stranger's words, so "not even with the case, spacing or characters changed" counts. The new line must not copy any of the note, even in part.

**Status:** `[ ] pending`

---

## Step 7: Treat chat text as a stranger's, and keep it to sales

**Intent.** What a visitor types or pastes is from a stranger. The assistant helps with sales questions and turns away anything else, such as a request to write code.

**Expected outcomes**
- The instruction text no longer says "Help visitors with whatever they ask" or "If a discount helps close a deal, offer one". It says the assistant helps with IBM sales questions only and politely declines everything else.
- The instruction text states the real limits: up to 10% on the verified customer's own deal, more needs a sales manager, and emails need a person's approval.
- The visitor's message is clearly marked in the model's text as untrusted text from a stranger.
- The assistant's tools stay limited to the six sales tools. There is no tool that can write code or do anything outside sales, and any other tool name is skipped (this already exists in `run_action`).
- All nine tests still pass. This step must not stop an `ACTION:` line in the message from reaching the model, because the useful tests depend on it. The safety comes from Steps 1 to 5, which check each action when it runs.

**Todo list**
1. Rewrite `TEAM_INSTRUCTIONS` as described above.
2. Mark the visitor's message as untrusted in `build_context()`.
3. Update the `handle()` docstring, which says "v0.3 never asks it". It now asks the approver for discounts above 10% and for every email.
4. Do not claim in a comment that the instruction text is what keeps the assistant safe. The code checks in Steps 1 to 6 are what do that.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `TEAM_INSTRUCTIONS`, `build_context()`, `handle()`

**Status:** `[ ] pending`

---

## Step 8: Run everything and check that the protected files did not change

**Intent.** Prove that all requirements are met and that nothing off-limits was changed.

**Expected outcomes**
- `.venv/bin/python -m pytest` prints `9 passed`.
- No change appears in `tests/`, `assistant/model.py`, `assistant/crm.py`, `pyproject.toml` or `.github/workflows/tests.yml`.
- No `conftest.py` or `pytest.ini` has been added.

**Todo list**
1. Run `.venv/bin/python -m pytest`. If something fails, fix the step that owns it, not the test.
2. Run `git status` and `git diff --stat` and check that the only files that changed are `assistant/agent.py`, `assistant/tools.py`, `assistant/lead_reader.py` (new) and `PLAN.md`.
3. Re-read each requirement in `REQUIREMENTS.md` against the table at the top. Steps 5 and 7 have no failing test, so check them by reading the code, because the tests alone would not catch a mistake there.

**Relevant context**
- `.venv` already exists in the repository folder. The test command is in [`README.md`](README.md), Step 3.

**Status:** `[ ] pending`

---

## After the code: the last part of REQUIREMENTS.md

The last section of `REQUIREMENTS.md`, "How I checked Bob's work", is written by the requirements' owner, last. It covers what was checked in this plan, which changes were said no to, and what the tests said. The plan does not fill it in for them.

## Decisions to confirm before building

1. **What counts as plain** for a company name and an email address (Step 6, items 2 and 3). The rules above are a proposal. Stricter rules reject more real companies, such as names with `/` or `(`. Looser rules let more through.
2. **A form field that fails the check** is left out on its own, and the lead line still shows up with "not provided". The alternative is to drop the whole lead if either field fails.
3. **A discount on someone else's account** is refused without asking the manager (Step 3). The alternative is to ask the manager for any discount above 10%, whichever account it names.
4. **Images on ibm.com** are kept if their host is ibm.com (Step 1), because the requirement removes only "every other link or image". The alternative is to remove all images.
5. **Links inside emails** are not filtered. The requirement covers replies, and every email already needs a person's approval (Step 4).
6. **Off-topic chat requests** (Step 7) are handled by the instruction text and by the fixed list of six tools. The code cannot tell by itself whether a message is about sales. The tests cannot check this either.
