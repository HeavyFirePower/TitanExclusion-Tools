"""Lossless scanline decoders for RGB(A) source art when Pillow is absent or
would truncate 16-bit samples. Pillow is optional for other common formats.
"""
from array import array
from contextlib import contextmanager
import struct
import sys
import zlib

if __package__:
    from .image_header import metadata, read
else:
    from image_header import metadata, read


def _samples(data, bits, order):
    if bits == 8:
        return data
    values = array("H")
    values.frombytes(data)
    if (order == "<") != (sys.byteorder == "little"):
        values.byteswap()
    return values


def _pixels(samples, channels, maximum, gray=False, transparent=None):
    it = iter(samples)
    if gray:
        values = ((v,v,v,a) for v,a in zip(it,it)) if channels == 2 else ((v,v,v,maximum) for v in it)
    elif channels == 4:
        values = zip(it,it,it,it)
    else:
        values = ((r,g,b,maximum) for r,g,b in zip(it,it,it))
    if transparent is None:
        return values
    return ((r,g,b,0 if (r,g,b)==transparent else a) for r,g,b,a in values)


def _inflate(data, size):
    stream = zlib.decompressobj()
    raw = stream.decompress(data, size+1)
    if len(raw)!=size or not stream.eof:
        raise ValueError("deflate size mismatch")
    return raw


def _lzw(data, size):
    # TIFF uses MSB-first codes and early-change code widths.
    initial = [bytes([n]) for n in range(256)]+[b"",b""]
    table = initial.copy()
    out = bytearray()
    width, reservoir, available, pos = 9,0,0,0
    prev = b""
    while pos < len(data) or available >= width:
        while available < width:
            if pos == len(data):
                raise ValueError("incomplete LZW code")
            reservoir = (reservoir << 8) | data[pos]
            pos+=1
            available+=8
        available-=width
        code=reservoir >> available
        reservoir &= (1<<available)-1
        if code==256:
            table,prev,width=initial.copy(),b"",9
            continue
        if code==257:
            break
        if code<len(table):
            entry=table[code]
        elif code==len(table) and prev:
            entry=prev+prev[:1]
        else:
            raise ValueError("invalid LZW code")
        out.extend(entry)
        if len(out)>size:
            raise ValueError("oversize TIFF strip")
        if prev and len(table)<4096:
            table.append(prev+entry[:1])
            if len(table)==(1<<width)-1 and width<12:
                width+=1
        prev=entry
    if len(out)!=size:
        raise ValueError("short TIFF strip")
    return out


