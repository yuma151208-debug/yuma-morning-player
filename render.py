import asyncio, json, os, pathlib, re, subprocess, datetime, sys
from functools import lru_cache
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
    if not 3 <= len(stories) <= 5 or len({s["title"] for s in stories}) != len(stories):
        raise ValueError("Require three to five distinct stories")
    for s in stories:
        src = urlsplit(s["url"])
        age = (date-datetime.date.fromisoformat(s["source_date"])).days
        if src.scheme != "https" or not src.hostname or not 0 <= age <= 3:
            raise ValueError("Missing or stale source")
        if len(s["parts"]) != 3 or any(len(p["voice"]) < 160 or not p["screen"].strip() for p in s["parts"]):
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
        d.rounded_rectangle((48, 215, 1232, 644), radius=22, fill=(9, 18, 30, 219))
        head, hf = fit_text(d, g["title"], 50, 36, 1100, 2)
        d.multiline_text((79, 240), head, font=hf, fill=accent, spacing=3)
        top = 326 + (44 if "\n" in head else 0)
        step = min(73, (632 - top) // len(items))
        for i, (name, value) in enumerate(items):
            y = top + i * step
            value = f"{float(value):+g}" if g["kind"] == "bars" else str(value)
            left, lf = fit_text(d, str(name), 40, 30, 510, 2)
            right, rf = fit_text(d, value, 40, 30, 550, 2)
            d.line((80, y - 8, 1200, y - 8), fill=(255, 255, 255, 65), width=1)
            d.multiline_text((83, y), left, font=lf, fill="#FFFFFF", spacing=1)
            d.multiline_text((628, y), right, font=rf, fill="#FFFFFF", spacing=1)
    else:
        label(d, (52, 444), f"{s['category']}  ｜  {PHASES[phase]}", 31, accent, True,
              stroke_width=2, stroke_fill="#111827")
        txt = s["title"] if phase == 0 else s["parts"][phase]["screen"]
        block, bf = fit_text(d, txt, 60, 46, 1168, 2)
        d.multiline_text((50, 490), block, font=bf, fill="#FFFFFF", spacing=3,
                         stroke_width=2, stroke_fill="#111827")

    label(d, (51, 664), f"記事出典：{s['source']}", 25, "#DAE8F6")
    d.rectangle((50, 703, 1230, 708), fill="#304661")
    d.rectangle((50, 703, 50 + 1180 * (turn + 1) // count, 708), fill=accent)
    im.save(path)


async def speech(line, voice, dest, sem):
    temp=dest.with_suffix(".tmp.mp3")
    async with sem:
        for attempt in range(4):
            temp.unlink(missing_ok=True)
            try:
                await asyncio.wait_for(edge_tts.Communicate(line,voice,rate="-3%").save(str(temp)), timeout=120)
                if duration(temp) < 1:
                    raise ValueError("empty speech")
                temp.replace(dest)
                return
            except (Exception,) as error:
                temp.unlink(missing_ok=True)
                if attempt == 3:
                    raise
                print(f"Speech retry {attempt+1}: {type(error).__name__}",flush=True)
                await asyncio.sleep(2**attempt)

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
                turns.append((s,i,j,chunk.strip()))
    P.mkdir(exist_ok=True)
    sem=asyncio.Semaphore(2)
    await asyncio.gather(*(speech(line, VOICES[n%2], P/f"{n}.mp3",sem) for n,(*_,line) in enumerate(turns)))
    total=sum(duration(P/f"{n}.mp3") for n in range(len(turns)))
    if 1140 <= total <= 1260:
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
        run("ffmpeg","-loglevel","error","-y","-loop","1","-framerate","12","-i",str(png),"-i",str(P/f"{n}.mp3"),"-af",f"atempo={speed:.5f}","-c:v","libx264","-preset","ultrafast","-tune","stillimage","-pix_fmt","yuv420p","-c:a","aac","-ar","44100","-ac","2","-shortest",str(clip))
        clips.append(f"file '{clip.name}'")
    (P/"concat.txt").write_text("\n".join(clips)+"\n")
    out=P/"YUMA-MORNING.mp4"
    run("ffmpeg","-loglevel","error","-y","-f","concat","-safe","0","-i",str(P/"concat.txt"),"-c","copy","-movflags","+faststart",str(out))
    seconds=round(duration(out),2)
    print(f"Episode duration: {seconds}s ({seconds/60:.2f} min)",flush=True)
    if "--preview" not in sys.argv and not 1140 <= seconds <= 1260:
        raise SystemExit("Not publishable: the episode must be 19–21 minutes")
    (P/"edition.json").write_text(json.dumps({"date":doc["date"],"seconds":seconds,"video":"latest.mp4","visual_style":"fullscreen-photos-v1","stories":[{k:s[k] for k in ("title","source","source_date","url")} for s in stories]},ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())
