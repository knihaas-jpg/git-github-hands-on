import re

from bs4 import BeautifulSoup


_HEADING = re.compile(r"^h[1-6]$")
_TEXT_FIX_RULES = {
    "img-alt-missing",
    "img-alt-empty",
    "img-alt-suspicious",
    "img-alt-generic",
    "link-empty",
    "link-generic",
    "link-raw-url",
    "link-duplicate-label",
}


def apply_finding_fix(html, rule_id, element_snippet, replacement_text="", occurrence=0):
    if not isinstance(html, str) or not isinstance(element_snippet, str):
        raise ValueError("The page content or finding target is invalid.")
    if isinstance(occurrence, bool) or not isinstance(occurrence, int) or occurrence < 0:
        raise ValueError("The finding target is no longer available. Run a fresh audit.")

    soup = BeautifulSoup(html, "html.parser")
    parsed_snippet = BeautifulSoup(element_snippet, "html.parser").find()
    if parsed_snippet is None:
        raise ValueError("The finding target is no longer available. Run a fresh audit.")
    if rule_id.startswith("img-alt-"):
        candidates = soup.find_all("img")
    elif rule_id.startswith("link-"):
        candidates = soup.find_all("a")
    elif rule_id.startswith("heading-"):
        candidates = soup.find_all(_HEADING)
    else:
        raise ValueError("This finding does not have an apply-to-page fix.")

    matching = [candidate for candidate in candidates if str(candidate)[:2000] == element_snippet]
    if occurrence >= len(matching):
        raise ValueError("The page changed since this audit. Run a fresh audit before applying a fix.")
    target = matching[occurrence]

    if rule_id in _TEXT_FIX_RULES:
        replacement_text = replacement_text.strip() if isinstance(replacement_text, str) else ""
        maximum_length = 500 if rule_id.startswith("img-alt-") else 300
        if not replacement_text or len(replacement_text) > maximum_length:
            raise ValueError(f"Enter replacement text of 1 to {maximum_length} characters.")
        if rule_id.startswith("img-alt-"):
            target["alt"] = replacement_text
        elif rule_id == "link-empty":
            target["aria-label"] = replacement_text
        else:
            target.clear()
            target.append(replacement_text)
    elif rule_id == "heading-empty":
        if " ".join(target.stripped_strings):
            raise ValueError("This heading is no longer empty. Run a fresh audit.")
        target.decompose()
    elif rule_id == "heading-level-skipped":
        headings = soup.find_all(_HEADING)
        previous_level = None
        for heading in headings:
            if heading is target:
                break
            previous_level = int(heading.name[1])
        current_level = int(target.name[1])
        if previous_level is None or current_level <= previous_level + 1:
            raise ValueError("This heading no longer skips a level. Run a fresh audit.")
        replacement = soup.new_tag(f"h{previous_level + 1}")
        replacement.attrs = dict(target.attrs)
        for child in list(target.contents):
            replacement.append(child.extract())
        target.replace_with(replacement)
    else:
        raise ValueError("This finding does not have an apply-to-page fix.")
    return str(soup)
