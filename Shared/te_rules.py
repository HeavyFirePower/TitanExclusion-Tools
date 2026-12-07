"""Pure v1.0 rules shared by Blender and the desktop source-image auditor."""
import json
from pathlib import Path
import re

RULES = json.loads(Path(__file__).with_name("te_rules_schema.json").read_text(encoding="utf-8-sig"))
ALBEDO = RULES["albedo_physical_range"]
NAMING = RULES["naming"]
TEXTURES = RULES["textures"]
_PATTERNS = [re.compile(NAMING[key], re.ASCII) for key in ("pattern", "numbered_texture_part_pattern")]
_ABBR = re.compile("(?i:" + "|".join(map(re.escape, NAMING["abbreviation_replacements"])) +
                   r")(?=[A-Z0-9_\W]|$)")
_EXPANSIONS = {k.casefold(): v for k, v in NAMING["abbreviation_replacements"].items()}

def name_issue(name, expected=None):
    """Return the first actionable issue, as a stable bilingual message key."""
    descriptor = name.rsplit("_", 1)[-1]
    texture = NAMING["roles"]["texture"]
    if expected == texture and descriptor in TEXTURES["forbidden_suffixes"]:
        return "height"
    match = next((m for pattern in _PATTERNS if (m := pattern.fullmatch(name))), None)
    if not match:
        return "format"
    prefix = match["prefix"]
    if prefix + "_" not in NAMING["prefixes"] or (expected and expected != prefix):
        return "prefix"
    if _ABBR.search(name):
        return "abbreviation"
    if prefix == texture:
        if descriptor in TEXTURES["forbidden_suffixes"]:
            return "height"
        if descriptor not in TEXTURES["suffixes"]:
            return "suffix"
    if prefix in NAMING["numbered_prefixes"] and not re.fullmatch("[0-9]{2}", descriptor):
        return "number"
    return None

def forbidden_directory(path):
    forbidden = {part.casefold() for part in RULES["forbidden_path_segments"]}
    return any(part.casefold() in forbidden for part in re.split(r"[/\\]+", str(path)))

def _pascal(text):
    text = _ABBR.sub(lambda m: _EXPANSIONS[m[0].casefold()], text)
    if re.search(r"[^A-Za-z0-9\s.-]", text):
        raise ValueError("format")
    return "".join(word[:1].upper() + word[1:] for word in re.findall(r"[A-Za-z0-9]+", text))

def mesh_name(source, prefix):
    """Keep asset identity and existing part/variant. Never truncate a serial number."""
    source = source.strip()
    if not name_issue(source, prefix):
        return source
    fields = source.split("_")
    if fields[0].upper() + "_" in NAMING["prefixes"]:
        fields.pop(0)
    if not fields or any(not f.strip() for f in fields):
        raise ValueError("format")
    serial = NAMING["default_descriptor"]
    if len(fields) >= 2 and fields[-1].isdigit():
        serial = fields.pop().zfill(2)
    if len(fields) > 2:
        raise ValueError("format")
    asset = _pascal(fields[0])
    part = _pascal(fields[1]) if len(fields) > 1 else NAMING["default_part"]
    result = "_".join((prefix, asset, part, serial))
    issue = name_issue(result, prefix)
    if issue:
        raise ValueError(issue)
    return result

def albedo_severity(count, total):
    """Exact, strict ratio boundaries for the number of eligible pixels."""
    from fractions import Fraction
    for key in ("fail", "warn"):
        limit = Fraction(str(ALBEDO[key + "_ratio"]))
        if count * limit.denominator > total * limit.numerator:
            return key
    return "pass"
