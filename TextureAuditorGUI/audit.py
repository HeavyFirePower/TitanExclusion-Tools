from dataclasses import dataclass
import os
from pathlib import Path
import sys
import struct
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Shared"))
import te_rules
from albedo import Measurement, measure
from image_header import SUPPORTED, REVIEW, metadata

@dataclass(frozen=True)
class Result:
    path: Path
    width: int = 0
    height: int = 0
    bits: tuple = ()
    errors: tuple = ()
    notes: tuple = ()
    albedo: Measurement | None = None
    warnings: tuple = ()

    @property
    def status(self):
        if self.errors or (self.albedo and self.albedo.status=="fail"): return "fail"
        if self.warnings or (self.albedo and self.albedo.status=="warn"): return "warn"
        return "pass"

def audit_file(path):
    config = te_rules.TEXTURES
    errors, notes = [], []
    stem, _ = te_rules.split_texture_tile(path.stem)
    channel = stem.rsplit("_", 1)[-1]
    issue = te_rules.name_issue(path.stem, te_rules.NAMING["roles"]["texture"])
    if issue:
        errors.append(issue)
    if te_rules.forbidden_directory(path.parent) or te_rules.forbidden_directory(path.parent.resolve()):
        errors.append("directory")
    if path.suffix.lower() not in SUPPORTED:
        return Result(path, errors=tuple(errors + ["unsupported"]))
    try:
        w,h,bits = metadata(path)
    except (ValueError, OSError, KeyError, OverflowError):
        return Result(path, errors=tuple(errors + ["header"]))
    if config["power_of_two"] and (w & (w-1) or h & (h-1)):
        errors.append("pot")
    if min(bits) < config["minimum_channel_bits"]:
        errors.append("depth")
    elif channel in config["normal_suffixes"] and min(bits) < config["recommended_normal_bits"]:
        notes.append("normal")
    pixels = None
    warnings = []
    placeholder = path.stem.lower().startswith("t_default_") or "_core" in (p.casefold() for p in path.parts)
    if stem.lower().endswith("_bc") and not placeholder:
        try:
            pixels = measure(path)
        except (ValueError, OSError, RuntimeError, KeyError, OverflowError, MemoryError, EOFError,
                SyntaxError, StopIteration, struct.error, zlib.error):
            warnings.append("pixel_read")
    return Result(path, w, h, bits, tuple(errors), tuple(notes), pixels, tuple(warnings))

def scan(folder, recursive, on_result, on_error, cancelled, *, include_legacy=False):
    def error(exc):
        on_error(str(exc))
    folder = Path(folder)
    try:
        if (te_rules.excluded_directory(folder.absolute(), include_legacy=include_legacy)
                or te_rules.excluded_directory(folder.resolve(), include_legacy=include_legacy)):
            return
    except (OSError, RuntimeError) as exc:
        error(exc)
        return

    for current, dirs, files in os.walk(folder, topdown=True, onerror=error, followlinks=False):
        if cancelled():
            return
        dirs[:] = sorted(d for d in dirs if recursive
                         and not te_rules.excluded_directory(d, include_legacy=include_legacy)
                         and not os.path.islink(os.path.join(current, d))
                         and not getattr(os.path, "isjunction", lambda p: False)(os.path.join(current, d)))
        for name in sorted(files):
            if cancelled():
                return
            path = Path(current) / name
            if path.suffix.lower() in SUPPORTED | REVIEW:
                try:
                    on_result(audit_file(path))
                except (OSError, RuntimeError) as exc:
                    on_error(str(exc))
