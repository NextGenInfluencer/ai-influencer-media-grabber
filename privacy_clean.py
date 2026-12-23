"""Privacy-only cleaning: remove private metadata without re-encoding the media.

Location, device, author, date and editing-history metadata is removed. Pictures, sound and
Content Credentials (C2PA) are left as they are. When removed metadata says that a file was made
with AI, a standard IPTC "digital source type" label is written back in its place.
"""
import io
import os
import re
import struct
import zlib

import job_process as subprocess

SOURCE_TYPE = 'http://cv.iptc.org/newscodes/digitalsourcetype/'
_SOURCE_TYPE_RE = re.compile(
    rb'digitalsourcetype/(trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|algorithmicMedia'
    rb'|algorithmicallyEnhanced|compositeSynthetic|dataDrivenMedia|virtualRecording|digitalCreation)\b')
# Only unambiguous generator traces: a false match would label a real photo as AI-made.
_AI_TRACE_RE = re.compile(
    rb'made with google ai|midjourney|dall[\xb7\-\s]?e\s?\d|stable diffusion|comfyui|novelai|adobe firefly|openai'
    rb'|"class_type"|steps: \d+, sampler|\baigc\b|ai[- ]generated', re.IGNORECASE)
# Content Credentials can also be stored online, with only this link in the file.
_PROVENANCE_RE = re.compile(rb'''dcterms:provenance(?:=["']|>)(https?://[^"'<>\s]{1,2000})''')
_XMP_UUID = bytes.fromhex('be7acfcb97a942e89c71999491e3afac')
_C2PA_UUID = bytes.fromhex('d8fec3d61b0e483c92975828877ec481')
_EMPTY_XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"></x:xmpmeta>'
_PNG_MAGIC = b'\x89PNG\r\n\x1a\n'


class PrivacyError(ValueError):
    """The file cannot be cleaned safely in this mode."""


def find_ai_label(blobs):
    """Return (IPTC source type, Content Credentials link) found in removed metadata, or None."""
    data = b'\n'.join(blobs)
    data += b'\n' + data.replace(b'\0', b'')  # EXIF comments are often UTF-16.
    match = _SOURCE_TYPE_RE.search(data)
    source = match.group(1).decode() if match else 'trainedAlgorithmicMedia' if _AI_TRACE_RE.search(data) else None
    link = _PROVENANCE_RE.search(data)
    link = link.group(1).decode() if link else None
    return (source, link) if source or link else None


def label_xmp(label):
    source, link = label
    values = f' Iptc4xmpExt:DigitalSourceType="{SOURCE_TYPE}{source}"' if source else ''
    values += f' dcterms:provenance="{link}"' if link else ''
    return ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
            f'xmlns:dcterms="http://purl.org/dc/terms/"{values}/></rdf:RDF></x:xmpmeta>').encode()


def label_text(label):
    return ' '.join(([f'DigitalSourceType: {SOURCE_TYPE}{label[0]}'] if label[0] else [])
                    + ([f'Content Credentials: {label[1]}'] if label[1] else []))


def _exif_orientation(exif):
    """Read only the orientation from a TIFF-structured EXIF block."""
    try:
        order = {b'II': '<', b'MM': '>'}[exif[:2]]
        offset = struct.unpack_from(order + 'I', exif, 4)[0]
        for index in range(struct.unpack_from(order + 'H', exif, offset)[0]):
            tag, kind, _count, value = struct.unpack_from(order + 'HHIH', exif, offset + 2 + index * 12)
            if tag == 0x0112 and kind == 3 and 1 <= value <= 8:
                return value
    except (KeyError, struct.error):
        pass
    return 1


def _orientation_exif(orientation):
    return b'MM\0*\0\0\0\x08\0\x01' + struct.pack('>HHIHH', 0x0112, 3, 1, orientation, 0) + b'\0\0\0\0'


# --- JPEG -----------------------------------------------------------------------------------

