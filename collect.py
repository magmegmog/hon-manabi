import json, datetime, pathlib, urllib.request, urllib.parse, xml.etree.ElementTree as ET, hashlib, email.utils
from concurrent.futures import ThreadPoolExecutor
ROOT=pathlib.Path(__file__).resolve().parent
UTC=datetime.timezone.utc

def local(tag): return tag.rsplit('}',1)[-1]
def field(el,*names):
    for name in names:
        for c in el:
            if local(c.tag)==name and c.text and c.text.strip(): return c.text.strip()
    return ''
def date(s):
    try:
        try: d=email.utils.parsedate_to_datetime(s)
        except (ValueError,TypeError): d=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
        return d.replace(tzinfo=d.tzinfo or UTC).astimezone(UTC).isoformat()
    except Exception: return ''
def parse(raw, source):
    root=ET.fromstring(raw); rows=[]
    if local(root.tag) not in ('rss','RDF','feed'): raise ValueError('RSS/Atomではありません')
    for el in root.iter():
        if local(el.tag) not in ('item','entry'): continue
        title=field(el,'title'); link=field(el,'link')
        if not link:
            link=next((c.get('href','') for c in el if local(c.tag)=='link' and c.get('rel','alternate')=='alternate'),'')
        link=urllib.parse.urljoin(source['url'],link) if link else ''
        if not title or urllib.parse.urlsplit(link).scheme not in ('https','http'): continue
        p=urllib.parse.urlsplit(link); link=urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,p.query,''))
        rows.append(dict(id=hashlib.sha256(link.encode()).hexdigest()[:24],title=title,link=link,source=source['name'],category=source['category'],date=date(field(el,'pubDate','published','updated','date'))))
    return rows

def fetch(s):
    try:
        req=urllib.request.Request(s['url'],headers={'User-Agent':'HonManabi personal RSS reader/0.1'})
        with urllib.request.urlopen(req,timeout=20) as r: raw=r.read(5_000_001)
        if len(raw)>5_000_000: raise ValueError('フィードが大きすぎます')
        rows=parse(raw,s); return rows,dict(name=s['name'],ok=True,count=len(rows))
    except Exception as e: return [],dict(name=s['name'],ok=False,error=str(e))
def main():
    sources=json.loads((ROOT/'sources.json').read_text()); path=ROOT/'data.json'
    old=json.loads(path.read_text()) if path.exists() else {'items':[]}
    now=datetime.datetime.now(UTC).isoformat(); merged={r['id']:r for r in old['items'] if r['source'] in {s['name'] for s in sources}}
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(fetch,sources))
    for rows,status in results:
        for r in rows:
            r['first_seen']=merged.get(r['id'],{}).get('first_seen',now); merged[r['id']]=r
    items=sorted(merged.values(),key=lambda r:r['date'] or r['first_seen'],reverse=True)[:1500]
    out=dict(updated=now,items=items,status=[s for _,s in results]); tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(out,ensure_ascii=False),encoding='utf-8'); tmp.replace(path)
    print(json.dumps(out['status'],ensure_ascii=False,indent=2))
if __name__=='__main__': main()
