import os,tempfile,unittest,io,re,urllib.parse,sqlite3
from pathlib import Path
TEMP=tempfile.TemporaryDirectory(); os.environ['DATABASE_PATH']=str(Path(TEMP.name)/'test.db'); os.environ['SECRET_KEY']='test-only'; import app
class Test(unittest.TestCase):
 def request(self,path='/',data=None,cookies=None):
  raw=urllib.parse.urlencode(data or {}).encode(); p,_,q=path.partition('?'); result={}; env={'PATH_INFO':p,'QUERY_STRING':q,'REQUEST_METHOD':'POST' if data is not None else 'GET','CONTENT_LENGTH':str(len(raw)),'wsgi.input':io.BytesIO(raw),'HTTP_COOKIE':'; '.join(f'{k}={v}' for k,v in (cookies or {}).items())}
  def start(s,h): result['status']=s; result['headers']=h
  result['body']=b''.join(app.application(env,start)).decode(); return result
 def login(self):
  r=self.request(); guest=next(v.split(';')[0].split('=',1)[1] for k,v in r['headers'] if k=='Set-Cookie'); r=self.request('/demo',{'csrf':guest},{'guest':guest}); self.assertTrue(r['status'].startswith('303')); session=next(v.split(';')[0].split('=',1)[1] for k,v in r['headers'] if k=='Set-Cookie' and v.startswith('session=')); return {'session':session},session.split(':')[1]
 def test_workflow(self):
  c,t=self.login(); u=app.auth(c['session']); today=app.date.today().isoformat(); week=app.monday(app.date.today()).isoformat()
  def post(p,**v): return self.request(p,{'csrf':t,**v},c)
  for p in ['/','/activities','/goals','/insights?period=month','/export']: self.assertTrue(self.request(p,cookies=c)['status'].startswith('200'),p)
  self.assertTrue(post('/type',name='Cycling',category=1)['status'].startswith('303'))
  self.assertTrue(post('/log',type=5,date=today,time='12:00',minutes=45,notes='test',tags='outdoor')['status'].startswith('303'))
  self.assertIn('Cycling',self.request('/activities?tag=outdoor',cookies=c)['body'])
  self.assertTrue(post('/checkin',date=today,mood=5,energy=4)['status'].startswith('303'))
  self.assertTrue(post('/checkin',date=today,mood=6,energy=4)['status'].startswith('400'))
  self.assertTrue(post('/goal',target='t:5',week=week,minutes=60)['status'].startswith('303'))
  self.assertTrue(post('/goal',target='t:5',week=week,minutes=60)['status'].startswith('400'))
  with app.connect() as d:
   self.assertEqual(next(g['completed'] for g in app.goals(d,u) if g['activity_type_id']==5),45)
   self.assertEqual(d.execute('SELECT COUNT(*) FROM daily_check_in WHERE user_id=? AND check_in_date=?',(u,today)).fetchone()[0],1)
  c2,t2=self.login(); self.assertNotIn('Cycling',self.request('/export',cookies=c2)['body']); self.assertTrue(self.request('/log',{'csrf':'wrong'},c)['status'].startswith('403'))
  self.assertTrue(post('/archive',id=5)['status'].startswith('303'))
  self.assertIn('Cycling (archived)',self.request('/activities',cookies=c)['body'])
if __name__=='__main__': unittest.main()