def _clean_jpeg(data):
    kept, removed, orientation = [], [], 1
    pos, end = 2, None
    while end is None:
        while data[pos:pos + 2] == b'\xff\xff':
            pos += 1
        if pos + 2 > len(data) or data[pos] != 0xFF:
            raise PrivacyError('Damaged JPEG file.')
        marker = data[pos + 1]
        if marker == 0xD9:
            end = pos + 2
            break
        size = struct.unpack_from('>H', data, pos + 2)[0]
        segment, body = data[pos:pos + 2 + size], data[pos + 4:pos + 2 + size]
        pos += 2 + size
        if marker == 0xDA:
            # Entropy-coded data runs until the next marker that is not a restart or a stuffed byte.
            scan_end = pos
            while True:
                scan_end = data.find(b'\xff', scan_end)
                if scan_end < 0 or scan_end + 1 >= len(data):
                    raise PrivacyError('Damaged JPEG file.')
                if data[scan_end + 1] == 0 or 0xD0 <= data[scan_end + 1] <= 0xD7:
                    scan_end += 2
                elif data[scan_end + 1] == 0xFF:
                    scan_end += 1
                else:
                    break
            kept.append(segment + data[pos:scan_end])
            pos = scan_end
            continue
        keep = (not (0xE0 <= marker <= 0xEF or marker == 0xFE)
                or (marker == 0xE0 and body.startswith(b'JFIF\0'))
                or (marker == 0xE2 and body.startswith(b'ICC_PROFILE\0'))
                or marker == 0xEB  # C2PA Content Credentials
                or (marker == 0xEE and body.startswith(b'Adobe')))
        if keep:
            kept.append(segment)
            continue
        removed.append(body)
        if marker == 0xE1 and body.startswith(b'Exif\0\0'):
            orientation = _exif_orientation(body[6:])
    # Anything after the end marker (previews, motion-photo video) can carry its own metadata.
    removed.append(data[end:])
    label = find_ai_label(removed)
    extra = b''
    if orientation != 1:
        payload = b'Exif\0\0' + _orientation_exif(orientation)
        extra += b'\xff\xe1' + struct.pack('>H', len(payload) + 2) + payload
    if label:
        payload = b'http://ns.adobe.com/xap/1.0/\0' + label_xmp(label)
        extra += b'\xff\xe1' + struct.pack('>H', len(payload) + 2) + payload
    at = 1 if kept and kept[0][1] == 0xE0 else 0
    return b'\xff\xd8' + b''.join(kept[:at]) + extra + b''.join(kept[at:]) + b'\xff\xd9', label


# --- PNG ------------------------------------------------------------------------------------

_PNG_KEEP = {b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS', b'cHRM', b'gAMA', b'iCCP', b'sBIT', b'sRGB', b'cICP',
             b'mDCV', b'cLLI', b'mDCv', b'cLLi', b'bKGD', b'hIST', b'pHYs', b'sPLT', b'acTL', b'fcTL', b'fdAT', b'caBX'}


def _png_chunk(kind, body):
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))


def _png_text(kind, body):
    """Undo text compression, so that AI traces inside it are seen."""
    try:
        packed = None
        if kind == b'zTXt':
            packed = body.split(b'\0', 1)[1][1:]
        elif kind == b'iTXt':
            _key, rest = body.split(b'\0', 1)
            if rest[0]:
                packed = rest[2:].split(b'\0', 2)[2]
        if packed is not None:
            return body + zlib.decompressobj().decompress(packed, 16 * 1024 * 1024)
    except (IndexError, ValueError, zlib.error):
        pass
    return body


