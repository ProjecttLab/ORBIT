"""Keep spoken corrections scoped to the action and its target."""
import re
from urllib.parse import quote, quote_plus

GMAIL = "https://mail.google.com/mail/u/0/#search/"
_NAMES = (
    (r"what(?:['’]?s| is)?\s*app(?:,? app)?", "WhatsApp"),
    (r"(?:vee ess|v s|vs|visual studio) (?:code|coat)", "VS Code"),
    (r"git hub", "GitHub"),
    (r"note pad", "Notepad"),
    (r"you tube", "YouTube"),
    (r"g mail|gee mail", "Gmail"),
)
_START = r"(^|(?:[,;] | (?:and then|then|and) ))((?:(?:could|can|would) you )?(?:please )?)"
_LAUNCH = r"(open|launch|start|bring up|pull up)( (?:my |the )?)"
_END = r"(?=$|[.,!?;]| (?:and|then|for|app|to)\b)"


def normalize(text):
    # An uncertain verb is corrected only at the start, with a plausible target.
    text = re.sub(
        r"^((?:(?:hey |hi |okay )?orbit[, ]+)?(?:please )?)(?:orbin|oppen|oh pen|opun)[, ]+(?=\w)",
        r"\1open ", text, flags=re.I,
    )
    for pattern, name in _NAMES:
        text = re.sub(
            _START + _LAUNCH + pattern + _END,
            lambda m: "".join(m.groups()) + name,
            text, flags=re.I,
        )
    return text


def combine(text):
    # Bind a site's search to its target before splitting independent actions.
    prefix = _START + r"(?:open|launch|start|go to|bring up) (?:my |the )?"
    join = r",? (?:and then |then |and |to )?(?:please )?"
    text = re.sub(
        prefix + r"(youtube|google|github|wikipedia|gmail)" + join
        + r"(?:search|look|find|look up) (?:for )?",
        r"\1\2search \3 for ", text, flags=re.I,
    )
    text = re.sub(
        prefix + r"youtube" + join + r"play ",
        r"\1\2search YouTube to play ", text, flags=re.I,
    )
    return re.sub(
        prefix + r"(?:vs code|vscode|visual studio code)" + join
        + r"(?:write|generate|draft|(?:build|make|create)(?= (?:a |the )?(?:\w+ )?(?:program|script|code|function)\b)) ",
        r"\1\2draft in VS Code ", text, flags=re.I,
    )


def search(text, youtube):
    match = re.fullmatch(r"play (.+?) (?:on|in) (?:you ?tube)", text, re.I)
    if not match:
        match = re.fullmatch(r"search youtube to play (.+)", text, re.I)
    if match:
        return "Find on YouTube · choose a result to play", youtube + quote_plus(match[1])
    match = re.fullmatch(r"(?:find|search|look for) (?:in )?(?:my )?g ?mail (?:for )?(.+)", text, re.I)
    if not match:
        match = re.fullmatch(
            r"(?:find|search for|show(?: me)?|look for) (?:my )?((?:e-?mails?|messages?|mail) .+?) (?:on|in) (?:my )?g ?mail", text, re.I,
        )
    if match:
        query = re.sub(r"^(?:my )?(?:e-?mails?|messages?|mail) (?=from )", "",
                       match[1], flags=re.I)
        sender = re.fullmatch(r"from (.+)", query, re.I)
        if sender:
            name = sender[1].strip()
            query = "from:" + ('"' + name + '"' if " " in name else name)
        return "Search Gmail in your browser", GMAIL + quote(query, safe="")
    return None
