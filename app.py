"""MindTrack: dependency-free WSGI web app backed by SQLite."""
import os, sqlite3, secrets, hashlib, hmac, html, csv, io, json, base64
from datetime import date, timedelta, time
from urllib.parse import parse_qs
from http.cookies import SimpleCookie
from pathlib import Path
from wsgiref.simple_server import make_server
ROOT=Path(__file__).parent
DB=os.environ.get('DATABASE_PATH',str(ROOT/'mindtrack.db'))
SECRET=os.environ.get('SECRET_KEY') or secrets.token_hex(32)
class Connection(sqlite3.Connection):
    def __exit__(self,*args):
        try: return super().__exit__(*args)
        finally: self.close()
def connect():
    d=sqlite3.connect(DB,factory=Connection); d.row_factory=sqlite3.Row; d.execute('PRAGMA foreign_keys=ON'); return d
def init():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    with connect() as d: d.executescript((ROOT/'schema.sql').read_text())
def esc(v): return html.escape(str(v if v is not None else ''),quote=True)
def hashpw(p,s=None):
    s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),600000).hex()
def token(u):
    raw=f'{u}:{secrets.token_hex(16)}'; return raw+':'+hmac.new(SECRET.encode(),raw.encode(),'sha256').hexdigest()
def auth(t):
    try:
        raw,sig=t.rsplit(':',1)
        if hmac.compare_digest(sig,hmac.new(SECRET.encode(),raw.encode(),'sha256').hexdigest()): return int(raw.split(':')[0])
    except (ValueError,AttributeError): pass
    return None