def _clean_png(data):
    kept, removed, orientation, pos = [], [], 1, 8
    while True:
        if pos + 12 > len(data):
            raise PrivacyError('Damaged PNG file.')
        size, kind = struct.unpack_from('>I4s', data, pos)
        body = data[pos + 8:pos + 8 + size]
        if kind in _PNG_KEEP:
            kept.append(data[pos:pos + 12 + size])
        elif not kind[0] & 0x20:
            raise PrivacyError('This PNG uses a feature the cleaner does not know.')
        else:
            removed.append(_png_text(kind, body))
            if kind == b'eXIf':
                orientation = _exif_orientation(body)
        pos += 12 + size
        if kind == b'IEND':
            break
    removed.append(data[pos:])
    label = find_ai_label(removed)
    extra = []
    if orientation != 1:
        extra.append(_png_chunk(b'eXIf', _orientation_exif(orientation)))
    if label:
        extra.append(_png_chunk(b'iTXt', b'XML:com.adobe.xmp\0\0\0\0\0' + label_xmp(label)))
    return _PNG_MAGIC + kept[0] + b''.join(extra) + b''.join(kept[1:]), label


# --- WebP -----------------------------------------------------------------------------------

def _clean_webp(data):
    kept, removed, orientation, pos = [], [], 1, 12
    end = min(len(data), 8 + struct.unpack_from('<I', data, 4)[0])
    while pos + 8 <= end:
        kind, size = struct.unpack_from('<4sI', data, pos)
        body = data[pos + 8:pos + 8 + size]
        if kind in {b'VP8 ', b'VP8L', b'VP8X', b'ALPH', b'ANIM', b'ANMF', b'ICCP', b'C2PA'}:
            kept.append([kind, body])
        else:
            removed.append(body)
            if kind == b'EXIF':
                orientation = _exif_orientation(body[6:] if body.startswith(b'Exif\0\0') else body)
        pos += 8 + size + (size & 1)
    removed.append(data[end:])
    label = find_ai_label(removed)
    if not kept:
        raise PrivacyError('Damaged WebP file.')
    # EXIF and XMP exist only in the extended format, so simple files never need a label moved.
    if kept[0][0] == b'VP8X':
        flags = kept[0][1][0] & ~0x0C
        if orientation != 1:
            flags |= 0x08
            kept.append([b'EXIF', _orientation_exif(orientation)])
        if label:
            flags |= 0x04
            kept.append([b'XMP ', label_xmp(label)])
        kept[0][1] = bytes([flags]) + kept[0][1][1:]
    elif label:
        raise PrivacyError('The AI label in this WebP cannot be kept.')
    body = b''.join(kind + struct.pack('<I', len(part)) + part + b'\0' * (len(part) & 1) for kind, part in kept)
    return b'RIFF' + struct.pack('<I', len(body) + 4) + b'WEBP' + body, label


# --- GIF ------------------------------------------------------------------------------------

def _clean_gif(data):
    def blocks(at):
        while data[at]:
            at += data[at] + 1
        return at + 1

    def table(flags):
        return 3 * (2 << (flags & 7)) if flags & 0x80 else 0

    try:
        pos = 13 + table(data[10])
        kept, removed = [data[:pos]], []
        while data[pos] != 0x3B:
            start = pos
            if data[pos] == 0x2C:
                pos = blocks(pos + 10 + table(data[pos + 9]) + 1)
                kept.append(data[start:pos])
            elif data[pos] == 0x21:
                kind, name = data[pos + 1], data[pos + 3:pos + 14]
                pos = blocks(pos + 2)
                wanted = kind in (0xF9, 0x01) or (kind == 0xFF and (
                    name in (b'NETSCAPE2.0', b'ANIMEXTS1.0', b'ICCRGBG1012') or name.startswith(b'C2PA')))
                (kept if wanted else removed).append(data[start:pos])
            else:
                raise PrivacyError('Damaged GIF file.')
    except IndexError:
        raise PrivacyError('Damaged GIF file.') from None
    removed.append(data[pos + 1:])
    label = find_ai_label(removed)
    if label:
        # The XMP-in-GIF format ends with a "magic trailer" that lets readers skip the raw packet.
        kept.append(b'\x21\xff\x0bXMP DataXMP' + label_xmp(label) + b'\x01' + bytes(range(255, -1, -1)) + b'\0')
    return b''.join(kept) + b';', label


