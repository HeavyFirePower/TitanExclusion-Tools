"""Read image metadata without decoding pixels or allocating according to image size."""
import struct

SUPPORTED = {".tif", ".tiff", ".png", ".tga", ".jpg", ".jpeg", ".bmp", ".psd", ".psb", ".exr"}
REVIEW = {".webp", ".dds", ".hdr", ".gif", ".jp2", ".jxl", ".heic", ".avif", ".ico"}

def read(f, n):
    data = f.read(n)
    if len(data) != n:
        raise ValueError("truncated")
    return data

def unpack(f, fmt):
    return struct.unpack(fmt, read(f, struct.calcsize(fmt)))

def tiff(f):
    order = {b"II": "<", b"MM": ">"}.get(read(f, 2))
    if not order:
        raise ValueError("signature")
    def get(fmt):
        return unpack(f, order + fmt)[0]
    version = get("H")
    if version == 42:
        offset, count, inline = "I", "H", 4
    elif version == 43 and get("H") == 8 and get("H") == 0:
        offset, count, inline = "Q", "Q", 8
    else:
        raise ValueError("version")
    f.seek(get(offset))
    n = get(count)
    if n > 65535:
        raise ValueError("directory size")
    fields = {}
    for _ in range(n):
        tag, kind = unpack(f, order + "HH")
        length = get(offset)
        value = read(f, inline)
        if tag not in (256, 257, 258):
            continue
        fmt = {3: "H", 4: "I", 16: "Q"}.get(kind)
        if not fmt or not 0 < length <= 64:
            raise ValueError("field type")
        size = struct.calcsize(order + fmt) * length
        if size > inline:
            pos = f.tell()
            f.seek(struct.unpack(order + offset, value)[0])
            value = read(f, size)
            f.seek(pos)
        fields[tag] = struct.unpack(order + str(length) + fmt, value[:size])
    return fields[256][0], fields[257][0], fields.get(258, (1,))

def jpeg(f):
    if read(f, 2) != b"\xff\xd8":
        raise ValueError("signature")
    frames = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    for _ in range(65536):
        if read(f, 1) != b"\xff":
            raise ValueError("marker")
        marker = read(f, 1)[0]
        while marker == 0xFF:
            marker = read(f, 1)[0]
        if marker in (0xDA, 0xD9):
            break
        if marker in {0x01, *range(0xD0, 0xD9)}:
            continue
        size, = unpack(f, ">H")
        if size < 2:
            break
        if marker in frames and size >= 8:
            bits, h, w = unpack(f, ">BHH")
            return w, h, (bits,)
        f.seek(size - 2, 1)
    raise ValueError("missing frame")

def tga(f):
    head = read(f, 18)
    kind, palette, depth = head[2], head[7], head[16]
    w, h = struct.unpack_from("<HH", head, 12)
    if kind in (1, 9) and head[1] == 1:
        depth = palette
    elif kind in (3, 11):
        if depth == 16 and head[17] & 15 == 8:
            return w, h, (8, 8)
        if depth in (8, 16):
            return w, h, (depth,)
        raise ValueError("grayscale depth")
    elif kind not in (2, 10):
        raise ValueError("image type")
    return w, h, {15: (5,)*3, 16: (5,)*3, 24: (8,)*3, 32: (8,)*4}[depth]

def bmp(f):
    if read(f, 2) != b"BM":
        raise ValueError("signature")
    f.seek(14)
    size, = unpack(f, "<I")
    if size == 12:
        w, h, _, depth = unpack(f, "<HHHH")
        compression = 0
    elif size >= 40:
        w, h, _, depth, compression = unpack(f, "<iiHHI")
    else:
        raise ValueError("header")
    if compression in (3, 6):
        f.seek(14 + 40)
        masks = unpack(f, "<IIII" if compression == 6 else "<III")
        bits = tuple(mask.bit_count() for mask in masks)
    else:
        bits = {1:(1,), 4:(4,), 8:(8,), 16:(5,5,5), 24:(8,8,8), 32:(8,8,8,8)}[depth]
    return w, abs(h), bits

def exr(f):
    if read(f, 4) != b"\x76\x2f\x31\x01":
        raise ValueError("signature")
    read(f, 4)
    def token():
        value = bytearray()
        for _ in range(256):
            char = read(f, 1)
            if char == b"\0":
                return bytes(value)
            value.extend(char)
        raise ValueError("attribute name")
    bits, window = [], None
    for _ in range(4096):
        name = token()
        if not name:
            break
        kind = token()
        size, = unpack(f, "<I")
        end = f.tell() + size
        if name == b"dataWindow" and kind == b"box2i" and size == 16:
            window = unpack(f, "<iiii")
        if name == b"channels" and kind == b"chlist":
            while f.tell() < end and token():
                channel, = unpack(f, "<i")
                bits.append({0:32, 1:16, 2:32}[channel])
                read(f, 12)
                if len(bits) > 1024 or f.tell() > end:
                    raise ValueError("channel list")
        f.seek(end)
    if not window or not bits:
        raise ValueError("missing channels or data window")
    x0,y0,x1,y1 = window
    return x1-x0+1, y1-y0+1, tuple(bits)

def metadata(path):
    ext = path.suffix.lower()
    with path.open("rb") as f:
        if ext in (".tif", ".tiff"):
            result = tiff(f)
        elif ext in (".jpg", ".jpeg"):
            result = jpeg(f)
        elif ext == ".tga":
            result = tga(f)
        elif ext == ".bmp":
            result = bmp(f)
        elif ext == ".exr":
            result = exr(f)
        elif ext == ".png":
            if read(f, 16) != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR":
                raise ValueError("signature")
            w,h,bits,color,compression,filtering,interlace = unpack(f, ">IIBBBBB")
            depths = {0:(1,2,4,8,16), 2:(8,16), 3:(1,2,4,8), 4:(8,16), 6:(8,16)}
            if bits not in depths[color] or compression or filtering or interlace > 1:
                raise ValueError("IHDR")
            result = w,h,(bits,)
        elif ext in (".psd", ".psb"):
            if read(f, 4) != b"8BPS" or unpack(f, ">H")[0] not in (1,2):
                raise ValueError("signature")
            f.seek(14)
            h,w,bits = unpack(f, ">IIH")
            result = w,h,(bits,)
        else:
            raise ValueError("unsupported")
    if min(result[0], result[1], *result[2]) <= 0:
        raise ValueError("invalid dimensions or channel depth")
    return result
