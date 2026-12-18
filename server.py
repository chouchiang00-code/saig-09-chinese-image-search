"""09 · Local desktop gallery server."""
import socket
import argparse, sys, base64, uuid, zipfile, traceback, webbrowser, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from search import *
STATE=RUNTIME/'local.db'
UPLOADS=RUNTIME/'uploads'
OUT=RUNTIME/'exports'
THUMBS=RUNTIME/'thumbs'
WEB=BASE/'web'
for d in (UPLOADS,OUT,THUMBS):d.mkdir(exist_ok=True)
stop=threading.Event()
def duration(t):return round((time.perf_counter()-t)*1000,1)
def initialize():
    global engine,report,issue,boot,baseline
    t=time.perf_counter();issue=''
    rows,report=catalogue()
    if not rows:print('未配置外部图库，可在本机导入授权图片。',flush=True)
    print(f'中文描述索引 {len(rows)} 张；{duration(t)} ms',flush=True)
    tm=time.perf_counter()
    try:model=Encoder()
    except Exception as err:
        model=None;issue='模型不可用，仅检索中文描述。请核对 SAIG09_MODEL_DIR 和依赖后重启。'
        print(issue,err,flush=True)
    report['model_ms']=duration(tm);report['encoder']='Chinese-CLIP ViT-B/16 · ONNX INT8' if model else '无'
    engine=Search(rows,model)
    engine.refresh()
    with db(STATE) as con:
        con.execute('create table if not exists imported(id text primary key, info text, vec blob)')
        con.execute('create table if not exists audits(seq integer primary key, q text, id text, verdict text, at text)')
        for key,info,vec in con.execute('select * from imported'):
            r=json.loads(info);r['path']=UPLOADS/key
            if r['path'].is_file() and r['path'].parent==UPLOADS:
                engine.add(r)
                if vec and model:engine.vector[r['md5']]=np.frombuffer(vec,'float32')
        for q,k,status in con.execute('select q,id,verdict from audits order by seq'):
            engine.rev[(q,k)]=status
    baseline={r['md5'] for r in rows.values()}
    boot=duration(t)
    print(f'自检完成，启动 {boot} ms，已有图像向量 {len(engine.vector)}',flush=True)
    return rows
def progress():
    with engine.lock:
        engine.refresh()
        return dict(version='1.0.2',data=report,boot=boot,total=len(engine.rows),loaded=len(baseline & engine.vector.keys()),
                added=len(engine.rows)-len(baseline),cams=engine.cameras(),issue=issue,
                model=bool(engine.encoder),indexing=worker.is_alive(),elapsed=duration(build_start) if worker.is_alive() else 0)
def index_images(rows):
    global issue
    try:build(rows,engine.encoder,stop=stop)
    except Exception as e:
        issue='图像编码中断，请检查原图、索引路径与写权限，修复后重启可续建。'
        print(issue,e,flush=True)
def review(data):
    with engine.lock:
        key=data['id'];status=data['status'];q=str(data.get('q',''))[:120]
        if status not in ['相关','误报','忽略','待复核'] or key not in engine.rows:raise ValueError('请重新选择候选及复核结果')
        with db(STATE) as con:con.execute('insert into audits(q,id,verdict,at) values(?,?,?,?)',(q,key,status,datetime.now().isoformat()))
        engine.rev[(q,key)]=status
        return {'status':status}