# --- TIFF -----------------------------------------------------------------------------------

def _clean_tiff(data):
    from PIL import Image, TiffImagePlugin
    with Image.open(io.BytesIO(data)) as image:
        if getattr(image, 'n_frames', 1) > 1:
            raise PrivacyError('Multipage TIFF files are not supported.')
        tags = image.tag_v2
        if 52545 in tags:
            raise PrivacyError('This TIFF has Content Credentials that this mode cannot keep.')
        removed = [data] if len(data) < 1024 * 1024 else []
        for tag, value in tags.items():
            if tag not in (273, 279, 324, 325):
                removed.append(value if isinstance(value, bytes) else str(value).encode())
        info = TiffImagePlugin.ImageFileDirectory_v2()
        label = find_ai_label(removed)
        if label:
            info[700] = label_xmp(label)
            info.tagtype[700] = 1
        profile = image.info.get('icc_profile')
        image.load()  # This also turns the picture upright, so the rotation tag is not needed.
        # Rebuild from pixels, so that no tag travels with the image object.
        plain = Image.frombytes(image.mode, image.size, image.tobytes())
        if image.mode == 'P':
            plain.putpalette(image.getpalette())
    out = io.BytesIO()
    options = {'icc_profile': profile} if profile else {}
    plain.save(out, 'TIFF', tiffinfo=info, compression='tiff_lzw' if plain.mode != 'F' else None, **options)
    return out.getvalue(), label


# --- MP4, MOV and HEIC ----------------------------------------------------------------------
# These store absolute offsets, so private boxes are blanked in place and nothing ever moves.

_TOP_LEVEL_KEEP = {b'ftyp', b'styp', b'moov', b'moof', b'mdat', b'mfra', b'sidx', b'ssix', b'meta', b'free', b'skip',
                   b'wide', b'pdin', b'prft'}
_MEDIA_HANDLERS = {b'vide', b'soun', b'sbtl', b'subt', b'text', b'clcp', b'auxv', b'pict'}


class _Boxes:
    def __init__(self, handle):
        self.file = handle
        self.size = os.fstat(handle.fileno()).st_size
        self.removed = []

    def read(self, start, end):
        self.file.seek(start)
        data = self.file.read(end - start)
        if len(data) != end - start:
            raise PrivacyError('Damaged file.')
        return data

    def write(self, start, data):
        self.file.seek(start)
        self.file.write(data)

    def children(self, start, end):
        """Yield (type, box start, content start, box end)."""
        while start + 8 <= end:
            size, kind = struct.unpack('>I4s', self.read(start, start + 8))
            body = start + 8
            if size == 1:
                size = struct.unpack('>Q', self.read(body, body + 8))[0]
                body += 8
            elif size == 0:
                size = end - start
            if size < body - start or start + size > end:
                # QuickTime user data may end in a 32-bit zero, which is not a box.
                raise PrivacyError('Damaged file.')
            yield kind, start, body, start + size
            start += size

    def zero(self, start, end, remember=True):
        while start < end:
            stop = min(end, start + 1024 * 1024)
            if remember:
                self.removed.append(self.read(start, stop))
                remember = len(self.removed) < 256
            self.write(start, b'\0' * (stop - start))
            start = stop

    def blank(self, start, body, end):
        self.zero(body, end)
        self.write(start + 4, b'free')


def _find(boxes, start, end, *path):
    for kind, _start, body, stop in boxes.children(start, end):
        if kind == path[0]:
            return (body, stop) if len(path) == 1 else _find(boxes, body, stop, *path[1:])
    return None


def _zero_dates(boxes, body):
    # Creation and modification dates directly follow the version and flags.
    boxes.write(body + 4, b'\0' * (16 if boxes.read(body, body + 1)[0] == 1 else 8))


def _table(boxes, where, fmt, header=8):
    if not where:
        return []
    data = boxes.read(*where)
    count = struct.unpack_from('>I', data, header - 4)[0]
    if header + count * struct.calcsize(fmt) > len(data):
        raise PrivacyError('Damaged file.')
    return [struct.unpack_from(fmt, data, header + i * struct.calcsize(fmt)) for i in range(count)]


