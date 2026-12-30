#!/usr/bin/env python3
"""Clear what a file says about the program, the person or the machine that made it, before it is shared.

The rule it serves has stood since the kit's first commit (project-template/CLAUDE.md): a generated
Office document leaves with its core properties cleared. It covers every kind the house publishes:

  .docx .xlsx .pptx .docm .xlsm .pptm  docProps/core.xml (creator, lastModifiedBy, title, subject,
        description, keywords, category, contentStatus, version), docProps/app.xml (Application,
        AppVersion, Company, Manager, Template, HyperlinkBase), the custom properties part, and the
        saved folder path a workbook keeps (x15ac:absPath). Every other part is copied byte for byte,
        in its order, with its own compression. No dependency. A signed package is refused.
  .pdf  the document information dictionary and every XMP and PieceInfo entry, on the catalog, the
        pages, the embedded images and any other object. Needs pypdf. A signed or encrypted PDF is
        refused.
  .png  the tEXt, zTXt, iTXt, tIME, eXIf and caBX (content credentials) chunks. No dependency, no
        re-encode. A PNG cut short is refused.
  .jpg .jpeg  the APP1 (EXIF, XMP), APP2 MPF, APP11 (content credentials), APP13 (IPTC) and COM
        segments, and any image a phone appends after the end of the picture. No dependency, no
        re-encode. A photo whose EXIF orientation is not 1 is refused and left as it is: without the
        tag it would show turned, so rotate it first.
  .webp  the EXIF, XMP and C2PA chunks, with the VP8X flags that announced them, and any data after
        the picture. No dependency, no re-encode.
  .ico  its PNG pictures cleared as above, its bitmaps copied byte for byte, and any bytes that no picture
        owns (between, inside or after them) dropped. A bitmap with a header other than the plain 40 byte
        one is refused. No dependency, no re-encode.
  .icns  the name, info and icnV blocks and any bytes after the last block, dropped; its PNG pictures
        cleared as above; raw and ARGB pictures copied byte for byte, and the table of contents written
        again. A JPEG 2000 picture or a block it does not know is refused. No dependency, no re-encode.
  .avif  a still image (ftyp, one meta box, mdat): a handler name other than the generic ones, blanked
        in place so every offset holds. An Exif or XMP item, another item kind, an item name, a box
        outside the ones a still image uses (at the top level, in meta and among the item
        properties), a padding box that is not all zero bytes, an external data reference, or an
        encoder name in the bytes (Lavc, Lavf, x264, x265, libavif, libheif, libaom, c2pa) is named
        and refused, since dropping it would move every offset: encode it again without metadata. An
        image sequence (a moov box) is refused. No dependency.
  .ply  the comment and obj_info lines of the header (Gaussian splat and mesh files alike); the data is
        copied byte for byte. No dependency.
  .sog  a splat zip: asset.generator, asset.copyright and any extras in meta.json, the EXIF, XMP and
        C2PA chunks of its WebP images, and the zip comment. An entry other than meta.json or a WebP
        image is refused. No dependency.
  .spz  version 4: the reserved header bytes; extension records are named and refused, since dropping
        them would move every stream. A legacy gzip file loses the extra, file name and comment fields
        of its gzip header; a second gzip member is named and refused. No dependency.
  .svg  comments outside CDATA, style sheet comments, metadata, a desc that says what it was created
        with, and the Inkscape and Sodipodi attributes, elements and namespaces (dc, cc and rdf with them). An embedded raster image, an
        absolute path in a link or another editor's namespace is named and refused, and a clear that
        would not parse is refused. No dependency.
  .hdr  the comment lines, SOFTWARE and any variable outside the Radiance set in the header; the
        pixels are copied byte for byte. No dependency.
  .ktx2  the KTXwriter and KTXwriterScParams values, blanked in place so every offset holds. A key
        outside the KTX set is named and refused, since its name alone can carry one. No dependency.
  .glb  in the JSON chunk, asset.generator, asset.copyright, every extras and the KHR_xmp_json_ld
        packets; the embedded PNG, JPEG, WebP and KTX2 textures, cleared as above. A texture that keeps its
        length is written back in place; one that shrinks has the binary chunk packed again, which is
        refused when an extension such as EXT_meshopt_compression points into that chunk itself, so
        clear such a model before compressing it. Geometry, Draco data included, is copied byte for byte. A local path in any name or URI is
        named and refused, since clearing it would change the model. An embedded texture of another
        kind, an image in a data URI or a chunk it does not know is refused. No dependency.
  .mp4 .mov .m4a .m4v .webm .mkv  the container and stream tags, the encoder tags, and on H.264 the SEI units
        where x264 writes its name and settings, by an ffmpeg stream copy (no re-encode); a WebM or MKV
        stream's alpha_mode 1 flag is kept, since it names nothing and a browser needs it. Every box of an MP4
        or MOV and every element of a WebM or MKV is read from its bytes, since ffprobe passes over most of
        them in silence: XMP, content credentials and other uuid boxes, udta, meta, chapter titles, words in a
        padding box, behind a zero byte or behind the end of a table, the vendor and the compressor name of
        every sample entry, dates, bytes after the last box and bytes of the media box that no track plays. A
        vendor of four zero bytes or spaces is no name. What it does not understand is named as such, never
        passed. In an MP4 or MOV without H.264 and with its index in front a clear writes zeros over all of it in place
        where it can, so no packet moves; else it takes the stream copy and blanks what ffmpeg wrote of its own (the
        vendor FFMP of a .mov). A track of chapter titles or of metadata goes; an attached cover picture stays,
        cleared as a .jpg or .png is. A colour profile, a file with two different sample entries that needs the
        stream copy, media in another file and codec settings with words in them are refused. Needs
        ffmpeg and ffprobe on PATH. A name written inside the frames is out of a stream copy's
        reach (ffmpeg's own AAC encoder writes one unless the encode took -flags +bitexact, x265
        writes one unless it took -x265-params info=0): such a file is refused and left as it is.
        A cleared MP4, MOV, M4A or M4V has its index (moov) in front of the media, wherever it was, so
        a phone or a browser starts it before the whole file arrives; the move changes no packet.
        The language of each track stays. A file cut short (its media ends before its index, its media box
        or its Matroska segment says) is refused and left as it is, since a stream copy would make a shorter
        file that looks whole. Not seen: a fragmented file cut exactly between two fragments, and a WebM or
        MKV of unknown length, as a live recorder writes it.
  .ttf .otf .woff .woff2  in each version record (name ID 5, every platform), what follows "Version" and its
        number (a build tool's name, such as ";gftools[0.9.28]"), cut; the tables a font tool leaves (FFTM,
        PfEd, TTFA, DSIG, Debg, the VTT sources TSI0 to TSIB, a meta table with tags beyond dlng and slng) and a
        WOFF's extended metadata and private blocks, dropped. The credit records (copyright, designer, licence
        and the like) stay, as the SIL Open Font License asks. A local path, the login or machine name or a
        line of the optional list ~/.claude/tools/meta-scrub-names.txt in any record or in a CFF table's
        strings (its Name and String INDEX, never its glyph code; a CFF2 table holds no strings and is not
        scanned), a font tool or AI program (Claude Code, claude.ai, Anthropic, OpenAI, ChatGPT, Copilot,
        never a bare Claude, which is also a designer's name) in a record other than a credit, a version record
        with no number, an image table and a table outside the OpenType set are named and refused, and a CFF
        table that does not parse is refused as damaged: produce it again from the upstream file. Every
        other table is copied byte for byte, and before the rename a proof reads the copy back and compares it
        with the original table by table (run alone: --font-proof). A WOFF2 needs node on PATH, whose built-in
        zlib does its Brotli; without it a .woff2 is not read. A WOFF2 keeps its head.checksumAdjustment as it
        was, since the decoder rebuilds glyf and loca and computes it again. A collection (.ttc, .otc) is not
        read.

Other media, document and model kinds (.gif, .heic, .heif, .tif, .mp3, .doc, .gltf, .obj, .fbx and
the like) are not read: each one is named as not read and the run exits 2, so a check never passes a file
it did not open.

    python meta-scrub.py <file or folder>...           # clear in place, one line per file changed
    python meta-scrub.py --check <file or folder>...   # change nothing; one line per file that still
                                                       # names something or could not be read, and
                                                       # a note for a clean MP4, MOV, M4A or M4V
                                                       # with its index at the end (exit code as is)
    python meta-scrub.py --font-proof <original> <copy>  # exit 0 when the copy is the original but for
                                                       # what a clear changes; 3 and PROOF REFUSED <tag> <field>

A folder is walked whole, skipping .git, node_modules and .venv. In a folder, a text, code or data file
(no control byte in its first 8 KB) is ignored, and a binary file of a kind the tool does not know (a
font collection, an archive, a model) is named as not read, the same as when it is named directly; UTF-16 text
holds NUL bytes, so it counts as binary. node, ffprobe and ffmpeg run only from a full path on PATH; one
found in the folder the tool is started from counts as missing. A file is replaced only through a
temporary file in its own folder, checked again before a rename, so a run that stops halfway, or a
clear that would leave a name behind, leaves the original. Exit codes: 0 every file read is clean
(--check) or cleared; 1 --check found a name; 2 a file was not read, refused or failed, which wins
over 1; 3 --font-proof refused the copy. Under --check every line goes to stdout; a clear names its
failures on stderr. A letter the output's code page does not hold is written as its escape (\\u65e5).
"""
import bisect
import hashlib
import json
import mmap
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree
import zipfile
import zlib

OFFICE = {".docx", ".xlsx", ".pptx", ".docm", ".xlsm", ".pptm"}
VIDEO = {".mp4", ".mov", ".m4a", ".m4v", ".webm", ".mkv"}
FONTS = {".ttf", ".otf", ".woff", ".woff2"}
KINDS = OFFICE | VIDEO | FONTS | {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".avif", ".glb", ".ktx2", ".hdr", ".ply",
                                  ".sog", ".spz", ".svg", ".ico", ".icns"}
# kinds that can carry a name too, which this tool does not clear: named, never passed in silence
NOT_READ = {".avi", ".wmv", ".flv", ".gif", ".heic", ".heif", ".tif",
            ".tiff", ".bmp", ".psd", ".mp3", ".wav", ".flac", ".ogg", ".opus", ".aac", ".odt",
            ".ods", ".odp", ".doc", ".xls", ".ppt", ".rtf", ".epub", ".gltf", ".obj", ".mtl", ".fbx",
            ".blend", ".usd", ".usda", ".usdc", ".usdz", ".dae", ".stl", ".3mf"}
# bytes that never occur in a text file: every control byte but tab, line feed, form feed, carriage
# return and escape
CONTROL = bytes(set(range(32)) - {9, 10, 12, 13, 27})
SKIP_DIRS = {".git", "node_modules", ".venv"}

CORE_PART = "docProps/core.xml"
APP_PART = "docProps/app.xml"
CUSTOM_PART = "docProps/custom.xml"
WORKBOOK_PART = "xl/workbook.xml"
CORE_FIELDS = ("creator", "lastModifiedBy", "title", "subject", "description", "keywords",
               "category", "contentStatus", "version")
APP_FIELDS = ("Application", "AppVersion", "Company", "Manager", "Template", "HyperlinkBase")
ABS_PATH = re.compile(r"<(?:[\w.-]+:)?absPath\b[^>]*?(?:/>|>.*?</(?:[\w.-]+:)?absPath\s*>)", re.S)
# Excel wraps the path in a markup-compatibility block, which goes whole so no empty choice is left
ABS_PATH_BLOCK = re.compile(r"<((?:[\w.-]+:)?AlternateContent)\b[^>]*>(?:(?!</\1\s*>).)*?absPath"
                            r"(?:(?!</\1\s*>).)*</\1\s*>", re.S)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_DROP = {b"tEXt", b"zTXt", b"iTXt", b"tIME", b"eXIf", b"caBX"}
JPEG_DROP = {0xE1: "APP1", 0xEB: "APP11", 0xED: "APP13", 0xFE: "COM"}
WEBP_DROP = {b"EXIF": "EXIF", b"XMP ": "XMP", b"C2PA": "C2PA"}
WEBP_FLAGS = 0x08 | 0x04  # the VP8X bits that announce EXIF and XMP

GLB_JSON = 0x4E4F534A
GLB_BIN = 0x004E4942
GLTF_XMP = "KHR_xmp_json_ld"
LOCAL_PATH = re.compile(r"\b[A-Za-z]:[\\/]|\\\\[^\\\s]+\\|/Users/|/home/|/mnt/|/Volumes/|~/")

# keys that carry a generator or its private data: on the catalog (an /Info there is not standard, but
# some writers put one) and on any other object
PDF_ROOT_KEYS = ("/Metadata", "/PieceInfo", "/Info")
PDF_OBJECT_KEYS = ("/Metadata", "/PieceInfo")

# tags an ffmpeg stream copy keeps that name nothing: the file brand and the generic handler names
VIDEO_PLAIN_FORMAT_TAGS = {"major_brand", "minor_version", "compatible_brands"}
VIDEO_PLAIN_HANDLERS = {"", "VideoHandler", "SoundHandler"}
# what a clear keeps of a language tag: a code in its written form, language, script and region (eng, en-US,
# zh-Hant-TW), since Matroska takes any text there
LANGUAGE = re.compile(r"[a-z]{2,3}(?:-[A-Z][a-z]{3})?(?:-(?:[A-Z]{2}|[0-9]{3}))?")
# names written inside the streams or in boxes a stream copy drops, matched whole so a frame's random
# bytes do not read as one: a versioned ffmpeg name, the x264 and x265 notes, a C2PA manifest box
VIDEO_NOTES = {"x264": re.compile(rb"x264 - core"), "x265": re.compile(rb"x265 \(build"),
               "Lavf": re.compile(rb"Lavf\d+\.\d+\.\d+"), "Lavc": re.compile(rb"Lavc\d+\.\d+\.\d+"),
               "c2pa": re.compile(rb"jumdc2pa")}
REMEDIES = {"Lavc": "an ffmpeg encode takes -flags +bitexact on every stream",
            "Lavf": "an ffmpeg encode takes -fflags +bitexact",
            "x265": "an x265 encode takes -x265-params info=0",
            "x264": "an x264 encode leaves it in its SEI note, which a clear removes on H.264 only"}


class Refused(Exception):
    """The file is left as it is, for the reason given."""


def element(name):
    # an element by its local name, under any prefix: open and close, or self-closed
    return re.compile(r"<((?:[\w.-]+:)?%s)(\s[^>]*?)?(?:/>|>(.*?)</\1\s*>)" % re.escape(name), re.S)


def office_named(xml, fields):
    found = []
    for field in fields:
        for m in element(field).finditer(xml):
            if (m.group(3) or "").strip():
                found.append(field)
                break
    return found


def office_cleared(xml, fields):
    for field in fields:
        xml = element(field).sub(lambda m: "<%s%s/>" % (m.group(1), m.group(2) or ""), xml)
    return xml


def office_open(path):
    z = zipfile.ZipFile(path)
    names = {i.filename for i in z.infolist()}
    if any(n.startswith("_xmlsignatures/") for n in names):
        z.close()
        raise Refused("signed document: clearing it breaks the signature, so clear it before it is signed")
    return z, names


def office_check(path):
    z, names = office_open(path)
    with z:
        part = lambda p: z.read(p).decode("utf-8") if p in names else ""
        found = office_named(part(CORE_PART), CORE_FIELDS) + office_named(part(APP_PART), APP_FIELDS)
        if CUSTOM_PART in names:
            found.append("custom properties")
        if ABS_PATH.search(part(WORKBOOK_PART)):
            found.append("saved folder path")
    return found


def office_scrub(path, tmp):
    z, names = office_open(path)
    with z as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            name = info.filename
            if name == CUSTOM_PART:
                continue
            data = zin.read(info)
            if name == CORE_PART:
                data = office_cleared(data.decode("utf-8"), CORE_FIELDS).encode("utf-8")
            elif name == APP_PART:
                data = office_cleared(data.decode("utf-8"), APP_FIELDS).encode("utf-8")
            elif name == WORKBOOK_PART:
                data = ABS_PATH.sub("", ABS_PATH_BLOCK.sub("", data.decode("utf-8"))).encode("utf-8")
            elif CUSTOM_PART in names and name in ("_rels/.rels", "[Content_Types].xml"):
                # the custom part goes, so its relationship and its content type go with it
                xml = data.decode("utf-8")
                xml = re.sub(r"<Relationship\b[^>]*Target=[\"']/?docProps/custom\.xml[\"'][^>]*/>", "", xml)
                xml = re.sub(r"<Override\b[^>]*PartName=[\"']/docProps/custom\.xml[\"'][^>]*/>", "", xml)
                data = xml.encode("utf-8")
            zout.writestr(info, data, compress_type=info.compress_type)


def pypdf_module():
    try:
        import pypdf
    except ImportError:
        raise Refused("needs pypdf (pip install pypdf)")
    return pypdf


def pdf_signed(root):
    """True when the PDF carries a signature: the signatures flag, a permissions entry, or a filled
    signature field (a blank one to be signed later is no signature yet)."""
    if "/Perms" in root:
        return True
    form = root.get("/AcroForm")
    if form is None:
        return False
    form = form.get_object()
    if int(form.get("/SigFlags", 0)) & 1:
        return True
    fields = list(form.get("/Fields") or [])
    for _ in range(100000):
        if not fields:
            break
        field = fields.pop().get_object()
        if field.get("/FT") == "/Sig" and "/V" in field:
            return True
        fields.extend(field.get("/Kids") or [])
    return False


def pdf_open(path):
    pypdf = pypdf_module()
    reader = pypdf.PdfReader(path)
    if reader.is_encrypted:
        raise Refused("encrypted PDF")
    if pdf_signed(reader.trailer["/Root"].get_object()):
        raise Refused("signed PDF: clearing it breaks the signature, so clear it before it is signed")
    writer = pypdf.PdfWriter(clone_from=reader)
    return reader, writer


def pdf_objects(writer):
    for obj in writer._objects:
        if obj is not None and hasattr(obj, "keys"):
            yield obj


def pdf_check(path):
    reader, writer = pdf_open(path)
    found = ["info " + str(k).lstrip("/") for k, v in (reader.metadata or {}).items() if str(v).strip()]
    root = writer._root_object
    found += ["catalog " + k.lstrip("/") for k in PDF_ROOT_KEYS if k in root]
    others = {k.lstrip("/") for obj in pdf_objects(writer) if obj is not root
              for k in PDF_OBJECT_KEYS if k in obj}
    return found + ["object " + k for k in sorted(others)]


def pdf_scrub(path, tmp):
    _, writer = pdf_open(path)
    writer.metadata = None  # no information dictionary at all, so pypdf adds no Producer of its own
    root = writer._root_object
    for key in PDF_ROOT_KEYS:
        if key in root:
            del root[key]
    for obj in pdf_objects(writer):
        for key in PDF_OBJECT_KEYS:
            if key in obj:
                del obj[key]
    # a cloned file keeps every object, the XMP streams just unlinked included, until they go
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    with open(tmp, "wb") as f:
        writer.write(f)


def png_chunks(data, cut="the PNG is cut short"):
    """Each chunk as (kind, bytes) through IEND; what follows IEND is not read. A chunk that runs past the end, or
    no IEND, is refused with the words of cut."""
    if not data.startswith(PNG_SIGNATURE):
        raise Refused("not a PNG file")
    i = len(PNG_SIGNATURE)
    while i + 8 <= len(data):
        length = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        end = i + 12 + length
        if end > len(data):
            break
        yield kind, data[i:end]
        i = end
        if kind == b"IEND":
            return
    raise Refused(cut)


def png_names(data):
    return sorted({kind.decode("ascii") for kind, _ in png_chunks(data) if kind in PNG_DROP})


def png_clean(data):
    return PNG_SIGNATURE + b"".join(chunk for kind, chunk in png_chunks(data) if kind not in PNG_DROP)


def jpeg_parts(data):
    """(the picture's segments as (marker, bytes) through its end marker, what follows the picture).

    Every marker is walked, the ones between progressive scans included; a scan segment runs on through
    its entropy-coded bytes, where FF is only ever followed by 00, a restart marker or another FF."""
    if not data.startswith(b"\xff\xd8"):
        raise Refused("not a JPEG file")
    segments = [(0xD8, data[:2])]
    i, n = 2, len(data)
    while i + 1 < n:
        if data[i] != 0xFF:
            raise Refused("damaged JPEG at byte %d" % i)
        while i + 1 < n and data[i + 1] == 0xFF:
            i += 1  # fill bytes
        marker = data[i + 1]
        if marker == 0xD9:
            segments.append((marker, data[i:i + 2]))
            return segments, data[i + 2:]
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            segments.append((marker, data[i:i + 2]))
            i += 2
            continue
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xDA:
            while True:
                end = data.find(b"\xff", end)
                if end < 0 or end + 1 >= n:
                    raise Refused("JPEG with no end of image")
                follow = data[end + 1]
                if follow == 0xFF:
                    end += 1
                elif follow == 0x00 or 0xD0 <= follow <= 0xD7:
                    end += 2
                else:
                    break
        segments.append((marker, data[i:end]))
        i = end
    raise Refused("JPEG with no end of image")


def jpeg_dropped(marker, segment):
    """The name of a segment that goes, None for one that stays."""
    if marker in JPEG_DROP:
        return JPEG_DROP[marker]
    if marker == 0xE2 and segment[4:8] == b"MPF\x00":
        return "APP2 MPF"  # the index of the images a phone appends, which go too
    return None


def jpeg_orientation(segment):
    """The EXIF orientation of an APP1 segment, 1 when it carries none."""
    body = segment[4:]
    if not body.startswith(b"Exif\x00\x00"):
        return 1
    tiff = body[6:]
    order = "little" if tiff[:2] == b"II" else "big"
    ifd = int.from_bytes(tiff[4:8], order)
    count = int.from_bytes(tiff[ifd:ifd + 2], order)
    for n in range(count):
        entry = tiff[ifd + 2 + 12 * n:ifd + 14 + 12 * n]
        if int.from_bytes(entry[:2], order) == 0x0112:
            return int.from_bytes(entry[8:10], order)
    return 1


def jpeg_names(data):
    segments, after = jpeg_parts(data)
    found = {jpeg_dropped(m, s) for m, s in segments} - {None}
    if after.rstrip(b"\x00"):
        found.add("data after the picture")
    return sorted(found)


def jpeg_clean(data):
    segments, _ = jpeg_parts(data)
    for marker, segment in segments:
        if marker == 0xE1 and jpeg_orientation(segment) != 1:
            raise Refused("EXIF orientation %d: rotate the photo first, the tag is all that turns it"
                          % jpeg_orientation(segment))
    return b"".join(s for m, s in segments if jpeg_dropped(m, s) is None)


