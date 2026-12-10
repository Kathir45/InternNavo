"""Populate all internship skills with approved catalogue links and YouTube candidates.
Run from the project folder. Default: one search per unique skill, skip recent
searches, keep new video candidates pending for review. No API key is exported.
"""
import argparse, json, os, time, urllib.error
from contextlib import closing
from pathlib import Path
import server
import learning_resources as lr

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--domain',choices=sorted(server.P),help='Fetch only skills in one internship')
    p.add_argument('--max-videos',type=int,default=5,choices=range(1,11))
    p.add_argument('--limit',type=int,default=31,help='Maximum search requests in this run')
    p.add_argument('--refresh',action='store_true',help='Ignore seven-day search cache')
    p.add_argument('--approve',action='store_true',help='Publish discovered candidates automatically (not quality reviewed)')
    p.add_argument('--catalog-only',action='store_true',help='Export existing documentation/course catalogue without API calls')
    args=p.parse_args()
    if args.limit<1:p.error('--limit must be positive')
    if not os.getenv("DATABASE_URL"):server.init()
    skills=server.P[args.domain]['skills'] if args.domain else list(server.RESOURCES)
    count=0; failed=False
    if not args.catalog_only:
        if not os.getenv('YOUTUBE_API_KEY','').strip():print('Set YOUTUBE_API_KEY in .env first, or use --catalog-only.');return 1
        with closing(server.db()) as c:
            for skill in skills:
                if count>=args.limit:break
                last=c.execute('SELECT fetched_at FROM resource_fetches WHERE skill=?',(skill,)).fetchone()
                if last and not args.refresh and last[0]>time.time()-7*86400:
                    if args.approve:
                        with c:c.execute("UPDATE discovered SET status='approved' WHERE skill=? AND status='pending' AND fetched_at>=?",(skill,int(time.time())-lr.MAX_AGE))
                    print(f'{skill}: cached (use --refresh to search again)');continue
                try:
                    count+=1
                    items=lr.discover(skill,server.http_json,args.max_videos)
                    with c:
                        n=sum(lr.store(c,skill,i,args.approve) for i in items)
                        c.execute('INSERT OR REPLACE INTO resource_fetches VALUES(?,?)',(skill,int(time.time())))
                    print(f'{skill}: {n} video candidates saved',flush=True)
                except Exception as exc:
                    # Avoid printing URLs, request headers, or keys.
                    print(f'{skill}: search failed ({type(exc).__name__}, HTTP {getattr(exc,"code","unknown")}). Resume later; completed skills are cached.');failed=True;break
    # Export only authored static links (no transient API metadata or personal data).
    output=Path(__file__).resolve().parent/'course-resource-catalog.json'
    output.write_text(json.dumps({'domains':[{'id':p['id'],'title':p['title'],'skills':p['skills']} for p in server.PROGRAMS], 'resources':{s:[{'title':t,'url':u,'type':k} for t,u,k in r] for s,r in server.RESOURCES.items()}},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'{count} YouTube searches attempted. Static resource catalogue: {output.name}.')
    print('Open /skills to learn; new videos require Admin → Resources approval unless --approve was used.')
    return int(failed)
if __name__=='__main__':raise SystemExit(main())