def _zero_samples(boxes, stbl):
    """Erase a track's samples, such as GPS positions recorded while filming."""
    offsets = _table(boxes, _find(boxes, *stbl, b'stco'), '>I') or _table(boxes, _find(boxes, *stbl, b'co64'), '>Q')
    layout = _table(boxes, _find(boxes, *stbl, b'stsc'), '>III')
    sizes_at = _find(boxes, *stbl, b'stsz')
    if not sizes_at:
        raise PrivacyError('A hidden data track in this video cannot be erased.')
    fixed, total = struct.unpack('>II', boxes.read(sizes_at[0] + 4, sizes_at[0] + 12))
    sizes = None if fixed else [size for size, in _table(boxes, sizes_at, '>I', header=12)]
    sample = step = 0
    for chunk, (offset,) in enumerate(offsets, 1):
        while step + 1 < len(layout) and layout[step + 1][0] <= chunk:
            step += 1
        count = min(layout[step][1], total - sample) if layout else 0
        length = fixed * count if fixed else sum(sizes[sample:sample + count])
        if offset + length > boxes.size:
            raise PrivacyError('Damaged file.')
        boxes.zero(offset, offset + length)
        sample += count


def _clean_track(boxes, start, body, end, fragmented):
    """Clean one track. Returns its id when the whole track was private data and is now gone."""
    track_id = None
    handler = b''
    for kind, box, inner, stop in list(boxes.children(body, end)):
        if kind == b'tkhd':
            wide = boxes.read(inner, inner + 1)[0] == 1
            track_id = struct.unpack('>I', boxes.read(inner + (20 if wide else 12), inner + (24 if wide else 16)))[0]
            _zero_dates(boxes, inner)
        elif kind == b'mdia':
            for sub, _sub_start, sub_body, sub_end in list(boxes.children(inner, stop)):
                if sub == b'mdhd':
                    _zero_dates(boxes, sub_body)
                elif sub == b'hdlr':
                    handler = boxes.read(sub_body + 8, sub_body + 12)
                    boxes.zero(sub_body + 24, sub_end)  # Track name, often the recording app or device.
        elif kind in (b'udta', b'meta', b'uuid'):
            boxes.blank(box, inner, stop)
    if handler in _MEDIA_HANDLERS:
        return None
    if fragmented:
        raise PrivacyError('A hidden data track in this video cannot be erased.')
    stbl = _find(boxes, body, end, b'mdia', b'minf', b'stbl')
    if stbl:
        _zero_samples(boxes, stbl)
    boxes.blank(start, body, end)
    return track_id


def _clean_movie(boxes, start, end, fragmented):
    gone = set()
    for kind, box, body, stop in list(boxes.children(start, end)):
        if kind == b'mvhd':
            _zero_dates(boxes, body)
        elif kind == b'trak':
            gone.add(_clean_track(boxes, box, body, stop, fragmented))
        elif kind in (b'udta', b'meta', b'uuid'):
            boxes.blank(box, body, stop)
        elif kind == b'cmov':
            raise PrivacyError('This older compressed QuickTime format is not supported.')
    gone.discard(None)
    if not gone:
        return
    for kind, _box, body, stop in list(boxes.children(start, end)):
        if kind != b'trak':
            continue
        for sub, _sub_box, sub_body, sub_end in list(boxes.children(body, stop)):
            if sub != b'tref':
                continue
            for _ref, ref_box, ref_body, ref_end in list(boxes.children(sub_body, sub_end)):
                ids = struct.unpack(f'>{(ref_end - ref_body) // 4}I', boxes.read(ref_body, ref_end))
                if gone.intersection(ids):
                    boxes.blank(ref_box, ref_body, ref_end)