def nextid(d,table,col,u): return d.execute(f'SELECT COALESCE(MAX({col}),0)+1 FROM {table} WHERE user_id=?',(u,)).fetchone()[0]
def monday(day): return day-timedelta(days=day.weekday())
def day(v): return date.fromisoformat(v).isoformat()
def options(rows, key, label, selected=None): return ''.join(f'<option value="{esc(r[key])}"'+(' selected' if str(r[key])==str(selected) else '')+f'>{esc(r[label])}</option>' for r in rows)
def inp(n,label,typ='text',v='',extra=''): return f'<label>{label}<input name="{n}" type="{typ}" value="{esc(v)}" {extra}></label>'
def sel(n,label,opts): return f'<label>{label}<select name="{n}">{opts}</select></label>'
def form(action,body,csrf,button='Save'): return f'<form method="post" action="/{action}"><input type="hidden" name="csrf" value="{esc(csrf)}">{body}<button>{button}</button></form>'
def hidden(n,v): return f'<input type="hidden" name="{n}" value="{esc(v)}">'
def table(headers,rows): return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{esc(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def layout(body,u=None,msg='',path='/'):
    links=[('/', 'Overview','◈'),('/activities','Activities','≡'),('/goals','Goals','◎'),('/insights','Insights','↗'),('/export','CSV export','↓')]
    nav='<nav aria-label="Main navigation"><span class="nav-label">WORKSPACE</span>'+''.join(f'<a href="{url}"'+(' aria-current="page"' if path==url else '')+f'><span aria-hidden="true">{icon}</span>{name}</a>' for url,name,icon in links)+'</nav>' if u else ''
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>MindTrack</title><link rel="stylesheet" href="/style.css"><body class="{"workspace" if u else "guest"}"><header><a class="brand" href="/"><span class="logo">M</span><span>MindTrack<small>PERSONAL ANALYTICS</small></span></a>{nav}<div class="sidebar-note">Your activity. Your progress.</div></header><main><div class="eyebrow">PERSONAL WELLBEING / {esc(path.strip("/").upper() or "OVERVIEW")}</div>{("<aside>"+esc(msg)+"</aside>") if msg else ""}{body}<footer>MindTrack · Personal analytics, not medical advice.</footer></main></body></html>'
def trend_chart(checks):
    rows=list(reversed(checks[:14]))
    if not rows: return '<p>No check-ins yet. Record your first rating to see trends.</p>'
    w,h=640,220
    x=lambda i: 40+i*570/max(1,len(rows)-1)
    y=lambda v: 185-(v-1)*40
    svg=['<svg class="trend" viewBox="0 0 640 220" role="img" aria-label="Mood and energy ratings over the latest 14 recorded days">']
    for v in range(1,6): svg.append(f'<path d="M40 {y(v)} H610" stroke="#dce6e5"/><text x="15" y="{y(v)+4}">{v}</text>')
    for col,color in [('mood_rating','#087d70'),('energy_rating','#6976c9')]:
        svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" points="'+ ' '.join(f'{x(i):.1f},{y(r[col])}' for i,r in enumerate(rows))+'"/>')
        for i,r in enumerate(rows): svg.append(f'<circle cx="{x(i)}" cy="{y(r[col])}" r="4" fill="{color}"><title>{esc(r["check_in_date"])}: {r[col]}</title></circle>')
    for i in sorted(set([0,len(rows)//2,len(rows)-1])): svg.append(f'<text x="{x(i)}" y="209" text-anchor="middle">{esc(rows[i]["check_in_date"][5:])}</text>')
    return ''.join(svg)+'</svg><div class="legend"><span>● Mood</span><span>● Energy</span></div>'
def analytics(d,u):
    return d.execute('''WITH days AS (SELECT DISTINCT user_id,activity_type_id,activity_date FROM activity_log WHERE user_id=?) SELECT t.type_name, SUM(CASE WHEN a.activity_date IS NOT NULL THEN 1 ELSE 0 END) AS n_with, AVG(CASE WHEN a.activity_date IS NOT NULL THEN c.mood_rating END) AS mood_with, AVG(CASE WHEN a.activity_date IS NULL THEN c.mood_rating END) AS mood_without, AVG(CASE WHEN a.activity_date IS NOT NULL THEN c.energy_rating END) AS energy_with, AVG(CASE WHEN a.activity_date IS NULL THEN c.energy_rating END) AS energy_without, SUM(CASE WHEN a.activity_date IS NULL THEN 1 ELSE 0 END) AS n_without FROM activity_type t JOIN daily_check_in c ON c.user_id=t.user_id LEFT JOIN days a ON a.user_id=t.user_id AND a.activity_type_id=t.activity_type_id AND a.activity_date=c.check_in_date WHERE t.user_id=? GROUP BY t.activity_type_id,t.type_name ORDER BY mood_with DESC''',(u,u)).fetchall()
def goals(d,u):
    return d.execute('''SELECT g.*,COALESCE(c.category_name,t.type_name) AS name,COALESCE((SELECT SUM(l.duration_minutes) FROM activity_log l JOIN activity_type a ON a.user_id=l.user_id AND a.activity_type_id=l.activity_type_id WHERE l.user_id=g.user_id AND l.activity_date>=g.week_start_date AND l.activity_date<date(g.week_start_date,'+7 days') AND (g.activity_type_id=l.activity_type_id OR g.category_id=a.category_id)),0) AS completed FROM weekly_goal g LEFT JOIN activity_category c ON c.category_id=g.category_id LEFT JOIN activity_type t ON t.user_id=g.user_id AND t.activity_type_id=g.activity_type_id WHERE g.user_id=? ORDER BY g.week_start_date DESC''',(u,)).fetchall()
def seed(d,u):
    for i,(n,c) in enumerate([('Walking',1),('Studying',2),('Reading',6),('Socializing',3)],1): d.execute('INSERT INTO activity_type VALUES (?,?,?,?,0)',(u,i,c,n))
    today=date.today()
    for i in range(28):
        dt=(today-timedelta(days=i)).isoformat(); mood=4 if i%3 else 3
        d.execute('INSERT INTO daily_check_in VALUES (?,?,?,?,?)',(u,dt,mood,4 if i%2 else 3,'Synthetic demo'))
        d.execute('INSERT INTO activity_log VALUES (?,?,?,?,?,?,?)',(u,i+1,i%4+1,dt,'09:00',30+i%5*15,'Synthetic demo'))
    d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)',(u,1,monday(today).isoformat(),150,1,None))
def application(env,start):
    path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); cookies=SimpleCookie(); cookies.load(env.get('HTTP_COOKIE','')); tok=cookies['session'].value if 'session' in cookies else ''; u=auth(tok); csrf=tok.split(':')[1] if u else (cookies['guest'].value if 'guest' in cookies else secrets.token_hex(16)); headers=[]
    def respond(body,status='200 OK',ctype='text/html; charset=utf-8',extra=()):
        start(status,[('Content-Type',ctype),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")]+headers+list(extra)); return [body.encode() if isinstance(body,str) else body]
    def redirect(where='/'): return respond('', '303 See Other',extra=[('Location',where)])
    def cookie(name,value): headers.append(('Set-Cookie',f'{name}={value}; Path=/; HttpOnly; SameSite=Lax'+('; Secure' if os.environ.get('HTTPS_ONLY')=='1' else '')))
    if path=='/style.css': return respond((ROOT/'static/style.css').read_bytes(),ctype='text/css')
    q={k:v[-1] for k,v in parse_qs(env.get('QUERY_STRING',''),keep_blank_values=True).items()}; f={}; msg=''
    if method=='POST':
        try:
            size=int(env.get('CONTENT_LENGTH') or 0)
            if size>65536: return respond('Request too large','413 Payload Too Large')
            f={k:v[-1] for k,v in parse_qs(env['wsgi.input'].read(size).decode(),keep_blank_values=True).items()}
            if not hmac.compare_digest(f.get('csrf',''),csrf): return respond('Invalid form token','403 Forbidden')
        except (ValueError,UnicodeError): return respond('Invalid request','400 Bad Request')
    with connect() as d:
        try:
            if not u:
                cookie('guest',csrf)
                if method=='POST' and path in ('/register','/login','/demo'):
                    name=f.get('name','').strip(); pw=f.get('password','')
                    if path=='/demo': name='Demo-'+secrets.token_hex(6); pw=secrets.token_hex(24)
                    if path in ('/register','/demo'):
                        if not 1<=len(name)<=60 or not 8<=len(pw)<=128: raise ValueError('Use a name and a password of 8–128 characters.')
                        uid=d.execute('INSERT INTO user_profile(profile_name,password_hash) VALUES (?,?)',(name,hashpw(pw))).lastrowid
                        if path=='/demo': seed(d,uid)
                    else:
                        r=d.execute('SELECT * FROM user_profile WHERE profile_name=?',(name,)).fetchone()
                        if not r or not hmac.compare_digest(r['password_hash'],hashpw(pw,r['password_hash'].split(':')[0])): raise ValueError('Invalid credentials.')
                        uid=r['user_id']
                    cookie('session',token(uid)); return redirect()
                return respond(layout('<h1>Understand your daily patterns.</h1><p>Track activities, mood and energy, and see your progress.</p><div class="grid"><section><h2>Sign in</h2>'+form('login',inp('name','Profile name',extra='required')+inp('password','Password','password',extra='required'),csrf,'Sign in')+'</section><section><h2>Create profile</h2>'+form('register',inp('name','Profile name',extra='required')+inp('password','Password','password',extra='required minlength="8"'),csrf,'Create profile')+'</section></div><section><h2>Explore synthetic data</h2>'+form('demo','',csrf,'Launch demo')+'</section>'))
            if method=='POST':
                if path=='/logout': cookie('session',''); return redirect()
                if path=='/type':
                    name=f['name'].strip()
                    if not 1<=len(name)<=100: raise ValueError('Enter an activity name of 1–100 characters.')
                    if f.get('id'): d.execute('UPDATE activity_type SET type_name=?,category_id=? WHERE user_id=? AND activity_type_id=?',(name,int(f['category']),u,int(f['id'])))
                    else: d.execute('INSERT INTO activity_type VALUES (?,?,?,?,0)',(u,nextid(d,'activity_type','activity_type_id',u),int(f['category']),name))
                elif path=='/archive':
                    i=int(f['id']); used=d.execute('SELECT 1 FROM activity_log WHERE user_id=? AND activity_type_id=? UNION SELECT 1 FROM weekly_goal WHERE user_id=? AND activity_type_id=?',(u,i,u,i)).fetchone()
                    if used: d.execute('UPDATE activity_type SET is_archived=1 WHERE user_id=? AND activity_type_id=?',(u,i))
                    else: d.execute('DELETE FROM activity_type WHERE user_id=? AND activity_type_id=?',(u,i))
                elif path=='/log':
                    i=int(f['type']); old=f.get('id'); r=d.execute('SELECT is_archived FROM activity_type WHERE user_id=? AND activity_type_id=?',(u,i)).fetchone()
                    if not r or (r[0] and not (old and d.execute('SELECT 1 FROM activity_log WHERE user_id=? AND log_id=? AND activity_type_id=?',(u,int(old),i)).fetchone())): raise ValueError('Select an active activity type.')
                    vals=(i,day(f['date']),time.fromisoformat(f['time']).isoformat(timespec='minutes'),int(f['minutes']),f.get('notes',''))
                    lid=int(old) if old else nextid(d,'activity_log','log_id',u)
                    if old:
                        if not d.execute('UPDATE activity_log SET activity_type_id=?,activity_date=?,start_time=?,duration_minutes=?,notes=? WHERE user_id=? AND log_id=?',(*vals,u,lid)).rowcount: raise ValueError('Activity not found.')
                        d.execute('DELETE FROM activity_log_tag WHERE user_id=? AND log_id=?',(u,lid))
                    else: d.execute('INSERT INTO activity_log VALUES (?,?,?,?,?,?,?)',(u,lid,*vals))
                    for tag in {x.strip().casefold():x.strip() for x in f.get('tags','').split(',') if x.strip()}.values():
                        d.execute('INSERT OR IGNORE INTO activity_tag VALUES (?,?,?)',(u,nextid(d,'activity_tag','tag_id',u),tag)); tid=d.execute('SELECT tag_id FROM activity_tag WHERE user_id=? AND tag_name=?',(u,tag)).fetchone()[0]; d.execute('INSERT INTO activity_log_tag VALUES (?,?,?)',(u,lid,tid))
                elif path=='/delete-log': d.execute('DELETE FROM activity_log WHERE user_id=? AND log_id=?',(u,int(f['id'])))
                elif path=='/checkin': d.execute('INSERT INTO daily_check_in VALUES (?,?,?,?,?) ON CONFLICT(user_id,check_in_date) DO UPDATE SET mood_rating=excluded.mood_rating,energy_rating=excluded.energy_rating,comment=excluded.comment',(u,day(f['date']),int(f['mood']),int(f['energy']),f.get('comment','')))
                elif path=='/goal':
                    kind,i=f['target'].split(':'); vals=(day(f['week']),int(f['minutes']),int(i) if kind=='c' else None,int(i) if kind=='t' else None)
                    if f.get('id'): d.execute('UPDATE weekly_goal SET week_start_date=?,target_minutes=?,category_id=?,activity_type_id=? WHERE user_id=? AND goal_id=?',(*vals,u,int(f['id'])))
                    else: d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)',(u,nextid(d,'weekly_goal','goal_id',u),*vals))
                elif path=='/delete-goal': d.execute('DELETE FROM weekly_goal WHERE user_id=? AND goal_id=?',(u,int(f['id'])))
                else: return respond('Not found','404 Not Found')
                return redirect('/goals' if 'goal' in path else '/' if path=='/checkin' else '/activities')
        except (ValueError,KeyError,sqlite3.IntegrityError,AssertionError) as e:
            d.rollback(); return respond(layout('<h1>Unable to save</h1><p>'+esc(str(e) or 'Required field missing')+'</p><a href="/">Return to dashboard</a>',u),'400 Bad Request')
        today=date.today(); week=monday(today).isoformat(); cats=d.execute('SELECT * FROM activity_category').fetchall(); types=d.execute('SELECT * FROM activity_type WHERE user_id=? ORDER BY type_name',(u,)).fetchall(); active=[r for r in types if not r['is_archived']]; co=options(cats,'category_id','category_name'); to=options(active,'activity_type_id','type_name'); gs=goals(d,u)
        if path=='/export':
            out=io.StringIO(); w=csv.writer(out); w.writerow(['date','time','activity','minutes','notes']); w.writerows([[(chr(39)+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v) for v in row] for row in d.execute('SELECT l.activity_date,l.start_time,t.type_name,l.duration_minutes,l.notes FROM activity_log l JOIN activity_type t USING(user_id,activity_type_id) WHERE l.user_id=? ORDER BY l.activity_date',(u,))]); return respond(out.getvalue(),ctype='text/csv',extra=[('Content-Disposition','attachment; filename="mindtrack.csv"')])
        if path=='/activities':
            body='<h1>Activities</h1><div class="grid"><section><h2>Activity types</h2>'+form('type',inp('name','Name',extra='required')+sel('category','Category',co),csrf,'Add type')
            for r in types:
                body+='<details><summary>'+esc(r['type_name'])+(' (archived)' if r['is_archived'] else '')+'</summary>'+form('type',hidden('id',r['activity_type_id'])+inp('name','Name',v=r['type_name'],extra='required')+sel('category','Category',options(cats,'category_id','category_name',r['category_id'])),csrf,'Update')+form('archive',hidden('id',r['activity_type_id']),csrf,'Delete / archive')+'</details>'
            body+='</section><section><h2>Log activity</h2>'+form('log',sel('type','Activity',to)+inp('date','Date','date',today,'required')+inp('time','Start','time','09:00','required')+inp('minutes','Minutes','number',30,'min="1" max="1440" required')+inp('notes','Notes')+inp('tags','Tags (comma separated)'),csrf)+'</section></div><section><h2>Activity history</h2><form class="filters" method="get">'+inp('from','From','date',q.get('from',''))+inp('to','To','date',q.get('to',''))+sel('category','Category','<option value="">All</option>'+options(cats,'category_id','category_name',q.get('category')))+sel('type','Type','<option value="">All</option>'+options(types,'activity_type_id','type_name',q.get('type')))+inp('tag','Tag',v=q.get('tag',''))+'<button>Filter</button></form>'
            sql='SELECT l.*,t.type_name,(SELECT group_concat(a.tag_name) FROM activity_log_tag j JOIN activity_tag a USING(user_id,tag_id) WHERE j.user_id=l.user_id AND j.log_id=l.log_id) tags FROM activity_log l JOIN activity_type t USING(user_id,activity_type_id) WHERE l.user_id=?'; args=[u]
            for k,clause in [('from','l.activity_date>=?'),('to','l.activity_date<=?'),('category','t.category_id=?'),('type','t.activity_type_id=?'),('tag','EXISTS(SELECT 1 FROM activity_log_tag j JOIN activity_tag a USING(user_id,tag_id) WHERE j.user_id=l.user_id AND j.log_id=l.log_id AND a.tag_name=?)')]:
                if q.get(k): sql+=' AND '+clause; args.append(q[k])
            for r in d.execute(sql+' ORDER BY activity_date DESC,start_time DESC',args):
                body+='<details><summary>'+esc(f"{r['activity_date']} · {r['type_name']} · {r['duration_minutes']} min")+'</summary>'+form('log',hidden('id',r['log_id'])+sel('type','Activity',options([x for x in types if not x['is_archived'] or x['activity_type_id']==r['activity_type_id']],'activity_type_id','type_name',r['activity_type_id']))+inp('date','Date','date',r['activity_date'])+inp('time','Time','time',r['start_time'])+inp('minutes','Minutes','number',r['duration_minutes'])+inp('notes','Notes',v=r['notes'])+inp('tags','Tags',v=r['tags']),csrf,'Update')+form('delete-log',hidden('id',r['log_id']),csrf,'Delete')+'</details>'
            body+='</section>'
        elif path=='/goals':
            def targets(selected=''):
                return ''.join(f'<option value="{k}:{r[id]}"'+(' selected' if selected==f'{k}:{r[id]}' else '')+f'>{label}: {esc(r[n])}</option>' for k,rs,id,n,label in [('c',cats,'category_id','category_name','Category'),('t',[r for r in types if not r['is_archived'] or selected==f"t:{r['activity_type_id']}"],'activity_type_id','type_name','Activity')] for r in rs)
            body='<h1>Weekly goals</h1><section>'+form('goal',sel('target','Target',targets())+inp('week','Week starting Monday','date',week,'required')+inp('minutes','Target minutes','number',150,'min="1" required'),csrf,'Add goal')+'</section>'
            for g in gs:
                target=f"c:{g['category_id']}" if g['category_id'] else f"t:{g['activity_type_id']}"; body+=f'<section><h2>{esc(g["name"])}</h2><p>{g["week_start_date"]} · {g["completed"]} / {g["target_minutes"]} min · {"Met" if g["completed"]>=g["target_minutes"] else str(g["target_minutes"]-g["completed"])+" min remaining"}</p><progress value="{g["completed"]}" max="{g["target_minutes"]}"></progress>'+form('goal',hidden('id',g['goal_id'])+sel('target','Target',targets(target))+inp('week','Week','date',g['week_start_date'])+inp('minutes','Minutes','number',g['target_minutes']),csrf,'Update')+form('delete-goal',hidden('id',g['goal_id']),csrf,'Delete')+'</section>'
        elif path in ('/','/insights'):
            period=q.get('period','week'); startdate=week if period!='month' else today.replace(day=1).isoformat(); enddate=(monday(today)+timedelta(days=7)).isoformat() if period!='month' else (today.replace(day=28)+timedelta(days=4)).replace(day=1).isoformat()
            sums=d.execute('SELECT c.category_name,SUM(l.duration_minutes) minutes FROM activity_log l JOIN activity_type t USING(user_id,activity_type_id) JOIN activity_category c USING(category_id) WHERE l.user_id=? AND l.activity_date>=? AND l.activity_date<? GROUP BY c.category_name ORDER BY minutes DESC',(u,startdate,enddate)).fetchall(); checks=d.execute('SELECT * FROM daily_check_in WHERE user_id=? ORDER BY check_in_date DESC',(u,)).fetchall(); dates={r[0] for r in d.execute('SELECT DISTINCT activity_date FROM activity_log WHERE user_id=?',(u,))}; cursor=today if today.isoformat() in dates else today-timedelta(days=1); streak=0
            while cursor.isoformat() in dates: streak+=1; cursor-=timedelta(days=1)
            avg=lambda col,lo,hi:d.execute(f'SELECT AVG({col}) FROM daily_check_in WHERE user_id=? AND check_in_date>=? AND check_in_date<?',(u,lo,hi)).fetchone()[0]
            mood=avg('mood_rating',week,(monday(today)+timedelta(days=7)).isoformat()); prev=avg('mood_rating',(monday(today)-timedelta(days=7)).isoformat(),week); energy=avg('energy_rating',week,(monday(today)+timedelta(days=7)).isoformat()); fmt=lambda x:'—' if x is None else f'{x:.2f}'
            body='<h1>'+('Wellbeing insights' if path=='/insights' else 'Wellbeing overview')+'</h1><p class="subtitle">Personal patterns from your own records.</p><div class="metrics">'+''.join(f'<section><small>{n}</small><strong>{v}</strong></section>' for n,v in [('Period activity',f'{sum(r[1] for r in sums)/60:.1f} h'),('Weekly mood',fmt(mood)),('Weekly energy',fmt(energy)),('Activity streak',f'{streak} days')])+'</div><section><h2>Time by category</h2><a href="?period=week">This week</a> · <a href="?period=month">This month</a>'
            for r in sums: body+=f'<p>{esc(r[0])} · {r[1]} min</p><progress value="{r[1]}" max="{max(x[1] for x in sums)}"></progress>'
            body+='</section><section><h2>Mood &amp; energy trends</h2><p class="subtitle">Latest 14 recorded check-in days</p>'+trend_chart(checks)+'</section><div class="grid"><section><h2>Daily check-in</h2>'+form('checkin',inp('date','Date','date',today,'required')+inp('mood','Mood (1–5)','number',3,'min="1" max="5" required')+inp('energy','Energy (1–5)','number',3,'min="1" max="5" required')+inp('comment','Comment'),csrf)+'</section><section><h2>Weekly change</h2><p>Mood change: '+fmt(None if mood is None or prev is None else mood-prev)+'</p>'+table(['Date','Mood','Energy'],[(r['check_in_date'],r['mood_rating'],r['energy_rating']) for r in checks[:14]])+'</section></div>'
            overview_body=body; a=analytics(d,u); body+='<section><h2>Activity associations</h2><p>Distinct check-in days; association is not causation.</p>'+table(['Activity','Days with','Mood with','Mood without','Energy with','Energy without','Days without'],[(r[0],r[1],fmt(r[2]),fmt(r[3]),fmt(r[4]),fmt(r[5]),r[6]) for r in a])+'</section><section><h2>Recommendations</h2>'
            for g in gs:
                if g['week_start_date']==week and g['completed']<g['target_minutes']: body+=f'<p>Consider {esc(g["name"])}: {g["target_minutes"]-g["completed"]} minutes remaining this week.</p>'
            for r in a:
                if r[1]>=3 and r[6]>=3 and r[2]>r[3]: body+=f'<p>{esc(r[0])} is associated with higher recorded mood ({fmt(r[2])} vs {fmt(r[3])}). Consider repeating it if appropriate.</p>'
            body+='<p>More check-ins improve the usefulness of comparisons.</p></section>'
            if path=='/': body=overview_body+'<section><h2>Weekly goal progress</h2>'+''.join(f'<p>{esc(g["name"])} · {g["completed"]} / {g["target_minutes"]} min</p><progress value="{g["completed"]}" max="{g["target_minutes"]}"></progress>' for g in gs if g['week_start_date']==week)+'<p><a href="/goals">Manage goals</a> · <a href="/insights">Explore activity insights</a></p></section>'
        else: return respond('Not found','404 Not Found')
        body+=form('logout','',csrf,'Sign out'); return respond(layout(body,u,path=path))
init()
if __name__=='__main__':
    with make_server('0.0.0.0',int(os.environ.get('PORT','8000')),application) as server: print('MindTrack running at http://localhost:'+os.environ.get('PORT','8000'),flush=True); server.serve_forever()