def webp_parts(data):
    """(the chunks as (fourcc, bytes with their pad byte), what follows the RIFF container)."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise Refused("not a WebP file")
    end = 8 + int.from_bytes(data[4:8], "little")
    if end > len(data):
        raise Refused("damaged WebP: shorter than its header says")
    chunks, i = [], 12
    while i + 8 <= end:
        size = int.from_bytes(data[i + 4:i + 8], "little")
        if i + 8 + size > end:
            raise Refused("damaged WebP chunk at byte %d" % i)
        chunks.append((data[i:i + 4], data[i:i + 8 + size] + (b"\x00" if size & 1 else b"")))
        i += 8 + size + (size & 1)
    return chunks, data[end:]


def webp_names(data):
    chunks, after = webp_parts(data)
    found = {WEBP_DROP[fourcc] for fourcc, _ in chunks if fourcc in WEBP_DROP}
    if after.rstrip(b"\x00"):
        found.add("data after the picture")
    return sorted(found)


def webp_clean(data):
    kept = []
    for fourcc, chunk in webp_parts(data)[0]:
        if fourcc == b"VP8X":
            if len(chunk) < 18:
                raise Refused("damaged WebP: a VP8X chunk shorter than its ten bytes")
            chunk = chunk[:8] + bytes([chunk[8] & ~WEBP_FLAGS & 0xFF]) + chunk[9:]
        if fourcc not in WEBP_DROP:
            kept.append(chunk)
    body = b"WEBP" + b"".join(kept)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


# A still AVIF is read box by box, each box to its exact end, and its picture item unit by unit, each AV1
# unit to its exact end. A structure a still image may use but this reader does not parse (an item
# reference, an entity group, item data kept in meta, an auxiliary image such as alpha, a layered image, an
# ICC profile, configuration units in av1C) is refused as not read. What can name something is named: a
# brand outside the known ones, a handler name other than the generic ones, an item name, an Exif, XMP or
# other non-picture item, a box of any other type, padding that is not all zero bytes, bytes after the last
# field of a box, picture bytes outside the extents of the listed items, an AV1 metadata unit, an external
# data reference, and an encoder name in the bytes, matched whole so the picture's random bytes do not read
# as one. The compressed picture inside a sequence header or frame unit is searched only for those names,
# as a video stream is: text coded into it by hand would pass.
ICNS_DROP = {b"name", b"info", b"icnV"}  # the icon's own name, the tool's property list and its version
ICNS_RAW = {b"ICON", b"ICN#", b"icm#", b"icm4", b"icm8", b"ics#", b"ics4", b"ics8", b"icl4", b"icl8", b"ich#", b"ich4", b"ich8",
            b"is32", b"il32", b"ih32", b"it32", b"s8mk", b"l8mk", b"h8mk", b"t8mk"}  # pixels and masks, no room for a name
ICNS_PICTURES = {b"icp4", b"icp5", b"icp6", b"ic04", b"ic05", b"ic07", b"ic08", b"ic09", b"ic10", b"ic11", b"ic12", b"ic13",
                 b"ic14", b"icsb", b"icsB", b"sb24", b"SB24"}  # a PNG, or ARGB pixels


def ico_bitmap(image, what):
    """The length of one icon bitmap: its header, colour table, colours and mask."""
    if len(image) < 40 or int.from_bytes(image[:4], "little") != 40:
        raise Refused("%s has a header this tool does not know" % what)
    width, height, planes, bits, packing = struct.unpack("<iiHHI", image[4:20])
    used = int.from_bytes(image[32:36], "little")
    if width <= 0 or height == 0 or bits not in (1, 4, 8, 16, 24, 32) or packing not in (0, 3) or used > 256:
        raise Refused("%s is not a plain bitmap" % what)
    rows = abs(height) // 2  # the colours and the mask stand one over the other
    table = 12 if packing == 3 else 4 * (used or 1 << bits) if bits <= 8 else 4 * used
    colours = 40 + table + (width * bits + 31) // 32 * 4 * rows
    if len(image) < colours:
        raise Refused("%s ends before its last row" % what)
    return min(len(image), colours + (width + 31) // 32 * 4 * rows)


def ico_parts(data):
    """([(its 16 byte entry, its picture without what follows it)], the names found) of an icon file."""
    count = int.from_bytes(data[4:6], "little")
    if data[:4] != b"\0\0\1\0" or not count or len(data) < 6 + 16 * count:
        raise Refused("not an ICO file")
    parts, found, owned = [], set(), [(0, 6 + 16 * count)]
    for number in range(count):
        entry = data[6 + 16 * number:22 + 16 * number]
        size, start = struct.unpack("<II", entry[8:])
        image, what = data[start:start + size], "picture %d" % (number + 1)
        if start < 6 + 16 * count or not size or start + size > len(data):
            raise Refused("%s lies outside the file" % what)
        if image.startswith(PNG_SIGNATURE):
            early = "%s is a PNG that ends too early" % what
            chunks = list(png_chunks(image, early))
            if len(chunks[-1][1]) != 12:
                raise Refused(early)
            length = 8 + sum(len(chunk) for _, chunk in chunks)
            found.update(png_names(image))
        else:
            length = ico_bitmap(image, what)
        if image[length:].strip(b"\0"):
            found.add("data after a picture")
        owned.append((start, start + size))
        parts.append((entry, image[:length]))
    end = 0
    for first, last in sorted(owned):
        if data[end:first].strip(b"\0"):
            found.add("data between the pictures")
        end = max(end, last)
    if data[end:].strip(b"\0"):
        found.add("data after the last picture")
    return parts, sorted(found)


def ico_names(data):
    return ico_parts(data)[1]


def ico_clean(data):
    parts, _ = ico_parts(data)
    entries, body, at, placed = b"", b"", 6 + 16 * len(parts), {}
    for entry, image in parts:
        image = png_clean(image) if image.startswith(PNG_SIGNATURE) else image
        if image not in placed:  # two entries may share one picture
            placed[image] = at + len(body)
            body += image
        entries += entry[:8] + struct.pack("<II", len(image), placed[image])
    return data[:6] + entries + body


def icns_parts(data):
    """([(block type, its bytes)], the names found) of a Mac icon file."""
    total = int.from_bytes(data[4:8], "big")
    if data[:4] != b"icns" or total < 8 or total > len(data):
        raise Refused("not a whole ICNS file")
    parts, found, at = [], set(), 8
    while at < total:
        block, size = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "big")
        said = ascii(block.decode("latin-1"))[1:-1]
        if size < 8 or at + size > total:
            raise Refused("block %s is damaged" % said)
        body = data[at + 8:at + size]
        if block in ICNS_DROP:
            found.add("%s block" % said)
        elif block in ICNS_PICTURES and body.startswith(PNG_SIGNATURE):
            early = "the PNG of block %s ends too early" % said
            chunks = list(png_chunks(body, early))
            if len(chunks[-1][1]) != 12:
                raise Refused(early)
            found.update(png_names(body))
            if body[8 + sum(len(chunk) for _, chunk in chunks):].strip(b"\0"):
                found.add("data after a picture")
        elif not (block in ICNS_RAW or block == b"TOC " or (block in ICNS_PICTURES and body.startswith(b"ARGB"))):
            raise Refused("block %s is of a kind this tool does not read" % said)
        parts.append((block, body))
        at += size
    if data[total:].strip(b"\0"):
        found.add("data after the last block")
    return parts, sorted(found)


def icns_names(data):
    return icns_parts(data)[1]


def icns_clean(data):
    kept = [(block, png_clean(body) if body.startswith(PNG_SIGNATURE) and block in ICNS_PICTURES else body)
            for block, body in icns_parts(data)[0] if block not in ICNS_DROP]
    table = b"".join(block + struct.pack(">I", 8 + len(body)) for block, body in kept if block != b"TOC ")
    out = b"".join(block + struct.pack(">I", 8 + len(body)) + body
                   for block, body in ((b, table if b == b"TOC " else body) for b, body in kept))
    return b"icns" + struct.pack(">I", 8 + len(out)) + out


AVIF_PLAIN_HANDLERS = {"", "PictureHandler"}
AVIF_PLAIN_ITEM_NAMES = {"", "Color", "Image"}
AVIF_PADDING = {b"free", b"skip"}
AVIF_BRANDS = {b"avif", b"avis"}
AVIF_KNOWN_BRANDS = AVIF_BRANDS | {b"avio", b"mif1", b"mif2", b"msf1", b"miaf", b"MA1A", b"MA1B", b"iso8",
                                   b"tmap"}
AVIF_SINGLE_META = {b"hdlr", b"pitm", b"iloc", b"iinf", b"iprp", b"dinf"}
# AV1 units a still picture is made of: sequence header, temporal delimiter, frame header, tile group, frame
AV1_PICTURE_UNITS = {1, 2, 3, 4, 6}
AV1_METADATA, AV1_PADDING = 5, 15
AVIF_PICTURE_ITEMS = {"av01"}
AVIF_UNPARSED_META = {b"iref", b"grpl", b"idat"}
# the item properties of a still colour image, with the length of each body (None: read below)
AVIF_PROPERTIES = {b"ispe": 12, b"pixi": None, b"av1C": None, b"colr": None, b"irot": 1, b"imir": 1,
                   b"pasp": 8, b"clap": 32, b"clli": 4, b"mdcv": 24}
AVIF_UNPARSED_PROPERTIES = {b"auxC", b"a1op", b"lsel", b"a1lx", b"amve"}
AVIF_NOTES = dict(VIDEO_NOTES, libavif=re.compile(rb"libavif"), libheif=re.compile(rb"libheif"),
                  libaom=re.compile(rb"libaom"))


def isobmff_boxes(data, start, end, where):
    """(type, start, header length, end) of each box from start to end; a box that does not fit is refused."""
    boxes, i = [], start
    while i < end:
        if i + 8 > end:
            raise Refused("damaged %s: a box header cut at byte %d" % (where, i))
        size, box_type, header = int.from_bytes(data[i:i + 4], "big"), data[i + 4:i + 8], 8
        if size == 1:
            if i + 16 > end:
                raise Refused("damaged %s: a box header cut at byte %d" % (where, i))
            size, header = int.from_bytes(data[i + 8:i + 16], "big"), 16
        elif size == 0:
            size = end - i
        if size < header or i + size > end:
            raise Refused("damaged %s: box %r at byte %d" % (where, box_type.decode("latin-1"), i))
        boxes.append((box_type, i, header, i + size))
        i += size
    return boxes


def zero_terminated(data, start, end):
    """(the text up to the next zero byte, the offset after it), within end."""
    stop = data.find(b"\x00", start, end)
    stop = end if stop < 0 else stop
    return data[start:stop].decode("utf-8", "replace"), min(stop + 1, end)


def avif_uint(data, at, size, end, what):
    """(the big-endian number of size bytes at at, the offset after it); a field past end is refused."""
    if at + size > end:
        raise Refused("damaged AVIF: %s cut short" % what)
    return int.from_bytes(data[at:at + size], "big"), at + size


def avif_tail(data, at, end, what, found):
    """The bytes after the last field of a box may only be zero; anything else is named."""
    if at > end:
        raise Refused("damaged AVIF: %s longer than its box" % what)
    if data[at:end].strip(b"\x00"):
        found.add("bytes after the fields of " + what)


def avif_brands(data):
    """True when the file type box names AVIF as its major brand, or as a compatible one of a mif1 or msf1 file."""
    if len(data) < 16 or data[4:8] != b"ftyp":
        return False
    end = min(int.from_bytes(data[0:4], "big"), len(data))
    compatible = {data[i:i + 4] for i in range(16, end - 3, 4)}
    return data[8:12] in AVIF_BRANDS or (data[8:12] in (b"mif1", b"msf1") and bool(compatible & AVIF_BRANDS))


def avif_locations(data, body, end, found):
    """The file ranges of every item extent; an item kept anywhere but in this file's own bytes is not read."""
    version = data[body]
    if version > 2:
        raise Refused("an AVIF item location box of version %d, not read" % version)
    sizes, at = avif_uint(data, body + 4, 2, end, "iloc")
    offset_size, length_size, base_size = sizes >> 12, (sizes >> 8) & 15, (sizes >> 4) & 15
    index_size = sizes & 15 if version else 0
    if {offset_size, length_size, base_size, index_size} - {0, 4, 8}:
        raise Refused("damaged AVIF: an item location field that is not 0, 4 or 8 bytes long")
    count, at = avif_uint(data, at, 2 if version < 2 else 4, end, "iloc")
    ranges = []
    for _ in range(count):
        item, at = avif_uint(data, at, 2 if version < 2 else 4, end, "iloc item id")
        if version:
            method, at = avif_uint(data, at, 2, end, "iloc construction method")
            if method & 15:
                raise Refused("an AVIF item kept in item data or built from other items, not read")
        reference, at = avif_uint(data, at, 2, end, "iloc data reference")
        if reference:
            raise Refused("an AVIF item kept in another file, not read")
        base, at = avif_uint(data, at, base_size, end, "iloc base offset")
        extents, at = avif_uint(data, at, 2, end, "iloc extent count")
        for _ in range(extents):
            _, at = avif_uint(data, at, index_size, end, "iloc extent index")
            offset, at = avif_uint(data, at, offset_size, end, "iloc extent offset")
            length, at = avif_uint(data, at, length_size, end, "iloc extent length")
            if not length:
                raise Refused("an AVIF item extent that runs to the end of the file, not read")
            ranges.append((item, base + offset, base + offset + length))
    avif_tail(data, at, end, "iloc", found)
    return ranges


def avif_items(data, body, end, found):
    """The items as (id, type, name, content type); iinf holds its item entries and nothing else."""
    count, at = avif_uint(data, body + 4, 2 if data[body] == 0 else 4, end, "iinf")
    entries = isobmff_boxes(data, at, end, "AVIF iinf")
    if len(entries) != count or any(entry[0] != b"infe" for entry in entries):
        raise Refused("an AVIF item list that holds more than its %d item entries, not read" % count)
    items = []
    for _, start, header, entry_end in entries:
        at = start + header
        version = data[at]
        if version not in (2, 3):
            raise Refused("an AVIF item entry of version %d, not read" % version)
        item, at = avif_uint(data, at + 4, 2 if version == 2 else 4, entry_end, "item entry")
        at += 2  # the protection index
        item_type = data[at:at + 4].decode("latin-1")
        name, at = zero_terminated(data, at + 4, entry_end)
        content = ""
        if item_type in ("mime", "uri "):
            content, at = zero_terminated(data, at, entry_end)
            if item_type == "mime" and at < entry_end:
                at = zero_terminated(data, at, entry_end)[1]  # the content encoding
        avif_tail(data, at, entry_end, "an item entry", found)
        items.append((item, item_type, name, content))
    return items


def avif_properties(data, body, end, found):
    """iprp holds one ipco, whose properties are read to their ends, then its ipma boxes, read to theirs."""
    boxes = isobmff_boxes(data, body, end, "AVIF iprp")
    if not boxes or boxes[0][0] != b"ipco" or any(box[0] != b"ipma" for box in boxes[1:]):
        raise Refused("an AVIF property box that holds more than ipco and ipma, not read")
    _, start, header, ipco_end = boxes[0]
    for prop, prop_start, prop_header, prop_end in isobmff_boxes(data, start + header, ipco_end, "AVIF ipco"):
        prop_body, name = prop_start + prop_header, prop.decode("latin-1")
        if prop in AVIF_PADDING:
            avif_tail(data, prop_body, prop_end, "a padding box", found)
        elif prop in AVIF_UNPARSED_PROPERTIES:
            raise Refused("an AVIF image with the property %s (an auxiliary or layered image), not read" % name)
        elif prop not in AVIF_PROPERTIES:
            found.add("property box " + name)
        elif AVIF_PROPERTIES[prop] is not None:
            avif_tail(data, prop_body + AVIF_PROPERTIES[prop], prop_end, "property " + name, found)
        elif prop == b"av1C":
            if prop_end - prop_body != 4:
                raise Refused("an AVIF av1C box that holds configuration units, not read")
        elif prop == b"pixi":
            channels, at = avif_uint(data, prop_body + 4, 1, prop_end, "pixi")
            avif_tail(data, at + channels, prop_end, "property pixi", found)
        elif prop == b"colr":
            colour = data[prop_body:prop_body + 4]
            if colour != b"nclx":
                raise Refused("an AVIF colour box of type %r (an ICC profile), not read" % colour.decode("latin-1"))
            avif_tail(data, prop_body + 11, prop_end, "property colr", found)
    for _, ipma_start, ipma_header, ipma_end in boxes[1:]:
        at = ipma_start + ipma_header
        version, flags = data[at], int.from_bytes(data[at + 1:at + 4], "big")
        count, at = avif_uint(data, at + 4, 4, ipma_end, "ipma")
        for _ in range(count):
            _, at = avif_uint(data, at, 2 if version < 1 else 4, ipma_end, "ipma item id")
            links, at = avif_uint(data, at, 1, ipma_end, "ipma")
            at += links * (2 if flags & 1 else 1)
        avif_tail(data, at, ipma_end, "ipma", found)


def avif_references(data, body, end, found):
    """dinf holds one dref, whose entries may only point at this file itself."""
    boxes = isobmff_boxes(data, body, end, "AVIF dinf")
    if len(boxes) != 1 or boxes[0][0] != b"dref":
        raise Refused("an AVIF data information box that holds more than one dref, not read")
    _, start, header, dref_end = boxes[0]
    count, at = avif_uint(data, start + header + 4, 4, dref_end, "dref")
    entries = isobmff_boxes(data, at, dref_end, "AVIF dref")
    if len(entries) != count:
        raise Refused("damaged AVIF: a dref that holds %d entries and counts %d" % (len(entries), count))
    for entry_type, entry_start, entry_header, entry_end in entries:
        flags = int.from_bytes(data[entry_start + entry_header + 1:entry_start + entry_header + 4], "big")
        if entry_type != b"url " or not flags & 1 or entry_end != entry_start + entry_header + 4:
            found.add("data reference " + entry_type.decode("latin-1").strip())


def av1_units(data, found):
    """Walks the AV1 units of a picture item to its last byte; a unit that names something is named."""
    at = 0
    while at < len(data):
        header = data[at]
        unit, extension, sized = (header >> 3) & 15, (header >> 2) & 1, (header >> 1) & 1
        if header & 128 or not sized:
            raise Refused("an AVIF picture with an AV1 unit this reader cannot size, not read")
        at += 1 + extension
        size, shift = 0, 0
        while True:
            if at >= len(data) or shift > 49:
                raise Refused("damaged AVIF: an AV1 unit cut short")
            size |= (data[at] & 127) << shift
            at, shift = at + 1, shift + 7
            if not data[at - 1] & 128:
                break
        if at + size > len(data):
            raise Refused("damaged AVIF: an AV1 unit cut short")
        if unit == AV1_METADATA:
            found.add("AV1 metadata unit")
        elif unit == AV1_PADDING:
            if data[at:at + size].strip(b"\x00"):
                found.add("AV1 padding unit with content")
        elif unit not in AV1_PICTURE_UNITS:
            raise Refused("an AVIF picture with an AV1 unit of type %d, not read" % unit)
        at += size


def avif_parts(data):
    """(the span from the handler name to the end of its box, the items as (type, name, content type), what
    the boxes themselves name)."""
    if not avif_brands(data):
        raise Refused("not an AVIF file")
    found = set()
    top = isobmff_boxes(data, 0, len(data), "AVIF")
    ftyp_end = top[0][3]
    if (ftyp_end - 16) % 4:
        raise Refused("damaged AVIF: a file type box that is not a list of brands")
    if data[12:16].strip(b"\x00"):
        found.add("file type minor version")
    for at in [8] + list(range(16, ftyp_end, 4)):
        if data[at:at + 4] not in AVIF_KNOWN_BRANDS:
            found.add("file type brand " + data[at:at + 4].decode("latin-1"))
    metas = [box for box in top if box[0] == b"meta"]
    if b"moov" in [box[0] for box in top]:
        raise Refused("an AVIF image sequence (a moov box), not read")
    if len(metas) != 1:
        raise Refused("an AVIF with %d meta boxes, not read" % len(metas))
    for box_type, start, header, end in top[1:]:
        if box_type in AVIF_PADDING:
            avif_tail(data, start + header, end, "a padding box", found)
        elif box_type not in (b"meta", b"mdat"):
            found.add("top-level box " + box_type.decode("latin-1"))
    _, start, header, end = metas[0]
    name_span, items, ranges, seen = None, [], [], set()
    for box_type, box_start, box_header, box_end in isobmff_boxes(data, start + header + 4, end, "AVIF meta"):
        body = box_start + box_header
        if box_type in seen and box_type in AVIF_SINGLE_META:
            raise Refused("an AVIF meta box with two %s boxes, not read" % box_type.decode("latin-1"))
        seen.add(box_type)
        if box_type == b"hdlr":
            # version and flags, pre_defined, handler_type and three reserved words come before the name
            if body + 24 > box_end:
                raise Refused("damaged AVIF: a handler box shorter than its fields")
            name_span = (body + 24, box_end)
        elif box_type == b"pitm":
            avif_tail(data, body + 4 + (2 if data[body] == 0 else 4), box_end, "pitm", found)
        elif box_type == b"iloc":
            ranges = avif_locations(data, body, box_end, found)
        elif box_type == b"iinf":
            items = avif_items(data, body, box_end, found)
        elif box_type == b"iprp":
            avif_properties(data, body, box_end, found)
        elif box_type == b"dinf":
            avif_references(data, body, box_end, found)
        elif box_type in AVIF_PADDING:
            avif_tail(data, body, box_end, "a padding box", found)
        elif box_type in AVIF_UNPARSED_META:
            raise Refused("an AVIF image with a %s box (item references, groups or item data), not read"
                          % box_type.decode("latin-1"))
        else:
            found.add("meta box " + box_type.decode("latin-1"))
    missing = {b"hdlr", b"pitm", b"iloc", b"iinf", b"iprp"} - seen
    if missing:
        raise Refused("an AVIF meta box without %s, not read" % ", ".join(sorted(m.decode() for m in missing)))
    # every byte of the picture data belongs to an item extent; the extents lie inside the mdat boxes
    mdats = [(start + header, end) for box_type, start, header, end in top if box_type == b"mdat"]
    listed = {item for item, _, _, _ in items}
    for item, low, high in ranges:
        if not any(m_low <= low and high <= m_high for m_low, m_high in mdats):
            raise Refused("an AVIF item extent outside the picture data box, not read")
        if item not in listed:
            found.add("picture data of an item the item list does not name")
    for item, item_type, _, _ in items:
        if item_type in AVIF_PICTURE_ITEMS:
            av1_units(b"".join(data[low:high] for each, low, high in ranges if each == item), found)
    for m_low, m_high in mdats:
        at = m_low
        for low, high in sorted(r[1:] for r in ranges if m_low <= r[1] < m_high):
            if data[at:low].strip(b"\x00"):
                found.add("picture data bytes outside every item")
            at = max(at, high)
        if data[at:m_high].strip(b"\x00"):
            found.add("picture data bytes outside every item")
    return name_span, items, found


