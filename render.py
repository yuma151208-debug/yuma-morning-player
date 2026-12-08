import asyncio, subprocess, pathlib, json, os, datetime
from zoneinfo import ZoneInfo
import edge_tts
from PIL import Image, ImageDraw, ImageFont
P=pathlib.Path("output"); P.mkdir(exist_ok=True)
font="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
async def main():
    raw=json.loads(pathlib.Path(os.environ.get("SCRIPT_FILE","long-test.json")).read_text())
    scenes=[{"title":s["title"],"text":s["text"][j:j+168]} for s in raw for j in range(0,len(s["text"]),168)]
    clips=[]
    for i,s in enumerate(scenes):
        base=P/str(i)
        await edge_tts.Communicate(s["text"], "ja-JP-NanamiNeural" if i%2==0 else "ja-JP-KeitaNeural").save(str(base)+".mp3")
        im=Image.new("RGB",(1280,720),"#101e36"); d=ImageDraw.Draw(im)
        for y in range(720):
            d.line((0,y,1280,y),fill=(12+y//90,25+y//45,48+y//30))
        d.rectangle((0,0,1280,12),fill="#c9a45d")
        d.rectangle((0,640,1280,720),fill="#071224")
        d.rectangle((0,632,int(1280*(i+1)/len(scenes)),640),fill="#c9a45d")
        d.text((60,660),("女性キャスター" if i%2==0 else "男性キャスター")+"  /  "+str(i+1)+"・"+str(len(scenes)),font=ImageFont.truetype(font,24),fill="white")
        d.text((950,65),datetime.datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y.%m.%d"),font=ImageFont.truetype(font,28),fill="#e5c584")
        d.rectangle((45,255,1235,615),fill="#142944",outline="#536b86",width=2)
        d.text((60,55),"YUMA MORNING",font=ImageFont.truetype(font,55),fill="#e5c584")
        d.text((60,180),s["title"],font=ImageFont.truetype(font,48),fill="white")
        lines=[s["text"][j:j+28] for j in range(0,len(s["text"]),28)]
        if len(lines)>9: raise ValueError("Split long scenes into shorter paragraphs")
        d.multiline_text((60,280),"\n".join(lines),font=ImageFont.truetype(font,32),fill="white",spacing=12)
        im.save(str(base)+".png")
        clip=str(base)+".mp4"
        subprocess.run(["ffmpeg","-y","-loop","1","-i",str(base)+".png","-i",str(base)+".mp3","-c:v","libx264","-preset","ultrafast","-tune","stillimage","-pix_fmt","yuv420p","-c:a","aac","-r","12","-shortest",clip],check=True)
        clips.append("file '"+str(i)+".mp4'")
    (P/"concat.txt").write_text("\n".join(clips))
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(P/"concat.txt"),"-c","copy","-movflags","+faststart",str(P/"YUMA-MORNING.mp4")],check=True)
asyncio.run(main())
