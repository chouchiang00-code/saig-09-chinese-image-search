"""Local COCO-CN catalogue and Chinese-CLIP encoder. No network calls."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import io, csv, hashlib, sqlite3, json, time, re, threading, contextlib
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timedelta, time as dtime
import numpy as np
from PIL import Image, ImageOps
BASE=Path(__file__).resolve().parent
DATA=Path(os.getenv('SAIG_DATA_ROOT',BASE/'saig-data')).resolve()/'09_COCO_CN'
MODEL=Path(os.getenv('SAIG09_MODEL_DIR',BASE/'models')).resolve()
RUNTIME=Path(os.getenv('SAIG09_RUNTIME',BASE/'runtime')).resolve()
RUNTIME.mkdir(exist_ok=True,parents=True)
VECFILE=Path(os.getenv('SAIG09_INDEX',RUNTIME/'vectors.sqlite3')).resolve()
VECFILE.parent.mkdir(exist_ok=True,parents=True)
CAMS=['东门','西门','南广场','北站台','中央大厅','停车场']
MODEL_SHA='a2c2849329eafb24100acec5a9421a39f8cb445296444c5c98855b69e5e7a751'
VOC_SHA='45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c'
def md5(data):return hashlib.md5(data,usedforsecurity=False).hexdigest()
def readcsv(name):
    with (DATA/name).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def clean_id(s):
    return str(int(re.sub(r'^.*_','',Path(s).stem)))
def catalogue():
    caps=defaultdict(list); known=set()
    c=Counter(total=0,listed=0,paired=0,duplicate=0,missing=0,mismatch=0,unlicensed=0,no_caption=0,risk=0,invalid=0,descriptions=0)
    if not (DATA/'index.csv').is_file():
        return {},dict(c,unpaired=0,eligible=0)
    for r in readcsv('all_20341.csv'):
        known.add(clean_id(r['image_id']))
    c.update(total=len(known))
    for r in readcsv('captions_zh.csv'):
        key=clean_id(r['image_id'])
        desc=r['human_caption_zh'].strip()
        if desc and desc not in caps[key]:caps[key].append(desc)
    rows={}; digests=set(); local=set()
    for r in readcsv('index.csv'):
        c['listed']+=1
        key=clean_id(r['image_id'])
        path=(DATA/r['image']).resolve()
        if key!=clean_id(path.name) or key not in known or not path.is_relative_to(DATA.resolve()):
            c['mismatch']+=1; continue
        if not path.is_file(): c['missing']+=1;continue
        if key in local or r['md5'] in digests:c['duplicate']+=1;continue
        local.add(key);digests.add(r['md5'])
        if not caps[key]:c['no_caption']+=1;continue
        c['paired']+=1
        if r['license'] not in ('CC-BY-2.0','CC-BY-ND-2.0','CC-BY-NC-2.0','CC-BY-NC-ND-2.0','CC-BY-SA-2.0','CC-BY-NC-SA-2.0'):
            c['unlicensed']+=1;continue
        desc=' ｜ '.join(caps[key])
        if re.search('监控|截屏|截图|摄像头|监视器|监视画面|视频片',desc):
            c['risk']+=1;continue
        seed=int(hashlib.sha256(key.encode()).hexdigest()[:12],16)
        stamp=datetime(2026,12,18)+timedelta(minutes=seed%1440)
        rows[key]=dict(id=key,md5=r['md5'],path=path,caption=desc,cam=CAMS[(seed//1440)%len(CAMS)],
                       stamp=stamp.isoformat(timespec='minutes'),sim=True,source='COCO-CN',license=r['license'],url=r['flickr_page_by_id'],license_url=r['license_url'])
        c['descriptions']+=len(caps[key])
    c['unpaired']=len(known-local)
    c['eligible']=len(rows)
    return rows,dict(c)
def checked_image(data):
    with Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP']) as im:
        if im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1:raise ValueError('需单帧图片，不超过 2400 万像素')
        return ImageOps.exif_transpose(im).convert('RGB')
def preprocess(im):
    a=np.asarray(im.resize((224,224),Image.Resampling.BICUBIC),dtype=np.float32)/255.
    return ((a-[0.48145466,0.4578275,0.40821073])/[0.26862954,0.26130258,0.27577711]).transpose(2,0,1).astype('float32')
class Encoder:
    def __init__(self,n=3):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        for name,sig in [('model_quantized.onnx',MODEL_SHA),('vocab.txt',VOC_SHA)]:
            if hashlib.sha256((MODEL/name).read_bytes()).hexdigest()!=sig:
                raise ValueError(f'模型校验失败，请替换 {name}')
        self.vocab={s:i for i,s in enumerate((MODEL/'vocab.txt').read_text(encoding='utf-8').rstrip('\n').split('\n'))}
        # BERT vocab contains Unicode line separators as tokens. Split only on LF.
        if self.vocab.get('中')!=704 or self.vocab.get('国')!=1744 or self.vocab.get('[CLS]')!=101 or self.vocab.get('[SEP]')!=102:
            raise ValueError('词表序号不符，请检查换行解析与来源')
        opt=ort.SessionOptions();opt.intra_op_num_threads=n;opt.inter_op_num_threads=1
        opt.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.s=ort.InferenceSession(str(MODEL/'model_quantized.onnx'),sess_options=opt,providers=['CPUExecutionProvider'])
        self.runopt=ort.RunOptions();self.runopt.only_execute_path_to_fetches=True
    def run(self,out,ids,images):
        t=np.array([ids],np.int64)
        vals=self.s.run([out],{'input_ids':t,'attention_mask':np.ones_like(t),'pixel_values':images},self.runopt)[0]
        if not np.isfinite(vals).all():raise ValueError('模型输出异常')
        return vals/np.maximum(np.linalg.norm(vals,axis=1,keepdims=True),1e-8)
    def images(self,images):
        return self.run('image_embeds',[101,102],np.stack(images))
    def text(self,q):
        tok=re.findall(r'[a-z0-9]+|[^\s]',q.lower())
        ids=[101]+[self.vocab.get(x,100) for x in tok[:120]]+[102]
        return self.run('text_embeds',ids,np.zeros((1,3,224,224),'float32'))[0]
def deadline():
    now=datetime.now()
    return now.date().isoformat() in ('2026-12-18','2026-12-19') and now.time()>=dtime(17,50)
@contextlib.contextmanager
def db(path):
    with contextlib.closing(sqlite3.connect(path,timeout=20)) as con:
        with con: yield con
def build(rows,encoder,n=8,limit=0,callback=None,stop=None):
    with db(VECFILE) as con:
        con.execute('create table if not exists image_vec (hash text primary key, v blob)')
        done={h for h, in con.execute('select hash from image_vec')}
    pending=[r for r in rows.values() if r['md5'] not in done]
    if limit:pending=pending[:limit]
    t=time.perf_counter()
    for i in range(0,len(pending),n):
        if deadline() or (stop and stop.is_set()):break
        tensors=[]; keys=[]
        for r in pending[i:i+n]:
            raw=r['path'].read_bytes()
            if md5(raw)!=r['md5']:raise ValueError(f"原图校验不符，请核验 {r['id']}")
            tensors.append(preprocess(checked_image(raw)));keys.append(r['md5'])
        vectors=encoder.images(tensors)
        with db(VECFILE) as con:
            con.executemany('insert or replace into image_vec values(?,?)',[(k,v.tobytes()) for k,v in zip(keys,vectors)])
        if callback:callback(dict(zip(keys,vectors)))
        if i==0 or i%(n*10)==0 or i+n>=len(pending):
            print(f'{i+len(keys)}/{len(pending)}  {time.perf_counter()-t:.3f} s',flush=True)
if __name__=='__main__':
    import argparse
    arg=argparse.ArgumentParser()
    arg.add_argument('--limit',type=int,default=0)
    arg.add_argument('--threads',type=int,default=4)
    a=arg.parse_args()
    print(datetime.now(),flush=True)
    t=time.perf_counter();rows,stats=catalogue()
    print(stats,'秒',time.perf_counter()-t,flush=True)
    model=Encoder(a.threads)
    print('模型已加载',time.perf_counter()-t,flush=True)
    build(rows,model,limit=a.limit)
    print(datetime.now(),flush=True)