def avif_names(data):
    name_span, items, found = avif_parts(data)
    rest = data
    if name_span:
        name, after = zero_terminated(data, name_span[0], name_span[1])
        if name not in AVIF_PLAIN_HANDLERS:
            found.add("handler name " + name)
        if data[after:name_span[1]].strip(b"\x00"):
            found.add("handler name, bytes after it")
        # the handler name is cleared in place, so it is left out of the byte search
        rest = data[:name_span[0]] + bytes(name_span[1] - name_span[0]) + data[name_span[1]:]
    for _, item_type, name, content in items:
        if item_type == "Exif":
            found.add("Exif item")
        elif item_type == "mime":
            found.add("XMP item" if "xml" in content.lower() or "xmp" in content.lower() else "item " + content)
        elif item_type not in AVIF_PICTURE_ITEMS:
            found.add("item of type " + item_type.strip())
        if name not in AVIF_PLAIN_ITEM_NAMES:
            found.add("item name " + name)
    found.update(note for note, pattern in AVIF_NOTES.items() if pattern.search(rest))
    return sorted(found)


def avif_clean(data):
    left = [name for name in avif_names(data) if not name.startswith("handler name")]
    if left:
        raise Refused("%s: dropping it would move every offset; encode it again without metadata (ffmpeg "
                      "-map_metadata -1 -fflags +bitexact -flags +bitexact, avifenc --ignore-exif --ignore-xmp)"
                      % ", ".join(left))
    start, end = avif_parts(data)[0]
    return data[:start] + bytes(end - start) + data[end:]


KTX2_ID = b"\xabKTX 20\xbb\r\n\x1a\n"
# keys the KTX 2.0 spec defines that describe the texture; KTXwriter and KTXwriterScParams name the tool
# and its settings, and a key outside the KTX set can carry anything, in its name as much as its value
KTX2_KEEP = {"KTXcubemapIncomplete", "KTXorientation", "KTXglFormat", "KTXdxgiFormat__",
             "KTXmetalPixelFormat", "KTXswizzle", "KTXanimData", "KTXastcDecodeMode"}
KTX2_WRITER = {"KTXwriter", "KTXwriterScParams"}


def ktx2_values(data):
    """(key, start, end of its value) for each key/value entry."""
    if len(data) < 80 or not data.startswith(KTX2_ID):
        raise Refused("not a KTX2 file")
    start = int.from_bytes(data[56:60], "little")
    end = start + int.from_bytes(data[60:64], "little")
    if end > len(data):
        raise Refused("damaged KTX2: its key/value data runs past the file")
    entries, i = [], start
    while i + 4 <= end:
        length = int.from_bytes(data[i:i + 4], "little")
        body = i + 4
        if length == 0 or body + length > end:
            raise Refused("damaged KTX2 key/value entry at byte %d" % i)
        cut = data.find(b"\x00", body, body + length)
        if cut < 0:
            raise Refused("KTX2 key/value entry at byte %d has no key end" % i)
        entries.append((data[body:cut].decode("utf-8", "replace"), cut + 1, body + length))
        i = body + length + (-length % 4)
    return entries


def ktx2_names(data):
    found = set()
    for key, start, end in ktx2_values(data):
        if key in KTX2_WRITER and data[start:end].strip(b"\x00"):
            found.add(key)
        elif key not in KTX2_WRITER and key not in KTX2_KEEP:
            found.add("key %s" % key)  # a clear cannot drop an entry without moving every offset after it
    return sorted(found)


def ktx2_clean(data):
    out = bytearray(data)
    for key, start, end in ktx2_values(data):
        if key in KTX2_WRITER:
            out[start:end] = bytes(end - start)  # an empty string in the same bytes
    return bytes(out)


IMAGE_BYTES = {"image/png": (png_names, png_clean), "image/jpeg": (jpeg_names, jpeg_clean),
               "image/webp": (webp_names, webp_clean), "image/ktx2": (ktx2_names, ktx2_clean)}


def glb_parts(data):
    """(the JSON document, the binary chunk or None, what follows the file its header measures)."""
    if len(data) < 20 or data[:4] != b"glTF":
        raise Refused("not a binary glTF file")
    if int.from_bytes(data[4:8], "little") != 2:
        raise Refused("glTF version %d, only 2 is read" % int.from_bytes(data[4:8], "little"))
    total = int.from_bytes(data[8:12], "little")
    if total > len(data):
        raise Refused("damaged glTF: shorter than its header says")
    doc = binary = None
    i = 12
    while i + 8 <= total:
        length = int.from_bytes(data[i:i + 4], "little")
        chunk_type = int.from_bytes(data[i + 4:i + 8], "little")
        if i + 8 + length > total:
            raise Refused("damaged glTF chunk at byte %d" % i)
        body = data[i + 8:i + 8 + length]
        if chunk_type == GLB_JSON and doc is None:
            doc = json.loads(body.decode("utf-8"))
        elif chunk_type == GLB_BIN and doc is not None and binary is None:
            binary = body
        else:
            raise Refused("a glTF chunk it does not read (type 0x%08X)" % chunk_type)
        i += 8 + length
    if not isinstance(doc, dict):
        raise Refused("glTF with no JSON chunk")
    return doc, binary, data[total:]