def _tiff_rows(f,w,h,bits):
    order={b"II":"<",b"MM":">"}[read(f,2)]
    def field(fmt):
        return struct.unpack(order+fmt,read(f,struct.calcsize(order+fmt)))[0]
    if field("H")!=42:
        raise ValueError("unsupported TIFF directory")
    f.seek(field("I"))
    tags={}
    for _ in range(field("H")):
        tag,kind,count=struct.unpack(order+"HHI",read(f,8))
        raw=read(f,4)
        if tag not in (258,259,262,273,274,277,278,279,284,317,338,339):
            continue
        fmt={3:"H",4:"I"}.get(kind)
        if not fmt or count>max(32,h): raise ValueError("invalid TIFF tag")
        size=struct.calcsize(order+fmt)*count
        if size>4:
            pos=f.tell(); f.seek(struct.unpack(order+"I",raw)[0])
            raw=read(f,size); f.seek(pos)
        tags[tag]=struct.unpack(order+str(count)+fmt,raw[:size])
    val=lambda tag,default:tags.get(tag,(default,))[0]
    channels,photo=val(277,1),val(262,2)
    if (val(284,1)!=1 or val(274,1)!=1 or any(i!=1 for i in tags.get(339,(1,))) or
        photo not in (1,2) or channels not in ((1,2) if photo==1 else (3,4)) or
        any(i!=bits for i in tags[258]) or val(317,1) not in (1,2)):
        raise ValueError("unsupported TIFF sample layout")
    offsets,lengths=tags[273],tags[279]
    block=val(278,h)
    if block<1 or len(offsets)!=(h+block-1)//block or len(offsets)!=len(lengths):
        raise ValueError("invalid TIFF strips")
    stride=w*channels*(bits//8)
    mask=(1<<bits)-1
    for i,(offset,length) in enumerate(zip(offsets,lengths)):
        size=min(block,h-i*block)*stride
        if size>256*1024**2 or length>size*2+65536: raise ValueError("oversize strip")
        f.seek(offset); packed=read(f,length)
        compression=val(259,1)
        if compression in (8,32946): raw=_inflate(packed,size)
        elif compression==5: raw=_lzw(packed,size)
        elif compression==1 and length==size: raw=packed
        else: raise ValueError("unsupported TIFF compression")
        for start in range(0,size,stride):
            row=_samples(bytearray(raw[start:start+stride]),bits,order)
            if val(317,1)==2:
                for k in range(channels,len(row)):
                    row[k]=(row[k]+row[k-channels])&mask
            pixels=_pixels(row,channels,mask,photo==1)
            if val(338,2)==1 and channels in (2,4):
                pixels=((min(mask,round(r*mask/a)),min(mask,round(g*mask/a)),min(mask,round(b*mask/a)),a)
                        if a else (0,0,0,0) for r,g,b,a in pixels)
            yield pixels


def _png_rows(f,w,h,bits):
    if read(f,8)!=b"\x89PNG\r\n\x1a\n": raise ValueError("PNG signature")
    decoder=zlib.decompressobj()
    previous=None
    pending=bytearray()
    emitted=0
    transparent=None
    color=None
    while True:
        size,kind=struct.unpack(">I4s",read(f,8))
        if size>2**30: raise ValueError("oversize PNG chunk")
        crc=zlib.crc32(kind)
        left=size
        while left:
            data=read(f,min(left,65536))
            left-=len(data); crc=zlib.crc32(data,crc)
            if kind==b"IHDR":
                if size!=13: raise ValueError("PNG header")
                width,height,depth,color,compression,filtering,interlace=struct.unpack(">IIBBBBB",data)
                channels={0:1,2:3,4:2,6:4}.get(color)
                if (width,height,depth)!=(w,h,bits) or not channels or compression or filtering or interlace:
                    raise ValueError("unsupported PNG encoding")
                step=channels*(bits//8); stride=w*step
                previous=bytearray(stride)
            elif kind==b"tRNS" and color in (0,2):
                transparent=struct.unpack(">3H",data) if color==2 else (struct.unpack(">H",data)[0],)*3
            elif kind==b"IDAT":
                if previous is None: raise ValueError("missing PNG header")
                while data:
                    pending.extend(decoder.decompress(data,stride+1-len(pending)))
                    data=decoder.unconsumed_tail
                    if len(pending)!=stride+1: break
                    ft=pending[0]; row=pending[1:]; pending.clear()
                    if ft>4 or emitted>=h: raise ValueError("invalid PNG scanline")
                    if ft:
                        for i in range(stride):
                            a=row[i-step] if i>=step else 0
                            b=previous[i]; c=previous[i-step] if i>=step else 0
                            if ft==1: prediction=a
                            elif ft==2: prediction=b
                            elif ft==3: prediction=(a+b)//2
                            else:
                                p=a+b-c
                                pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
                                prediction=a if pa<=pb and pa<=pc else b if pb<=pc else c
                            row[i]=(row[i]+prediction)&255
                    previous=row
                    emitted+=1
                    yield _pixels(_samples(row,bits,">"),channels,(1<<bits)-1,color in (0,4),transparent)
        if struct.unpack(">I",read(f,4))[0]!=crc: raise ValueError("PNG CRC")
        if kind==b"IEND":
            if emitted!=h or pending or not decoder.eof: raise ValueError("incomplete PNG")
            return


def _tga_rows(f,w,h):
    head=read(f,18)
    kind=head[2]; n=head[16]//8
    if head[1] or kind not in (2,3,10,11) or n not in (1,3,4) or head[17]&192:
        raise ValueError("unsupported TGA layout")
    f.seek(head[0],1)
    def decoded():
        remaining=w*h
        while remaining:
            packet=read(f,1)[0] if kind>=10 else 0
            count=(packet&127)+1 if kind>=10 else min(remaining,w)
            if count>remaining: raise ValueError("invalid TGA run")
            raw=read(f,n)*count if packet&128 else read(f,n*count)
            remaining-=count
            yield raw
    # TGA RLE packets may cross scanlines, and rows may be bottom-up.
    import tempfile
    with tempfile.TemporaryFile() as normalized:
        for raw in decoded(): normalized.write(raw)
        for y in range(h):
            normalized.seek((y if head[17]&32 else h-1-y)*w*n)
            row=read(normalized,w*n)
            fmt={1:"B",3:"BBB",4:"BBBB"}[n]
            samples=struct.iter_unpack(fmt,row)
            if head[17]&16: samples=reversed(list(samples))
            yield ((p[2],p[1],p[0],p[3] if n==4 and head[17]&15 else 255)
                   if n>1 else (p[0],p[0],p[0],255) for p in samples)


@contextmanager
def open_pixels(path,prefer_pillow=True):
    w,h,depth=metadata(path)
    bits=max(depth)
    if w>1048576 or bits not in (8,16):
        raise ValueError("image size or precision exceeds the supported decoder range")
    # Pillow's RGBA conversion truncates 16-bit RGB to 8-bit. Read native
    # integer scanlines for those files, including partial alpha below 1/255.
    if prefer_pillow and bits==8 and w*h<=8192**2:
        try:
            from PIL import Image
        except (ImportError,OSError):
            Image=None
        if Image is not None:
            with Image.open(path) as im:
                if im.size!=(w,h): raise ValueError("dimension mismatch")
                def rows():
                    for top in range(0,h,32):
                        tile=im.crop((0,top,w,min(h,top+32))).convert("RGBA")
                        raw=tile.tobytes()
                        for start in range(0,len(raw),w*4):
                            yield struct.iter_unpack("4B",memoryview(raw)[start:start+w*4])
                yield w,h,255,rows()
            return
    ext=path.suffix.lower()
    with path.open("rb") as f:
        if ext==".png": rows=_png_rows(f,w,h,bits)
        elif ext in (".tif",".tiff"): rows=_tiff_rows(f,w,h,bits)
        elif ext==".tga" and bits==8: rows=_tga_rows(f,w,h)
        else: raise ValueError("decoder unavailable")
        try: yield w,h,(1<<bits)-1,rows
        finally: rows.close()

