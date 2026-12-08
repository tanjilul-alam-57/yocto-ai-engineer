from pathlib import Path
import fnmatch
import hashlib
import re

ASSIGN = re.compile(r"^\s*([A-Za-z0-9_${}:+.-]+)\s*(\?=|\?\?=|:=|\+=|=|\.=|=\.)")
FILE_URI = re.compile(r"""file://([^\s"'\\]+)""")
MISTAKES = {
    "INCULDEPV": ("error", "Likely misspelling; INCULDEPV is not a standard BitBake variable."),
    "FILESEXTRAPATHS_prepend": ("warning", "Use modern override syntax: FILESEXTRAPATHS:prepend."),
    "FILESEXTRAPATHS_append": ("warning", "Use modern override syntax: FILESEXTRAPATHS:append."),
    "SRC_URI_append": ("warning", "Use modern override syntax: SRC_URI:append."),
    "DEPENDS_append": ("warning", "Use modern override syntax: DEPENDS:append."),
}

def issue(severity, code, message, line=None, suggestion=None):
    return {"severity": severity, "code": code, "message": message,
            "line": line, "suggestion": suggestion}

def active_lines(content):
    for n, raw in enumerate(content.splitlines(), 1):
        s = raw.strip()
        if s and not s.startswith("#"):
            yield n, raw

def assignments(content):
    found = {}
    for n, raw in active_lines(content):
        m = ASSIGN.match(raw)
        if m:
            found.setdefault(m.group(1), n)
    return found

def check_balance(content, issues):
    quote = None
    quote_line = None
    escaped = False
    depth = 0
    brace_line = None
    for n, raw in enumerate(content.splitlines(), 1):
        for ch in raw:
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
                    quote_line = None
            else:
                if ch in ("'", '"'):
                    quote, quote_line = ch, n
                elif ch == "#":
                    break
                elif ch == "{":
                    depth += 1
                    if brace_line is None:
                        brace_line = n
                elif ch == "}":
                    depth -= 1
                    if depth < 0:
                        issues.append(issue("error", "UNMATCHED_BRACE",
                            "Closing '}' has no matching opening '{'.", n,
                            "Check task blocks and variable expansions."))
                        depth, brace_line = 0, None
                    elif depth == 0:
                        brace_line = None
    if quote:
        issues.append(issue("error", "UNCLOSED_QUOTE",
            f"Unclosed {quote} quote.", quote_line, "Close the string with the matching quote."))
    if depth:
        issues.append(issue("error", "UNCLOSED_BRACE",
            "One or more opening '{' braces are not closed.", brace_line,
            "Check task blocks and ${...} variable expansions."))

def check_src_files(content, recipe_dir, issues):
    if not recipe_dir:
        return
    base = Path(recipe_dir).expanduser().resolve()
    for n, raw in active_lines(content):
        for m in FILE_URI.finditer(raw):
            name = m.group(1).split(";")[0]
            if not name or "${" in name:
                issues.append(issue("info", "DYNAMIC_SRC_URI",
                    f"Cannot statically resolve file://{name}.", n,
                    "Confirm the file is available through FILESPATH at parse time."))
            elif not any((d / name).is_file() for d in (base, base / "files")):
                issues.append(issue("warning", "SRC_FILE_NOT_FOUND",
                    f"Could not find '{name}' in the recipe directory or its files/ subdirectory.",
                    n, "Add the file or configure FILESEXTRAPATHS; BitBake FILESPATH may include other locations."))

def check_append(filename, layer_root, issues):
    if not layer_root:
        issues.append(issue("info", "APPEND_MATCH_NOT_CHECKED",
            "No layer_root supplied; .bbappend target was not checked."))
        return
    stem = Path(filename).name[:-len(".bbappend")]
    pattern = stem.replace("%", "*")
    found = False
    try:
        for p in Path(layer_root).expanduser().resolve().rglob("*.bb"):
            if p.name == stem or fnmatch.fnmatch(p.stem, pattern):
                found = True
                break
    except OSError:
        pass
    if not found:
        issues.append(issue("warning", "APPEND_TARGET_NOT_FOUND",
            f"No matching .bb recipe found under {layer_root}.",
            suggestion="Check the .bbappend filename and included layers."))

def validate_recipe_content(content, filename="generated.bb", recipe_dir=None, layer_root=None):
    issues = []
    if not isinstance(content, str) or not content.strip():
        issues.append(issue("error", "EMPTY_CONTENT", "Recipe content is empty."))
        content = ""
    if not filename.endswith((".bb", ".bbappend")):
        issues.append(issue("error", "INVALID_EXTENSION",
            "Filename must end in .bb or .bbappend."))
    append = filename.endswith(".bbappend")
    found = assignments(content)

    if not append:
        for key in ("SUMMARY", "LICENSE"):
            if key not in found:
                issues.append(issue("error", "MISSING_" + key,
                    f"Required recipe metadata '{key}' is missing or commented out.",
                    suggestion=f'Add an active {key} = "..." assignment.'))
        closed = any(re.match(r"""^\s*LICENSE\s*(?:\?=|:=|\+=|=)\s*['"]CLOSED['"]""", raw)
                     for _, raw in active_lines(content))
        if "LICENSE" in found and not closed and "LIC_FILES_CHKSUM" not in found:
            issues.append(issue("warning", "MISSING_LIC_FILES_CHKSUM",
                "LIC_FILES_CHKSUM is not present for a non-CLOSED license.",
                found["LICENSE"], "For source recipes, add a checksum for the applicable license text."))

    for n, raw in active_lines(content):
        for token, (severity, message) in MISTAKES.items():
            if re.search(r"\b" + re.escape(token) + r"\b", raw):
                issues.append(issue(severity, "SUSPICIOUS_VARIABLE", message, n,
                                    "Review the variable name and use current BitBake syntax."))
        if re.match(r"^\s*P\s*(?:=|:=|\?=)", raw):
            issues.append(issue("warning", "OVERRIDES_P",
                "P normally represents PN-PV; overriding it is unusual.", n,
                "Remove this assignment unless you have a verified reason."))
        if re.match(r"^\s*FILESEXTRAPATHS\s*=", raw):
            issues.append(issue("warning", "FILESEXTRAPATHS_ASSIGNMENT",
                "FILESEXTRAPATHS is commonly extended with :prepend and a trailing colon.", n,
                'For example: FILESEXTRAPATHS:prepend := "${THISDIR}/files:".'))

    check_balance(content, issues)
    check_src_files(content, recipe_dir, issues)
    if append:
        check_append(filename, layer_root, issues)

    seen, unique = set(), []
    for item in issues:
        key = (item["severity"], item["code"], item["line"], item["message"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    errors = sum(x["severity"] == "error" for x in unique)
    warnings = sum(x["severity"] == "warning" for x in unique)
    return {
        "valid": errors == 0,
        "error_count": errors,
        "warning_count": warnings,
        "info_count": sum(x["severity"] == "info" for x in unique),
        "issues": unique,
        "checks": {
            "required_metadata": not append,
            "common_mistakes": True,
            "quote_and_brace_balance": True,
            "src_uri_files": bool(recipe_dir),
            "append_target": append and bool(layer_root),
        },
        "validation_mode": "static_only_not_bitbake_parse",
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "limitations": [
            "This is a conservative static checker, not BitBake's parser.",
            "It does not evaluate variable expansion, overrides, Python expressions, classes, providers, tasks, or build results.",
            "SRC_URI checks cover conventional recipe and files/ locations only; FILESPATH may include other locations."
        ],
    }
