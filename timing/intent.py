"""The call routing rule receives text only."""

import re


def intent(text):
    clean = re.sub("[^a-z]+", " ", text.lower())
    if re.search(r"\b(cancel|never ?mind|do not|don t|hold off|forget)\b", clean):
        return "hold"
    days = re.findall(
        r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", clean
    )
    return days[-1].title() if days else "review"
