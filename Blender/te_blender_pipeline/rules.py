"""The packager embeds the canonical Shared files alongside this module."""
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location

_here = Path(__file__).resolve()
_path = _here.with_name("shared") / "te_rules.py"
if not _path.exists():
    _path = _here.parents[2] / "Shared" / "te_rules.py"
_spec = spec_from_file_location(__name__ + "_shared", _path)
shared = module_from_spec(_spec)
_spec.loader.exec_module(shared)
