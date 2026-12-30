"""meta-scrub reads every box of a movie and every element of a Matroska file. Each case makes a file that names
somebody where ffprobe shows nothing: --check must exit 1 or 2, a clear must exit 0, the words must be gone, --check
must then exit 0, and the packets of every stream must keep their md5. The files of fixtures/meta-scrub are a test
pattern of ffmpeg with an invented name put in one more place each. All of it skips without ffmpeg and ffprobe.

    python -I test-meta-scrub-containers.py
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "meta-scrub.py")
SAVED = os.path.join(HERE, "fixtures", "meta-scrub")
# the saved files that name nobody; esds-tag6.mov is one, since its name was never written into it
CLEAN = {"att-ctl.webm", "cov-ctl.m4a", "ctl.mov", "ctl.mp4", "ctl.webm", "esds-tag6.mov"}
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}
WHO, WHERE = b"Jane Doe", b"D:/films/jane/film.prproj"
RESULTS = []  # (name, right, what was seen)
d = ""  # the folder of the run
def read(path):
    with open(path, "rb") as f:
        return f.read()
def save(path, data):
    with open(path, "wb") as f:
        f.write(data.encode() if isinstance(data, str) else data)
def call(*a): return subprocess.run(a, capture_output=True, text=True, errors="replace", **QUIET)
def run(*a): return call(sys.executable, "-I", TOOL, *a)
def ff(*a):
    r = call("ffmpeg", "-v", "error", "-y", "-threads", "2", *a)
    if r.returncode:
        raise unittest.SkipTest("this ffmpeg cannot make a clip of the cases: " + r.stderr.strip()[-200:])
def case(name, ok, more=""): RESULTS.append((name, bool(ok), more))
def box(kind, body): return struct.pack(">I", 8 + len(body)) + kind + body
def md5(p):
    out = call("ffmpeg", "-v", "error", "-i", p, "-map", "0:v?", "-map", "0:a?", "-c", "copy", "-f", "streamhash", "-hash", "md5", "-").stdout
    return sorted(line.split(",", 1)[1] for line in out.split())
CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"udta"}
def path_to(data, *kinds):
    """Offsets of the size fields from the top down to the last kind; the first of each kind."""
    at, end, found = 0, len(data), []
    for kind in kinds:
        while data[at + 4:at + 8] != kind:
            at += struct.unpack(">I", data[at:at + 4])[0]
            assert at < end, kind
        found.append(at); end = at + struct.unpack(">I", data[at:at + 4])[0]; at += 8
    return found
def add(data, extra, *kinds):
    """extra put at the end of the box the kinds lead to; the index must stand last, so no offset moves."""
    d, places = bytearray(data), path_to(data, *kinds)
    last = places[-1]; end = last + struct.unpack(">I", d[last:last + 4])[0]
    for at in places: d[at:at + 4] = struct.pack(">I", struct.unpack(">I", d[at:at + 4])[0] + len(extra))
    d[end:end] = extra
    return bytes(d)
def put(data, at, new):
    d = bytearray(data); d[at:at + len(new)] = new; return bytes(d)
STBL = (b"moov", b"trak", b"mdia", b"minf", b"stbl")
def entry(data): return path_to(data, *STBL, b"stsd")[-1] + 16      # the first sample entry, its size field
def two(data, first, last):
    e = entry(data); size = struct.unpack(">I", data[e:e + 4])[0]
    one = put(put(data, e + 20, last), e + 12, data[e + 12:e + 14])
    d = add(one, one[e:e + size], *STBL, b"stsd")
    return put(put(d, e - 4, struct.pack(">I", 2)), e + 20, first)
def wrong(name, data, ext, clears=True, words=(WHO, WHERE)):
    p = os.path.join(d, "case" + ext)
    with open(p, "wb") as f: f.write(data)
    c = run("--check", p); case(name + ": check says it", c.returncode in (1, 2), "exit %d %s" % (c.returncode, c.stdout.strip()[-160:]))
    before = md5(p); r = run(p)
    if clears:
        left = read(p)
        case(name + ": clear, words gone, same packets", r.returncode == 0 and run("--check", p).returncode == 0
             and not any(w in left for w in words) and before == md5(p) and len(before) > 0, "exit %d %s" % (r.returncode, (r.stdout + r.stderr).strip()[-220:]))
    else:
        case(name + ": refused, left as it was", r.returncode == 2 and read(p) == data, "exit %d" % r.returncode)
def right(name, data, ext):
    p = os.path.join(d, "right" + ext)
    with open(p, "wb") as f: f.write(data)
    c = run("--check", p); case(name + ": check 0", c.returncode == 0, "exit %d %s" % (c.returncode, c.stdout.strip()[-200:]))
def cases():
    B = ("-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact")
    P = ("-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.4")
    f = lambda n: os.path.join(d, n)
    ff(*P, "-c:v", "prores_ks", "-profile:v", "2", *B, "-metadata:s:0", "encoder=", f("b.mov")); ffmov = read(f("b.mov"))
    mov = put(ffmov, entry(ffmov) + 20, b"\0" * 4)
    ff(*P, "-c:v", "libx264", *B, "-bsf:v", "filter_units=remove_types=6", "-metadata:s:0", "encoder=", f("b.mp4")); mp4 = read(f("b.mp4"))
    ff("-f", "lavfi", "-i", "sine=d=0.4", "-c:a", "aac", *B, "-metadata:s:0", "encoder=", f("b.m4a")); m4a = read(f("b.m4a"))
    ff(*P, "-f", "lavfi", "-i", "sine=d=0.4", "-c:v", "libvpx-vp9", "-c:a", "libopus", *B, f("s.webm")); assert run(f("s.webm")).returncode == 0
    webm = read(f("s.webm"))
    ff("-i", f("b.mp4"), "-c", "copy", *B, f("b.mkv")); assert run(f("b.mkv")).returncode in (0, 2); mkv = read(f("b.mkv"))
    right("vendor of zeros", mov, ".mov"); right("vendor of spaces", put(mov, entry(mov) + 20, b"    "), ".mov")
    right("vendor of zeros and spaces", put(mov, entry(mov) + 20, b" \0 \0"), ".mov")
    for n, data, ext in (("mp4", mp4, ".mp4"), ("m4a", m4a, ".m4a"), ("webm", webm, ".webm"), ("mkv", mkv, ".mkv")): right("clean " + n, data, ext)
    wrong("ffmpeg's own vendor", ffmov, ".mov", words=(b"FFMP",))
    for v in (b"Jane", b"\0Jan", b"\0\0\0a", b"\xa0" * 4, b"[0] ", b"0000", b"appl"): wrong("vendor %r" % v, put(mov, entry(mov) + 20, v), ".mov", words=())
    wrong("two entries, the first names", two(mov, b"Jane", b"\0" * 4), ".mov", words=(b"Jane",))
    wrong("two entries, the last names", two(mov, b"\0" * 4, b"Jane"), ".mov", words=(b"Jane",))
    XMP = b'<x:xmpmeta><dc:creator>' + WHO + b"</dc:creator><p>" + WHERE + b"</p></x:xmpmeta>"
    U, C2 = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC"), bytes.fromhex("D8FEC3D61B0E483C92975828877EC481")
    for ext, base in ((".mov", mov), (".mp4", mp4), (".m4a", m4a)):
        for n, x in (("XMP in uuid", box(b"uuid", U + XMP)), ("content credentials in uuid", box(b"uuid", C2 + b"\0" * 4 + b"manifest\0" + WHO)),
                     ("jumb box", box(b"jumb", WHO)), ("words in free", box(b"free", WHO)), ("words in skip", box(b"skip", WHO)), ("meta box", box(b"meta", b"\0" * 4 + WHO)),
                     ("words after the last box", WHO + WHERE), ("an unknown box", box(b"abcd", WHO)), ("a second mdat no track plays", box(b"mdat", WHO))):
            wrong(ext + " " + n, base + x, ext)
        for n, x, where in (("XMP_ in udta", box(b"udta", box(b"XMP_", XMP)), (b"moov",)), ("udta tag", box(b"udta", box(b"\xa9xyz", WHO)), (b"moov",)),
                            ("Nero chapter titles", box(b"udta", box(b"chpl", b"\1\0\0\0\0\1" + b"\0" * 8 + b"\x08" + WHO)), (b"moov",)),
                            ("a track name", box(b"udta", box(b"name", WHO)), (b"moov", b"trak")), ("uuid in a track", box(b"uuid", U + XMP), (b"moov", b"trak")),
                            ("words behind a table", WHO, STBL + (b"stts",))):
            wrong(ext + " " + n, add(base, x, *where), ext)
        h = path_to(base, b"moov", b"trak", b"mdia", b"hdlr")[-1]
        wrong(ext + " handler name behind a zero", put(base, h + 32, b"\0Jane Doe\0\0"), ext); wrong(ext + " handler manufacturer", put(base, h + 20, b"Jane"), ext, words=(b"Jane",))
        wrong(ext + " date of the track", put(base, path_to(base, b"moov", b"trak", b"tkhd")[-1] + 12, b"\xe0\x12\x34\x56"), ext)
    for ext, base in ((".mov", mov), (".mp4", mp4)):
        for n, x in (("length 0", b"\0" + WHO), ("length 9 and a zero", b"\x09\0" + WHO), ("its right length", b"\x08" + WHO)):
            wrong("%s compressor, %s" % (ext, n), put(base, entry(base) + 50, x), ext)
    wrong(".mp4 unknown box in a sample entry", add(mp4, b"", b"moov")[:0] + (lambda e, n: add(put(mp4, e, struct.pack(">I", struct.unpack(">I", mp4[e:e + 4])[0] + n)),
          box(b"abcd", WHO), *STBL, b"stsd"))(entry(mp4), 16), ".mp4", clears=False)
    ff("-i", f("b.mp4"), "-c", "copy", *B, "-bsf:v", "h264_metadata=sei_user_data=086f3693-b7b3-4f2c-9653-21492feee5b8+Jane Doe", "-movflags", "+faststart", f("sei.mp4"))
    p = f("sei.mp4"); data = read(p); save(p, data + box(b"free", b"words")); r = run(p); left = read(p)
    case(".mp4 a note of another program in the H.264 goes with a clear", WHO in data and r.returncode == 0 and WHO not in left and b"words" not in left, r.stderr[-200:])
    meta = f("ch.txt"); save(meta, ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=300\ntitle=Jane Doe\n")
    for ext in (".mp4", ".mov", ".mkv"):
        ff("-i", f("b" + (".mov" if ext == ".mov" else ".mp4")), "-i", meta, "-map_metadata", "1", "-c", "copy", *B, f("ch" + ext)); wrong(ext + " chapters", read(f("ch" + ext)), ext)
    ff("-f", "lavfi", "-i", "color=c=blue:s=64x64:d=0.1", "-frames:v", "1", f("c.jpg")); jpg = read(f("c.jpg"))
    named = jpg[:2] + b"\xff\xe1" + struct.pack(">H", 2 + 6 + len(WHO)) + b"Exif\0\0" + WHO + jpg[2:]; save(f("n.jpg"), named)
    ff("-i", f("b.m4a"), "-f", "jpeg_pipe", "-i", f("n.jpg"), "-map", "0", "-map", "1", "-c", "copy", "-disposition:v", "attached_pic", *B, f("cov.m4a"))
    data = read(f("cov.m4a")); assert WHO in data
    p = f("cc.m4a"); save(p, data); c = run("--check", p); r = run(p); left = read(p)
    case(".m4a cover with its own EXIF: said, cleared, the picture stays", c.returncode == 1 and r.returncode == 0 and WHO not in left and jpg[-200:] in left and run("--check", p).returncode == 0
         and call("ffprobe", "-v", "error", "-show_entries", "stream_disposition=attached_pic", "-of", "csv=p=0", p).stdout.split() == ["0", "1"], r.stderr[-200:])
    ff("-i", f("b.mp4"), "-attach", f("n.jpg"), "-metadata:s:t", "mimetype=image/jpeg", "-metadata:s:t", "filename=Jane Doe.jpg", "-c", "copy", *B, f("cov.mkv"))
    p = f("cov.mkv"); c = run("--check", p); r = run(p); left = read(p)
    # the rule before the walk stops every attached file of a .mkv by its filename, and nothing it stops may pass: refused, left as it is
    case(".mkv cover with a name and EXIF: said, refused, the file as it was", c.returncode == 1 and r.returncode == 2 and WHO in left and run("--check", p).returncode == 1, r.stderr[-200:])
    void = lambda body: b"\xec" + bytes([0x80 | len(body)]) + body
    for ext, base in ((".webm", webm), (".mkv", mkv)):
        for n, x in (("words in a void", void(WHO)), ("an unknown element", b"\x4a\xbc" + bytes([0x80 | len(WHO)]) + WHO), ("words after the end", WHO + b" was here")):
            wrong(ext + " " + n, base + x, ext)
        at = base.index(b"\x4d\x80\x84Lavf"); info = base.index(bytes.fromhex("1549a966"))
        wrong(ext + " muxing app behind a zero", put(base, at + 3, b"\0Doe"), ext, words=(b"\0Doe",))
    ff("-f", "lavfi", "-i", "color=c=red@0.5:s=64x64:d=0.4,format=yuva420p", "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", *B, f("al.webm")); run(f("al.webm")); al = read(f("al.webm"))
    right("alpha webm", al, ".webm"); wrong("data beside the blocks of a track without alpha", al.replace(bytes.fromhex("53C08101"), bytes.fromhex("53C08100")), ".webm", clears=False)
    ff("-f", "lavfi", "-i", "sine=d=0.4", "-c:a", "libvorbis", *B, f("v.mkv")); wrong("vorbis comment header of a .mkv", read(f("v.mkv")), ".mkv", words=(b"Xiph.Org", b"libVorbis"))
    S, V = ("-f", "lavfi", "-i", "sine=d=0.4"), ("-f", "lavfi", "-i", "testsrc=d=0.4:s=128x128:r=10")
    save(f("w.srt"), "1\n00:00:00,000 --> 00:00:00,300\nhello\n")
    for n, args in (("frag.mp4", (*V, *S, "-c:v", "mpeg4", "-g", "2", "-c:a", "aac", "-movflags", "+frag_keyframe+empty_moov")), ("cmaf.mp4", (*V, "-c:v", "libx264", "-g", "2",
                    "-movflags", "+cmaf+frag_keyframe+default_base_moof+global_sidx")), ("pcm.mov", (*S, "-c:a", "pcm_s16le")), ("pcm24.mov", (*S, "-c:a", "pcm_s24le", "-ar", "96000")),
                    ("ima.mov", (*S, "-c:a", "adpcm_ima_qt")), ("alaw.mov", (*S, "-c:a", "pcm_alaw")), ("alac.m4a", (*S, "-c:a", "alac")), ("flac.mp4", (*S, "-c:a", "flac")), ("opus.mp4", (*S, "-c:a", "libopus")),
                    ("ac3.mp4", (*S, "-c:a", "ac3")), ("mp3.mp4", (*S, "-c:a", "libmp3lame")), ("hevc.mp4", (*V, "-c:v", "libx265", "-x265-params", "info=0:log-level=none", "-tag:v", "hvc1")),
                    ("vp9.mp4", (*V, "-c:v", "libvpx-vp9")), ("av1.mp4", (*V, "-c:v", "libaom-av1", "-cpu-used", "8")), ("av1.mkv", (*V, "-c:v", "libaom-av1", "-cpu-used", "8")), ("4444.mov", (*V, "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le")),
                    ("raw.mov", (*V, "-c:v", "rawvideo")), ("jpeg.mov", (*V, "-c:v", "mjpeg")), ("dnx.mov", (*V, "-vf", "scale=1920:1080", "-c:v", "dnxhd", "-b:v", "120M", "-r", "25", "-pix_fmt", "yuv422p")),
                    ("words.mp4", (*V, "-i", f("w.srt"), "-c:v", "mpeg4", "-c:s", "mov_text")), ("words.mkv", (*V, "-i", f("w.srt"), "-c:v", "mpeg4", "-c:s", "srt")),
                    ("flac.mkv", (*S, "-c:a", "flac")), ("hdr.mp4", (*V, "-c:v", "libx264", "-colorspace", "bt2020nc", "-color_primaries", "bt2020", "-color_trc", "smpte2084"))):
        r = call("ffmpeg", "-v", "error", "-y", "-threads", "2", *args, *B, "-metadata", "title=Jane Doe", f(n))
        if r.returncode:
            print("skip %s: %s" % (n, r.stderr.strip()[-100:])); continue
        before = md5(f(n)); c = run("--check", f(n)); r = run(f(n)); after = run("--check", f(n))
        same = before == md5(f(n)) or n in ("cmaf.mp4", "hdr.mp4")  # the x264 note goes from the packets
        case("a real encode, %s: named, cleared, then clean" % n, c.returncode == 1 and r.returncode == 0 and after.returncode == 0 and same,
             "%d %d %d same=%s %s" % (c.returncode, r.returncode, after.returncode, same, (r.stderr or after.stdout).strip()[-230:]))
    ff(*V, "-c:v", "prores_ks", "-timecode", "01:00:00:00", *B, f("time.mov")); wrong("a timecode track, as before", read(f("time.mov")), ".mov", clears=False)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg and ffprobe")
class Containers(unittest.TestCase):
    def test_a_name_in_any_box_or_element_is_said_and_cleared(self):
        global d
        d = tempfile.mkdtemp(prefix="msc-")
        try:
            cases()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertGreater(len(RESULTS), 150)
        for name, right_, more in RESULTS:
            with self.subTest(name):
                self.assertTrue(right_, more)

    def test_the_saved_files_that_name_somebody_are_stopped_and_the_clean_ones_pass(self):
        names = sorted(os.listdir(SAVED))
        self.assertEqual(len(names), 91)
        for name in names:
            with self.subTest(name):
                code = run("--check", os.path.join(SAVED, name)).returncode
                self.assertEqual(code == 0, name in CLEAN, "exit %d" % code)


if __name__ == "__main__":
    unittest.main(verbosity=1)
