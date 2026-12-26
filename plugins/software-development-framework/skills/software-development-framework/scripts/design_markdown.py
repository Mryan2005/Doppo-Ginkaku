"""Read design sections and validate fenced language blocks in one pass."""

from dataclasses import dataclass
from difflib import get_close_matches
import re

from design_pseudocode import validate_pseudocode
from design_sql import validate_sql, validate_sql_like
from design_theme import validate_theme
from design_ui import validate_ui
from design_uml import validate_uml
from syntax_options import SQL_FORMATS, syntax_error


HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+)$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*?)\s*$")


def markdown_parts(text):
    opener = None
    for number, line in enumerate(text.splitlines(), 1):
        fence = FENCE.match(line)
        if opener is None:
            if fence:
                delimiter, info = fence.groups()
                opener = delimiter, info.split(), number
                body = []
            else:
                yield number, None, line
        elif (fence and fence[1][0] == opener[0][0]
              and len(fence[1]) >= len(opener[0]) and not fence[2].strip()):
            _, info_words, start = opener
            yield start, info_words, "\n".join(body)
            opener = None
        else:
            body.append(line)
    if opener:
        raise syntax_error("unclosed Markdown code fence", opener[2])


PYTHON_FENCES = {"python", "python3", "py"}
VALIDATORS = {"ui": validate_ui, "uml": validate_uml, "theme": validate_theme}


def validate_fragment(language, content, dialect=None, filename="<source>"):
    if language in PYTHON_FENCES:
        compile(content, filename, "exec", dont_inherit=True)
    elif language in SQL_FORMATS:
        checker = validate_sql if language == "sql" else validate_sql_like
        checker(content, dialect)
    elif language in VALIDATORS:
        VALIDATORS[language](content)
    else:
        raise ValueError(f"unsupported fragment: {language}")


def _flowchart(content):
    """Check the header only. Full Mermaid rendering is a separate check."""
    lines = [line.strip() for line in content.splitlines()]
    body = [line for line in lines if line and not line.startswith("%%")]
    if not body or any(line.startswith("%%{") for line in lines):
        raise SyntaxError("expected a Mermaid diagram without initialization directives")
    if not re.match(r"^(flowchart|graph)\b", body[0]):
        return False
    if len(body) < 2 or not re.match(r"^(flowchart|graph)\s+(TD|TB|LR|RL|BT)\b", body[0]):
        raise SyntaxError("expected a Mermaid flowchart direction and body")
    return True


def validate_fence(info, content):
    """Return whether a non-pseudocode fence counts as a design block."""
    language = info[0].lower() if info else ""
    if language == "mermaid":
        return _flowchart(content)
    if language in SQL_FORMATS and len(info) > 2:
        raise SyntaxError("expected at most one SQL dialect in the code fence")
    if language in VALIDATORS or language in SQL_FORMATS or language in PYTHON_FENCES:
        dialect = info[1].lower() if len(info) == 2 else None
        validate_fragment(language, content, dialect)
        return language not in PYTHON_FENCES
    if language and get_close_matches(language, ["pseudocode"], cutoff=0.85):
        raise syntax_error("use the pseudocode fence label", 0)
    return False


@dataclass
class DesignPart:
    start: int
    info: list[str] | None
    content: str
    cases: dict[str, int] | None = None
    behavior: bool = False


def design_parts(text):
    """Parse pseudocode once. Other fences are checked only for a full syntax review."""
    if "\x00" in text or text.removeprefix("\ufeff").lstrip().startswith("%PDF-"):
        raise syntax_error("expected plain Markdown text, not PDF or binary data", 1)
    for start, info, content in markdown_parts(text):
        part = DesignPart(start, info, content)
        if info and info[0].lower() == "pseudocode":
            try:
                part.cases, part.behavior = validate_pseudocode(content)
            except SyntaxError as error:
                raise syntax_error(error.msg, start + (error.lineno or 1)) from error
        yield part


def _index_cases(cases, part):
    for name, line in part.cases.items():
        if name in cases:
            raise syntax_error(f"duplicate test {name}", part.start + line)
        cases[name] = part.start + line


def design_index(parts):
    sections = []
    cases = {}
    for part in parts:
        if part.info is None and (heading := HEADING.match(part.content)):
            sections.append((heading[1], [part]))
        elif sections:
            sections[-1][1].append(part)
        if part.cases:
            _index_cases(cases, part)
    return sections, cases


def _validate_document_fence(part):
    try:
        return validate_fence(part.info, part.content)
    except SyntaxError as error:
        line = part.start + (1 if error.lineno is None else error.lineno)
        raise syntax_error(error.msg, line) from error


def validate_markdown(parts, *, require_tests=False, require_behavior=False):
    cases = {}
    has_behavior = has_design = False
    for part in parts:
        if part.info is None:
            continue
        if part.cases is not None:
            has_design = True
            has_behavior |= part.behavior
            _index_cases(cases, part)
            continue
        has_design |= _validate_document_fence(part)
    if not has_design:
        raise SyntaxError("no pseudocode, ui, uml, theme, or SQL code fence found")
    if require_tests and not cases:
        raise SyntaxError("design needs at least one pseudocode test case")
    if require_behavior and not has_behavior:
        raise SyntaxError("design needs behavior in a pseudocode fence")
