"""Rule 26 on full-resolution source samples. No GPU or array runtime required."""
from array import array
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from itertools import repeat
from struct import error as StructError
from zlib import error as ZlibError
if __package__:
    from .pixel_source import open_pixels
    from .image_header import SUPPORTED, REVIEW
    from importlib import import_module
    _rules = import_module((__package__.rpartition(".")[0] + ".Shared.te_rules").lstrip("."))
    ALBEDO, albedo_severity = _rules.ALBEDO, _rules.albedo_severity
    split_texture_tile = _rules.split_texture_tile
else:
    from pixel_source import open_pixels
    from image_header import SUPPORTED, REVIEW
    from te_rules import ALBEDO, albedo_severity, split_texture_tile


@lru_cache(maxsize=2)
def linear_lut(maximum):
    # UE ImageCore stores linear channel results in float32.
    def linear(code):
        v=code/maximum
        return v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4
    return array("f",(linear(i) for i in range(maximum+1)))


@dataclass
class Measurement:
    visible: int=0
    dark: int=0
    dielectric: int=0
    bright: int=0
    mask: str=""
    mask_unreadable: bool=False

    @property
    def status(self):
        return max((albedo_severity(self.dark,self.visible),
                    ("warn" if self.mask_unreadable and self.visible else albedo_severity(self.bright,self.dielectric))),key=("pass","warn","fail").index)


def paired_mask(path):
    stem, tile = split_texture_tile(path.stem)
    target = ((stem[:-3] + "_ORM").casefold(), tile)
    matches = [p for p in path.parent.iterdir()
               if p.suffix.lower() in SUPPORTED | REVIEW
               and split_texture_tile(p.stem.casefold()) == target and p.is_file()]
    same=[p for p in matches if p.suffix.lower()==path.suffix.lower()]
    choices=same or matches
    if len(choices)>1:
        raise ValueError("ambiguous ORM")
    return choices[0] if choices else None


def _measure_pair(path,mask,prefer_pillow):
    counts=Measurement(mask=mask.name if mask else "")
    ref=linear_lut(255)
    low,high=ref[ALBEDO["min_srgb"]]-1e-8,ref[ALBEDO["max_non_metal_srgb"]]+1e-8
    with ExitStack() as stack:
        w,h,maximum,rows=stack.enter_context(open_pixels(path,prefer_pillow))
        lut=linear_lut(maximum)
        wr,wg,wb=ALBEDO["linear_luminance_weights"]
        red,green,blue=([weight*x for x in lut] for weight in (wr,wg,wb))
        if mask:
            mw,mh,mask_max,mask_rows=stack.enter_context(open_pixels(mask,prefer_pillow))
            half=ALBEDO["metallic_nonmetal_max_u8"] if mask_max==255 else (mask_max+1)//2
            xs=[(2*x+1)*mw//(2*w) for x in range(w)] if mw!=w else None
            mask_y=-1
        for y,pixels in enumerate(rows):
            if mask:
                target=(2*y+1)*mh//(2*h)
                while mask_y<target:
                    mask_row=[p[2]<=half for p in next(mask_rows)]
                    mask_y+=1
                flags=(mask_row[x] for x in xs) if xs else mask_row
            else:
                flags=repeat(True)
            for (r,g,b,a),nonmetal in zip(pixels,flags):
                if a==0: continue
                luminance=red[r]+green[g]+blue[b]
                counts.visible+=1
                counts.dark+=luminance<low
                if nonmetal:
                    counts.dielectric+=1
                    counts.bright+=luminance>high
        if mask:
            for _ in mask_rows: pass  # Verify any unused rows and the end of the file.
    return counts



def measure(path, prefer_pillow=True):
    # Preserve the valid dark reading if only the paired file is ambiguous or unreadable.
    failures=(OSError, ValueError, RuntimeError, KeyError, OverflowError, EOFError,
              SyntaxError, StopIteration, StructError, ZlibError)
    def read_pair(mask):
        if not prefer_pillow:
            return _measure_pair(path,mask,False)
        try:
            return _measure_pair(path,mask,True)
        except failures:
            return _measure_pair(path,mask,False)
    try:
        mask=paired_mask(path)
    except ValueError:
        mask=None
    else:
        if mask is None:
            return read_pair(None)
        try:
            return read_pair(mask)
        except failures:
            pass
    dark_only=read_pair(None)
    dark_only.dielectric=dark_only.bright=0
    dark_only.mask_unreadable=True
    dark_only.mask=mask.name if mask else ""
    return dark_only