def gltf_walk(node, where, found):
    """Name the extras, the XMP packets and any local path under a JSON node; the walk does not go into
    the extras or the XMP packets, which go whole."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "extras":
                found.add("extras")
                continue
            if key == "extensions" and isinstance(value, dict) and GLTF_XMP in value:
                found.add("XMP")
                value = {k: v for k, v in value.items() if k != GLTF_XMP}
            if key in ("extensionsUsed", "extensionsRequired") and isinstance(value, list) \
                    and GLTF_XMP in value:
                found.add("XMP")
            gltf_walk(value, "%s.%s" % (where, key) if where else key, found)
    elif isinstance(node, list):
        for n, value in enumerate(node):
            gltf_walk(value, "%s[%d]" % (where, n), found)
    elif isinstance(node, str) and LOCAL_PATH.search(node):
        found.add("a local path at %s" % where)


def gltf_strip(node):
    if isinstance(node, dict):
        node.pop("extras", None)
        extensions = node.get("extensions")
        if isinstance(extensions, dict) and GLTF_XMP in extensions:
            del extensions[GLTF_XMP]
            if not extensions:
                del node["extensions"]
        for key in ("extensionsUsed", "extensionsRequired"):
            if isinstance(node.get(key), list) and GLTF_XMP in node[key]:
                node[key] = [name for name in node[key] if name != GLTF_XMP]
                if not node[key]:
                    del node[key]
        for value in node.values():
            gltf_strip(value)
    elif isinstance(node, list):
        for value in node:
            gltf_strip(value)


def glb_images(doc, binary):
    """(view number, the texture's bytes, its two handlers) for each texture embedded in the file."""
    views, buffers = doc.get("bufferViews", []), doc.get("buffers", [])
    for n, image in enumerate(doc.get("images", [])):
        if str(image.get("uri", "")).startswith("data:"):
            raise Refused("image %d sits in a data URI, which is not read" % n)
        if "bufferView" not in image:
            continue  # a file beside the model, read on its own
        handlers = IMAGE_BYTES.get(image.get("mimeType"))
        if handlers is None:
            raise Refused("image %d is %s, which is not read" % (n, image.get("mimeType") or "untyped"))
        view = views[image["bufferView"]]
        if binary is None or view.get("buffer", 0) != 0 or "uri" in buffers[0]:
            raise Refused("image %d sits outside the file's binary chunk, which is not read" % n)
        start = view.get("byteOffset", 0)
        if start + view["byteLength"] > len(binary):
            raise Refused("image %d runs past the binary chunk" % n)
        yield n, image["bufferView"], binary[start:start + view["byteLength"]], handlers


def glb_names(data):
    doc, binary, after = glb_parts(data)
    found = set()
    asset = doc.get("asset", {})
    found.update("asset.%s" % field for field in ("generator", "copyright") if asset.get(field))
    gltf_walk(doc, "", found)
    for n, _, texture, (names, _) in glb_images(doc, binary):
        found.update("image %d %s" % (n, name) for name in names(texture))
    if after.rstrip(b"\x00"):
        found.add("data after the model")
    return sorted(found)


def gltf_addresses_buffer(node, top=True):
    """True when an object other than a buffer view itself names a buffer, the way EXT_meshopt_compression
    points a view's compressed bytes into the file's binary chunk; moving bytes would break it."""
    if isinstance(node, dict):
        if not top and "buffer" in node:
            return True
        return any(gltf_addresses_buffer(value, False) for value in node.values())
    if isinstance(node, list):
        return any(gltf_addresses_buffer(value, False) for value in node)
    return False


def glb_repack(doc, binary, textures):
    """The binary chunk again when a cleared texture shrank: every view of the file's buffer in its order,
    each one starting on a four byte boundary, which no accessor needs more than. Refused when an
    extension addresses the chunk itself, since those offsets would no longer match."""
    views = doc["bufferViews"]
    if any(gltf_addresses_buffer(view.get("extensions", {}), False) for view in views) \
            or any(gltf_addresses_buffer(buffer.get("extensions", {}), False) for buffer in doc.get("buffers", [])):
        raise Refused("an extension points into the binary chunk (EXT_meshopt_compression or the like), so "
                      "a texture that shrinks cannot be cleared after compression: clear the model first")
    order = sorted((n for n, view in enumerate(views) if view.get("buffer", 0) == 0),
                   key=lambda n: views[n].get("byteOffset", 0))
    if any("extensions" in views[n] for n in order):
        raise Refused("a buffer view carries an extension, so its bytes cannot be moved")
    spans = [(views[n].get("byteOffset", 0), views[n].get("byteOffset", 0) + views[n]["byteLength"])
             for n in order]
    if any(later[0] < earlier[1] for earlier, later in zip(spans, spans[1:])):
        raise Refused("buffer views overlap, so the textures cannot be cleared in place")
    out = bytearray()
    for n, (start, stop) in zip(order, spans):
        out += b"\x00" * (-len(out) % 4)
        part = textures.get(n, binary[start:stop])
        views[n]["byteOffset"] = len(out)
        views[n]["byteLength"] = len(part)
        out += part
    doc["buffers"][0]["byteLength"] = len(out)
    return bytes(out)


def glb_clean(data):
    doc, binary, _ = glb_parts(data)
    asset = doc.get("asset", {})
    for field in ("generator", "copyright"):
        asset.pop(field, None)
    gltf_strip(doc)
    textures = {view: (texture, clean(texture)) for _, view, texture, (names, clean) in glb_images(doc, binary)
                if names(texture)}
    if all(len(old) == len(new) for old, new in textures.values()):
        patched = bytearray(binary or b"")  # same length: written back where it was, no offset moves
        for view, (_, new) in textures.items():
            start = doc["bufferViews"][view].get("byteOffset", 0)
            patched[start:start + len(new)] = new
        binary = bytes(patched) if binary is not None else None
    else:
        binary = glb_repack(doc, binary, {view: new for view, (_, new) in textures.items()})
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    body = len(text).to_bytes(4, "little") + GLB_JSON.to_bytes(4, "little") + text
    if binary is not None:
        padded = binary + b"\x00" * (-len(binary) % 4)
        body += len(padded).to_bytes(4, "little") + GLB_BIN.to_bytes(4, "little") + padded
    return b"glTF" + (2).to_bytes(4, "little") + (12 + len(body)).to_bytes(4, "little") + body


PLY_DROP = {b"comment", b"obj_info"}


def ply_parts(data):
    """(the header through its end_header line, the data after it)."""
    if not (data.startswith(b"ply\n") or data.startswith(b"ply\r\n")):
        raise Refused("not a PLY file")
    pos = 0
    while True:
        end = data.find(b"\n", pos)
        if end < 0 or end > 1 << 20:
            raise Refused("damaged PLY: no end_header line in its first MB")
        if data[pos:end].strip() == b"end_header":
            return data[:end + 1], data[end + 1:]
        pos = end + 1


def ply_first_word(line):
    words = line.split(None, 1)
    return words[0] if words else b""


def ply_lines(head):
    """The header's lines split on line feeds only, each with its end, so a bare carriage return stays
    inside the line it belongs to."""
    return [line + b"\n" for line in head.split(b"\n")[:-1]]


def ply_names(data):
    head, _ = ply_parts(data)
    return sorted({ply_first_word(line).decode("ascii") for line in ply_lines(head)
                   if ply_first_word(line) in PLY_DROP})


def ply_clean(data):
    head, rest = ply_parts(data)
    return b"".join(line for line in ply_lines(head) if ply_first_word(line) not in PLY_DROP) + rest


GZIP_NAMES = {0x04: "gzip extra field", 0x08: "gzip file name", 0x10: "gzip comment"}


def gzip_header_end(data):
    """Where the first gzip member's compressed data starts."""
    flags, i = data[3], 10
    if flags & 0x04:
        i += 2 + int.from_bytes(data[i:i + 2], "little")
    for bit in (0x08, 0x10):
        if flags & bit:
            i = data.index(b"\x00", i) + 1
    if flags & 0x02:
        i += 2
    return i


def spz_v4(data):
    if len(data) < 32:
        raise Refused("damaged SPZ: shorter than its 32 byte header")
    version = int.from_bytes(data[4:8], "little")
    if version != 4:
        raise Refused("SPZ version %d with an NGSP header is not read" % version)


def spz_names(data):
    if data[:4] == b"NGSP":
        spz_v4(data)
        found = set()
        if data[14] & 0x2 or int.from_bytes(data[16:20], "little") > 32:
            found.add("extension records")
        if data[20:32].strip(b"\x00"):
            found.add("reserved bytes")
        return sorted(found)
    if data[:2] == b"\x1f\x8b" and len(data) >= 10:
        found = {name for bit, name in GZIP_NAMES.items() if data[3] & bit}
        unpack = zlib.decompressobj(-15)
        unpack.decompress(data[gzip_header_end(data):])
        if not unpack.eof or len(unpack.unused_data) < 8:  # the checksum and the size that end a gzip member
            raise Refused("the SPZ is cut short")
        if unpack.unused_data[8:].strip(b"\x00"):
            found.add("data after the first gzip member")  # left as it is, so a clear refuses the file
        return sorted(found)
    raise Refused("not an SPZ file")


def spz_clean(data):
    if data[:4] == b"NGSP":
        spz_v4(data)
        if data[14] & 0x2 or int.from_bytes(data[16:20], "little") > 32:
            raise Refused("SPZ extension records are not read, and dropping them would move every stream: "
                          "export it without extensions")
        return data[:20] + bytes(12) + data[32:]
    # the extra field, the name, the comment and the header checksum that covered them all go
    return data[:3] + bytes([0]) + data[4:10] + data[gzip_header_end(data):]


def sog_open(path):
    z = zipfile.ZipFile(path)
    names = [info.filename for info in z.infolist()]
    other = [n for n in names if n != "meta.json" and not n.lower().endswith(".webp")]
    if "meta.json" not in names or other:
        z.close()
        raise Refused("a SOG entry it does not read: %s" % (other[0] if other else "no meta.json"))
    return z


def sog_check(path):
    z = sog_open(path)
    found = set()
    with z:
        doc = json.loads(z.read("meta.json").decode("utf-8"))
        asset = doc.get("asset") if isinstance(doc, dict) else None
        if isinstance(asset, dict):
            found.update("meta.json asset.%s" % f for f in ("generator", "copyright") if asset.get(f))
        walked = set()
        gltf_walk(doc, "", walked)
        found.update("meta.json %s" % name for name in walked)
        if z.comment:
            found.add("zip comment")
        for info in z.infolist():
            if info.filename.lower().endswith(".webp"):
                found.update("%s %s" % (info.filename, name) for name in webp_names(z.read(info)))
            if info.comment:
                found.add("%s comment" % info.filename)
    return sorted(found)


def sog_scrub(path, tmp):
    z = sog_open(path)
    with z as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == "meta.json":
                doc = json.loads(data.decode("utf-8"))
                if isinstance(doc.get("asset"), dict):
                    for field in ("generator", "copyright"):
                        doc["asset"].pop(field, None)
                gltf_strip(doc)
                data = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            elif info.filename.lower().endswith(".webp") and webp_names(data):
                data = webp_clean(data)
            info.comment = b""
            zout.writestr(info, data, compress_type=info.compress_type)


HDR_KEEP = {b"FORMAT", b"EXPOSURE", b"COLORCORR", b"PRIMARIES", b"PIXASPECT", b"VIEW", b"GAMMA"}


def hdr_parts(data):
    """(the header lines after the magic line, everything from the resolution line on)."""
    if not (data.startswith(b"#?RADIANCE\n") or data.startswith(b"#?RGBE\n")):
        raise Refused("not a Radiance HDR file")
    end = data.find(b"\n\n", 0, 65536)
    if end < 0:
        raise Refused("damaged Radiance header: no blank line in its first 64 KB")
    return data[:end].split(b"\n"), data[end + 2:]


def hdr_dropped(line):
    """What a header line names, None for one that stays."""
    if line.startswith(b"#"):
        return "comment"
    var = line.split(b"=", 1)[0].strip()
    if b"=" in line and var in HDR_KEEP:
        return None
    return "header %s" % var.decode("ascii", "replace")


def hdr_names(data):
    lines, _ = hdr_parts(data)
    return sorted({hdr_dropped(line) for line in lines[1:] if line} - {None})


def hdr_clean(data):
    lines, rest = hdr_parts(data)
    kept = [lines[0]] + [line for line in lines[1:] if line and hdr_dropped(line) is None]
    return b"\n".join(kept) + b"\n\n" + rest


SVG_COMMENT = re.compile(rb"<!--.*?-->", re.S)
SVG_METADATA = re.compile(rb"<(?:[\w.-]+:)?metadata(?![\w.-])[^>]*?(?:/>|>.*?</(?:[\w.-]+:)?metadata\s*>)", re.S)
SVG_CDATA = re.compile(rb"(<!\[CDATA\[.*?\]\]>)", re.S)
SVG_STYLE = re.compile(rb"(<style\b[^>]*>)(.*?)(</style\s*>)", re.S | re.I)
CSS_COMMENT = re.compile(rb"/\*.*?\*/", re.S)
SVG_DESC_TOOL = re.compile(rb"<desc\b[^>]*>\s*(?:Created|Made|Generated) (?:with|by)\b[^<]*</desc\s*>", re.I)
SVG_EDITORS = (b"inkscape", b"sodipodi", b"dc", b"cc", b"rdf")
SVG_EDITOR_ELEMENT = re.compile(rb"<(inkscape|sodipodi|dc|cc|rdf):([\w.-]+)\b[^>]*?(?:/>|>.*?</\1:\2\s*>)", re.S)
SVG_EDITOR_ATTR = re.compile(rb"""\s(?:inkscape|sodipodi):[\w.-]+\s*=\s*(?:"[^"]*"|'[^']*')""")
SVG_EDITOR_LEFT = re.compile(rb"[<\s](?:inkscape|sodipodi|dc|cc|rdf):")
SVG_NS = re.compile(rb"""\sxmlns:([\w.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SVG_NS_PLAIN = {b"http://www.w3.org/2000/svg", b"http://www.w3.org/1999/xlink", b"http://www.w3.org/XML/1998/namespace"}
SVG_EMBEDDED = re.compile(rb"""(?:href|src)\s*=\s*["']\s*data:image/""", re.I)
SVG_ABS_LINK = re.compile(rb"""(?:href|src)\s*=\s*["']\s*(?:file:|[a-z]:[\\/]|\\\\|/(?:users|home)/)""", re.I)


def svg_other_ns(data):
    return sorted({m.group(1).decode("ascii", "replace") for m in SVG_NS.finditer(data)
                   if (m.group(2) if m.group(2) is not None else m.group(3)) not in SVG_NS_PLAIN
                   and m.group(1) not in SVG_EDITORS})


def svg_text(data):
    """Refuse what the byte patterns cannot read: a UTF-16 file, or NUL bytes anywhere (review note 1)."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in data:
        raise Refused("a UTF-16 or binary SVG is not read: save it as UTF-8")


def svg_outside_cdata(data, edit):
    """Apply edit to the markup only; a CDATA block is script or style text and stays as written (review note 2)."""
    return b"".join(part if i % 2 else edit(part) for i, part in enumerate(SVG_CDATA.split(data)))


def svg_style_comments(data):
    return any(CSS_COMMENT.search(m.group(2)) for m in SVG_STYLE.finditer(data))


def svg_names(data):
    svg_text(data)
    found = set()
    if any(SVG_COMMENT.search(part) for i, part in enumerate(SVG_CDATA.split(data)) if not i % 2):
        found.add("comment")
    if SVG_METADATA.search(data):
        found.add("metadata")
    if svg_style_comments(data):
        found.add("style comment")
    if SVG_DESC_TOOL.search(data):
        found.add("desc naming a tool")
    if SVG_EDITOR_LEFT.search(data) or any(m.group(1) in SVG_EDITORS for m in SVG_NS.finditer(data)):
        found.add("editor attributes")
    found.update("namespace " + prefix for prefix in svg_other_ns(data))
    if SVG_EMBEDDED.search(data):
        found.add("embedded image")
    if SVG_ABS_LINK.search(data):
        found.add("absolute path")
    return sorted(found)


def svg_clean(data):
    svg_text(data)
    if SVG_EMBEDDED.search(data) or SVG_ABS_LINK.search(data):
        raise Refused("an embedded image or an absolute path is inside it: export it again without that")
    other = svg_other_ns(data)
    if other:
        raise Refused("another editor's namespace (%s) is inside it: export it as plain SVG" % ", ".join(other))
    data = svg_outside_cdata(data, lambda part: SVG_COMMENT.sub(b"", part))
    data = SVG_STYLE.sub(lambda m: m.group(1) + CSS_COMMENT.sub(b"", m.group(2)) + m.group(3), data)
    data = SVG_METADATA.sub(b"", data)
    data = SVG_DESC_TOOL.sub(b"", data)
    data = SVG_EDITOR_ELEMENT.sub(b"", data)
    data = SVG_EDITOR_ATTR.sub(b"", data)
    data = SVG_NS.sub(lambda m: b"" if m.group(1) in SVG_EDITORS else m.group(0), data)
    if SVG_EDITOR_LEFT.search(data):
        raise Refused("an editor element it cannot take out cleanly is inside it: export it as plain SVG")
    try:
        xml.etree.ElementTree.fromstring(data)
    except xml.etree.ElementTree.ParseError as e:
        raise Refused("the cleared SVG would not parse (%s): export it as plain SVG" % e)
    return data


# A font is read table by table and cleared by a splice: the version records lose what follows the version
# number, the tables a font tool leaves go, and every other table is copied byte for byte. The credit records
# stay, since the SIL Open Font License asks every copy to keep them. Before the rename a proof reads the copy
# back and compares it with the original, table by table and field by field.
SFNT_FLAVORS = {0x00010000, 0x4F54544F, 0x74727565}  # TrueType, CFF ('OTTO'), Apple TrueType ('true')
SFNT_COLLECTION = 0x74746366  # 'ttcf'
# the OpenType tables the house's web fonts use; any other tag is named
FONT_TABLES = {"cmap", "head", "hhea", "hmtx", "maxp", "name", "OS/2", "post", "glyf", "loca", "cvt ", "fpgm", "prep",
               "gasp", "kern", "GDEF", "GPOS", "GSUB", "CFF ", "CFF2", "VORG", "BASE", "JSTF", "MATH", "STAT", "avar",
               "fvar", "gvar", "cvar", "HVAR", "MVAR", "VVAR", "vhea", "vmtx", "COLR", "CPAL", "hdmx", "LTSH", "VDMX",
               "PCLT", "meta"}
# tables a font tool or an editor leaves and no renderer needs (FontForge, ttfautohint, a signature, the VTT
# sources): named, and dropped by a clear
FONT_DROP = {"FFTM", "PfEd", "TTFA", "DSIG", "Debg", "TSI0", "TSI1", "TSI2", "TSI3", "TSI4", "TSI5", "TSIV", "TSIP",
             "TSIS", "TSID", "TSIJ", "TSIB"}
# image tables can hold an editor's comments or a PNG's text: named, and refused
FONT_IMAGES = {"SVG ", "sbix", "CBDT", "CBLC", "EBDT", "EBLC"}
FONT_META_PLAIN = {"dlng", "slng"}  # meta tags that only list scripts; any other one makes the table go
# copyright, trademark, manufacturer, designer, vendor and designer URLs, licence and its URL: the foundry's own
# words, where only a trace of this house is looked for, never a program's name
FONT_CREDITS = {0, 7, 8, 9, 11, 12, 13, 14}
FONT_VERSION_ID = 5
FONT_VERSION = re.compile(r"version +\d+(?:\.\d+)*", re.I)
# the font tools, and the AI programs only in forms no person or typeface bears (the bare word claude is also
# Claude Garamond, the designer a Garamond's description cites)
FONT_PROGRAMS = re.compile(r"\b(?:fonttools|pyftsubset|fontforge|glyphhanger|transfonter|fontsquirrel|ttfautohint|"
                           r"gftools|woff2_compress|sfnt2woff|claude\s+code|claude\.ai|anthropic|openai|chatgpt|"
                           r"copilot)\b", re.I)
FONT_NAMES_FILE = "~/.claude/tools/meta-scrub-names.txt"  # optional, one word a line, never copied to the kit
WOFF_HEADER = ">4sIIHHIHHIIIII"
WOFF2_HEADER = ">4sIIHHIIHHIIIII"
WOFF2_TAGS = ("cmap", "head", "hhea", "hmtx", "maxp", "name", "OS/2", "post", "cvt ", "fpgm", "glyf", "loca", "prep",
              "CFF ", "VORG", "EBDT", "EBLC", "gasp", "hdmx", "kern", "LTSH", "PCLT", "VDMX", "vhea", "vmtx", "BASE",
              "GDEF", "GPOS", "GSUB", "EBSC", "JSTF", "MATH", "CBDT", "CBLC", "COLR", "CPAL", "SVG ", "sbix", "acnt",
              "avar", "bdat", "bloc", "bsln", "cvar", "fdsc", "feat", "fmtx", "fvar", "gvar", "hsty", "just", "lcar",
              "mort", "morx", "opbd", "prop", "trak", "Zapf", "Silf", "Glat", "Gloc", "Feat", "Sill")
NODE_BROTLI = ("const z = require('zlib'), k = z.constants, parts = [];"
               "process.stdin.on('data', d => parts.push(d));"
               "process.stdin.on('end', () => { const b = Buffer.concat(parts);"
               " process.stdout.write(process.argv[1] === 'pack'"
               " ? z.brotliCompressSync(b, {params: {[k.BROTLI_PARAM_MODE]: k.BROTLI_MODE_FONT,"
               " [k.BROTLI_PARAM_QUALITY]: 11, [k.BROTLI_PARAM_SIZE_HINT]: b.length}})"
               " : z.brotliDecompressSync(b, {maxOutputLength: Number(process.argv[2])})); });")


class FontTable:
    """A table: its tag, its bytes as the container keeps them, its plain bytes (None while a WOFF2 transform
    holds them), and the container's own fields for it."""

    def __init__(self, tag, stored, plain, **fields):
        self.tag, self.stored, self.plain, self.fields = tag, stored, plain, fields


class Font:
    def __init__(self, container, flavor, tables, header, meta=None, private=None):
        self.container, self.flavor, self.tables, self.header = container, flavor, tables, header
        self.meta, self.private = meta, private  # a WOFF's extended metadata (decompressed) and private block

    def table(self, tag):
        return next((t for t in self.tables if t.tag == tag), None)


class ProofRefused(Exception):
    """A copy a clear wrote differs from its original in more than the clear may change."""

    def __init__(self, tag, field, detail=""):
        Exception.__init__(self, tag, field, detail)
        self.tag, self.field, self.detail = tag.strip() or tag, field, detail

    def __str__(self):
        return "PROOF REFUSED %s %s%s" % (self.tag, self.field, " (%s)" % self.detail if self.detail else "")


def node_brotli(data, op, size=0):
    """data packed ('pack') or unpacked ('unpack', to at most size bytes) by node's built-in Brotli. node is
    found on PATH, the way ffmpeg is (program), and runs with no NODE_OPTIONS or NODE_PATH from this environment."""
    node = program("node")
    if not node:
        raise Refused("needs node on PATH: a WOFF2 is Brotli-compressed and node's built-in zlib reads it")
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("NODE_OPTIONS", "NODE_PATH")}
    done = subprocess.run([node, "-e", NODE_BROTLI, op, str(max(size, 1))], input=data, capture_output=True,
                          env=env, timeout=120)
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["no message"]
        raise Refused("damaged WOFF2: its Brotli data does not %s (%s)"
                      % ("pack" if op == "pack" else "decode", next((l for l in lines if "Error" in l), lines[-1])))
    return done.stdout


def font_fields(data, at, layout, what):
    """The fields of a struct layout at offset at; a font cut short is refused."""
    if at < 0 or at + struct.calcsize(layout) > len(data):
        raise Refused("damaged font: %s cut short" % what)
    return struct.unpack_from(layout, data, at)


def font_round(n):
    return (n + 3) & ~3


def font_tag(raw, seen):
    tag = raw.decode("latin-1")
    if any(not 32 <= byte <= 126 for byte in raw):
        raise Refused("damaged font: a table tag %r that is not text" % tag)
    if tag in seen:
        raise Refused("damaged font: two %s tables" % tag.strip())
    seen.add(tag)
    return tag


def font_flavor(flavor, what):
    if flavor == SFNT_COLLECTION:
        raise Refused("a font collection, not read")
    if flavor not in SFNT_FLAVORS:
        raise Refused("not a %s font" % what)


def font_checksum(data):
    data = bytes(data) + bytes(-len(data) % 4)
    return sum(struct.unpack(">%dI" % (len(data) // 4), data)) & 0xFFFFFFFF


def table_checksum(tag, plain):
    """A table's checksum; head's is taken with its checksumAdjustment at zero, as the sfnt directory keeps it."""
    return font_checksum(plain[:8] + bytes(4) + plain[12:] if tag == "head" else plain)


def font_inflate(stored, size, what):
    unpack = zlib.decompressobj()
    try:
        plain = unpack.decompress(stored, size + 1)
    except zlib.error:
        raise Refused("damaged font: %s does not decompress" % what)
    if len(plain) != size or not unpack.eof:
        raise Refused("damaged font: %s decompresses to another size than its directory says" % what)
    return plain


def sfnt_read(data):
    flavor, count, search, selector, shift = font_fields(data, 0, ">IHHHH", "the sfnt header")
    font_flavor(flavor, "TrueType or OpenType")
    tables, seen = [], set()
    for n in range(count):
        tag, checksum, offset, length = font_fields(data, 12 + 16 * n, ">4sIII", "the table directory")
        tag = font_tag(tag, seen)
        if offset + length > len(data):
            raise Refused("damaged font: table %s runs past the end of the file" % tag.strip())
        body = data[offset:offset + length]
        tables.append(FontTable(tag, body, body, length=length, checksum=checksum, offset=offset))
    return Font("sfnt", flavor, tables, {"search": (search, selector, shift)})


def woff_block(data, offset, length, what):
    if not length:
        return None
    if offset + length > len(data):
        raise Refused("damaged WOFF: its %s block runs past the end of the file" % what)
    return data[offset:offset + length]


def woff_read(data):
    (signature, flavor, length, count, reserved, total_sfnt, major, minor, meta_offset, meta_length, meta_size,
     private_offset, private_length) = font_fields(data, 0, WOFF_HEADER, "the WOFF header")
    if signature != b"wOFF":
        raise Refused("not a WOFF font")
    font_flavor(flavor, "WOFF")
    if length != len(data) or reserved:
        raise Refused("damaged WOFF: a header that does not match the file (length %d of %d)" % (length, len(data)))
    tables, seen = [], set()
    for n in range(count):
        tag, offset, comp, orig, checksum = font_fields(data, 44 + 20 * n, ">4sIIII", "the table directory")
        tag = font_tag(tag, seen)
        if offset + comp > len(data) or comp > orig:
            raise Refused("damaged WOFF: table %s does not fit its directory entry" % tag.strip())
        stored = data[offset:offset + comp]
        plain = stored if comp == orig else font_inflate(stored, orig, "WOFF table " + tag.strip())
        tables.append(FontTable(tag, stored, plain, offset=offset, compLength=comp, origLength=orig,
                                origChecksum=checksum))
    meta = woff_block(data, meta_offset, meta_length, "metadata")
    header = {"totalSfntSize": total_sfnt, "version": (major, minor),
              "blocks": (meta_offset, meta_length, meta_size, private_offset, private_length)}
    return Font("woff", flavor, tables, header, None if meta is None else font_inflate(meta, meta_size, "WOFF metadata"),
                woff_block(data, private_offset, private_length, "private"))


def woff2_number(data, at):
    """A UIntBase128 at offset at, read as the reference decoder reads it: (the number, the offset after it)."""
    value = 0
    for n in range(5):
        (byte,) = font_fields(data, at + n, ">B", "the table directory")
        if (n == 0 and byte == 0x80) or value & 0xFE000000:
            raise Refused("damaged WOFF2: a malformed number in its table directory")
        value = value << 7 | byte & 127
        if not byte & 128:
            return value, at + n + 1
    raise Refused("damaged WOFF2: a number longer than five bytes in its table directory")


def woff2_encode(value):
    out = [value & 127]
    while value > 127:
        value >>= 7
        out.append(128 | value & 127)
    return bytes(reversed(out))


def woff2_read(data):
    (signature, flavor, length, count, reserved, total_sfnt, total_compressed, major, minor, meta_offset, meta_length,
     meta_size, private_offset, private_length) = font_fields(data, 0, WOFF2_HEADER, "the WOFF2 header")
    if signature != b"wOF2":
        raise Refused("not a WOFF2 font")
    font_flavor(flavor, "WOFF2")
    if length != len(data) or reserved:
        raise Refused("damaged WOFF2: a header that does not match the file (length %d of %d)" % (length, len(data)))
    at, entries, seen = 48, [], set()
    for _ in range(count):
        (flags,) = font_fields(data, at, ">B", "the table directory")
        at += 1
        if flags & 63 == 63:
            (raw,) = font_fields(data, at, ">4s", "the table directory")
            at += 4
        else:
            raw = WOFF2_TAGS[flags & 63].encode("latin-1")
        tag, version = font_tag(raw, seen), flags >> 6
        orig, at = woff2_number(data, at)
        # glyf and loca are transformed at version 0 (3 is the null transform); any other table at a version
        # other than 0, and only hmtx at 1 is a transform the reference decoder knows
        transformed = version == 0 if tag in ("glyf", "loca") else version != 0
        transform_length = None
        if transformed:
            if tag not in ("glyf", "loca", "hmtx") or (tag == "hmtx" and version != 1):
                raise Refused("a WOFF2 table %s with a transform this reader does not know, not read" % tag.strip())
            transform_length, at = woff2_number(data, at)
            if tag == "loca" and transform_length:
                raise Refused("damaged WOFF2: a transformed loca with a length")
        entries.append((tag, flags & 63, version, orig, transform_length))
    end = at + total_compressed
    if end > len(data):
        raise Refused("damaged WOFF2: its compressed tables run past the end of the file")
    size = sum(orig if transform_length is None else transform_length for _, _, _, orig, transform_length in entries)
    stream = node_brotli(data[at:end], "unpack", size)
    if len(stream) != size:
        raise Refused("damaged WOFF2: its tables decompress to %d bytes, the directory says %d" % (len(stream), size))
    tables, pos = [], 0
    for tag, index, version, orig, transform_length in entries:
        body = stream[pos:pos + (orig if transform_length is None else transform_length)]
        pos += len(body)
        tables.append(FontTable(tag, body, body if transform_length is None else None, index=index, transform=version,
                                origLength=orig, transformLength=transform_length))
    # the blocks lie where the reference decoder looks: each on the four byte boundary after the one before
    after, meta, private = font_round(end), None, None
    if meta_offset:
        if meta_offset != after or meta_offset + meta_length > len(data):
            raise Refused("damaged WOFF2: its metadata block is not where its header says")
        meta = node_brotli(data[meta_offset:meta_offset + meta_length], "unpack", meta_size)
        if len(meta) != meta_size:
            raise Refused("damaged WOFF2: its metadata decompresses to another size than its header says")
        after = font_round(meta_offset + meta_length)
    if private_offset:
        if private_offset != after or private_offset + private_length > len(data):
            raise Refused("damaged WOFF2: its private block is not where its header says")
        private = data[private_offset:private_offset + private_length]
        after = font_round(private_offset + private_length)
    if after != font_round(len(data)):
        raise Refused("damaged WOFF2: bytes after its last block")
    header = {"totalSfntSize": total_sfnt, "totalCompressedSize": total_compressed, "start": at,
              "version": (major, minor), "blocks": (meta_offset, meta_length, meta_size, private_offset, private_length)}
    return Font("woff2", flavor, tables, header, meta, private)


def font_read(data, ext):
    return {".woff2": woff2_read, ".woff": woff_read}.get(ext, sfnt_read)(data)


def name_records(table):
    """(format, records as (platform, encoding, language, name id, bytes), language tags as bytes) of a name table."""
    form, count, storage = font_fields(table, 0, ">HHH", "the name table")
    if form not in (0, 1):
        raise Refused("a name table of format %d, not read" % form)

    def string(length, offset, what):
        if storage + offset + length > len(table):
            raise Refused("damaged font: %s runs past the name table" % what)
        return table[storage + offset:storage + offset + length]
    records = []
    for n in range(count):
        platform, encoding, language, name_id, length, offset = font_fields(table, 6 + 12 * n, ">6H", "a name record")
        records.append((platform, encoding, language, name_id, string(length, offset, "name record %d" % name_id)))
    tags = []
    if form == 1:
        (tag_count,) = font_fields(table, 6 + 12 * count, ">H", "the name table's language tags")
        for n in range(tag_count):
            length, offset = font_fields(table, 8 + 12 * count + 4 * n, ">HH", "a language tag")
            tags.append(string(length, offset, "a language tag"))
    return form, records, tags


def name_table(form, records, tags):
    """A name table again: the records in their order, each string once in the storage, nothing else kept."""
    storage, placed = bytearray(), {}

    def place(raw):
        if raw not in placed:
            placed[raw] = len(storage)
            storage.extend(raw)
        return placed[raw]
    entries = b"".join(struct.pack(">6H", p, e, l, i, len(raw), place(raw)) for p, e, l, i, raw in records)
    tail = b""
    if form == 1:
        tail = struct.pack(">H", len(tags)) + b"".join(struct.pack(">HH", len(raw), place(raw)) for raw in tags)
    if len(storage) > 0xFFFF:
        raise Refused("a name table whose strings pass 64 KB, not read")
    return struct.pack(">HHH", form, len(records), 6 + len(entries) + len(tail)) + entries + tail + bytes(storage)


def name_text(platform, encoding, raw):
    """(the text of a name record, the bytes a character of its ASCII prefix takes): UTF-16 on the Unicode and
    Windows platforms, Mac Roman on the Mac's, one byte a character on any other."""
    if platform in (0, 3) or (platform == 2 and encoding == 1):
        return raw.decode("utf-16-be", "replace"), 2
    return raw.decode("mac_roman" if platform == 1 and encoding == 0 else "latin-1"), 1


def font_quote(text, at=0):
    """A record's text for a message, in ASCII, a long one cut to the part around offset at."""
    if len(text) > 100:
        start = max(0, min(at - 40, len(text) - 100))
        text = ("..." if start else "") + text[start:start + 100] + ("..." if start + 100 < len(text) else "")
    text = text.encode("ascii", "backslashreplace").decode("ascii")
    return '"%s"' % text.replace("\r", "\\r").replace("\n", "\\n")


def house_traces():
    """(what, pattern) for each trace of this house: a local path, the login and machine names (three letters or
    more, as whole words), and each line of the optional private list."""
    traces = [("a local path", LOCAL_PATH)]
    try:
        login = os.getlogin()
    except OSError:
        login = os.environ.get("USERNAME", "")
    for what, word in (("the login name", login), ("the machine name", socket.gethostname())):
        if len(word) >= 3:
            traces.append((what, re.compile(r"(?<!\w)%s(?!\w)" % re.escape(word), re.I)))
    try:
        with open(os.path.expanduser(FONT_NAMES_FILE), encoding="utf-8-sig") as f:
            words = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        words = []
    return traces + [("a listed word", re.compile(re.escape(word), re.I)) for word in words]


def font_hits(text, traces, programs):
    """(what the text holds, in order, where the first one starts)."""
    hits = [(m.start(), what) for what, pattern in traces for m in [pattern.search(text)] if m]
    if programs:
        hits += [(m.start(), "the program " + m.group(0).lower()) for m in FONT_PROGRAMS.finditer(text)]
    hits.sort()
    found = []
    for _, what in hits:
        if what not in found:
            found.append(what)
    return found, hits[0][0] if hits else 0


def cff_index(table, at, what):
    """The entries of the CFF INDEX at offset at, and the offset just past it; one that does not hold together
    is refused."""
    count, = font_fields(table, at, ">H", what)
    if not count:
        return [], at + 2
    size, = font_fields(table, at + 2, ">B", what)
    start, base = at + 3, at + 2 + (count + 1) * size
    if not 1 <= size <= 4 or base + 1 > len(table):
        raise Refused("damaged font: %s %s" % (what, "cut short" if 1 <= size <= 4 else "with offset size %d" % size))
    offsets = [int.from_bytes(table[start + n * size:start + (n + 1) * size], "big") for n in range(count + 1)]
    if offsets[0] != 1 or any(b < a for a, b in zip(offsets, offsets[1:])) or base + offsets[-1] > len(table):
        raise Refused("damaged font: %s whose offsets are out of order or run past its table" % what)
    return [table[base + a:base + b] for a, b in zip(offsets, offsets[1:])], base + offsets[-1]


def cff_strings(table):
    """The text a CFF table holds: its Name INDEX (the font names) and its String INDEX, where the Top DICT's
    Notice, Copyright, FullName, FamilyName and Weight point, with the glyph names and every other custom string.
    The charstrings and subroutines are glyph code, not text, and are not read. A CFF table that does not parse
    is refused as damaged."""
    major, _, size, offsize = font_fields(table, 0, ">4B", "the CFF header")
    if major != 1 or size < 4 or not 1 <= offsize <= 4:
        raise Refused("damaged font: a CFF table whose header is not CFF 1 (version %d, size %d, offset size %d)"
                      % (major, size, offsize))
    names, at = cff_index(table, size, "the CFF Name INDEX")
    tops, at = cff_index(table, at, "the CFF Top DICT INDEX")
    if not names or len(tops) != len(names):
        raise Refused("damaged font: a CFF table with %d names and %d Top DICTs" % (len(names), len(tops)))
    return names + cff_index(table, at, "the CFF String INDEX")[0]


def meta_tags(table):
    _, _, _, count = font_fields(table, 0, ">IIII", "the meta table")
    tags = set()
    for n in range(count):
        tag, offset, length = font_fields(table, 16 + 12 * n, ">4sII", "the meta table")
        if offset + length > len(table):
            raise Refused("damaged font: a meta table entry runs past its table")
        tags.add(tag.decode("latin-1"))
    return tags


def version_kept(platform, encoding, raw):
    """The bytes of a version record a clear keeps: "Version" and its number, as the record writes them."""
    text, width = name_text(platform, encoding, raw)
    found = FONT_VERSION.match(text)
    if not found:
        raise Refused("a version record (name 5) with no leading version number, %s: produce it again from the "
                      "upstream file" % font_quote(text))
    return raw[:found.end() * width]


def font_review(font):
    """What a font names, as (named, refused, cuts, dropped): every finding in order, the ones a clear refuses, the
    version records a clear cuts as {record number: the bytes kept}, and the tables a clear drops."""
    traces = house_traces()
    named, refused, cuts, dropped = [], [], {}, set()

    def refuse(item):
        named.append(item)
        refused.append(item)
    for table in font.tables:
        tag, label = table.tag, "table " + table.tag.strip()
        if tag in FONT_DROP:
            named.append(label)
            dropped.add(tag)
        elif tag in FONT_IMAGES:
            refuse(label + " (an image table)")
        elif tag not in FONT_TABLES:
            refuse(label + " (outside the OpenType set)")
        elif tag == "meta":
            other = sorted(meta_tags(table.plain) - FONT_META_PLAIN)
            if other:
                named.append("%s (%s)" % (label, ", ".join(other)))
                dropped.add(tag)
        elif tag == "CFF ":  # a CFF2 table has no Name or String INDEX and holds no text, so it is not scanned
            found = []
            for raw in cff_strings(table.plain):
                found += [what for what in font_hits(raw.decode("latin-1"), traces, False)[0] if what not in found]
            if found:
                refuse("%s holds %s" % (label, ", ".join(found)))
    name = font.table("name")
    for number, (platform, encoding, language, name_id, raw) in enumerate(name_records(name.plain)[1] if name else []):
        text = name_text(platform, encoding, raw)[0]
        where = "name %d [%d/%d/0x%X]" % (name_id, platform, encoding, language)
        if name_id == FONT_VERSION_ID:
            kept = version_kept(platform, encoding, raw)
            if kept != raw:
                named.append("%s %s" % (where, font_quote(text)))
                cuts[number] = kept
            continue
        found, at = font_hits(text, traces, name_id not in FONT_CREDITS)
        if found:
            refuse("%s %s holds %s" % (where, font_quote(text, at), ", ".join(found)))
    if font.meta is not None:
        found, _ = font_hits(font.meta.decode("utf-8", "replace"), traces, False)
        named.append("metadata block" + (" holding %s" % ", ".join(found) if found else ""))
    if font.private is not None:
        named.append("private block")
    return named, refused, cuts, dropped


def sfnt_build(flavor, tables):
    """An sfnt from (tag, bytes) pairs laid out in the order given, its directory sorted by tag, every checksum
    and head's checksumAdjustment computed over the bytes written."""
    count = len(tables)
    if not count:
        raise Refused("a font with no tables, not read")
    power = 1 << (count.bit_length() - 1)
    header = struct.pack(">IHHHH", flavor, count, power * 16, count.bit_length() - 1, count * 16 - power * 16)
    body, placed = bytearray(), {}
    for tag, raw in tables:
        if tag == "head":
            raw = raw[:8] + bytes(4) + raw[12:]
        placed[tag] = (12 + 16 * count + len(body), raw)
        body += raw + bytes(-len(raw) % 4)
    directory = b"".join(struct.pack(">4sIII", tag.encode("latin-1"), font_checksum(raw), at, len(raw))
                         for tag, (at, raw) in sorted(placed.items()))
    out = bytearray(header + directory + body)
    if "head" in placed:
        at = placed["head"][0]
        out[at + 8:at + 12] = struct.pack(">I", (0xB1B0AFBA - font_checksum(out)) & 0xFFFFFFFF)
    return bytes(out)


def sfnt_write(font, kept, name):
    return sfnt_build(font.flavor, [(t.tag, name if t.tag == "name" and name is not None else t.plain)
                                    for t in sorted(kept, key=lambda t: t.fields["offset"])])


def woff_head(flavor, plains):
    """head with the checksumAdjustment of the sfnt a WOFF decodes to, its tables laid out in tag order."""
    if "head" not in plains:
        return None
    return sfnt_read(sfnt_build(flavor, sorted(plains.items()))).table("head").plain


def woff_write(font, kept, name):
    plains = {t.tag: name if t.tag == "name" and name is not None else t.plain for t in kept}
    head = woff_head(font.flavor, plains)
    if head is not None:
        plains["head"] = head
    start = 44 + 20 * len(kept)
    body, directory = bytearray(), []
    for table in sorted(kept, key=lambda t: t.fields["offset"]):
        plain = plains[table.tag]
        stored = table.stored  # the kept tables' compressed bytes, as they were
        if plain != table.plain:
            packed = zlib.compress(plain, 9)
            stored = packed if len(packed) < len(plain) else plain
        directory.append(struct.pack(">4sIIII", table.tag.encode("latin-1"), start + len(body), len(stored), len(plain),
                                     table_checksum(table.tag, plain)))
        body += stored + bytes(-len(stored) % 4)
    total = 12 + 16 * len(kept) + sum(font_round(len(p)) for p in plains.values())
    header = struct.pack(WOFF_HEADER, b"wOFF", font.flavor, start + len(body), len(kept), 0, total,
                         *font.header["version"], 0, 0, 0, 0, 0)
    return header + b"".join(sorted(directory)) + bytes(body)


def woff2_write(font, kept, name):
    directory, stream, sizes = bytearray(), [], []
    for table in kept:
        fields, raw, orig = table.fields, table.stored, table.fields["origLength"]
        if table.tag == "name" and name is not None:
            raw, orig = name, len(name)
        directory.append(fields["transform"] << 6 | fields["index"])
        if fields["index"] == 63:
            directory += table.tag.encode("latin-1")
        directory += woff2_encode(orig)
        if fields["transformLength"] is not None:
            directory += woff2_encode(fields["transformLength"])
        stream.append(raw)
        sizes.append(orig)
    packed = node_brotli(b"".join(stream), "pack")
    start = 48 + len(directory)
    length = font_round(start + len(packed))
    total = 12 + 16 * len(kept) + sum(font_round(size) for size in sizes)
    # head.checksumAdjustment stays as it was: the reference decoder rebuilds glyf and loca and recomputes it
    header = struct.pack(WOFF2_HEADER, b"wOF2", font.flavor, length, len(kept), 0, total, len(packed),
                         *font.header["version"], 0, 0, 0, 0, 0)
    return header + bytes(directory) + packed + bytes(length - start - len(packed))


def font_clean(data, ext):
    font = font_read(data, ext)
    _, refused, cuts, dropped = font_review(font)
    if refused:
        raise Refused("%s: a clear cuts only the version records and drops only tool tables, so produce it again "
                      "from the upstream file" % "; ".join(refused))
    head = font.table("head")
    if head is not None and len(head.plain) < 54:
        raise Refused("damaged font: a head table shorter than 54 bytes")
    name = None
    if cuts:
        form, records, tags = name_records(font.table("name").plain)
        name = name_table(form, [r[:4] + (cuts.get(n, r[4]),) for n, r in enumerate(records)], tags)
    kept = [t for t in font.tables if t.tag not in dropped]
    return {"sfnt": sfnt_write, "woff": woff_write, "woff2": woff2_write}[font.container](font, kept, name)


def proof_name(old, new, cuts):
    old_form, old_records, old_tags = name_records(old.plain)
    try:
        form, records, tags = name_records(new.plain)
    except Refused as e:
        raise ProofRefused("name", "unreadable", str(e))
    if form != old_form:
        raise ProofRefused("name", "format")
    if len(records) != len(old_records):
        raise ProofRefused("name", "count")
    for number, (before, after) in enumerate(zip(old_records, records)):
        if before[:4] != after[:4] or after[4] != cuts.get(number, before[4]):
            raise ProofRefused("name", "record", "%d, name %d [%d/%d/0x%X]" % ((number, before[3]) + before[:3]))
    if tags != old_tags:
        raise ProofRefused("name", "langTag")


def proof_table(container, old, new, cuts):
    """The container's fields and the bytes of one kept table, against the original's."""
    tag = new.tag
    fields = {"sfnt": ("length",), "woff": ("compLength", "origLength"),
              "woff2": ("index", "transform", "origLength", "transformLength")}[container]
    for field in fields:
        if (tag == "name" and field in ("length", "compLength", "origLength")) \
                or (tag == "head" and container == "woff" and field == "compLength"):
            continue  # the cut name changes its lengths; a WOFF's head is compressed again
        if old.fields[field] != new.fields[field]:
            raise ProofRefused(tag, "flags" if field == "index" else field)
    if tag == "name":
        proof_name(old, new, cuts)
    elif tag == "head" and container != "woff2":
        if len(old.plain) != len(new.plain) or old.plain[:8] + old.plain[12:] != new.plain[:8] + new.plain[12:]:
            raise ProofRefused(tag, "bytes")
    elif (old.stored != new.stored) if container == "woff2" else (old.plain != new.plain):
        raise ProofRefused(tag, "bytes")


def proof_layout(tables, start, length_field, data):
    """Each table starts where the one before ends, on a four byte boundary, with zero padding, and the file ends
    after the last one."""
    at = start
    for table in sorted(tables, key=lambda t: t.fields["offset"]):
        if table.fields["offset"] != at:
            raise ProofRefused(table.tag, "offset")
        end = at + table.fields[length_field]
        if data[end:font_round(end)].strip(b"\x00"):
            raise ProofRefused(table.tag, "padding")
        at = font_round(end)
    if len(data) != at:
        raise ProofRefused("header", "length")


def proof_header(font, new, data):
    """The copy's header, directory and checksums, computed again from the bytes it holds."""
    count = len(new.tables)
    if count != len(font.tables) - len({t.tag for t in font.tables} - {t.tag for t in new.tables}):
        raise ProofRefused("header", "numTables")
    if new.container == "sfnt":
        power = 1 << (count.bit_length() - 1)
        if new.header["search"] != (power * 16, count.bit_length() - 1, count * 16 - power * 16):
            raise ProofRefused("header", "searchRange")
        for table in new.tables:
            if table.fields["checksum"] != table_checksum(table.tag, table.plain):
                raise ProofRefused(table.tag, "checksum")
        proof_layout(new.tables, 12 + 16 * count, "length", data)
        head = new.table("head")
        if head is not None:
            at = head.fields["offset"]
            zeroed = data[:at + 8] + bytes(4) + data[at + 12:]
            if struct.unpack(">I", head.plain[8:12])[0] != (0xB1B0AFBA - font_checksum(zeroed)) & 0xFFFFFFFF:
                raise ProofRefused("head", "checksumAdjustment")
        return
    if new.header["version"] != font.header["version"]:
        raise ProofRefused("header", "version")
    if new.header["blocks"][:3] != (0, 0, 0):
        raise ProofRefused("header", "metaOffset")
    if new.header["blocks"][3:] != (0, 0):
        raise ProofRefused("header", "privOffset")
    if new.header["totalSfntSize"] != 12 + 16 * count + sum(font_round(t.fields["origLength"]) for t in new.tables):
        raise ProofRefused("header", "totalSfntSize")
    if new.container == "woff":
        if [t.tag for t in new.tables] != sorted(t.tag for t in new.tables):
            raise ProofRefused("header", "directoryOrder")
        for table in new.tables:
            if table.fields["origChecksum"] != table_checksum(table.tag, table.plain):
                raise ProofRefused(table.tag, "origChecksum")
        proof_layout(new.tables, 44 + 20 * count, "compLength", data)
        head = new.table("head")
        if head is not None and head.plain != woff_head(new.flavor, {t.tag: t.plain for t in new.tables}):
            raise ProofRefused("head", "checksumAdjustment")
        return
    end = new.header["start"] + new.header["totalCompressedSize"]
    if len(data) % 4 or len(data) != font_round(end) or data[end:].strip(b"\x00"):
        raise ProofRefused("header", "totalCompressedSize")


def font_proof(original, copy, ext):
    """Raise ProofRefused unless copy is original with only its version records cut and its dropped tables and
    blocks left out: every other table byte for byte, its container fields equal, head's other bytes equal, and
    the copy's header, directory and checksums right for the bytes it holds. An original it cannot read is
    Refused."""
    font = font_read(original, ext)
    _, _, cuts, dropped = font_review(font)
    try:
        new = font_read(copy, ext)
    except Refused as e:
        raise ProofRefused("file", "unreadable", str(e))
    if new.flavor != font.flavor:
        raise ProofRefused("header", "flavor")
    want = [t.tag for t in font.tables if t.tag not in dropped]
    got = [t.tag for t in new.tables]
    for tag in want:
        if tag not in got:
            raise ProofRefused(tag, "missing")
    for tag in got:
        if tag not in want:
            raise ProofRefused(tag, "extra")
    if font.container == "woff2" and got != want:  # a WOFF2 stream holds its tables in directory order
        raise ProofRefused(next(g for g, w in zip(got, want) if g != w), "order")
    old = {t.tag: t for t in font.tables}
    for table in new.tables:
        proof_table(font.container, old[table.tag], table, cuts)
    proof_header(font, new, copy)


def font_write(path, data):
    """The one writer a font clear uses (a test replaces it to show the proof refuses a damaged copy)."""
    with open(path, "wb") as f:
        f.write(data)


def font_check(path):
    with open(path, "rb") as f:
        return font_review(font_read(f.read(), kind(path)))[0]


def font_scrub(path, tmp):
    with open(path, "rb") as f:
        data = f.read()
    font_write(tmp, font_clean(data, kind(path)))
    with open(tmp, "rb") as f:
        copy = f.read()
    try:
        font_proof(data, copy, kind(path))
    except ProofRefused as e:
        raise Refused("the cleared copy failed its proof (%s), so the original is left as it is" % e)


def font_proof_main(paths):
    if len(paths) != 2 or kind(paths[0]) not in FONTS:
        sys.stderr.write("usage: meta-scrub.py --font-proof <original .ttf .otf .woff or .woff2> <its cleared copy>\n")
        return 2
    try:
        with open(paths[0], "rb") as f:
            original = f.read()
        with open(paths[1], "rb") as f:
            copy = f.read()
        font_proof(original, copy, kind(paths[0]))
    except ProofRefused as e:
        print(e)
        return 3
    except Exception as e:  # the original or the copy cannot be opened, or node is missing: no proof either way
        sys.stderr.write("meta-scrub: %s: %s\n" % (paths[0], e))
        return 2
    print("PROOF HOLDS")
    return 0


def bytes_check(names):
    def check(path):
        with open(path, "rb") as f:
            return names(f.read())
    return check


def bytes_scrub(clean):
    def scrub_to(path, tmp):
        with open(path, "rb") as f:
            data = f.read()
        with open(tmp, "wb") as f:
            f.write(clean(data))
    return scrub_to


def program(name):
    """The full path of the program name on PATH, or None. A match that is not an absolute path, or that sits in
    the folder the tool runs from, counts as missing: Windows looks in that folder before PATH (unless
    NoDefaultCurrentDirectoryInExePath is set) and a PATH entry can be ".", so a node.cmd or an ffmpeg.cmd left
    in the folder being shared would run otherwise."""
    found = shutil.which(name)
    if not found or not os.path.isabs(found):
        return None
    here, folder = os.getcwd(), os.path.dirname(found)
    if any(os.path.normcase(form(here)) == os.path.normcase(form(folder)) for form in (os.path.normpath,
                                                                                       os.path.realpath)):
        return None
    return found


def tool(name):
    found = program(name)
    if not found:
        raise Refused("needs %s on PATH" % name)
    return found


def video_probe(path):
    out = subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries",
                          "format_tags:stream=index,codec_name,id:stream_disposition=attached_pic:stream_tags", "-of", "json", path],
                         capture_output=True, encoding="utf-8", errors="replace", check=True).stdout
    return json.loads(out)


def video_notes(path):
    found = set()
    tail = b""
    with open(path, "rb") as f:
        while True:
            block = f.read(8 << 20)
            if not block:
                break
            window = tail + block
            found.update(name for name, note in VIDEO_NOTES.items() if note.search(window))
            tail = block[-32:]
    return sorted(found)


# the rule of the version before the walk, kept word for word: nothing it stops may ever pass
def video_check_live(path):
    matroska = os.path.splitext(path)[1].lower() in (".webm", ".mkv")
    if (segment_cut if matroska else movie_cut)(path):
        raise Refused("cut short: its media ends before the file says it does; get the whole file again")
    probe = video_probe_once(path)
    # an empty tag names nothing, and a bare "Lavf" is the muxing app Matroska must write, which ffmpeg
    # leaves without its version under bitexact; a versioned one is still named, here and by the notes
    found = ["format " + k for k, v in (probe.get("format", {}).get("tags") or {}).items()
             if k not in VIDEO_PLAIN_FORMAT_TAGS and v != "" and not (matroska and v == "Lavf")]
    for stream in probe.get("streams", []):
        for k, v in (stream.get("tags") or {}).items():
            # Matroska and WebM carry a DURATION tag on every stream, a time and nothing else; alpha_mode 1 is
            # the flag a VP9 stream with an alpha track needs, or a browser plays it opaque, and names nothing (a remux
            # that sets it writes the AlphaMode element and also a SimpleTag that reads back as ALPHA_MODE)
            if (k == "language" or v == "" or (matroska and k == "DURATION")
                    or (matroska and k.lower() == "alpha_mode" and v == "1")
                    or (k == "handler_name" and v in VIDEO_PLAIN_HANDLERS)):
                continue
            found.append("stream %s %s" % (stream.get("index"), k))
    return found + ["note " + n for n in video_notes_once(path) if not any(n in f for f in found)]


READ = {}


def once(read):
    """read(path), kept in READ for the time of one check."""
    def again(path):
        if (read, path) not in READ:
            READ[read, path] = read(path)
        return READ[read, path]
    return again


video_probe_once, video_notes_once = once(video_probe), once(video_notes)
ONLY_VENDOR = re.compile(r"stream \d+ vendor_id")


def video_check(path):
    """Clean only when the rule of before and the walk both say so. One red of the first is lifted: a vendor_id of a
    .mov, when it is all the first names and the walk, which reads every byte of every sample entry, names nothing."""
    READ.clear()  # both read the whole file for its notes: once is enough within one check, never beyond it
    try:
        first, second = video_check_live(path), video_check_walk(path)
    finally:
        READ.clear()
    if (first and not second and os.path.splitext(path)[1].lower() == ".mov"
            and all(ONLY_VENDOR.fullmatch(label) for label in first)):
        return []
    return list(dict.fromkeys(second + first))


def video_check_walk(path):
    """What a video names: the tags ffprobe shows, what its boxes or elements hold beside them, and the notes."""
    matroska = os.path.splitext(path)[1].lower() in (".webm", ".mkv")
    if (segment_cut if matroska else movie_cut)(path):
        raise Refused("cut short: its media ends before the file says it does; get the whole file again")
    probe = video_probe_once(path)
    # an empty tag names nothing, and a bare "Lavf" is the muxing app Matroska must write, which ffmpeg
    # leaves without its version under bitexact; a versioned one is still named, here and by the notes
    found = ["format " + k for k, v in (probe.get("format", {}).get("tags") or {}).items()
             if k not in VIDEO_PLAIN_FORMAT_TAGS and v != "" and not (matroska and v == "Lavf")]
    for stream in probe.get("streams", []):
        for k, v in (stream.get("tags") or {}).items():
            # Matroska and WebM carry a DURATION tag on every stream, a time and nothing else; alpha_mode 1 is
            # the flag a VP9 stream with an alpha track needs, or a browser plays it opaque, and names nothing (a remux
            # that sets it writes the AlphaMode element and also a SimpleTag that reads back as ALPHA_MODE)
            # a vendor_id of an MP4 or MOV is read from every sample entry by container(), where ffprobe shows the last
            if ((k == "language" and (not matroska or LANGUAGE.fullmatch(v))) or v == "" or (matroska and k == "DURATION")
                    or (not matroska and k == "vendor_id") or (matroska and k == "mimetype" and v.startswith("image/"))
                    or (matroska and k == "filename" and v in MKV_COVERS)
                    or (matroska and k.lower() == "alpha_mode" and v == "1")
                    or (k == "handler_name" and v in VIDEO_PLAIN_HANDLERS)):
                continue
            found.append("stream %s %s" % (stream.get("index"), k))
    found = list(dict.fromkeys(found + [label for label, _ in container(path).found]))
    return found + ["note " + n for n in video_notes_once(path) if not any(n in f for f in found)]


def movie_boxes(f, at, end):
    """(type, start of its body, its end) of each MP4 or MOV box from at to end, headers read only. The end of the
    last can lie past end; a header that does not fit or a size no box has ends the walk."""
    while at + 8 <= end:
        f.seek(at)
        head = f.read(16)
        size, body = int.from_bytes(head[:4], "big"), at + 8
        if size == 0:  # a box that runs to the end of the file
            size = end - at
        elif size == 1:
            size, body = int.from_bytes(head[8:], "big"), at + 16
        if size < body - at:
            return
        yield head[4:8], body, at + size
        at += size


def index_last(path):
    """True when the index (moov) of an MP4 or MOV stands after its media (mdat), never for another kind. A box that
    does not fit ends the walk: this is a note, no reason to refuse."""
    media = False
    with open(path, "rb") as f:
        for box, _, _ in movie_boxes(f, 0, os.path.getsize(path)):
            if box == b"moov":
                return media
            media = media or box == b"mdat"
    return False


def track_tables(f, at, end):
    """The bodies of the tables that say where the media of a track lies, by type, without version and flags."""
    found = {}
    for box, body, stop in movie_boxes(f, at, end):
        if box in (b"mdia", b"minf", b"dinf", b"stbl"):
            found.update(track_tables(f, body, min(stop, end)))
        elif box in (b"dref", b"stsc", b"stsz", b"stco", b"co64"):
            f.seek(body + 4)
            found[box] = f.read(max(0, min(stop, end) - body - 4))
    return found


def numbers(table, skip, width=4, row=1):
    """The big-endian numbers a table holds after its first skip bytes, the last four of which count its rows."""
    count = min(int.from_bytes(table[skip - 4:skip], "big") * row, max(0, len(table) - skip) // width)
    return struct.unpack(">%d%s" % (count, "Q" if width == 8 else "I"), table[skip:skip + count * width])


def track_end(tables):
    """Where the last chunk of a track ends in this file, or 0 for a track with none here: it is empty, its media
    is in fragments, or it is kept in another file (a QuickTime reference). When the samples share one size only
    their first byte counts, since old QuickTime sound writes a size there that is not in bytes."""
    links = tables.get(b"dref", b"")
    at = 4
    while at + 12 <= len(links):
        if not links[at + 11] & 1:
            return 0
        at += max(12, int.from_bytes(links[at:at + 4], "big"))
    chunks = numbers(tables.get(b"co64", b""), 4, 8) or numbers(tables.get(b"stco", b""), 4)
    if not chunks:
        return 0
    last = max(range(len(chunks)), key=chunks.__getitem__)
    sizes = tables.get(b"stsz", b"")
    if any(sizes[:4]) or not sizes:
        return chunks[last] + 1
    # a run of chunks: its first one, counted from 1, the samples in each, and a number of no use here
    runs, first, count = numbers(tables.get(b"stsc", b""), 4, row=3), 0, 0
    starts = [start - 1 for start in runs[0::3]]
    for start, stop, samples in zip(starts, starts[1:] + [len(chunks)], runs[1::3]):
        first += (min(stop, last) - start) * samples
        if last < stop:
            count = samples
            break
    return chunks[last] + sum(numbers(sizes, 8)[first:first + count])


def movie_cut(path):
    """True for an MP4 or MOV whose media or index ends before its boxes or its index say. Bytes after the media
    that are no box say nothing, and a file with no index at all is left to ffprobe, which cannot open it."""
    end, fragment = os.path.getsize(path), False
    with open(path, "rb") as f:
        for box, body, stop in movie_boxes(f, 0, end):
            if box in (b"moov", b"mdat") and stop > end:
                return True
            if box == b"moov":
                for part, start, close in movie_boxes(f, body, stop):
                    if part == b"trak" and track_end(track_tables(f, start, min(close, stop))) > end:
                        return True
            # each fragment is its own index (moof) and then its media, so a file never ends on a moof
            fragment = box == b"moof" or (fragment and box != b"mdat")
    return fragment


def segment_cut(path):
    """True for a WebM or MKV whose segment, which holds all its media, says it ends past the end of the file."""
    at, end = 0, os.path.getsize(path)
    with open(path, "rb") as f:
        while at < end:
            f.seek(at)
            head = f.read(16)
            name = 9 - head[0].bit_length()  # the zero bits in front of the first 1 say how long each field is
            size = 9 - head[name].bit_length() if name < len(head) else 9
            if name > 4 or size > 8 or len(head) < name + size:
                return False
            length = int.from_bytes(head[name:name + size], "big") & ((1 << 7 * size) - 1)
            if length == (1 << 7 * size) - 1:  # all ones: a length the writer never knew
                return False
            at += name + size + length
            if head[:name] == b"\x18\x53\x80\x67" and at > end:
                return True
    return False


# ---- the containers read whole: every box of an MP4 or MOV and every element of a WebM or MKV. ffprobe shows the
# tags it knows and passes over the rest in silence, so what it does not show is read here from the bytes. A field that
# names something is named; a box, an element or a value outside these lists is named too, as not understood.
MOVIE_BRANDS = {b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"iso7", b"iso8", b"iso9", b"mp41", b"mp42", b"mp71",
                b"avc1", b"hvc1", b"hev1", b"av01", b"qt  ", b"M4V ", b"M4A ", b"M4VH", b"M4VP", b"M4B ", b"dash", b"msdh", b"msix",
                b"cmfc", b"cmff", b"cmfs", b"cmf2", b"3gp4", b"3gp5", b"3gp6", b"3g2a", b"dby1", b"f4v ", b"\0\0\0\0"}
MOVIE_FIRST = {b"ftyp", b"styp", b"moov", b"mdat", b"moof", b"sidx", b"uuid", b"free", b"skip", b"wide", b"pnot"}
MOVIE_PADDING = {b"free", b"skip", b"wide"}
MOVIE_UUIDS = {bytes.fromhex("be7acfcb97a942e89c71999491e3afac"): "XMP", bytes.fromhex("d8fec3d61b0e483c92975828877ec481"):
               "content credentials", bytes.fromhex("0537cdab9d0c4431a72afa561f2a113e"): "EXIF"}
MOVIE_CREDENTIALS = {b"jumb", b"c2pa", b"c2sh"}
# boxes of numbers only: the lengths a body has (one for each version of the box)
MOVIE_NUMBERS = {b"vmhd": 12, b"smhd": 8, b"gmin": 16, b"nmhd": 4, b"sthd": 4, b"hmhd": 20, b"mehd": (8, 12), b"trex": 24,
                 b"tfdt": (8, 12), b"mfhd": 8, b"mfro": 8, b"cslg": (24, 44), b"clef": 12, b"prof": 12, b"enof": 12, b"load": 16,
                 b"pasp": 8, b"clap": 32, b"fiel": 2, b"btrt": 12, b"gama": 4, b"mdcv": 24, b"clli": 4, b"SmDm": 28, b"CoLL": 8,
                 b"dvcC": 24, b"dvvC": 24, b"dvwC": 24, b"st3d": 5, b"chrm": 1, b"enda": 2, b"srat": 8, b"dac3": 3, b"pcmC": 6}
# tables: a version, a count of rows, and rows of this many bytes
MOVIE_ROWS = {b"stts": 8, b"ctts": 8, b"stsc": 12, b"stco": 4, b"co64": 8, b"stss": 4, b"stps": 4}
MOVIE_GROUPS = {b"roll", b"prol", b"rap ", b"tele", b"tsas", b"sync"}
MOVIE_LINKS = {b"tmcd", b"cdsc", b"subt", b"fall", b"folw", b"forc", b"sync", b"auxl", b"vdep", b"ssrc"}  # tref kinds, chap apart
MOVIE_HANDLERS = {b"vide", b"auxv", b"soun", b"tmcd", b"text", b"sbtl", b"subt", b"url ", b"alis", b"mdir", b"meta"}
MOVIE_PLAIN_HANDLERS = VIDEO_PLAIN_HANDLERS | {"DataHandler"}
MOVIE_FONTS = {b"", b"Serif", b"Sans-Serif", b"Monospace", b"Arial", b"Helvetica", b"Courier", b"Lucida Grande"}
MOVIE_ROLES = {b"main", b"alternate", b"commentary", b"dub", b"caption", b"subtitle", b"description", b"emergency", b"forced-subtitle"}
SAMPLE_BOXES = {b"avcC", b"hvcC", b"av1C", b"vpcC", b"esds", b"colr", b"glbl", b"auxi", b"ACLR", b"APRG", b"ARES", b"wave", b"frma", b"alac", b"dec3",
                b"dOps", b"dfLa", b"chan", b"chnl", b"damr", b"d263", b"mp4a", b"ftab"} | {
                b"pasp", b"clap", b"fiel", b"btrt", b"gama", b"mdcv", b"clli", b"SmDm", b"CoLL", b"dvcC", b"dvvC", b"dvwC", b"st3d", b"chrm",
                b"enda", b"srat", b"dac3", b"pcmC"}
WORDS = re.compile(rb"[A-Za-z][A-Za-z0-9 ._:/\\@-]{5,}")  # what reads as a word in a block of settings that holds none
COVER_KINDS = {".jpg": (jpeg_names, jpeg_clean), ".png": (png_names, png_clean)}
REFUSE = "refuse"  # a finding neither a stream copy nor a blank can take away without touching picture or sound


def noted(data):
    """True for settings that hold one of VIDEO_NOTES, which the check names by that note, with its remedy."""
    return any(note.search(data) for note in VIDEO_NOTES.values())


def cover_kind(data):
    return ".jpg" if data[:3] == b"\xff\xd8\xff" else ".png" if data[:8] == PNG_SIGNATURE else None


def avc_settings(data):
    """What an avcC holds beside its parameter sets, or None."""
    if len(data) < 7 or data[0] != 1:
        return "of an unknown form"
    at, left = 6, data[5] & 31
    for nal in (7, 8):
        for _ in range(left):
            size = int.from_bytes(data[at:at + 2], "big")
            if data[at + 2:at + 3] and data[at + 2] & 31 != nal:
                return "with a unit that is no parameter set"
            at += 2 + size
        if nal == 7:
            left, at = (data[at] if at < len(data) else 0), at + 1
    if data[1] not in (66, 77, 88) and len(data) >= at + 4:
        left, at = data[at + 3], at + 4
        for _ in range(left):
            at += 2 + int.from_bytes(data[at:at + 2], "big")
    return "cut short" if at > len(data) else "with bytes behind its sets" if data[at:].strip(b"\0") else None


def hevc_settings(data):
    if len(data) < 23 or data[0] != 1:
        return "of an unknown form"
    at = 23
    for _ in range(data[22]):
        nal, count = data[at] & 63 if at < len(data) else 0, int.from_bytes(data[at + 1:at + 3], "big")
        at += 3
        for _ in range(count):
            if at > len(data):
                return "cut short"
            size = int.from_bytes(data[at:at + 2], "big")
            # 39 and 40 are SEI units: light levels are numbers, but payloads 4 and 5 are free for any program's words
            if nal not in (32, 33, 34) and not (nal in (39, 40) and sei_numbers(data[at + 4:at + 2 + size])):
                return "with a note"
            at += 2 + size
    return "cut short" if at > len(data) else "with bytes behind its sets" if data[at:].strip(b"\0") else None


def flac_settings(data):
    at = 0
    while at + 4 <= len(data):
        block, size = data[at] & 127, int.from_bytes(data[at + 1:at + 4], "big")
        if block and not (block == 1 and not data[at + 4:at + 4 + size].strip(b"\0")):
            return "with a comment block"
        at += 4 + size
    return None


def word_settings(data):
    return "with words in it" if WORDS.search(data) else None


def descriptor_settings(data):
    """The MPEG-4 descriptors of an esds or iods: numbers, and one block of codec settings with no words."""
    at = 0
    while at < len(data):
        tag, size, at = data[at], 0, at + 1
        while at < len(data):
            size, more, at = size << 7 | data[at] & 127, data[at] & 128, at + 1
            if not more:
                break
        body = data[at:at + size]
        if tag == 0 and not data[at - 2:].strip(b"\0"):
            return None
        if tag in (3, 4) and len(body) >= 3:
            skip = 13
            if tag == 3:
                if body[2] & 0x40:
                    return "with an address"
                skip = 3 + (2 if body[2] & 0x80 else 0) + (2 if body[2] & 0x20 else 0)
            why = descriptor_settings(body[skip:])
            if why:
                return why
        elif tag == 5:
            if word_settings(body):
                return "with words in it"
        elif not (tag == 6 and body == b"\x02" or tag == 0x10 and size == 7 and not body[1] & 0x20 or tag == 0x0E and size == 4):
            return "with a part that is not understood"
        at += size
    return None


# ---- the net under the walk. The walk claims what it recognises for what it is: the head of a box or an element, a
# table of numbers proved by its own form, a parameter set read to its last bit, the media the index points to. Every
# other byte of the file is searched for words, so a field that nobody thought of is red when it holds one.
# A word is four letters in a row or more, accents included, in ASCII, UTF-8 or UTF-16 of either order. The length
# byte of a Pascal string stands before its letters and hides nothing.
TEXT = re.compile(rb"(?:[A-Za-z]|[\xc3-\xca\xce-\xd3][\x80-\xbf]){4,}|(?:\0[A-Za-z\xc0-\xff]){4,}|(?:[A-Za-z\xc0-\xff]\0){4,}")
WIDE = re.compile(rb"(?:\0[A-Za-z\xc0-\xff]){4,}|(?:[A-Za-z\xc0-\xff]\0){4,}")
LONG = re.compile(rb"(?:[A-Za-z]|[\xc3-\xca\xce-\xd3][\x80-\xbf]){6,}")
# the words a format itself writes, matched whole, each group with where it comes from
KNOWN = {word.encode() for line in (
    "vide soun auxv tmcd text sbtl subt mdir meta alis mhlr dhlr appl",  # ISO 14496-12 and QuickTime, hdlr and dref
    "VideoHandler SoundHandler DataHandler",  # ffmpeg, movenc.c, mov_write_hdlr_tag
    "nclx nclc",  # ISO 14496-12 and QuickTime, colr
    "roll prol tele tsas sync",  # ISO 14496-12 and 14496-15, the kind of a sample group
    "ACLR APRG ARES",  # Avid's boxes as ffmpeg writes them for DNxHD, movenc.c, mov_write_avid_tag
    "alac sowt twos lpcm alaw ulaw apcn apch apcs apco fLaC Opus",  # QuickTime codings, frma
    "Serif Sans Monospace Arial Helvetica Courier Lucida Grande",  # MOVIE_FONTS above
    "mpeg mpegB cicp systems auxiliary alpha dash role",  # ISO 23001-8 and 23009-1, the two addresses the walk knows
    "main alternate commentary caption subtitle description emergency forced",  # MOVIE_ROLES above
    "vorbis theora",  # the three heads of a Vorbis or Theora track
    "Lavf webm matroska DURATION ALPHA alpha mode MODE OpusHead",  # ffmpeg, matroskaenc.c; RFC 7845
    "Latn Cyrl Hans Hant Arab Deva Hebr Jpan Kore Thai",  # ISO 15924, the script of a language
    "Script Info ScriptType Styles PlayResX PlayResY WrapStyle ScaledBorderAndShadow YCbCr Matrix None",  # an ASS head
) for word in line.split()}
MKV_CODECS = set(b"""V_VP8 V_VP9 V_AV1 V_MPEG4/ISO/AVC V_MPEGH/ISO/HEVC V_MPEG4/ISO/ASP V_MPEG4/MS/V3 V_MPEG1 V_MPEG2 V_THEORA
V_PRORES V_FFV1 V_MJPEG V_UNCOMPRESSED V_QUICKTIME V_MS/VFW/FOURCC A_OPUS A_VORBIS A_FLAC A_AAC A_AC3 A_EAC3 A_ALAC A_DTS A_TRUEHD
A_MPEG/L1 A_MPEG/L2 A_MPEG/L3 A_PCM/INT/LIT A_PCM/INT/BIG A_PCM/FLOAT/IEEE A_MS/ACM S_TEXT/UTF8 S_TEXT/ASS S_TEXT/SSA S_TEXT/WEBVTT
S_ASS S_SSA S_VOBSUB S_HDMV/PGS S_DVBSUB D_WEBVTT/SUBTITLES D_WEBVTT/CAPTIONS""".split())  # matroska.org, codec mappings

# the code books libvorbis writes, thousands of packed bits: md5 of the setup head, by our own ffmpeg for 44100 and 48000 Hz,
# one and two channels, quality -1 to 10. Any other is searched for words, and four letters fall there by chance
VORBIS_BOOKS = set("""0b6339a19129 1f92705545e0 30a6055bf9d9 32fdefc036f9 34ea921eb050 3a4d949e829c 3cc200b95e85 43a846b20070 4cb14682bee9
53a0106295e8 63ab60885a90 68ff2c13695d 6d8b64269a8e 72a3e1442d08 753243d0f3a0 77b789674241 7eaa15e5ea37 9926d0e6ca94
9dc8a1de0534 aeba6cba241f b2d92460fa62 b5a2845c46c3 b653b09eca6e bc6953ebca4f be4b7be59630 c145175c2db5 c3a0de28397e
cec0a8d18191 d27d1a9ba380 e78c3720f621 fb6b5d944eda fdab46a40134""".split())


def house_words():
    """The login and machine names and the private list, in any case, in one byte a letter or two."""
    found = []
    try:
        found.append(os.getlogin())
    except OSError:
        found.append(os.environ.get("USERNAME", ""))
    found.append(socket.gethostname())
    try:
        with open(os.path.expanduser(FONT_NAMES_FILE), encoding="utf-8-sig") as f:
            found += [line.strip() for line in f]
    except FileNotFoundError:
        pass
    return [re.compile(rb"\0?".join(re.escape(bytes([c])) for c in word.encode()), re.I) for word in found if len(word) >= 3]


HOUSE = house_words()


def words(data, pattern=TEXT):
    """The place of the first word in data that no format writes, as a (start, end), or None."""
    for hit in pattern.finditer(data):
        if hit[0].replace(b"\0", b"") not in KNOWN and re.search(rb"[A-Za-z]", hit[0]):
            return hit.span()
    for trace in HOUSE:
        hit = trace.search(data)
        if hit:
            return hit.span()
    return None


def sei_numbers(data):
    """True when no message of an SEI unit is of a kind that is free for any program's words. Every message is walked."""
    data, at = data.replace(b"\0\0\3", b"\0\0"), 0
    while at < len(data) and data[at:].strip(b"\0") != b"\x80":
        pair = []
        for _ in range(2):  # the kind and the size, each in runs of 255
            value = 0
            while at < len(data) and data[at] == 255:
                value, at = value + 255, at + 1
            if at >= len(data):
                return False
            pair.append(value + data[at])
            at += 1
        if pair[0] not in (0, 1, 6, 129, 136, 137, 144, 147, 148) or at + pair[1] > len(data):
            return False
        at += pair[1]
    return True


class Bits:
    """The fields of a parameter set. A value outside what the standard allows, or a set that does not end where its
    bytes end, is a ValueError: then it is no such set, and its bytes are searched as any others."""

    def __init__(self, data):
        self.bits = "".join(map("{:08b}".format, data.replace(b"\0\0\3", b"\0\0")))
        self.at, self.last = 0, self.bits.rfind("1")  # the last 1 is the stop bit

    def u(self, n=1, top=None):
        if self.at + n > self.last:
            raise ValueError("past its end")
        value, self.at = int(self.bits[self.at:self.at + n], 2), self.at + n
        if top is not None and value > top:
            raise ValueError("out of range")
        return value

    def ue(self, top):
        zeros = 0
        while not self.u():
            zeros += 1
        value = (1 << zeros) - 1 + (self.u(zeros) if zeros else 0)
        if value > top:
            raise ValueError("out of range")
        return value

    def close(self):
        if self.at != self.last or len(self.bits) - self.last > 8:
            raise ValueError("bytes behind its end")

    def scaling(self, count):
        for k in range(count):
            if self.u():
                last = following = 8
                for _ in range(16 if k < 6 else 64):
                    if following:
                        step = self.ue(256)
                        following = (last + (step + 1 >> 1 if step & 1 else -(step >> 1))) % 256
                    last = following or last

    def hrd(self):
        count = self.ue(31) + 1
        self.u(8)
        for _ in range(count):
            self.ue(1 << 28), self.ue(1 << 28), self.u()
        self.u(20)


def avc_sps(b):
    profile = b.u(8)
    b.u(8), b.u(8, 62), b.ue(31)
    if profile not in (66, 77, 88, 100, 110, 122, 244, 44):
        raise ValueError("an unknown profile")
    if profile not in (66, 77, 88):
        chroma = b.ue(3)
        if chroma == 3:
            b.u()
        b.ue(6), b.ue(6), b.u()
        if b.u():
            b.scaling(12 if chroma == 3 else 8)
    b.ue(12)
    order = b.ue(2)
    if order == 0:
        b.ue(12)
    elif order == 1:
        b.u(), b.ue(1 << 17), b.ue(1 << 17)
        for _ in range(b.ue(16)):
            b.ue(1 << 17)
    b.ue(16), b.u(), b.ue(1023), b.ue(1023)
    if not b.u():
        b.u()
    b.u()
    if b.u():
        [b.ue(8192) for _ in range(4)]
    if b.u():
        if b.u() and b.u(8) == 255:
            b.u(32)
        if b.u():
            b.u()
        if b.u():
            b.u(4)
            if b.u():
                b.u(24)
        if b.u():
            b.ue(5), b.ue(5)
        if b.u():
            b.u(32, 1 << 29), b.u(32, 1 << 29), b.u()
        nal = b.u()
        if nal:
            b.hrd()
        other = b.u()
        if other:
            b.hrd()
        if nal or other:
            b.u()
        b.u()
        if b.u():
            b.u(), [b.ue(16) for _ in range(6)]
    b.close()


def avc_pps(b):
    b.ue(255), b.ue(31), b.u(2)
    b.ue(0), b.ue(31), b.ue(31), b.u(3), b.ue(104), b.ue(104), b.ue(24), b.u(3)  # one slice group: no more is written today
    if b.at < b.last:
        eight = b.u()
        if b.u():
            b.scaling(6 + 2 * eight)
        b.ue(24)
    b.close()


def avc_sets(data):
    """(reader, start, end) of each parameter set of an avcC, without the byte that says its kind."""
    at, left = 6, data[5] & 31 if len(data) > 6 else 0
    for reader in (avc_sps, avc_pps):
        for _ in range(left):
            size = int.from_bytes(data[at:at + 2], "big")
            yield reader, at + 3, at + 2 + size
            at += 2 + size
        left, at = data[at] if at < len(data) else 0, at + 1


class Net:
    """What Movie and Matroska share: what was recognised, and the search of all the rest."""

    def claim(self, a, b):
        if b > a:
            self.claims.append((a, b))

    def numbers(self, a, b, tops=True):
        """Claims a table of 32-bit numbers. Four letters in a row always fall on the first byte of one of them and make
        it a thousand million or more, which no count, size or time here is; letters of two bytes are searched for."""
        rows = self.data[a:b]
        if not (tops and re.search(rb"[\x41-\xef]", rows[::4])) and not WIDE.search(rows):
            self.claim(a, b)

    def tiled(self):
        """True when the media the index points to lies one piece behind the other and fills the media boxes."""
        ends = sorted(self.owned)
        inside = all(any(a <= x and y <= b for a, b in self.media) for x, y in (ends[:1] + ends[-1:]))
        return inside and all(x[1] <= y[0] for x, y in zip(ends, ends[1:])) and not any("no track plays" in l for l, _ in self.found)

    def sets(self, box, data, base):
        """Claims each parameter set that reads whole and holds no long word."""
        if box == b"avcC":
            for reader, a, b in avc_sets(data):
                try:
                    reader(Bits(data[a:b]))
                except ValueError:
                    continue
                if not words(data[a:b], LONG) and not WIDE.search(data[a:b]):
                    self.claim(base + a, base + b)

    def search(self, media):
        named = [fix[1:] for _, fix in self.found if isinstance(fix, tuple)]
        at = 0
        for a, b in sorted(self.claims + media + named) + [(len(self.data),) * 2]:
            if a > at:
                hit = words(self.data[at:a])
                if hit:
                    place = at + hit[0]
                    inside = [(y - x, text) for x, y, text in self.places if x <= place < y]
                    text = min(inside)[1] if inside else "the file"
                    self.name("words in " + text, REFUSE if " stsd " in text and not text.endswith(" stsd text")
                              and not noted(self.data[at:a]) else None)
            at = max(at, b)


SETTINGS = {b"avcC": avc_settings, b"hvcC": hevc_settings, b"dfLa": lambda d: flac_settings(d[4:]),
            b"esds": lambda d: descriptor_settings(d[4:])}


class Movie(Net):
    """What the boxes of an MP4, MOV, M4A or M4V name. found holds (label, fix): fix is (what, start, end) for a run of
    bytes that a clear can blank in place, None for what a stream copy leaves behind, REFUSE for the rest."""

    def __init__(self, data):
        self.data, self.found, self.covers, self.drop, self.media, self.owned = data, [], [], set(), [], []
        self.sizes, self.tracks, self.several, self.quicktime = {}, 0, False, data[8:12] == b"qt  "
        self.claims, self.places, self.offsets = [], [], []
        if data[4:8] not in MOVIE_FIRST:
            return self.raw()
        self.walk(0, len(data), "", {b"ftyp": self.brands, b"styp": self.brands, b"mdat": self.mdat, b"moov": self.moov,
                                     b"moof": self.moof, b"mfra": self.mfra, b"sidx": self.sidx})
        self.unused_media()
        self.owned.sort()
        for a, b, row in self.offsets:  # where the chunks lie: proved when they fill the media box, end to end
            if self.tiled() or not re.search(rb"[\x41-\xef]", self.data[a + (4 if row == 8 else 0):b:row]):
                self.numbers(a, b, tops=False)
        # a size that is no size can claim the whole file: only what lies in a media box is media
        self.media.sort()
        media, outside = [], False
        for a, b in self.owned:
            at = bisect.bisect_right(self.media, (a, len(self.data) + 1)) - 1
            x, y = self.media[at] if at >= 0 else (0, 0)
            outside = outside or b > a and not (x <= a and b <= y)
            media.append((a, min(b, y)))
        if outside:
            self.name("an index that points outside the media box", REFUSE)
        self.search([(a, b) for a, b in media if b > a])
        for label, fix in self.found:
            if isinstance(fix, tuple) and any(a < fix[2] and b > fix[1] for a, b in self.owned):
                raise Refused("%s lies over the media of a track; not understood" % label)

    def name(self, label, fix=None):
        self.found.append((label, fix))

    def raw(self):
        """A raw stream under a movie's name has no box to hold words: only its own notes, SEI on H.264 and user data on
        MPEG-1 and 2. Any other file that does not start with a box is not understood."""
        start = 4 if self.data[:4] == b"\0\0\0\1" else 3
        notes = {b"\0\0\0\1": rb"\x00\x00\x01[\x06\x26\x46\x66]", b"\0\0\1\xb3": rb"\x00\x00\x01\xb2"}.get(self.data[:4])
        if self.data[:3] == b"\0\0\1" and self.data[3] & 31 in (7, 9) and not self.data[3] & 128:
            notes = rb"\x00\x00\x01[\x06\x26\x46\x66]"
        if start and self.data[start:start + 2] in (b"\x40\1", b"\x42\1", b"\x44\1", b"\x46\1", b"\x4e\1", b"\x50\1"):
            notes = rb"\x00\x00\x01[\x4e\x4f\x50\x51]"  # HEVC: its SEI units are 39 and 40
        if not notes:
            self.name("a file that is no MP4 or MOV, not understood", REFUSE)
        elif re.search(notes, self.data):
            self.name("a note in a raw stream", REFUSE)

    def used(self, a, b):
        return any(self.data[at:min(at + (1 << 20), b)].strip(b"\0") for at in range(a, b, 1 << 20))

    def blank(self, label, a, b):
        if self.used(a, b):
            self.name(label, ("zero", a, b))

    def number(self, at, size=4):
        return int.from_bytes(self.data[at:at + size], "big")

    def boxes(self, at, end, where):
        while at < end:
            size, box, body = self.number(at), self.data[at + 4:at + 8], at + 8
            if size == 1:
                size, body = self.number(at + 8, 8), at + 16
            elif size == 0 and not where and box.strip(b"\0"):
                size = end - at  # the last box of a file can run to its end
            if end - at < 8 or size < body - at or at + size > end:
                return self.blank("bytes that are no box in " + (where or "the file"), at, end)
            self.claim(at, body)
            self.places.append((at, at + size, (where + " " if where else "") + box.decode("ascii", "backslashreplace")))
            yield box, at, body, at + size
            at += size

    def walk(self, at, end, where, known):
        for box, start, body, stop in self.boxes(at, end, where):
            text = (where + " " if where else "") + box.decode("ascii", "backslashreplace")
            if box in MOVIE_PADDING:
                self.blank("words in a %s box" % box.decode(), body, stop)
            elif box in known and known[box]:
                known[box](body, stop, text)
            elif box == b"udta":
                self.udta(body, stop, text)
            elif box == b"meta":
                self.meta(start, body, stop, text)
            elif box == b"uuid":
                self.name("%s in a uuid box" % MOVIE_UUIDS.get(self.data[body:body + 16], "something not understood"),
                          ("free", start, stop))
            elif box in MOVIE_CREDENTIALS:
                self.name("content credentials in a %s box" % box.decode(), ("free", start, stop))
            elif box in MOVIE_NUMBERS:
                sizes = MOVIE_NUMBERS[box]
                sizes = sizes if isinstance(sizes, tuple) else (sizes,)
                want = sizes[-1] if self.data[body] == 1 else sizes[0]
                if stop - body < want:
                    self.name("%s of an unknown form" % text, REFUSE)
                if box in (b"dvcC", b"dvvC", b"dvwC"):
                    want = 5  # what follows is reserved and zero
                self.blank("bytes behind the numbers of %s" % text, body + want, stop)
            elif box in MOVIE_ROWS:
                rows = min(stop, body + 8 + self.number(body + 4) * MOVIE_ROWS[box])
                if box in (b"stco", b"co64"):
                    self.offsets.append((body + 8, rows, MOVIE_ROWS[box]))
                else:
                    self.numbers(body + 8, rows)
                self.blank("bytes behind the rows of %s" % text, rows, stop)
            elif not (box == b"\0\0\0\0" and body == stop):
                self.name("box %s, not understood" % text, REFUSE if where.startswith("stream") else None)

    def brands(self, body, stop, text):
        for at in [body] + list(range(body + 8, stop, 4)):
            if self.data[at:min(at + 4, stop)] not in MOVIE_BRANDS:
                self.name("a file brand that is not understood")
            else:
                self.claim(at, at + 4)

    def mdat(self, body, stop, text):
        self.media.append((body, stop))

    def moov(self, body, stop, text):
        self.walk(body, stop, "moov", {b"mvhd": self.times, b"trak": self.trak, b"mvex": self.inside({b"trex": self.trex}), b"iods": self.settings})

    def trex(self, body, stop, text):
        self.sizes[self.number(body + 4)] = self.number(body + 16)
        self.blank("bytes behind the numbers of " + text, body + 24, stop)

    def inside(self, known):
        return lambda body, stop, text: self.walk(body, stop, text, known)

    def settings(self, body, stop, text):
        box = text[-4:].encode("latin-1")
        data = self.data[body + 4 * (box == b"iods"):stop]
        why = (descriptor_settings if box == b"iods" else SETTINGS.get(box, word_settings))(data)
        if box == b"glbl" and data.strip(b"\0"):
            why = "of an unknown form"
        if why and not noted(data):
            self.name("%s %s" % (text, why), REFUSE)
        self.sets(box, data, stop - len(data))

    def times(self, body, stop, text):
        box, long = text[-4:], self.data[body] == 1
        at = body + (20 if long else 12)
        self.blank("creation_time in " + text, body + 4, at)
        if not long and box != "tkhd":
            self.numbers(at, at + 4), self.numbers(at + 4, at + 8)
        if box == "mdhd":
            code = at + (12 if long else 8)
            if self.number(code, 2) < 1 << 15 and all(0 < self.number(code, 2) >> n & 31 < 27 for n in (0, 5, 10)):
                self.claim(code, code + 2)  # a language of three letters, five bits each
        if box == "mvhd":
            at += 12 if long else 8
            self.blank("reserved bytes of mvhd", at + 6, at + 16)
            self.blank("reserved bytes of mvhd", at + 52, at + 76)
            at += 80
        elif box == "tkhd":
            self.track, at = self.number(at), at + 4
            self.blank("reserved bytes of tkhd", at, at + 4)
            at += 12 if long else 8
            self.blank("reserved bytes of tkhd", at, at + 8)
            at += 60
        else:
            at += 16 if long else 12
            self.blank("quality of mdhd", at - 2, at)
        self.blank("bytes behind the numbers of " + text, at, stop)

    def trak(self, body, stop, text):
        where, self.kind, self.entry, self.track = "stream %d" % self.tracks, b"", None, 0
        self.tracks += 1
        table = {b"stsd": self.stsd, b"stsz": self.stsz, b"stz2": self.stz2, b"sdtp": self.settings, b"sgpd": self.group, b"sbgp": self.group}
        gmhd = {b"text": self.settings, b"tmcd": self.inside({b"tcmi": self.tcmi})}
        minf = {b"hdlr": self.hdlr, b"dinf": self.inside({b"dref": self.dref}), b"stbl": self.inside(table), b"gmhd": self.inside(gmhd)}
        mdia = {b"mdhd": self.times, b"hdlr": self.hdlr, b"minf": self.inside(minf), b"elng": self.elng}
        self.walk(body, stop, where, {b"tkhd": self.times, b"edts": self.inside({b"elst": self.elst}), b"mdia": self.inside(mdia),
                                      b"tref": self.tref, b"tapt": self.inside({})})
        if self.kind == b"meta":
            self.name(where + " a track of metadata")
            self.drop.add(self.track)
        self.chunks(track_tables(self.data, body, stop))

    def tref(self, body, stop, text):
        for box, _, start, end in self.boxes(body, stop, text):
            if box == b"chap":
                self.name("chapter titles in a track")
                self.drop.update(self.number(at) for at in range(start, end, 4))
            elif box not in MOVIE_LINKS:
                self.name("box %s %s, not understood" % (text, box.decode("ascii", "backslashreplace")), REFUSE)

    def elst(self, body, stop, text):
        self.blank("bytes behind the rows of " + text, body + 8 + self.number(body + 4) * (20 if self.data[body] == 1 else 12), stop)

    def stsz(self, body, stop, text):
        self.numbers(body + 12, body + 12 + (0 if self.number(body + 4) else 4 * self.number(body + 8)))
        self.blank("bytes behind the rows of " + text, body + 12 + (0 if self.number(body + 4) else 4 * self.number(body + 8)), stop)

    def stz2(self, body, stop, text):
        self.blank("bytes behind the rows of " + text, body + 12 + (self.number(body + 8) * self.data[body + 7] + 7) // 8, stop)

    def group(self, body, stop, text):
        if self.data[body + 4:body + 8] not in MOVIE_GROUPS or WORDS.search(self.data[body + 8:stop]):
            self.name("box %s, not understood" % text, REFUSE)

    def elng(self, body, stop, text):
        if not LANGUAGE.fullmatch(self.data[body + 4:stop].rstrip(b"\0").decode("latin-1")):
            self.name("words in the language of " + text, REFUSE)

    def tcmi(self, body, stop, text):
        name = self.data[body + 24:stop].rstrip(b"\0")
        if name not in MOVIE_FONTS and name[1:] not in MOVIE_FONTS:
            self.name("words in the font name of " + text, ("zero", body + 24, stop))

    def hdlr(self, body, stop, text):
        where, kind = " ".join(text.split()[:2]), self.data[body + 8:body + 12]
        if self.data[body + 4:body + 8] not in (b"\0\0\0\0", b"mhlr", b"dhlr"):
            self.name(where + " words in the handler's kind", ("zero", body + 4, body + 8))
        if kind not in MOVIE_HANDLERS:
            self.name(where + " a kind of track that is not understood", REFUSE)
        for at, ok in ((4, self.data[body + 4:body + 8] in (b"mhlr", b"dhlr")), (8, kind in MOVIE_HANDLERS),
                       (12, kind == b"mdir" and self.data[body + 12:body + 16] == b"appl")):
            if ok:  # each code by its own place, since they stand one against the other
                self.claim(body + at, body + at + 4)
        if text.endswith("mdia hdlr"):
            self.kind = kind
        if not (kind == b"mdir" and self.data[body + 12:body + 16] == b"appl"):  # every iTunes cover list says it
            self.blank(where + " handler manufacturer", body + 12, body + 16)
        self.blank(where + " handler flags", body + 16, body + 24)
        said = self.data[body + 24:stop].rstrip(b"\0")
        if not any(said in (n.encode(), bytes([len(n)]) + n.encode()) for n in MOVIE_PLAIN_HANDLERS):
            self.name(where + " handler_name", ("zero", body + 24, stop))

    def dref(self, body, stop, text):
        for box, _, start, end in self.boxes(body + 8, stop, text):
            if not self.data[start + 3] & 1:
                self.name("the media is in another file, which %s names" % text, REFUSE)
            elif box not in (b"url ", b"alis", b"urn "):
                self.name("box %s %s, not understood" % (text, box.decode("ascii", "backslashreplace")), REFUSE)
            else:
                self.blank("a file address in " + text, start + 4, end)

    def stsd(self, body, stop, text):
        where, seen = " ".join(text.split()[:2]), set()
        for box, _, at, end in self.boxes(body + 8, stop, text):
            seen.add(self.data[at - 4:at + 12] + self.data[at + 16:at + 42] + self.data[at + 74:end])
            self.blank(where + " reserved bytes of a sample entry", at, at + 6)
            if self.kind in (b"vide", b"auxv", b"soun"):
                if self.data[at + 12:at + 16].strip(b"\0 "):  # every entry of the track, where ffprobe shows the last one
                    self.name(where + " vendor_id", ("zero", at + 12, at + 16))
                self.blank(where + " revision of a sample entry", at + 10, at + 12)
            if self.kind in (b"vide", b"auxv"):
                if (self.number(at + 8, 2) > 3 or self.number(at + 16) > 1024 or self.number(at + 20) > 1024
                        or max(self.number(at + 28), self.number(at + 32)) > 4800 << 16 or self.data[at + 76:at + 78] == b"\0\0"):
                    self.name(where + " a sample entry that is not understood", REFUSE)
                self.blank(where + " reserved bytes of a sample entry", at + 36, at + 40)
                self.blank(where + " encoder", at + 42, at + 74)  # the compressor name, its length byte included
                child = at + 78
            elif self.kind == b"soun":
                version, child = self.number(at + 8, 2), at + 28
                if version == 1 and (at + 44 >= end or self.data[at + 48:at + 52] in SAMPLE_BOXES):
                    child = at + 44
                elif version == 2:
                    child = at + 64
                self.entry = (version, at, box)
            elif self.kind == b"tmcd":
                child = at + 26
            elif box == b"tx3g":
                child = at + 38
            elif self.kind == b"meta" or box == b"text":  # goes whole when it is a list of chapters
                if self.kind != b"meta" and WORDS.search(self.data[at:end]):
                    self.name(where + " words in a text entry")
                continue
            else:
                self.name(where + " a sample entry that is not understood", REFUSE)
                continue
            self.walk(child, end, text, dict.fromkeys(SAMPLE_BOXES - set(MOVIE_NUMBERS), self.sample_box) if self.kind != b"tmcd" else
                      {b"name": lambda a, b, t: self.name(where + " reel_name", ("free", a - 8, b))})
        self.several = self.several or len(seen) > 1

    def sample_box(self, body, stop, text):
        box, data = text[-4:].encode("latin-1"), self.data[body:stop]
        if box == b"wave":
            return self.walk(body, stop, text, dict.fromkeys(SAMPLE_BOXES - set(MOVIE_NUMBERS), self.sample_box))
        if box == b"colr":
            if data[:4] not in (b"nclx", b"nclc") or len(data) > 11:
                self.name(text + " with a colour profile, which can carry a name", REFUSE)
        elif box == b"auxi":
            if data[4:].rstrip(b"\0") != b"urn:mpeg:mpegB:cicp:systems:auxiliary:alpha":
                self.name(text + ", not understood", REFUSE)
        elif box in (b"ACLR", b"APRG", b"ARES", b"frma"):
            if len(data) != 4 if box == b"frma" else data[:8] != box + b"0001" or WORDS.search(data[8:]):
                self.name(text + ", not understood", REFUSE)
        elif box == b"damr":
            self.blank(" ".join(text.split()[:2]) + " vendor_id", body, body + 4)
            self.blank("bytes behind the numbers of " + text, body + 9, stop)
        elif box == b"ftab":
            at = 2
            for _ in range(int.from_bytes(data[:2], "big")):
                size = data[at + 2] if at + 2 < len(data) else 0
                if data[at + 3:at + 3 + size].rstrip(b"\0") not in MOVIE_FONTS:
                    self.name(text + " with a font name that is not understood", REFUSE)
                at += 3 + size
            self.blank("bytes behind the numbers of " + text, body + at, stop)
        else:
            self.settings(body, stop, text)

    def udta(self, body, stop, text):
        for box, start, inner, end in self.boxes(body, stop, text):
            if box in MOVIE_PADDING:
                self.blank("words in a %s box" % box.decode(), inner, end)
            elif box == b"meta":
                self.meta(start, inner, end, text + " meta")
            elif box == b"kind":
                role = self.data[inner + 4:end].rstrip(b"\0").split(b"\0")
                if len(role) != 2 or role[0] != b"urn:mpeg:dash:role:2011" or role[1] not in MOVIE_ROLES:
                    self.name("words in " + text + " kind", ("free", start, end))
            elif box.strip(b"\0") or inner != end:
                what = {b"XMP_": "XMP", b"chpl": "chapter titles", b"name": "a track name"}.get(box, "tag " + box.decode("ascii", "backslashreplace"))
                self.name("%s in %s" % ("content credentials" if box in MOVIE_CREDENTIALS else what, text), ("free", start, end))

    def meta(self, start, body, stop, text):
        """Only the cover list of iTunes, with a handler, pictures and nothing else, is known; any other goes whole."""
        covers, other, at = [], False, body if self.data[body + 4:body + 8] == b"hdlr" else body + 4
        before = len(self.found)
        for box, _, inner, end in self.boxes(at, stop, text):
            if box == b"hdlr" and self.data[inner + 8:inner + 12] == b"mdir":
                self.hdlr(inner, end, text + " hdlr")
            elif box == b"ilst":
                for item, _, a, b in self.boxes(inner, end, text + " ilst"):
                    if item == b"covr":
                        for _, _, c, d in self.boxes(a, b, text):
                            covers.append(self.data[c + 8:d])
                            self.claim(c + 8, d)  # judged below by the picture's own reader
                    other = other or item != b"covr"
            elif box in MOVIE_PADDING:
                self.blank("words in a %s box" % box.decode(), inner, end)
            else:
                other = True
        if other:
            del self.found[before:]
            self.name("tags in " + text, None if covers else ("free", start, stop))
        for cover in covers:
            kind = cover_kind(cover)
            if not kind:
                self.name("a cover picture of a kind that is not understood", REFUSE)
                continue
            self.covers.append((kind, cover))
            for what in COVER_KINDS[kind][0](cover):
                self.name("cover picture " + what)

    def chunks(self, tables):
        """Where the samples of a track lie, so that bytes of the media box that no track plays are seen."""
        places = numbers(tables.get(b"co64", b""), 4, 8) or numbers(tables.get(b"stco", b""), 4)
        sizes, runs = tables.get(b"stsz", b""), numbers(tables.get(b"stsc", b""), 4, row=3)
        if not places or any(not flag for flag in self.links(tables.get(b"dref", b""))):
            return
        same, each = int.from_bytes(sizes[:4], "big"), numbers(sizes, 8)
        per, row = 1, same
        if same == 1 and self.entry:  # old QuickTime sound counts frames there, not bytes
            version, at, coding = self.entry
            if version == 1 and self.number(at + 28):
                per, row = self.number(at + 28), self.number(at + 36)
            elif version == 2:
                per, row = self.number(at + 60) or 1, self.number(at + 56)
            else:
                # the two telephone codings write 16 there and keep 8 bits a sample
                per, row = 8, self.number(at + 16, 2) * (8 if coding in (b"alaw", b"ulaw") else self.number(at + 18, 2))
        first, starts = 0, [n - 1 for n in runs[0::3]] + [len(places)]
        for k, samples in enumerate(runs[1::3]):
            for chunk in range(starts[k], min(starts[k + 1], len(places))):
                size = -(-samples // per) * row if same else sum(each[first:first + samples])
                first += samples
                self.owned.append((places[chunk], places[chunk] + size))

    @staticmethod
    def links(table):
        at = 4
        while at + 12 <= len(table):
            yield table[at + 11] & 1
            at += max(12, int.from_bytes(table[at:at + 4], "big"))

    def moof(self, body, stop, text):
        self.base = self.next = body - 8
        self.walk(body, stop, "moof", {b"traf": self.traf})

    def traf(self, body, stop, text):
        self.run = self.size = 0
        self.walk(body, stop, text, {b"tfhd": self.tfhd, b"trun": self.trun, b"sgpd": self.group, b"sbgp": self.group, b"sdtp": self.settings})

    def tfhd(self, body, stop, text):
        flags, track, at = self.number(body) & 0xFFFFFF, self.number(body + 4), body + 8
        self.run, self.size = self.base if flags & 0x20000 else self.next, self.sizes.get(track, 0)
        for bit, width in ((1, 8), (2, 4), (8, 4), (16, 4), (32, 4)):
            if flags & bit:
                self.run = self.number(at, 8) if bit == 1 else self.run
                self.size = self.number(at) if bit == 16 else self.size
                at += width
        self.origin = self.run
        self.blank("bytes behind the numbers of " + text, at, stop)

    def trun(self, body, stop, text):
        flags, count, at = self.number(body) & 0xFFFFFF, self.number(body + 4), body + 8
        if flags & 1:
            self.run, at = self.origin + int.from_bytes(self.data[at:at + 4], "big", signed=True), at + 4
        at += 4 if flags & 4 else 0
        fields = [bit for bit in (0x100, 0x200, 0x400, 0x800) if flags & bit]
        end = at + 4 * count * len(fields)
        size = count * self.size
        if flags & 0x200:
            size = sum(struct.unpack(">%dI" % (count * len(fields)), self.data[at:end])[fields.index(0x200)::len(fields)])
        self.owned.append((self.run, self.run + size))
        self.numbers(body, end)
        self.run = self.next = self.run + size
        self.blank("bytes behind the rows of " + text, end, stop)

    def sidx(self, body, stop, text):
        at = body + (28 if self.data[body] == 1 else 20)
        for row in range(at + 4, min(stop, at + 4 + 12 * self.number(at + 2, 2)), 12):
            if self.number(row + 8) & 0x0FFFFFFF < 1 << 16 and self.number(row) & 0x7FFFFFFF < 0x41 << 24:
                self.numbers(row, row + 8)
                self.claim(row + 8, row + 12)
        self.blank("bytes behind the rows of sidx", at + 4 + 12 * self.number(at + 2, 2), stop)

    def mfra(self, body, stop, text):
        def tfra(a, b, where):
            widths = self.number(a + 8)
            row = (16 if self.data[a] == 1 else 8) + sum((widths >> n & 3) + 1 for n in (0, 2, 4))
            self.blank("bytes behind the rows of " + where, a + 16 + row * self.number(a + 12), b)
        self.walk(body, stop, "mfra", {b"tfra": tfra})

    def unused_media(self):
        ranges, k = sorted(self.owned), 0
        for start, stop in sorted(self.media):
            at = start
            for a, b in ranges:
                if a >= stop:
                    break
                if a > at and self.used(at, a):
                    return self.name("bytes in the media box that no track plays")
                at = max(at, b)
            if at < stop and self.used(at, stop):
                return self.name("bytes in the media box that no track plays")


# the elements of a WebM or MKV, by the ones that hold them: "u" a number, "f" a float, a dict what an element holds,
# and any other word a check of its own (Matroska.leaf)
def elements(numbers_, **others):
    found = {int(k, 16): "u" for k in numbers_.split()}
    found.update({int(k[1:], 16): v for k, v in others.items()})
    return found


MKV_BLOCK = elements("9B FB FA 75A2", xA1="media", x75A1={0xA6: {0xEE: "add", 0xA5: "added"}})
MKV_CLUSTER = elements("E7 A7 AB", xA3="media", xA0=MKV_BLOCK)
MKV_VIDEO = elements("9A 9D 53B8 53B9 B0 BA 54AA 54BB 54CC 54DD 54B0 54BA 54B2 54B3 2FB523 2383E3",
                     x53C0="alpha", x2EB524="four", x55B0=elements("55B1 55B2 55B3 55B4 55B5 55B6 55B7 55B8 55B9 55BA 55BB 55BC 55BD",
                                    x55D0=elements("55D1 55D2 55D3 55D4 55D5 55D6 55D7 55D8 55D9 55DA")),
                     x7670=elements("7671 7673 7674 7675"))
MKV_TRACK = elements("D7 73C5 83 B9 88 55AA 55AB 55AC 55AD 55AE 55AF 9C 6DE7 6DF8 23E383 234E7A 23314F 55EE AA 6FAB 56AA 56BB",
                     x536E="a track name", x22B59C="language", x22B59D="language", x86="codec", x63A2="private",
                     x258688="a codec name", x3A9697="codec settings", x3B4040="an address", x26B240="an address",
                     xE0=MKV_VIDEO, xE1=elements("B5 78B5 9F 6264 52F1"),
                     x6D80={0x6240: elements("5031 5032 5033", x5034=elements("4254", x4255="words"))},
                     x41E4=elements("41F0 41E7", x41A4="a block name", x41ED="words"))
MKV_INFO = elements("2AD7B1 4489", x4D80="app", x5741="app", x7BA9="a title", x4461="creation_time", x73A4="uid", x7384="a file name",
                    x3CB923="uid", x3C83AB="a file name", x3EB923="uid", x3E83BB="a file name", x4444="uid")
MKV_TAGS = {0x7373: {0x63C0: elements("68CA 63C5 63C9 63C4 63C6", x63CA="a tag target"), 0x67C8: "tag"}}
MKV_SEGMENT = {0x114D9B74: {0x4DBB: elements("53AC", x53AB="four")}, 0x1549A966: MKV_INFO, 0x1654AE6B: {0xAE: MKV_TRACK},
               0x1F43B675: MKV_CLUSTER, 0x1254C367: MKV_TAGS, 0x1941A469: {0x61A7: "attachment"}, 0x1043A770: "chapter titles",
               0x1C53BB6B: {0xBB: elements("B3", xB7=elements("F7 F1 F0 B2 5378 EA", xDB=elements("96")))}}
MKV_FILE = {0x1A45DFA3: elements("4286 42F7 42F2 42F3 4287 4285", x4282="doctype"), 0x18538067: MKV_SEGMENT}
MKV_COVERS = {"cover.jpg", "cover.jpeg", "cover.png", "small_cover.jpg", "small_cover.png", "cover_land.jpg", "cover_land.png",
              "small_cover_land.jpg", "small_cover_land.png"}
MKV_CODEC = re.compile(rb"[VASB]_[A-Z0-9_./]{2,30}")
CLOCK = re.compile(rb"[\d:.]*")


class Matroska(Net):
    """What the elements of a WebM or MKV name; found, covers and drop as in Movie."""

    def __init__(self, data):
        self.data, self.found, self.covers, self.drop, self.several, self.codec = data, [], [], set(), False, b""
        self.alpha = self.added = False
        self.claims, self.places, self.declared, self.played = [], [], set(), set()
        self.walk(0, len(data), MKV_FILE, "the file")
        if self.played - self.declared:
            self.name("a block of a track that is not declared", REFUSE)
        self.search([])
        if self.added and not self.alpha:  # the second picture of an alpha track is the one addition known here
            self.name("data beside the blocks, not understood", REFUSE)

    def name(self, label, fix=None):
        self.found.append((label, fix))

    def field(self, at, end, marked):
        """The number of an id (its marker kept) or of a size (its marker cut, None when the writer never knew it)."""
        head = self.data[at] if at < end else 0
        width = 9 - head.bit_length()
        if not head or at + width > end:
            return None, 0
        value = int.from_bytes(self.data[at:at + width], "big")
        if marked:
            return value, width
        value &= (1 << 7 * width) - 1
        return (None if value == (1 << 7 * width) - 1 else value), width

    def walk(self, at, end, known, where):
        """Reads the elements from at to end; returns where it stopped, which is before end only for a cluster of unknown
        length, at the first element that is not its own."""
        while at < end:
            element, width = self.field(at, end, True)
            size, more = self.field(at + width, end, False) if width else (None, 0)
            body = at + width + more
            if not width or not more or (size is not None and body + size > end):
                if self.data[at:end].strip(b"\0"):
                    self.name("bytes that are no element in " + where)
                return end
            what, stop = known.get(element), end if size is None else body + size
            self.claim(at, body)
            if not isinstance(what, dict) and element != 0xEC:
                self.places.append((at, stop, "element %X in %s" % (element, where)))
            if known is MKV_CLUSTER and what is None and element in MKV_SEGMENT:
                return at
            if element == 0xEC:
                if self.data[body:stop].strip(b"\0"):
                    self.name("words in a void element")
            elif element == 0xBF and size == 4:  # the checksum of all that stands beside it
                if int.from_bytes(self.data[body:stop], "little") != zlib.crc32(self.data[stop:end]):
                    self.name("a checksum that is not true in " + where)
                self.claim(body, stop)
            elif isinstance(what, dict):
                if size is None and element not in (0x18538067, 0x1F43B675):
                    self.name("an element of unknown length in " + where, REFUSE)
                    return end
                stop = self.walk(body, stop, what, "element %X" % element)
            elif what == "u" and size is not None and size <= 8:
                if element == 0xD7 and known is MKV_TRACK:
                    self.declared.add(int.from_bytes(self.data[body:stop], "big"))
            elif what == "media":
                track, wide = self.field(body, stop, False)
                self.played.add(track)
                if not wide or stop - body < wide + 3:
                    self.name("a block that is not understood", REFUSE)
                self.claim(body, stop)
            else:
                self.leaf(what, body, stop, "element %X in %s, not understood" % (element, where))
            at = stop
        return end

    def parts(self, body, stop):
        while body < stop:
            element, width = self.field(body, stop, True)
            size, more = self.field(body + width, stop, False) if width else (None, 0)
            if size is None or not more or body + width + more + size > stop:
                if self.data[body:stop].strip(b"\0"):
                    yield None, self.data[body:stop]  # bytes that are no element
                return
            self.claim(body, body + width + more)
            body += width + more
            yield element, self.data[body:min(body + size, stop)]
            body += size

    def leaf(self, what, body, stop, unknown):
        data = self.data[body:stop]
        text = data.rstrip(b"\0")
        if what in (None, "u"):
            self.name(unknown)
        elif what == "app":  # the bare name ffmpeg leaves under bitexact, which Matroska must have
            if text not in (b"", b"Lavf"):
                self.name("format encoder")
        elif what == "doctype":
            if text not in (b"webm", b"matroska"):
                self.name("a file kind that is not understood", REFUSE)
        elif what == "uid":
            if len(data) != 16 or re.fullmatch(rb"[ -~]+\0*", data):
                self.name("words in a file number")
        elif what == "language":
            if text and not LANGUAGE.fullmatch(text.decode("latin-1")):
                self.name("words in the language of a track")
        elif what == "codec":
            self.codec = text
            if text not in MKV_CODECS:
                self.name("a codec that is not understood", REFUSE)
            else:
                self.claim(body, stop)
        elif what == "private":
            self.private(data, body)
        elif what == "add":
            if len(data) > 1 or (data.strip(b"\0") not in (b"", b"\x01", b"\x04")):
                self.name("a block addition that is not understood", REFUSE)
        elif what == "added":
            self.added = True
            self.claim(body, stop)  # a picture, as the media of a block
        elif what == "alpha":
            self.alpha = self.alpha or data.lstrip(b"\0") == b"\x01"
        elif what == "words":
            if word_settings(data):
                self.name("words in " + unknown.split(",")[0], REFUSE)
        elif what == "four":
            if len(data) > 4:
                self.name(unknown)
        elif what == "tag":
            tag, twice = self.single(body, stop)
            name, value = tag.pop(0x45A3, b"").rstrip(b"\0"), tag.pop(0x4487, b"").rstrip(b"\0")
            flag, language = tag.pop(0x4484, b""), tag.pop(0x447A, b"und").rstrip(b"\0")
            plain = name == b"DURATION" and CLOCK.fullmatch(value) or name.lower() == b"alpha_mode" and value == b"1" or not name and not value
            if not plain or tag or twice or len(flag) > 1 or not LANGUAGE.fullmatch(language.decode("latin-1")):
                self.name("a tag")
        elif what == "attachment":
            self.attachment(*self.single(body, stop))
            self.claim(body, stop)  # each part of it judged there
        elif text:
            self.name(what)

    def single(self, body, stop):
        """The parts of an element whose parts stand once each, and True when one stands twice or is no element."""
        found = list(self.parts(body, stop))
        return dict(found), len({element for element, _ in found}) < len(found) or any(element is None for element, _ in found)

    def attachment(self, part, twice):
        name, picture = part.pop(0x466E, b"").rstrip(b"\0").decode("latin-1"), part.pop(0x465C, b"")
        kind = cover_kind(picture)
        if not kind:
            return self.name("an attached file that is no picture", REFUSE)
        self.covers.append((kind, picture))
        number = part.pop(0x46AE, b"")
        twice = twice or len(number) > 8 or bool(words(number))
        media = part.pop(0x4660, b"").rstrip(b"\0")
        if name not in MKV_COVERS or part or twice or media not in (b"image/jpeg", b"image/png"):
            self.name("words beside an attached picture")
        for what in COVER_KINDS[kind][0](picture):
            self.name("cover picture " + what)

    def private(self, data, body):
        codec, why = self.codec, None
        self.sets({b"V_MPEG4/ISO/AVC": b"avcC", b"V_MPEGH/ISO/HEVC": b"hvcC"}.get(codec, codec), data, body)
        if codec in (b"A_VORBIS", b"V_THEORA"):
            at, ends = 1, []
            for _ in range(data[0] if data else 0):  # sizes of the first two headers, in runs of 255
                size = 0
                while at < len(data):
                    size, at = size + data[at], at + 1
                    if data[at - 1] != 255:
                        break
                ends.append(size)
            if len(ends) == 2:
                start = at + ends[0] + 7
                end = at + sum(ends)
                size = int.from_bytes(data[start:start + 4], "little")
                runs, start = [(start + 4, start + 4 + size)], start + 4 + size
                count, start = int.from_bytes(data[start:start + 4], "little"), start + 4
                for _ in range(min(count, len(data))):
                    size = int.from_bytes(data[start:start + 4], "little")
                    runs.append((start + 4, start + 4 + size))
                    start += 4 + size
                for a, b in runs:
                    if b > end:
                        return self.name("sound settings that are not understood", REFUSE)
                    if data[a:b].strip(b" \0"):
                        self.name("words in the sound settings", ("space", body + a, body + b))
                if hashlib.md5(data[end:]).hexdigest()[:12] in VORBIS_BOOKS:
                    self.claim(body + end, body + len(data))
                return None
            why = "of an unknown form"
        elif codec == b"V_MPEG4/ISO/AVC":
            why = avc_settings(data)
        elif codec == b"V_MPEGH/ISO/HEVC":
            why = hevc_settings(data)
        elif codec == b"A_FLAC":
            why = flac_settings(data[4:]) if data[:4] == b"fLaC" else "of an unknown form"
        elif codec == b"A_OPUS":
            why = word_settings(data[8:]) if data[:8] == b"OpusHead" else "of an unknown form"
        elif codec in (b"S_TEXT/ASS", b"S_TEXT/SSA"):
            head = data.split(b"[V4", 1)[0].replace(b"\r", b"").split(b"\n")
            plain = (b"", b"[script info]", b"scripttype", b"playresx", b"playresy", b"wrapstyle", b"scaledborderandshadow", b"ycbcr matrix")
            why = "with words in it" if any(line.lstrip(b"\xef\xbb\xbf").split(b":")[0].strip().lower() not in plain for line in head) else None
        else:
            why = word_settings(data)
        if why and not noted(data):
            self.name("codec settings " + why, REFUSE)


def container(path):
    """The Movie or Matroska of a file, read through a memory map, so a long film is never held whole."""
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        found = (Matroska if os.path.splitext(path)[1].lower() in (".webm", ".mkv") else Movie)(data)
        found.data = None
        return found


def blank_in_place(path, found):
    """Writes zeros (or spaces) over each finding that has a place, and "free" over the name of a box that goes: no
    byte moves, so every packet stays where the index says."""
    with open(path, "r+b") as f:
        for _, fix in found:
            if isinstance(fix, tuple):
                what, at, end = fix
                if what == "free":
                    f.seek(at)
                    at += 16 if f.read(4) == b"\0\0\0\1" else 8
                    f.seek(fix[1] + 4)
                    f.write(b"free")
                f.seek(at)
                while at < end:
                    at += f.write((b" " if what == "space" else b"\0") * min(1 << 20, end - at))


def video_scrub(path, tmp):
    held = container(path)
    hard = [label for label, fix in held.found if fix == REFUSE]
    if hard:
        raise Refused("it names %s, which cannot go without touching picture or sound" % ", ".join(dict.fromkeys(hard)))
    ext = os.path.splitext(path)[1].lower()
    matroska = ext in (".webm", ".mkv")
    in_place = not matroska and held.found and all(isinstance(fix, tuple) for _, fix in held.found) and not video_notes(path)
    # a blank in place leaves the SEI units of H.264, where any program can write, so that goes by the stream copy
    h264 = any(s.get("codec_name") == "h264" for s in video_probe(path).get("streams", []))
    if in_place and (held.several or not (h264 or index_last(path))):
        shutil.copyfile(path, tmp)
        blank_in_place(tmp, held.found)
        if not video_check(tmp):
            return
    if held.several:
        raise Refused("a track has two different sample entries and a stream copy keeps one; produce it again")
    if held.covers and ext == ".mov":
        raise Refused("a stream copy would drop the cover picture of a .mov; take the picture out first")
    covers = tempfile.mkdtemp(prefix="meta-scrub-")
    try:
        stream_copy(path, tmp, held, matroska, covers)
    finally:
        shutil.rmtree(covers, ignore_errors=True)
    # what ffmpeg writes of its own in any copy: its vendor, FFMP, on the tracks of a .mov
    blank_in_place(tmp, container(tmp).found)


def stream_copy(path, tmp, held, matroska, folder):
    """An ffmpeg copy of every packet without the tags, the chapter and metadata tracks, and with its covers cleared."""
    probe = video_probe(path)
    # +faststart puts the index of an MP4 or MOV in front: ffmpeg writes it last unless told, and a player then
    # waits for the whole file. The WebM and MKV muxer has no such flag and ffmpeg passes over it
    command = [tool("ffmpeg"), "-v", "error", "-y", "-i", path]
    pictures = []
    for kind_, picture in held.covers:
        pictures.append(os.path.join(folder, "cover%d%s" % (len(pictures), kind_)))
        with open(pictures[-1], "wb") as f:
            f.write(COVER_KINDS[kind_][1](picture))
        if not matroska:
            command += ["-f", "jpeg_pipe" if kind_ == ".jpg" else "png_pipe", "-i", pictures[-1]]
    streams = [s for s in probe.get("streams", []) if int(s.get("id", "0"), 16) not in held.drop
               and not (pictures and (s.get("disposition") or {}).get("attached_pic"))]
    for stream in streams:
        command += ["-map", "0:%d" % stream["index"]]
    if not matroska:
        for k in range(len(pictures)):
            command += ["-map", "%d:0" % (k + 1), "-disposition:%d" % (len(streams) + k), "attached_pic"]
    command += ["-map_metadata", "-1", "-map_chapters", "-1", "-c", "copy", "-fflags", "+bitexact", "-flags:v", "+bitexact",
                "-flags:a", "+bitexact", "-movflags", "+faststart"]
    if any(fix and fix[0] == "space" for _, fix in held.found):
        command += ["-write_crc32", "0"]  # words in the sound settings are blanked after the copy, under any checksum
    for index, stream in enumerate(streams):
        language = (stream.get("tags") or {}).get("language", "")
        if LANGUAGE.fullmatch(language):  # it names no one, and a player picks the track by it
            command += ["-metadata:s:%d" % index, "language=" + language]
        if stream.get("codec_name") == "h264":
            # NAL type 6 is SEI on H.264 only; x264 writes its name and settings there
            command += ["-bsf:%d" % index, "filter_units=remove_types=6"]
        command += ["-metadata:s:%d" % index, "handler_name=", "-metadata:s:%d" % index, "encoder="]
        if any(k.lower() == "alpha_mode" and v == "1" for k, v in (stream.get("tags") or {}).items()) and matroska:
            # -map_metadata -1 drops the alpha flag, and a browser then plays the alpha track as opaque black
            command += ["-metadata:s:%d" % index, "alpha_mode=1"]
    if matroska:
        for k, picture in enumerate(pictures):
            jpeg = picture.endswith(".jpg")
            command += ["-attach", picture, "-metadata:s:t:%d" % k, "mimetype=image/" + ("jpeg" if jpeg else "png"),
                        "-metadata:s:t:%d" % k, "filename=cover" + (".jpg" if jpeg else ".png")]
    command.append(tmp)
    done = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise Refused("ffmpeg failed: " + (done.stderr.strip().splitlines() or ["no message"])[-1])


HANDLERS = {".pdf": (pdf_check, pdf_scrub)}
HANDLERS.update({ext: (bytes_check(names), bytes_scrub(clean)) for ext, names, clean in (
    (".png", png_names, png_clean), (".jpg", jpeg_names, jpeg_clean), (".jpeg", jpeg_names, jpeg_clean),
    (".webp", webp_names, webp_clean), (".avif", avif_names, avif_clean), (".glb", glb_names, glb_clean),
    (".ktx2", ktx2_names, ktx2_clean),
    (".hdr", hdr_names, hdr_clean), (".ply", ply_names, ply_clean), (".spz", spz_names, spz_clean),
    (".svg", svg_names, svg_clean), (".ico", ico_names, ico_clean), (".icns", icns_names, icns_clean))})
HANDLERS[".sog"] = (sog_check, sog_scrub)
HANDLERS.update({ext: (office_check, office_scrub) for ext in OFFICE})
HANDLERS.update({ext: (video_check, video_scrub) for ext in VIDEO})
HANDLERS.update({ext: (font_check, font_scrub) for ext in FONTS})


def kind(path):
    return os.path.splitext(path)[1].lower()


def is_binary(path):
    """True for a file with a control byte in its first 8 KB, which no text, code or data file has."""
    try:
        with open(path, "rb") as f:
            head = f.read(8192)
    except OSError:
        return True  # named, and the read fails again with its reason
    return any(byte in CONTROL for byte in head)


def files(targets):
    for target in targets:
        if os.path.isdir(target):
            for root, dirs, names in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for name in sorted(names):
                    path = os.path.join(root, name)
                    if kind(name) in KINDS or kind(name) in NOT_READ or is_binary(path):
                        yield path  # a binary file of a kind it does not know is named, never passed
        elif os.path.isfile(target):
            yield target  # named directly: read, or named as not read, whatever its kind
        else:
            raise Refused("%s: no such file or folder" % target)


def remedy(left):
    said = [REMEDIES[k] for k in REMEDIES if any(k in item for item in left)]
    return "; ".join(said) if said else "produce it again without that"


def scrub(path):
    """Clear one file in place; returns the fields it named, [] when it was already clean."""
    check, clear = HANDLERS[kind(path)]
    found = check(path)
    if not found:
        return []
    folder, name = os.path.split(os.path.abspath(path))
    stem, ext = os.path.splitext(name)
    tmp = os.path.join(folder, ".%s.scrub-tmp%s" % (stem, ext))  # ffmpeg reads the kind from the extension
    try:
        clear(path, tmp)
        left = check(tmp)
        if left:
            raise Refused("cleared %s but it would still name %s; produce it again without that (%s)"
                          % (", ".join(found), ", ".join(left), remedy(left)))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return found


def main(argv):
    # a name or a key in letters the output's code page lacks is written escaped, as stderr always does: an error
    # there would end the run on that file and pass over the ones after it
    if hasattr(sys.stdout, "reconfigure"):  # a caller in the same process can have put its own stream there
        sys.stdout.reconfigure(errors="backslashreplace")
    if argv[:1] == ["--font-proof"]:
        return font_proof_main(argv[1:])
    check_only = "--check" in argv
    targets = [a for a in argv if a != "--check"]
    if not targets or any(a.startswith("-") for a in targets):
        sys.stderr.write(__doc__)
        return 2
    named = failed = 0
    try:
        paths = list(files(targets))
    except Refused as e:
        sys.stderr.write("meta-scrub: %s\n" % e)
        return 2

    def fail(path, why):
        # under --check the line goes to stdout too, so a check never reads clean on a file it skipped
        if check_only:
            print("%s: not read, %s" % (path, why))
        else:
            sys.stderr.write("meta-scrub: %s: %s\n" % (path, why))

    for path in paths:
        if kind(path) not in HANDLERS:
            failed += 1
            fail(path, "meta-scrub does not handle %s files" % (kind(path) or "extensionless"))
            continue
        try:
            if check_only:
                found = HANDLERS[kind(path)][0](path)
                if found:
                    named += 1
                    print("%s: names %s" % (path, ", ".join(found)))
                elif kind(path) in VIDEO and index_last(path):
                    print("%s: clean; note, its index is at the end, so a phone or a browser starts it late (ffmpeg "
                          "-map 0 -c copy -fflags +bitexact -movflags +faststart moves it to the front)" % path)
            else:
                found = scrub(path)
                if found:
                    print("%s: cleared %s" % (path, ", ".join(found)))
        except (Refused, OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as e:
            failed += 1
            fail(path, e)
        except Exception as e:  # a parser's own error on a damaged file: name it, go on with the rest
            failed += 1
            fail(path, "%s: %s" % (type(e).__name__, e))
    if failed:
        return 2
    return 1 if named else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
