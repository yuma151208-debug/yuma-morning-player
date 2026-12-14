import asyncio, json, os, pathlib, re, subprocess, datetime, sys
from functools import lru_cache
import difflib, unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont, ImageOps
import edge_tts

P = pathlib.Path("output")
JST = ZoneInfo("Asia/Tokyo")
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-{}.ttc"
VOICES = ("ja-JP-NanamiNeural", "ja-JP-KeitaNeural")
PHASES = ("何が起きた？", "背景と数字", "仕事・暮らしへの影響")
COLORS = ("#57D8D0", "#F8BE73", "#BCACFC", "#A8E389", "#F5A9BC")
BRIEF = "brief-v1"
BRIEF_STORY_SECONDS = (90, 150)

def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)

def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))

def font(n, bold=False):
    return ImageFont.truetype(FONT.format("Bold" if bold else "Regular"), n, index=0)

def wrap(d, txt, f, width):
    lines = []
    for para in txt.splitlines():
        row = ""
        for c in para:
            if row and d.textlength(row+c, font=f) > width:
                lines.append(row)
                row = ""
            row += c
        lines.append(row)
    return "\n".join(lines)

def label(d, xy, txt, size, color="#F4F8FE", bold=False, **kwargs):
    d.text(xy, txt, font=font(size, bold), fill=color, **kwargs)

def validate(doc, today):
    if today and doc["date"] != datetime.datetime.now(JST).date().isoformat():
        raise ValueError("No reviewed edition for today's Tokyo date")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", doc["date"]):
        raise ValueError("Invalid edition date")
    date = datetime.date.fromisoformat(doc["date"])
    stories = doc["stories"]
    edition_format = doc.get("format")
    if edition_format not in (None, BRIEF):
        raise ValueError("Unknown edition format")
    moment_minimum = 65 if edition_format == BRIEF else 160
    if not 3 <= len(stories) <= 5 or len({s["title"] for s in stories}) != len(stories):
        raise ValueError("Require three to five distinct stories")
    for s in stories:
        src = urlsplit(s["url"])
        age = (date-datetime.date.fromisoformat(s["source_date"])).days
        if src.scheme != "https" or not src.hostname or not 0 <= age <= 3:
            raise ValueError("Missing or stale source")
        if len(s["parts"]) != 3 or any(len(p["voice"].strip()) < moment_minimum or not p["screen"].strip() for p in s["parts"]):
            raise ValueError("Every story requires facts, context and impact, not a headline")
        if not 2 <= len(s["graphic"]["items"]) <= 4:
            raise ValueError("A data comparison or explained relationship is required")
    return stories

ROOT = pathlib.Path(__file__).resolve().parent
PHOTOS = {
    "city": ("Stephen Kelly / CC BY 2.0", "東京・新宿の街並み"),
    "world": ("NASA Earth Observatory / NOAA", "地球の夜景"),
    "japan": ("Douglas P. Perkins / CC BY 3.0", "国会議事堂"),
    "energy": ("NOAA / USDA–FSA", "米国の製油所"),
    "london": ("Wikimedia Commons / CC0", "ロンドンの街並み"),
    "farm": ("USDA", "小麦の収穫"),
}

def photo_key(story):
    explicit = story.get("photo")
    if isinstance(explicit, str) and explicit in PHOTOS:
        return explicit
    topic = story["category"] + " " + story["title"]
    for words, key in (
        (r"石油|原油|製油|燃料供給", "energy"),
        (r"有機|農業|農産|食料|小麦", "farm"),
        (r"英国|イギリス|ロンドン", "london"),
        (r"日本政治|国会|閣議|内閣", "japan"),
    ):
        if re.search(words, topic):
            return key
    return "city" if re.search(r"国内|日本|大阪|東京|自治体", topic) else "world"

@lru_cache(maxsize=48)
def backdrop(key, variant):
    for name in (key, "world"):
        try:
            with Image.open(ROOT / "visuals" / f"{name}.webp") as photo:
                crop = (0.48 + 0.02 * variant, 0.47)
                return ImageOps.fit(photo.convert("RGB"), (1280, 720), Image.Resampling.LANCZOS, centering=crop), name
        except OSError:
            pass
    return Image.new("RGB", (1280, 720), "#101F32"), None