def _heif_items(boxes, start, end):
    """Return {item id: type} and {item id: [(offset, length)]} from an item-based meta box."""
    names, places = {}, {}
    data_box = _find(boxes, start, end, b'idat')
    where = _find(boxes, start, end, b'iinf')
    if where:
        version = boxes.read(where[0], where[0] + 1)[0]
        for kind, _box, body, stop in boxes.children(where[0] + (8 if version else 6), where[1]):
            entry = boxes.read(body, stop)
            if kind == b'infe' and entry[0] >= 2:
                wide = entry[0] == 3
                item = int.from_bytes(entry[4:8 if wide else 6], 'big')
                names[item] = entry[10 if wide else 8:]
    where = _find(boxes, start, end, b'iloc')
    if where:
        data, at = boxes.read(*where), 6
        version = data[0]

        def number(size):
            nonlocal at
            at += size
            if at > len(data):
                raise PrivacyError('Damaged file.')
            return int.from_bytes(data[at - size:at], 'big')

        offset_size, length_size = data[4] >> 4, data[4] & 15
        base_size, index_size = data[5] >> 4, data[5] & 15 if version else 0
        for _ in range(number(4 if version == 2 else 2)):
            item = number(4 if version == 2 else 2)
            method = number(2) & 15 if version else 0
            number(2)
            base = number(base_size)
            places[item] = []
            for _ in range(number(2)):
                number(index_size)
                offset, length = base + number(offset_size), number(length_size)
                if method == 1 and data_box:
                    offset += data_box[0]
                elif method:
                    offset = None
                places[item].append((offset, length))
    return names, places


def _clean_heif_items(boxes, start, end):
    """Blank EXIF, XMP and other text items. Returns the XMP places a label can go back into."""
    names, places = _heif_items(boxes, start, end)
    spots = []
    for item, name in names.items():
        kind = name[:4]
        if kind not in (b'Exif', b'mime', b'uri ') or b'c2pa' in name.lower():
            continue
        for offset, length in places.get(item, []):
            if offset is None or not length or offset + length > boxes.size:
                raise PrivacyError('The private details in this photo cannot be erased.')
            boxes.zero(offset, offset + length)
        if len(places.get(item, [])) == 1:
            offset, length = places[item][0]
            if kind == b'Exif' and length >= 18:
                boxes.write(offset, b'\0\0\0\0MM\0*\0\0\0\x08\0\0\0\0\0\0')  # Valid, and empty.
            elif b'application/rdf+xml' in name:
                if length >= len(_EMPTY_XMP):
                    boxes.write(offset, _EMPTY_XMP.ljust(length))
                spots.append((offset, length))
    properties = _find(boxes, start, end, b'iprp', b'ipco')
    if properties:
        for kind, _box, body, stop in list(boxes.children(*properties)):
            if kind == b'udes':
                # Four empty strings: language, name, description and tags.
                boxes.zero(body + 4, stop)
    return spots


def _clean_isobmff(path):
    with open(path, 'r+b') as handle:
        boxes = _Boxes(handle)
        top = list(boxes.children(0, boxes.size))
        fragmented = any(kind == b'moof' for kind, *_ in top)
        spots = []
        for kind, start, body, end in top:
            if kind == b'moov':
                _clean_movie(boxes, body, end, fragmented)
            elif kind == b'meta':
                if boxes.read(body + 4, body + 8) == b'hdlr':  # QuickTime style, without version.
                    boxes.blank(start, body, end)
                elif _find(boxes, body + 4, end, b'iloc'):
                    spots += _clean_heif_items(boxes, body + 4, end)
                else:
                    boxes.blank(start, body, end)
            elif kind in (b'free', b'skip'):
                boxes.zero(body, end)
            elif kind == b'uuid' and boxes.read(body, body + 16) == _C2PA_UUID:
                continue
            elif kind not in _TOP_LEVEL_KEEP:
                boxes.blank(start, body, end)
        label = find_ai_label(boxes.removed)
        if label:
            packet = label_xmp(label)
            spot = next(((at, size) for at, size in spots if size >= len(packet)), None)
            if spot:
                boxes.write(spot[0], packet.ljust(spot[1]))
            else:
                last_start = top[-1][1]
                if boxes.read(last_start, last_start + 4) == b'\0\0\0\0':
                    raise PrivacyError('The AI label in this file cannot be kept.')
                boxes.write(boxes.size, struct.pack('>I4s', len(packet) + 24, b'uuid') + _XMP_UUID + packet)
    return label


