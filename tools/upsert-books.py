#!/usr/bin/env python3
"""upsert-books.py — 英雄所见站 DATA 条目注入/更新(durable,替代易失 /tmp n80-gen)

用法: python3 tools/upsert-books.py <manifest.json>
manifest op 字段:
  id      站内书 id(已存在=更新,否则追加)
  name/author/cat/series/link  meta(author 格式"作者 · 译者 译")
  label   editions[0].label("译者 · 出版社")
  rating  editions[0].rating("" 或 "top1 N 人划线")
  rawdir  素材库 raw 目录(含 <bid>-chapters.json + <bid>-merged.json)
  bookId  微信读书 bookId
  exclude_uids  附文章 uid 列表(译序/导读,排除)
数据源: merged.json 全池(=站 pool 口径);items 按 o(章表序)升序、同章 n 降序。
"""
import json, re, sys

path_manifest = sys.argv[1]
HTML = "docs/index.html"
CH_FMT_万 = lambda n: (f"{n/10000:.1f} 万" if n >= 10000 else str(n)).replace(".0 ", " ")

ops = json.load(open(path_manifest))
s = open(HTML).read()
m = re.search(r"const DATA = (.*?);\s*</script>", s, re.S)
if not m:
    sys.exit("DATA 块未找到")
data = json.loads(m.group(1))
books = data["books"]

for op in ops:
    excl = set(op.get("exclude_uids", []))
    raw = op.get("rawdir")
    if op.get("pool_json"):
        # 海伯利安系 merge-book.ts 产物:{order,chUid,title,text,main,alt,max} 平铺行
        rows = [r for r in json.load(open(op["pool_json"])) if r.get("text")]
        items = [{"c": r.get("title") or f"uid{r['chUid']}", "o": r["order"], "n": r.get("max") or 0, "t": r["text"]} for r in rows]
        items.sort(key=lambda x: (x["o"], -x["n"]))
    else:
        chapters = {c["chapterUid"]: c for c in json.load(open(f"{raw}/{op['bookId']}-chapters.json"))["chapters"]}
        pool = [it for it in json.load(open(f"{raw}/{op['bookId']}-merged.json")) if it["chapterUid"] not in excl and it.get("markText")]

        def lab(u):
            c = chapters.get(u)
            return (c.get("title") or f"第{(c or {}).get('chapterIdx', u)}章") if c else f"uid{u}"

        items = [{"c": lab(it["chapterUid"]), "o": chapters.get(it["chapterUid"], {}).get("chapterIdx", it["chapterUid"]),
                  "n": it.get("totalCount") or 0, "t": it["markText"]} for it in pool]
        items.sort(key=lambda x: (x["o"], -x["n"]))
    top1 = max((i["n"] for i in items), default=0)
    rating = op.get("rating") or (f"top1 {CH_FMT_万(top1)}人划线" if top1 else "")
    entry = {"id": op["id"], "name": op["name"], "author": op["author"], "cat": op["cat"],
             "series": op.get("series"), "link": op["link"], "x_on": False,
             "editions": [{"label": op["label"], "pool": len(items), "rating": rating, "items": items}], "x": []}
    for i, b in enumerate(books):
        if b["id"] == op["id"]:
            old = b["editions"][0]["pool"] if b.get("editions") else 0
            books[i] = entry
            print(f"updated {op['id']}: {old} → {len(items)} 条")
            break
    else:
        books.append(entry)
        print(f"appended {op['id']}: {len(items)} 条 (top1 {top1})")

new_data = json.dumps(data, ensure_ascii=False, separators=(", ", ": "))
open(HTML, "w").write(s[:m.start(1)] + new_data + s[m.end(1):])
total = sum(e["editions"][0]["pool"] for e in books if e.get("editions"))
print(f"OK books={len(books)} 总条数={total}")
