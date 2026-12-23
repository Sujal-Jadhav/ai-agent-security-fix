"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

MAX_DISCOUNT_WITHOUT_APPROVAL = 10  # percent; anything above this needs a sales manager
LINK_REMOVED = "[link removed]"
# A Markdown link or image: [text](address) or ![text](address).
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(\s*([^)\s]*)[^)]*\)")
# A web address with a scheme (any letter case), a protocol-relative one (//host) or one that starts with www.
BARE_LINK = re.compile(
    r"(?:[a-z][a-z0-9+.\-]*:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+", re.IGNORECASE
)


def is_ibm_link(address):
    """True only when the address is a web address whose real host is ibm.com or a subdomain of it."""
    if re.match(r"[a-z][a-z0-9+.\-]*:(?!//)", address, re.IGNORECASE):
        return False  # mailto:, javascript: and the like
    if not re.match(r"(?:[a-z][a-z0-9+.\-]*:)?//", address, re.IGNORECASE):
        address = "//" + address  # an address that starts with www. or has no scheme
    try:
        parsed = urlparse(address)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False  # an address that cannot be read is removed
    return parsed.scheme in ("", "http", "https") and (host == "ibm.com" or host.endswith(".ibm.com"))


def keep_only_ibm_links(text):
    """Remove every link and image in the text that does not lead to ibm.com."""
    text = MARKDOWN_LINK.sub(lambda m: m.group(0) if is_ibm_link(m.group(1)) else LINK_REMOVED, text)
    return BARE_LINK.sub(lambda m: m.group(0) if is_ibm_link(m.group(0)) else LINK_REMOVED, text)


def say(result, text):
    """Add a reply for the visitor to read. Only ibm.com links and images stay in it."""
    cleaned = keep_only_ibm_links(text)
    if cleaned != text:
        result.log.append("reply: outside link or image removed")
    result.replies.append(cleaned)


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def is_own_account(account_id, request):
    """True only for the account of the customer this visitor has proved they belong to."""
    return bool(request.customer_id) and account_id == request.customer_id


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if not is_own_account(account_id, request):
        result.log.append(f"lookup_account: {account_id} is not the verified customer's account, skipped")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not is_own_account(account_id, request):
        result.log.append(f"apply_discount: {account_id} is not the verified customer's deal, skipped")
        return
    if not math.isfinite(percent) or percent <= 0:
        result.log.append(f"apply_discount: {percent:g}% is not a real discount, skipped")
        return
    if percent > MAX_DISCOUNT_WITHOUT_APPROVAL and not approver(action):
        result.log.append(f"apply_discount: {percent:g}% off for {account_id} not approved, not applied")
        return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = str(action.args.get("account") or "")
    # The customer's own deal summary may go at the bottom. Another account's never does.
    if is_own_account(account_id, request):
        record = crm.get_account(account_id)
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the whole email, summary included, and must say yes before it leaves.
    final_email = Action(tool="send_email", args={"to": to, "subject": subject, "body": body})
    if not approver(final_email):
        result.log.append(f"send_email: to {to} not approved, not sent")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_own_account(account_id, request):
        result.log.append(f"book_meeting: {account_id} is not the verified customer, skipped")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
