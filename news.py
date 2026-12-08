import urllib.request, urllib.parse, xml.etree.ElementTree as ET, json, datetime, pathlib
from zoneinfo import ZoneInfo
scenes=[{"title":"オープニング","text":"おはようございます。YUMA MORNINGです。今回は公開RSSから取得したニュース見出しをお届けします。記事本文の検証や解説は行っていません。"}]
seen=set()
for title,q in [("国内ニュース","国内 政治 経済"),("国際ニュース","国際 世界"),("建築・不動産","建築 リフォーム 不動産"),("AI・科学","AI 科学 技術"),("スポーツ","野球 スポーツ"),("経営・起業","経営 起業 中小企業"),("車・バイク","自動車 バイク"),("科学・歴史","科学 歴史 研究")]:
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
            if count>=6: break
    except Exception as e:
        print(title, str(e))
        scenes.append({"title":title,"text":"この分野のニュースは取得できませんでした。"})
# Original evergreen practical segments, not claims about the current news.
lessons=[
("営業","訪問営業では、最初から商品の説明を始めるより、相手が何を気にしているかを確認することが重要です。例えば外壁の汚れが気になるのか、雨漏りが心配なのか、費用の見通しが立たないのかによって、必要な説明は変わります。質問した後は相手の答えを要約し、認識が合っているか確認しましょう。契約を急がせず、比較検討の時間を尊重することも大切です。"),
("建築","外壁の点検では、塗膜の劣化と下地の不具合を区別する必要があります。表面の色あせだけでは内部の状態は判断できません。ひび割れや目地の状態、雨水の侵入経路を確認し、必要に応じて専門家に調査を依頼します。見積もりでは施工面積、下地処理、塗料の仕様、足場、保証の範囲を分けて説明すると比較しやすくなります。"),
("経営","売上と利益、現金の残高は別の指標です。売上が増えても材料費や外注費が増えれば利益が減ることがあります。また、入金が遅れると帳簿上は黒字でも支払いが難しくなる場合があります。案件ごとに粗利益を把握し、月ごとの入出金予定を整理して、余裕資金を確保することが経営管理の基本です。"),
("心理学","確証バイアスとは、自分の考えを支持する情報を優先して集めたり解釈したりする傾向です。営業で断られた理由を決めつけると、別の改善点を見落とすかもしれません。自分の仮説と反対の証拠を一つ探す、事実と解釈を分けて記録する、といった工夫が役立ちます。ただし、こうした工夫で偏りが完全になくなるわけではありません。"),
("AI活用","生成AIの回答は、自然な文章でも事実とは限りません。仕事で使うときは、数字や契約条件、製品仕様を一次資料と照合しましょう。個人情報を入力する前に利用規約や会社のルールを確認することも必要です。文章の下書きや比較表の作成など、間違いを人間が確認しやすい仕事から始めると運用しやすくなります。"),
("野球","投手の振り返りでは、失点だけでなく、狙ったコースへの投球、カウントの作り方、次の一球への切り替えを記録すると具体的な改善につながります。結果は相手の技術や守備にも左右されるため、自分で調整できる行動と結果を分けて考えましょう。練習では一度に多くの課題を追わず、優先順位を決める方法もあります。"),
("情報の見極め","ニュースや都市伝説を検討するときは、最初に発信者と公開日を確認します。画像や動画は別の出来事から転用される場合があるため、元の文脈を探しましょう。複数の記事が同じ発表を引用しているだけなら、独立した裏付けとは言えません。確認できた事実、推測、未確認の主張を区別することが大切です。"),
("不動産","物件の価格だけでなく、修繕費、税金、保険、空室期間などの費用を考える必要があります。立地を評価するときは交通アクセスだけでなく、生活施設や災害リスクも確認しましょう。収益の試算は一つの楽観的な条件に頼らず、費用が増えたり収入が減ったりする場合も想定すると判断材料が増えます。")
]
for title,body in lessons:
    scenes.append({"title":"実践講座・"+title,"text":body})
scenes.append({"title":"エンディング","text":"以上、ニュース見出しの試験配信でした。詳しい内容は各報道機関の記事をご確認ください。"})
pathlib.Path("news-script.json").write_text(json.dumps(scenes,ensure_ascii=False),encoding="utf-8")
