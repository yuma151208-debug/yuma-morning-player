import urllib.request, urllib.parse, xml.etree.ElementTree as ET, json, datetime, pathlib
from zoneinfo import ZoneInfo
scenes=[{"title":"オープニング","text":"おはようございます。YUMA MORNINGです。今回は公開RSSから取得したニュース見出しをお届けします。記事本文の検証や解説は行っていません。"}]
seen=set()
for title,q in [("国内ニュース","国内 政治 経済"),("国際ニュース","国際 世界"),("建築・不動産","建築 リフォーム 不動産"),("AI・科学","AI 科学 技術"),("スポーツ","野球 スポーツ")]:
    url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":q+" when:1d","hl":"ja","gl":"JP","ceid":"JP:ja"})
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req,timeout=20) as res: root=ET.fromstring(res.read())
        count=0
        for item in root.findall("./channel/item"):
            headline=item.findtext("title","")
            if not headline or headline in seen: continue
            seen.add(headline)
            scenes.append({"title":title,"text":"ニュースの見出しです。"+headline})
            count+=1
            if count>=4: break
    except Exception as e:
        print(title, str(e))
        scenes.append({"title":title,"text":"この分野のニュースは取得できませんでした。"})
scenes.append({"title":"エンディング","text":"以上、ニュース見出しの試験配信でした。詳しい内容は各報道機関の記事をご確認ください。"})
pathlib.Path("news-script.json").write_text(json.dumps(scenes,ensure_ascii=False),encoding="utf-8")