def upload(data):
    t=time.perf_counter()
    desc=str(data.get('caption','')).strip()
    cam=str(data.get('cam','')).strip()
    stamp=clean_stamp(data.get('stamp'))
    source=data.get('source')
    if source not in ('已获同意的自摄图','AI 生成图','已核实许可的公开图') or data.get('agreed')!=True:raise ValueError('请核实图片来源与使用许可')
    provenance=str(data.get('license','')).strip()
    if not cam or not stamp or not provenance:raise ValueError('请填写时间、点位及来源授权说明')
    if len(desc)>240 or len(cam)>30 or len(provenance)>180:raise ValueError('字段过长，请精简描述、来源或点位')
    if not desc and not engine.encoder:raise ValueError('当前仅支持中文描述，请补充描述或恢复本地模型')
    try:
        raw=base64.b64decode(data['bytes'],validate=True)
        if len(raw)>12*1024**2:raise ValueError()
        im=checked_image(raw)
        ext={'JPEG':'jpg','PNG':'png','WEBP':'webp'}[Image.open(io.BytesIO(raw)).format]
    except Exception:raise ValueError('无法解码。请选择 12 MB 内的单帧 JPG、PNG 或 WebP 图片，最多 2400 万像素')
    digest=md5(raw)
    with engine.lock:
        duplicate=next((r for r in engine.rows.values() if r['md5']==digest),None)
        if duplicate:raise ValueError('相同图片已在库中，编号 '+duplicate['id']+'，无需重复导入')
        tic=time.perf_counter()
        vec=engine.encoder.images([preprocess(im)])[0] if engine.encoder else None
        encoding_ms=duration(tic)
        key='L'+uuid.uuid4().hex[:12]+'.'+ext
        r=dict(id=key,md5=digest,caption=desc,cam=cam,stamp=stamp,sim=False,source=source,license=provenance,url='',license_url='')
        with (UPLOADS/key).open('xb') as f:f.write(raw)
        with db(STATE) as con:
            con.execute('insert into imported values(?,?,?)',(key,json.dumps(r),vec.tobytes() if vec is not None else None))
        r['path']=UPLOADS/key;engine.add(r)
        if vec is not None:engine.vector[digest]=vec
        return dict(item=engine.public(r,''),ms=duration(t),encoding_ms=encoding_ms)
def csvsafe(s):
    return "'"+s if s.lstrip().startswith(('=','+','-','@','\t','\r')) else s
def export(data):
    ids=list(dict.fromkeys(data['ids']))
    q=str(data.get('q',''))[:120]
    if not ids or len(ids)>120:raise ValueError('请选择 1 至 120 张图片')
    if data.get('confirm')!=True:raise ValueError('请确认仅在本机私下核验')
    name=datetime.now().strftime('09_%Y%m%d_%H%M%S_')+uuid.uuid4().hex[:8]+'.zip'
    records=[]
    manifest=io.StringIO(newline='')
    writer=csv.writer(manifest)
    writer.writerow(['文件','图片ID','时间','时间性质','点位','点位性质','来源','许可或授权说明','来源页','许可页','中文描述','查询','人工复核','SHA256'])
    path=OUT/name
    try:
        with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_STORED) as z:
            for key in ids:
                r=engine.rows[key]
                raw=r['path'].read_bytes()
                if md5(raw)!=r['md5']:raise ValueError('原图内容有变，请核查后重试')
                n=r['path'].name
                sig=hashlib.sha256(raw).hexdigest()
                z.writestr(n,raw)
                records.append(dict(name=n,id=key,sha256=sig))
                writer.writerow(list(map(csvsafe,[n,key,r['stamp'],'模拟时间' if r['sim'] else '人工填写',r['cam'],'模拟点位' if r['sim'] else '人工填写',
                    r['source'],r['license'],r['url'],r['license_url'],r['caption'],q,engine.rev.get((q,key),'待复核'),sig])))
            z.writestr('清单.csv',manifest.getvalue().encode('utf-8-sig'))
        with zipfile.ZipFile(path) as z:
            for item in records:
                if hashlib.sha256(z.read(item['name'])).hexdigest()!=item['sha256']:raise ValueError('导出校验失败，请重试')
            if len(list(csv.reader(io.StringIO(z.read('清单.csv').decode('utf-8-sig')))))!=len(records)+1:raise ValueError('清单校验失败')
    except FileExistsError:raise ValueError('文件名冲突，请重试')
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return dict(file=name,members=records,folder=str(OUT))
def original(key,small):
    row=engine.rows[key];path=row['path'];cache=THUMBS/(row['md5']+'.jpg')
    if small and cache.is_file():return cache.read_bytes(),'image/jpeg'
    raw=path.read_bytes()
    if small:
        im=checked_image(raw);im.thumbnail((440,340))
        buf=io.BytesIO();im.save(buf,format='JPEG',quality=85)
        tmp=cache.with_suffix('.'+uuid.uuid4().hex)
        tmp.write_bytes(buf.getvalue());tmp.replace(cache)
        return buf.getvalue(),'image/jpeg'
    return raw,mimetypes.guess_type(path.name)[0] or 'image/jpeg'