# --- MKV, WebM and AVI ----------------------------------------------------------------------

def _remux(path, ffmpeg_exe):
    probe = subprocess.run([ffmpeg_exe, '-hide_banner', '-i', path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    info = probe.stderr.split(b'\nInput #0', 1)[-1].split(b'\n', 1)[-1]
    with open(path, 'rb') as handle:
        head = handle.read(4 * 1024 * 1024)
        handle.seek(max(0, os.path.getsize(path) - 4 * 1024 * 1024))
        if b'c2pa' in (head + handle.read()).lower():
            raise PrivacyError('This video has Content Credentials that this mode cannot keep.')
    label = find_ai_label([info])
    temp = path + '.privacy' + os.path.splitext(path)[1]
    command = [ffmpeg_exe, '-y', '-i', path, '-map', '0:V', '-map', '0:a?', '-map', '0:s?', '-c', 'copy',
               '-map_metadata', '-1', '-map_chapters', '-1', '-fflags', '+bitexact']
    kinds = {'Video': 'v', 'Audio': 'a', 'Subtitle': 's'}
    seen = {}
    for language, kind, rest in re.findall(r'Stream #0:\d+(?:\[\w+\])?(?:\((\w+)\))?: (Video|Audio|Subtitle):(.*)',
                                           info.decode('utf-8', 'replace')):
        if 'attached pic' in rest:
            continue
        index = seen[kind] = seen.get(kind, -1) + 1
        if language:
            command += [f'-metadata:s:{kinds[kind]}:{index}', f'language={language}']
    if label:
        command += ['-metadata', 'comment=' + label_text(label)]
    try:
        result = subprocess.run(command + [temp], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode or not os.path.exists(temp) or not os.path.getsize(temp):
            raise PrivacyError('FFmpeg failed: ' + result.stderr.decode('utf-8', 'replace')[-200:])
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return label


# --- Entry point ----------------------------------------------------------------------------

def clean_private_metadata(path, ffmpeg_exe=None):
    """Clean the file at `path` in place. Returns the AI label or Content Credentials link kept, or None.

    Call this on a copy: on an error the file may be partly cleaned and must be thrown away.
    """
    with open(path, 'rb') as handle:
        head = handle.read(16)
    # The content decides, because phones and websites often use the wrong extension.
    if head[4:8] in (b'ftyp', b'moov', b'mdat', b'wide', b'free', b'skip'):
        return _clean_isobmff(path)
    if head.startswith(b'\x1a\x45\xdf\xa3') or (head.startswith(b'RIFF') and head[8:12] == b'AVI '):
        if not ffmpeg_exe:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        return _remux(path, ffmpeg_exe)
    if head.startswith(b'\xff\xd8'):
        clean = _clean_jpeg
    elif head.startswith(_PNG_MAGIC):
        clean = _clean_png
    elif head.startswith(b'RIFF') and head[8:12] == b'WEBP':
        clean = _clean_webp
    elif head.startswith((b'GIF87a', b'GIF89a')):
        clean = _clean_gif
    elif head.startswith((b'II*\0', b'MM\0*')):
        clean = _clean_tiff
    elif head.startswith(b'BM'):
        return None  # BMP has no metadata.
    else:
        raise PrivacyError('This file type is not supported.')
    with open(path, 'rb') as handle:
        data = handle.read()
    try:
        cleaned, label = clean(data)
    except struct.error:
        raise PrivacyError('Damaged file.') from None
    with open(path, 'wb') as handle:
        handle.write(cleaned)
    return label
