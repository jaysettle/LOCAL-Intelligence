"""Turn an agent reply (markdown, code, paths, tables) into something worth saying aloud.

The screen still shows the full reply. What gets spoken is the prose: code
blocks and tables are skipped, markdown markers are stripped, long paths are
cut to their last part, and the whole thing is capped so a long answer does
not become a five-minute monologue. When anything was left out, the speech
ends by saying so.
"""

import re

ON_SCREEN = "The rest is on screen."

_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL = re.compile(r"https?://\S+")
_INLINE_CODE = re.compile(r"`([^`]*)`")
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|~~)(?=\S)(.+?)(?<=\S)\1")
# A path with at least two separators: C:\a\b\c.txt, /usr/local/bin, ~/x/y
_PATH = re.compile(r"(?:[A-Za-z]:)?(?:[\\/~.]?[\w.\- ]*[\\/]){2,}([\w.\-]+)")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _clean_line(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^#{1,6}\s*", "", s)              # headings
    s = re.sub(r"^>\s?", "", s)                   # quotes
    s = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s)  # bullets / numbered lists
    s = _LINK.sub(r"\1", s)
    s = _URL.sub("a link", s)
    s = _INLINE_CODE.sub(r"\1", s)
    s = _PATH.sub(r"\1", s)
    s = _EMPHASIS.sub(r"\2", s)
    s = s.replace("**", "").replace("`", "")
    return s.strip()


def to_speech(markdown: str, max_chars: int = 600) -> str:
    """The spoken version of a reply; empty when there is nothing to say."""
    if not markdown or not markdown.strip():
        return ""
    left_out = False
    text, n = _FENCE.subn(" ", markdown)
    left_out |= n > 0

    parts = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):          # table rows and separators
            left_out = True
            continue
        if re.fullmatch(r"[-*_=]{3,}", stripped):  # horizontal rules
            continue
        cleaned = _clean_line(line)
        if not cleaned:
            continue
        # A line without end punctuation (a heading, a bullet) still deserves a pause.
        if cleaned[-1] not in ".!?:;,":
            cleaned += "."
        parts.append(cleaned)
    speech = " ".join(parts)
    speech = re.sub(r"\s+", " ", speech).strip()

    if len(speech) > max_chars:
        kept = ""
        for sentence in _SENTENCE_END.split(speech):
            if kept and len(kept) + 1 + len(sentence) > max_chars:
                break
            kept = f"{kept} {sentence}".strip()
        if len(kept) > max_chars:  # one enormous sentence
            kept = kept[:max_chars].rsplit(" ", 1)[0] + "."
        speech = kept
        left_out = True

    if not speech:
        return ON_SCREEN if left_out else ""
    if left_out:
        speech = f"{speech} {ON_SCREEN}"
    return speech
