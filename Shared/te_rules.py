"""Pure v1.0 rules for Blender, Painter and the desktop source-image auditor."""
import json
from pathlib import Path
import re

RULES = json.loads(Path(__file__).with_name("te_rules_schema.json").read_text(encoding="utf-8-sig"))
ALBEDO = RULES["albedo_physical_range"]
NAMING = RULES["naming"]
TEXTURES = RULES["textures"]
_EXCLUDED_DIRECTORIES = frozenset(name.casefold() for name in RULES["excluded_directories"])
_PATTERNS = [re.compile(NAMING[key], re.ASCII) for key in ("pattern", "numbered_texture_part_pattern")]
_UDIM_SUFFIX = re.compile(NAMING["udim_suffix_pattern"], re.ASCII)
_ABBR = re.compile("(?i:" + "|".join(map(re.escape, NAMING["abbreviation_replacements"])) +
                   r")(?=[A-Z0-9_\W]|$)")
_EXPANSIONS = {k.casefold(): v for k, v in NAMING["abbreviation_replacements"].items()}

def split_texture_tile(stem):
    """Split a source stem (without file extension) into channel-bearing stem and tile ID."""
    match = _UDIM_SUFFIX.search(stem)
    if match:
        return stem[:match.start()], match["tile"]
    return stem, None


def name_issue(name, expected=None):
    """Return the first actionable issue, as a stable bilingual message key."""
    texture = NAMING["roles"]["texture"]
    if name.startswith(texture + "_"):
        name, _ = split_texture_tile(name)
    descriptor = name.rsplit("_", 1)[-1]
    if expected == texture and descriptor in TEXTURES["forbidden_suffixes"]:
        return "height"
    matches = (pattern.fullmatch(name) for pattern in _PATTERNS)
    match = next((result for result in matches if result), None)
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

def excluded_directory(path, *, include_legacy=False):
    """Check complete directory components. The opt-in applies only to Legacy."""
    parts = (part.casefold() for part in re.split(r"[/\\]+", str(path)))
    return any(part in _EXCLUDED_DIRECTORIES and (part != "legacy" or not include_legacy)
               for part in parts)


def forbidden_directory(path):
    forbidden = {part.casefold() for part in RULES["forbidden_path_segments"]}
    return any(part.casefold() in forbidden for part in re.split(r"[/\\]+", str(path)))

def pascal_part(text):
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
    asset = pascal_part(fields[0])
    part = pascal_part(fields[1]) if len(fields) > 1 else NAMING["default_part"]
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


def measure_albedo(path, prefer_pillow=True):
    """Run the desktop auditor's full-resolution Rule 26 on a base-color image."""
    from importlib import import_module
    parent = (__package__ or "").rpartition(".")[0]
    analyzer = import_module((parent + ".TextureAuditorGUI.albedo").lstrip("."))
    return analyzer.measure(Path(path), prefer_pillow=prefer_pillow)
