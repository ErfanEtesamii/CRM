"""Turn HTML left over from the Didar import into plain text.

    python clean_html.py            preview only, changes nothing
    python clean_html.py --apply    save the old values to a backup file, then update
Run it from the backend folder.
"""
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from html.parser import HTMLParser

sys.path.insert(0, os.getcwd())

from sqlalchemy import text  # noqa: E402

from app.core.db import sessionmaker  # noqa: E402

COLUMNS = [("activities", "title"), ("activities", "description"), ("activities", "result"),
           ("notes", "body"), ("comments", "body"), ("pipeline_items", "title"), ("pipeline_items", "description")]
BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}
TAGS = "|".join(sorted(BLOCK | {"span", "a", "b", "strong", "i", "em", "u", "s", "img", "td", "th", "tbody", "font", "mention"}))
# only real tags count, so text such as «a<b» or an e-mail in <brackets> is left alone
HAS_HTML = rf"</?({TAGS})(\s[^<>]*)?/?>|&nbsp;|&zwnj;"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK:
            self.out.append("\n• " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        self.out.append(data)


def plain(value: str) -> str:
    p = _Text()
    p.feed(re.sub(r"</?[a-zA-Z][^<>]*$", "", value))   # a tag cut in half by the title length limit
    p.close()
    s = "".join(p.out).replace("\xa0", " ")
    s = re.sub(r"[ \t]*\n\s*", "\n", s)
    return s.strip()


async def main(apply: bool):
    async with sessionmaker()() as s:
        changes = []
        for table, col in COLUMNS:
            info = (await s.execute(text("select is_nullable from information_schema.columns where table_schema = current_schema() "
                                         "and table_name = :t and column_name = :c"), {"t": table, "c": col})).first()
            if not info:
                continue
            rows = (await s.execute(text(f"select id, {col} from {table} where {col} ~* :r"), {"r": HAS_HTML})).all()
            n = 0
            for rid, old in rows:
                new = plain(old)
                if col == "title":
                    new = " ".join(new.split())[:300] or old
                elif not new and info[0] == "YES":
                    new = None
                if new != old:
                    changes.append({"table": table, "column": col, "id": str(rid), "old": old, "new": new})
                    n += 1
            print(f"{table}.{col}: {n}")
        print("total:", len(changes))
        name = f"clean_html_{'backup' if apply else 'preview'}_{datetime.now():%Y%m%d_%H%M%S}.json"
        with open(name, "w", encoding="utf-8-sig") as f:
            json.dump(changes if apply else changes[:30], f, ensure_ascii=False, indent=1)
        if apply:
            for c in changes:
                await s.execute(text(f"update {c['table']} set {c['column']} = :v where id = :i"), {"v": c["new"], "i": c["id"]})
            await s.commit()
            print("updated. old values:", name)
        else:
            print("nothing changed. samples:", name)


asyncio.run(main("--apply" in sys.argv))