class LocalServer(ThreadingHTTPServer):
    # Windows permits two SO_REUSEADDR listeners on the same address.
    allow_reuse_address=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

def bind_server(port):
    try:return LocalServer(('127.0.0.1',port),Handler)
    except OSError:
        if not port:raise
        return LocalServer(('127.0.0.1',0),Handler)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,payload,typ='application/json; charset=utf-8',status=200,filename=None):
        if not isinstance(payload,bytes):payload=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(payload)))
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','private, max-age=3600' if typ.startswith('image/') else 'no-store')
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(payload)
    def check(self):
        h=self.headers.get('Host','')
        return h in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'] and self.headers.get('Origin','http://'+h)=='http://'+h
    def process(self):
        if not self.check():return self.send(dict(error='仅限本机'),status=403)
        p=urlsplit(self.path);path=p.path
        if self.command=='POST':
            n=int(self.headers['Content-Length'])
            if self.headers.get_content_type()!='application/json' or n>17*1024**2 or n<=0:raise ValueError('请检查请求大小和格式')
            f={'/api/search':engine.query,'/api/upload':upload,'/api/review':review,'/api/export':export}[path]
            return self.send(f(json.loads(self.rfile.read(n))))
        if path=='/api/info':return self.send(progress())
        if path in ('/thumb','/image'):
            return self.send(*original(parse_qs(p.query)['id'][0],path=='/thumb'))
        if path.startswith('/download/') and re.fullmatch(r'/download/09_\d{8}_\d{6}_[a-f0-9]{8}\.zip',path):
            name=path.split('/')[-1];return self.send((OUT/name).read_bytes(),'application/zip',filename=name)
        if path=='/':path='/index.html'
        if path in ('/index.html','/app.css','/app.js','/mark.svg'):
            return self.send((WEB/path[1:]).read_bytes(),{'.js':'text/javascript','.html':'text/html','.css':'text/css','.svg':'image/svg+xml'}[Path(path).suffix]+'; charset=utf-8')
        return self.send({'error':'资源不存在'},status=404)
    def do_GET(self):
        try:self.process()
        except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError):pass
        except (KeyError,IndexError,TypeError,FileNotFoundError):self.send({'error':'请求无效或原图已移走，请核对数据目录'},status=400)
        except ValueError as e:self.send({'error':str(e)},status=400)
        except Exception:
            traceback.print_exc()
            self.send({'error':'本机处理失败，请检查文件、可用空间及控制台信息后重试'},status=500)
    do_POST=do_GET
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',default=8009,type=int)
    ap.add_argument('--open',action='store_true')
    ap.add_argument('--no-build',action='store_true')
    ap.add_argument('--check',action='store_true')
    args=ap.parse_args()
    rows=initialize()
    if args.check:
        print(report,DATA,MODEL,VECFILE)
        sys.exit(0 if engine.encoder else 1)
    httpd=bind_server(args.port)
    if args.port and httpd.server_port!=args.port:
        print(f'端口 {args.port} 不可用，已自动改用 {httpd.server_port}。',flush=True)
    build_start=time.perf_counter();worker=threading.Thread(target=index_images,args=(rows,),daemon=True)
    if engine.encoder and not args.no_build and baseline-engine.vector.keys():worker.start()
    url=f'http://127.0.0.1:{httpd.server_port}/'
    (RUNTIME/'address.txt').write_text(url)
    print('本机地址',url,' · 按 Ctrl+C 退出',flush=True)
    if args.open:webbrowser.open(url)
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        stop.set();httpd.server_close()
        if worker.is_alive():worker.join(timeout=5)
