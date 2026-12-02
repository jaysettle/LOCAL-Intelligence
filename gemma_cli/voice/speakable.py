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


_SENTENCE_DONE = re.compile(r"^(.*?[.!?])[\"')\]]*\s+(?=\S)", re.S)


class SentenceStream:
    """The streaming version of to_speech: feed the reply as it is generated and
    get back sentences ready to say, so speech starts with the first sentence
    instead of after the whole answer.

    Code fences and tables are skipped as they arrive; the budget is the same
    max_chars, and finish() ends with "the rest is on screen" when anything was
    left out.
    """

    def __init__(self, max_chars: int = 600):
        self.max_chars = max_chars
        self.spoken = 0
        self.left_out = False
        self.full = False
        self._buf = ""        # text of the current, unfinished line
        self._in_code = False

    def _say(self, raw: str):
        cleaned = _clean_line(raw)
        if not cleaned:
            return []
        if cleaned[-1] not in ".!?:;,":
            cleaned += "."
        if self.full:
            self.left_out = True
            return []
        if self.spoken and self.spoken + len(cleaned) > self.max_chars:
            self.full = self.left_out = True
            return []
        self.spoken += len(cleaned) + 1
        return [cleaned]

    def _line(self, line: str):
        stripped = line.strip()
        if stripped.startswith("```"):
            self._in_code = not self._in_code
            self.left_out = True
            return []
        if self._in_code or stripped.startswith("|"):
            self.left_out = True
            return []
        if not stripped or re.fullmatch(r"[-*_=]{3,}", stripped):
            return []
        return self._say(line)

    def feed(self, text: str):
        """Sentences completed by this piece of the reply."""
        out = []
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            out += self._line(line)
        # Inside an unfinished line: hand over its finished sentences early,
        # unless the line may turn out to be code, a table or a fence.
        head = self._buf.lstrip()
        if not self._in_code and head and head[0] not in "|`":
            while True:
                m = _SENTENCE_DONE.match(self._buf)
                if not m:
                    break
                out += self._say(m.group(0))
                self._buf = self._buf[m.end():]
        return out

    def finish(self):
        """Whatever is left, plus "the rest is on screen" if something was skipped."""
        out = self._line(self._buf) if self._buf.strip() else []
        self._buf = ""
        if self.left_out:
            out.append(ON_SCREEN)
        return out
