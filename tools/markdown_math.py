r"""A small Python-Markdown extension for LaTeX math.

Markdown sees the math before MathJax does. The extension replaces math with
private-use placeholders, then swaps in `\(...\)` / `\[...\]` *after* Markdown
has finished. That matters because Python-Markdown's escape pass would strip the
backslash from `\[`, `\]`, `\(` and `\)`.

Supported:
    $inline$          -> <span class="math math-inline">\(inline\)</span>
    $$display$$       -> <span class="math math-display">\[display\]</span>
    $$ display $$     -> <div class="math math-display">\[display\]</div>

Fenced/indented code and inline code are left alone:
- inline math registers below the backtick pattern,
- block math registers below the indented-code block processor.
"""
from __future__ import annotations

import html as htmlmod
import re
import xml.etree.ElementTree as etree

from markdown.blockprocessors import BlockProcessor
from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor

INLINE_MATH_RE = r"(?<!\\)\$(?!\$)([^\n$]+?)(?<!\\)\$(?!\$)"
INLINE_DISPLAY_RE = r"(?<!\\)\$\$(.+?)(?<!\\)\$\$"
BLOCK_DISPLAY_RE = r"^\s*\$\$(.+?)\$\$\s*$"
TOKEN_RE = re.compile("MATH(\\d+)")


class MathExtension(Extension):
    """Replace math with placeholders, then restore TeX delimiters at the end."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._items: list[tuple[bool, str]] = []

    def add(self, tex: str, display: bool) -> int:
        self._items.append((display, tex))
        return len(self._items) - 1

    def postprocess(self, text: str) -> str:
        def replace(match: re.Match) -> str:
            index = int(match.group(1))
            display, tex = self._items[index]
            open_delim, close_delim = (r"\[", r"\]") if display else (r"\(", r"\)")
            return open_delim + htmlmod.escape(tex, quote=False) + close_delim

        return TOKEN_RE.sub(replace, text)

    def extendMarkdown(self, md):
        # 190 is `backtick`: math must run after code spans so `$x$` in code is safe.
        md.inlinePatterns.register(
            _MathInlineProcessor(INLINE_DISPLAY_RE, md, self, display=True),
            "math-display", 186,
        )
        md.inlinePatterns.register(
            _MathInlineProcessor(INLINE_MATH_RE, md, self, display=False),
            "math-inline", 185,
        )
        # 80 is indented code; 75 keeps `$$` blocks from eating code blocks.
        md.parser.blockprocessors.register(
            _MathBlockProcessor(md.parser, self), "math-block", 75,
        )


class _MathInlineProcessor(InlineProcessor):
    def __init__(self, pattern: str, md, extension: MathExtension,
                 display: bool = False):
        super().__init__(pattern, md)
        self.extension = extension
        self.display = display

    def handleMatch(self, match, data):
        element = etree.Element("span")
        element.set("class", "math math-display" if self.display else "math math-inline")
        index = self.extension.add(match.group(1).strip(), self.display)
        element.text = f"MATH{index}"
        return element, match.start(0), match.end(0)


class _MathBlockProcessor(BlockProcessor):
    RE = re.compile(BLOCK_DISPLAY_RE, re.S)

    def __init__(self, parser, extension: MathExtension):
        super().__init__(parser)
        self.extension = extension

    def test(self, parent, block):
        return bool(self.RE.match(block))

    def run(self, parent, blocks):
        block = blocks.pop(0)
        match = self.RE.match(block)
        if not match:
            return False
        element = etree.SubElement(parent, "div")
        element.set("class", "math math-display")
        index = self.extension.add(match.group(1).strip(), True)
        element.text = f"MATH{index}"
        return True
