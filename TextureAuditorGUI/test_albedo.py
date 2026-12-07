"""Boundary and cross-format regressions for the desktop Rule 26 implementation."""
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zlib
import sys

from audit import audit_file
from albedo import measure


def png(path, rows, depth=8):
    def chunk(t,b):
        return struct.pack(">I",len(b))+t+b+struct.pack(">I",zlib.crc32(t+b))
    width=len(rows[0])
    pack=struct.Struct(">4B" if depth==8 else ">4H").pack
    data=b"".join(b"\0"+b"".join(pack(*p) for p in row) for row in rows)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,len(rows),depth,6,0,0,0))
                     +chunk(b"IDAT",zlib.compress(data))+chunk(b"IEND",b""))


class AlbedoTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.bc=Path(self.dir.name)/"T_Brick_01_BC.png"
        self.orm=self.bc.with_name("T_Brick_01_ORM.png")

    def test_fraction_boundaries_and_grayscale(self):
        for n,status in [(5,"pass"),(6,"warn"),(15,"warn"),(16,"fail")]:
            for extreme in [29,244]:
                row=[(extreme,)*3+(255,)]*n+[(30,30,30,255),(243,243,243,255)]+[(100,100,100,255)]*(98-n)
                png(self.bc,[row])
                m=measure(self.bc)
                self.assertEqual((m.visible,m.dielectric,m.dark+m.bright,m.status),(100,100,n,status))

    def test_mask_centers_and_alpha(self):
        png(self.bc,[[(250,250,250,1),(255,255,255,0),(255,255,255,255),(0,0,0,255)]])
        png(self.orm,[[(200,250,128,0),(1,0,129,255)]])
        for no_pillow in [False,True]:
            with patch.dict(sys.modules,{"PIL":None} if no_pillow else {}):
                m=measure(self.bc)
                self.assertEqual((m.visible,m.dark,m.dielectric,m.bright),(3,1,1,1))

    def test_16bit_precision(self):
        png(self.bc,[[(30*257-1,)*3+(1,),(30*257,)*3+(65535,),
                      (243*257+1,)*3+(65535,),(243*257,)*3+(65535,)]],16)
        png(self.orm,[[(0,0,32768,65535)]],16)
        m=measure(self.bc)
        self.assertEqual((m.visible,m.dark,m.dielectric,m.bright),(4,1,4,1))

    def test_tga_rle_bottom_up_with_png_mask(self):
        # First packet is the bottom image row; the mask tests only the top.
        tga=self.bc.with_suffix(".tga")
        head=struct.pack("<3B5x4H2B",0,0,10,0,0,2,2,32,8)
        tga.write_bytes(head+bytes([129,0,0,0,255,129,250,250,250,255]))
        png(self.orm,[[(0,0,128,0)],[(0,0,129,255)]])
        with patch.dict(sys.modules,{"PIL":None}):
            m=measure(tga)
        self.assertEqual((m.visible,m.dark,m.dielectric,m.bright),(4,2,2,2))

    def test_16bit_tiff_rgb_and_opaque_fallback(self):
        # Classic little-endian RGB TIFF, one strip; put samples immediately
        # after the out-of-line BitsPerSample array.
        tiff=self.bc.with_suffix(".tif")
        fields=[(256,4,1,2),(257,4,1,1),(258,3,3,0),(259,3,1,1),(262,3,1,2),
                (273,4,1,0),(277,3,1,3),(278,4,1,1),(279,4,1,12),(284,3,1,1)]
        offset=8+2+12*len(fields)+4
        tags=b"".join(struct.pack("<HHII",t,k,n,offset if t==258 else offset+6 if t==273 else v)
                      for t,k,n,v in fields)
        raw=struct.pack("<3H",16,16,16)+struct.pack("<6H",*([30*257-1]*3+[243*257+1]*3))
        tiff.write_bytes(b"II"+struct.pack("<HIH",42,8,len(fields))+tags+bytes(4)+raw)
        m=measure(tiff)
        self.assertEqual((m.visible,m.dark,m.dielectric,m.bright),(2,1,2,1))

    def test_blank_and_unreadable_mask(self):
        png(self.bc,[[(255,255,255,0)]])
        self.assertEqual(measure(self.bc).visible,0)
        self.orm.write_bytes(b"broken")
        png(self.bc,[[(0,0,0,255)]])
        result=audit_file(self.bc)
        self.assertTrue(result.albedo.mask_unreadable)
        self.assertEqual((result.albedo.dark,result.status),(1,"fail"))

if __name__=="__main__":
    unittest.main()

