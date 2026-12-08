import json, os, re, sys, unicodedata, urllib.request, urllib.parse, urllib.error, time
from pathlib import Path
from datetime import datetime, timezone
ROOT='1H1oRH9Tuu_qSmDth_PuqQTbg48g_DUr4'
BASE=Path(__file__).resolve().parents[1]
def norm(s):
 return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode()).strip()
def version(s):
 s=norm(s)
 if re.search(r'\b(estendid[oa]|extended|longa|longo|long)\b',s): return 'Estendido'
 if re.search(r'\b(normal|original|curta|curto)\b',s): return 'Normal'
 return ''
def orientation(f):
 m=f.get('videoMediaMetadata',{}); w=int(m.get('width',0)); h=int(m.get('height',0)); n=norm(f['name'])
 if w and h: return 'Vertical' if h>w else 'Horizontal' if w>h else 'Quadrado'
 return 'Vertical' if re.search(r'\b(vertical|portrait)\b',n) else 'Horizontal' if re.search(r'\b(horizontal|landscape)\b',n) else 'Outro'
def theme(n):
 s=norm(re.sub(r'\.[^.]+$','',n)); s=re.sub(r'^\d{1,2}\s+','',s)
 return re.sub(r'\b(versao|version|estendid[oa]|extended|longa|longo|long|normal|original|curta|curto|horizontal|vertical|portrait|landscape|1080p|720p|4k)\b',' ',s).split()
def cat(i): return 'Especiais' if i==0 else 'Antigo Testamento' if 1<=i<=39 else 'Novo Testamento' if 40<=i<=66 else 'Compilados'
def make_video(f):
 m=f.get('videoMediaMetadata',{}); return {'id':f['id'],'name':f['name'],'format':orientation(f),'duration':int(m.get('durationMillis') or 0)/1000,'version':version(f['name']),'resourceKey':f.get('resourceKey','')}
def classify(videos):
 for fmt in {v['format'] for v in videos}:
  group=[v for v in videos if v['format']==fmt]; known=[v['duration'] for v in group if v['duration']>0 and v['version']!='Estendido']; normal=[v['duration'] for v in group if v['duration']>0 and v['version']=='Normal']; base=min(normal or known or [0])
  for v in group:
   if not v['version']: v['version']='Estendido' if base and v['duration']-base>2 else 'Normal'
 return sorted(videos,key=lambda v:(v['version']!='Normal',v['format']!='Horizontal',v['name']))
def list_files(parent,key,resource=''):
 out=[]; token=None
 while True:
  params={'q':f"'{parent}' in parents and trashed = false",'fields':'nextPageToken,incompleteSearch,files(id,name,mimeType,resourceKey,videoMediaMetadata(width,height,durationMillis))','pageSize':1000,'key':key}
  if token: params['pageToken']=token
  req=urllib.request.Request('https://www.googleapis.com/drive/v3/files?'+urllib.parse.urlencode(params),headers={'X-Goog-Drive-Resource-Keys':parent+'/'+resource} if resource else {})
  for attempt in range(4):
   try:
    with urllib.request.urlopen(req,timeout=30) as response: data=json.load(response)
    break
   except urllib.error.HTTPError as e:
    if e.code not in (429,500,502,503,504) or attempt==3: raise RuntimeError(f'Drive HTTP {e.code}; confira a API, restrições e acesso público.') from None
    time.sleep(2**attempt)
   except urllib.error.URLError:
    if attempt==3: raise RuntimeError('Falha de conexão com Drive.') from None
    time.sleep(2**attempt)
  if data.get('incompleteSearch'): raise RuntimeError('Busca incompleta; publicação cancelada.')
  out+=data.get('files',[]); token=data.get('nextPageToken')
  if not token: return out
def build(key):
 entries=[]; seen=set()
 def walk(folder,number,folder_title,depth=0):
  if depth>12 or folder['id'] in seen: return
  seen.add(folder['id']); files=list_files(folder['id'],key,folder.get('resourceKey','')); groups={}
  for f in files:
   if f['mimeType']=='application/vnd.google-apps.folder':
    walk(f,number,f['name'],depth+1); continue
   if not f['mimeType'].startswith('video/'): continue
   t=' '.join(theme(f['name'])) or norm(folder_title); groups.setdefault(t,[]).append(f)
  for t,fs in groups.items():
   isref=t.startswith('referencia '); label=folder_title if number in range(1,67) and (t.replace(' ','')==norm(folder_title).replace(' ','')) else t.title()
   if number==0 and t=='natal': label='Natal'
   entries.append({'title':label,'number':number,'category':cat(number) if not isref else 'Referências','videos':classify([make_video(f) for f in fs])})
 root_files=list_files(ROOT,key); root_videos=[]
 for f in root_files:
  if f['mimeType']=='application/vnd.google-apps.folder':
   m=re.match(r'^(\d+)\s*[-–]\s*(.+)',f['name']); walk(f,int(m.group(1)) if m else 0,m.group(2) if m else f['name'])
  elif f['mimeType'].startswith('video/'): root_videos.append(f)
 for t in sorted({' '.join(theme(f['name'])) for f in root_videos}):
  fs=[f for f in root_videos if ' '.join(theme(f['name']))==t]; label={'compilado':'Bíblia completa','compilado antigo testamento':'Antigo Testamento completo','compilado novo testamento':'Novo Testamento completo'}.get(t,t.title()); entries.append({'title':label,'number':99,'category':'Compilados','videos':classify([make_video(f) for f in fs])})
 if not entries: raise RuntimeError('Catálogo vazio; publicação cancelada.')
 return sorted(entries,key=lambda e:(e['number'],e['title']))
if __name__=='__main__':
 key=os.environ.get('DRIVE_API_KEY')
 if not key: sys.exit('Configure o segredo DRIVE_API_KEY.')
 entries=build(key); data={'updated':datetime.now(timezone.utc).isoformat(),'entries':entries}; content='window.IMCCF_CATALOG = '+json.dumps(data,ensure_ascii=True,separators=(',',':'))+';\n'; (BASE/'site/catalog.js').write_text(content); print(f'{len(entries)} títulos, {sum(len(x["videos"]) for x in entries)} vídeos')