def fit_text(d, txt, start, floor, width, max_lines):
    for size in range(start, floor - 1, -2):
        f = font(size, True)
        if d.textlength(txt, font=f) <= width:
            return txt, f
        if max_lines == 2:
            candidates = []
            for i in range(2, len(txt) - 1):
                a, b = txt[:i].rstrip(), txt[i:].lstrip()
                wa, wb = d.textlength(a, font=f), d.textlength(b, font=f)
                if max(wa, wb) <= width and min(wa, wb) >= width * 0.2:
                    priority = 0 if a[-1:] in "、。！？・ " or txt[i:i+1] == " " else width * 0.15
                    if b[:1] in "、。！？」』）":
                        priority += width
                    candidates.append((abs(wa-wb)+priority, a, b))
            if candidates:
                _, a, b = min(candidates)
                return a + "\n" + b, f
    lines = wrap(d, txt, f, width).splitlines()
    if len(lines) > max_lines:
        tail = lines[max_lines - 1]
        while tail and d.textlength(tail + "…", font=f) > width:
            tail = tail[:-1]
        lines = lines[:max_lines - 1] + [tail + "…"]
    return "\n".join(lines), f

def slide(path, doc, s, idx, phase, turn, count):
    background, key = backdrop(photo_key(s), turn % 3)
    im = background.copy()
    d = ImageDraw.Draw(im, "RGBA")
    accent = COLORS[idx % len(COLORS)]

    # Use off-center crops to keep wide mobile frames full-bleed, not letterboxed.
    for y in range(720):
        shade = max(0, 168 - y * 2, int(30 + max(0, y - 340) * 0.58))
        d.line((0, y, 1279, y), fill=(5, 11, 22, min(shade, 239)))
    label(d, (48, 24), "YUMA MORNING", 36, bold=True)
    label(d, (1231, 30), doc["date"].replace("-", "."), 28, anchor="ra")
    if key:
        credit, subject = PHOTOS[key]
        label(d, (48, 75), f"資料写真：{subject}  ｜  {credit}（トリミング）", 25, "#FFFFFF",
              stroke_width=2, stroke_fill="#111827")
    label(d, (1231, 76), f"{idx + 1:02d} / {len(doc['stories']):02d}", 24, "#FFFFFF", anchor="ra",
          stroke_width=2, stroke_fill="#111827")

    if phase == 1:
        g = s["graphic"]
        items = g["items"]
        d.rounded_rectangle((48, 136, 1232, 526), radius=22, fill=(9, 18, 30, 219))
        head, hf = fit_text(d, g["title"], 50, 36, 1100, 2)
        d.multiline_text((79, 150), head, font=hf, fill=accent, spacing=3)
        top = 230 + (44 if "\n" in head else 0)
        step = min(73, (518 - top) // len(items))
        for i, (name, value) in enumerate(items):
            y = top + i * step
            value = f"{float(value):+g}" if g["kind"] == "bars" else str(value)
            left, lf = fit_text(d, str(name), 40, 30, 510, 2)
            right, rf = fit_text(d, value, 40, 30, 550, 2)
            d.line((80, y - 8, 1200, y - 8), fill=(255, 255, 255, 65), width=1)
            d.multiline_text((83, y), left, font=lf, fill="#FFFFFF", spacing=1)
            d.multiline_text((628, y), right, font=rf, fill="#FFFFFF", spacing=1)
    else:
        label(d, (52, 337), f"{s['category']}  ｜  {PHASES[phase]}", 31, accent, True,
              stroke_width=2, stroke_fill="#111827")
        txt = s["title"] if phase == 0 else s["parts"][phase]["screen"]
        block, bf = fit_text(d, txt, 60, 46, 1168, 2)
        d.multiline_text((50, 382), block, font=bf, fill="#FFFFFF", spacing=3,
                         stroke_width=2, stroke_fill="#111827")

    label(d, (51, 535), f"記事出典：{s['source']}", 25, "#DAE8F6")
    d.rectangle((0, 566, 1279, 719), fill=(5,11,22,232))
    d.rectangle((50, 708, 1230, 712), fill="#304661")
    d.rectangle((50, 708, 50+1180*(turn+1)//count, 712), fill=accent)
    im.save(path)


CAPTION_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: News,Noto Sans CJK JP,49,&H00FFFFFF,&H000000FF,&H000A1120,&H000A1120,-1,0,0,0,100,100,0,0,1,2.7,0,2,56,56,32,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

def normal_caption(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())

def caption_segments(line):
    # Preserve punctuation and the entire script, but group it into short cues.
    clauses = re.findall(r"[^。！？、；]+[。！？、；]*|[。！？、；]+", line)
    segments = []
    current = ""
    for clause in clauses:
        while len(clause) > 39:
            if current:
                segments.append(current); current = ""
            segments.append(clause[:36])
            clause = clause[36:]
        if current and len(current + clause) > 39:
            segments.append(current); current = ""
        current += clause
        if current and len(current) >= 16 and current[-1] in "。！？":
            segments.append(current); current = ""
    if current:
        if segments and len(current) < 8 and len(segments[-1]+current) <= 43:
            segments[-1] += current
        else:
            segments.append(current)
    assert "".join(segments) == line
    return segments

def caption_clock(seconds):
    cs = max(0, round(seconds * 100))
    return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"

def write_captions(path, line, events, seconds, speed):
    pieces = caption_segments(line)
    original = normal_caption(line)
    received, spans = "", []
    for event in events:
        term = normal_caption(event["text"])
        if not term: continue
        ix = len(received); received += term
        start = event["offset"] / 10_000_000
        end = start + event["duration"] / 10_000_000
        spans.append((ix, len(received), start, end))
    lookup = {}
    for a,b,n in difflib.SequenceMatcher(None, original, received, autojunk=False).get_matching_blocks():
        for offset in range(n):
            lookup[b+offset]=a+offset
    anchors={0:0.07, len(original):max(.07,seconds-.06)}
    if len(lookup) >= max(1, len(original)*.65):
        for a,b,t0,t1 in spans:
            for word_index,t in ((a,t0),(b-1, max(t0,t1-.07))):
                pos=lookup.get(word_index)
                if pos is not None:
                    time=min(seconds-.06,max(.07,t))
                    if pos == len(original)-1 and word_index == b-1:
                        continue
                    anchors[pos]=min(anchors.get(pos,time),time)
    keys=sorted(anchors)
    for previous, current in zip(keys, keys[1:]):
        anchors[current] = max(anchors[previous], anchors[current])
    def at(idx):
        if not original: return 0.07
        for left,right in zip(keys,keys[1:]):
            if left<=idx<=right:
                return anchors[left]+(anchors[right]-anchors[left])*(idx-left)/(right-left)
        return seconds-.06
    offsets=[0]
    for piece in pieces:
        offsets.append(offsets[-1]+len(normal_caption(piece)))
    cue=[at(x)/speed for x in offsets]
    surface=ImageDraw.Draw(Image.new("RGB",(1,1)))
    out=[CAPTION_HEADER]
    for i,piece in enumerate(pieces):
        start=cue[i]
        end=max(start+.12,cue[i+1])
        block, _ = fit_text(surface, piece.strip(), 49, 49, 1150, 2)
        lines = block.splitlines()
        payload=r"\N".join(x.replace("\\","／").replace("{","（").replace("}","）") for x in lines)
        out.append(f"Dialogue: 0,{caption_clock(start)},{caption_clock(end)},News,,0,0,0,,{payload}\n")
    path.write_text("".join(out),encoding="utf-8")


async def speech(line, voice, dest, sem):
    temp=dest.with_suffix(".tmp.mp3")
    async with sem:
        for attempt in range(4):
            temp.unlink(missing_ok=True)
            try:
                async def speak_with_boundaries():
                    events = []
                    with temp.open("wb") as audio:
                        async for e in edge_tts.Communicate(line,voice,rate="-3%",boundary="WordBoundary").stream():
                            if e["type"] == "audio":
                                audio.write(e["data"])
                            elif e["type"] == "WordBoundary":
                                events.append(e)
                    return events
                events = await asyncio.wait_for(speak_with_boundaries(), timeout=120)
                if duration(temp) < 1:
                    raise ValueError("empty speech")
                temp.replace(dest)
                return events
            except (Exception,) as error:
                temp.unlink(missing_ok=True)
                if attempt == 3:
                    raise
                print(f"Speech retry {attempt+1}: {type(error).__name__}",flush=True)
                await asyncio.sleep(2**attempt)

def brief_durations(turns, lengths, story_count):
    seconds = [0.0] * story_count
    for (_, story, _, _), length in zip(turns, lengths, strict=True):
        seconds[story] += length
    return seconds

async def main():
    doc=json.loads(pathlib.Path(os.environ.get("EDITION_FILE","edition.json")).read_text())
    stories=validate(doc,"--today" in sys.argv)
    turns=[]
    for i,s in enumerate(stories):
        for j,part in enumerate(s["parts"]):
            bits=re.findall(r"[^。！？]+[。！？]?",part["voice"])
            chunks=[]
            for bit in bits:
                if chunks and len(chunks[-1]+bit) <= 180:
                    chunks[-1]+=bit
                else:
                    chunks.append(bit)
            for chunk in chunks:
                turns.append((s,i,j,re.sub(r"\s+", " ", chunk).strip()))
    P.mkdir(exist_ok=True)
    sem=asyncio.Semaphore(2)
    boundaries=await asyncio.gather(*(speech(line, VOICES[n%2], P/f"{n}.mp3",sem) for n,(*_,line) in enumerate(turns)))
    lengths=[duration(P/f"{n}.mp3") for n in range(len(turns))]
    total=sum(lengths)
    brief=doc.get("format") == BRIEF
    if brief:
        story_seconds=brief_durations(turns, lengths, len(stories))
        print("Brief story narration seconds: " + ", ".join(f"{s:.1f}" for s in story_seconds),flush=True)
        low, high=BRIEF_STORY_SECONDS
        if "--preview" not in sys.argv and not all(low <= s <= high for s in story_seconds):
            raise SystemExit("Not publishable: brief stories must each be 90–150 seconds")
        speed=1.0
    elif 1140 <= total <= 1260:
        speed=1.0
    elif 1045 <= total <= 1390:
        speed=total/1200
    else:
        speed=1.0
    print(f"Raw narration {total:.1f}s; tempo {speed:.3f}",flush=True)
    clips=[]
    for n,(s,i,j,line) in enumerate(turns):
        png=P/f"{n}.png"; clip=P/f"{n}.mp4"
        slide(png,doc,s,i,j,n,len(turns))
        ass=P/f"{n}.ass"
        write_captions(ass,line,boundaries[n],lengths[n],speed)
        run("ffmpeg","-loglevel","error","-y","-loop","1","-framerate","12","-i",str(png),"-i",str(P/f"{n}.mp3"),"-af",f"atempo={speed:.5f}","-vf",f"ass={ass}","-c:v","libx264","-preset","ultrafast","-tune","stillimage","-pix_fmt","yuv420p","-c:a","aac","-ar","44100","-ac","2","-shortest",str(clip))
        clips.append(f"file '{clip.name}'")
    (P/"concat.txt").write_text("\n".join(clips)+"\n")
    out=P/"YUMA-MORNING.mp4"
    run("ffmpeg","-loglevel","error","-y","-f","concat","-safe","0","-i",str(P/"concat.txt"),"-c","copy","-movflags","+faststart",str(out))
    seconds=round(duration(out),2)
    print(f"Episode duration: {seconds}s ({seconds/60:.2f} min)",flush=True)
    if not brief and "--preview" not in sys.argv and not 1140 <= seconds <= 1260:
        raise SystemExit("Not publishable: the episode must be 19–21 minutes")
    manifest={"date":doc["date"],"seconds":seconds,"video":"latest.mp4","visual_style":"fullscreen-photos-captions-v2","stories":[{k:s[k] for k in ("title","source","source_date","url")} for s in stories]}
    if brief:
        manifest["format"]=BRIEF
        for story, length in zip(manifest["stories"], story_seconds, strict=True):
            story["narration_seconds"]=round(length,2)
    (P/"edition.json").write_text(json.dumps(manifest,ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())
