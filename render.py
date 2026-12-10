import asyncio, json, os, pathlib, re, subprocess, datetime, sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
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

def slide(path, doc, s, idx, phase, turn, count):
    im = Image.new("RGB", (1280, 720))
    d = ImageDraw.Draw(im)
    for y in range(720):
        d.line((0,y,1280,y), fill=(10+y//120,20+y//80,39+y//45))
    accent = COLORS[idx % len(COLORS)]
    d.rectangle((0,0,1280,8), fill=accent)
    label(d,(54,31),"YUMA MORNING",33,accent,True)
    label(d,(1224,36),doc["date"].replace("-","."),24,"#B3C5DA",anchor="ra")
    label(d,(56,104),f"{idx+1:02d}  /  {s['category']}",22,accent,True)
    label(d,(55,146),wrap(d,s["title"],font(40,True),1150),40,bold=True)
    d.rounded_rectangle((54,258,572,591),radius=20,fill="#172944",outline="#324967",width=2)
    label(d,(80,279),PHASES[phase],24,accent,True)
    label(d,(81,338),wrap(d,s["parts"][phase]["screen"],font(34,True),465),34,bold=True)
    d.rounded_rectangle((601,258,1225,591),radius=20,fill="#13253D",outline="#324967",width=2)
    g = s["graphic"]
    label(d,(625,279),g["title"],24,accent,True)
    items = g["items"]
    if g["kind"] == "bars":
        max_abs = max([abs(float(v)) for _,v in items]+[1])
        d.line((981,329,981,553),fill="#8198B8",width=2)
        for i,(name,val) in enumerate(items):
            y = 345+i*63
            x = 981+int(152*float(val)/max_abs)
            label(d,(628,y+1),name,23)
            d.rounded_rectangle((min(x,981),y+4,max(x,981)+2,y+32),radius=4,fill=accent if float(val)>=0 else "#F1959B")
            label(d,(1190,y+2),f"{float(val):+g}",22,anchor="ra")
    else:
        w = (556-(len(items)-1)*28)//len(items)
        for i,(name,value) in enumerate(items):
            x = 627+i*(w+28)
            d.rounded_rectangle((x,367,x+w,521),radius=12,fill="#20415C",outline=accent,width=2)
            label(d,(x+12,385),wrap(d,name,font(22,True),w-22),22,accent,True)
            label(d,(x+12,431),wrap(d,value,font(23),w-22),23)
            if i+1<len(items):
                d.line((x+w+4,445,x+w+22,445),fill=accent,width=3)
                d.polygon(((x+w+17,438),(x+w+25,445),(x+w+17,452)),fill=accent)
    label(d,(56,619),f"出典：{s['source']}   {s['source_date']}",19,"#AFC3DB")
    label(d,(1224,619),"女性キャスター" if turn%2==0 else "男性キャスター",19,"#AFC3DB",anchor="ra")
    d.rectangle((55,675,1225,680),fill="#304661")
    d.rectangle((55,675,55+1170*(turn+1)//count,680),fill=accent)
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
    (P/"edition.json").write_text(json.dumps({"date":doc["date"],"seconds":seconds,"video":"latest.mp4","stories":[{k:s[k] for k in ("title","source","source_date","url")} for s in stories]},ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())
