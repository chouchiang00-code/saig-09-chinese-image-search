"""Filter first. Match caption n-grams with IDF and score cosine similarity on eligible images."""
from core import *
import math, unicodedata, heapq
SYNONYMS=(
    '自行车 单车 脚踏车','摩托车 摩托 机车','汽车 轿车 小车 小汽车','出租车 出租汽车 的士',
    '公共汽车 公交车 公共巴士 巴士 公车 大巴 公交','卡车 货车 载货汽车','火车 列车','飞机 客机',
    '街道 大街 马路 道路 街头','海边 海滩 沙滩','海面 海上','草地 草坪 草丛','房间 屋子 室内',
    '男人 男子 男生 男士','女人 女子 女生 女士','孩子 小孩 儿童 小朋友','男孩 小男孩','女孩 小女孩',
    '狗 小狗 狗狗 犬','猫 猫咪 小猫','手机 移动电话','电脑 计算机','笔记本电脑 笔记本 电脑',
    '背包 双肩包 书包','行李箱 拉杆箱 旅行箱','雨伞 遮阳伞 阳伞','电视 电视机','沙发 沙发椅',
    '红色 红 红衣','绿色 绿 绿衣','蓝色 蓝 蓝衣','黑色 黑 黑衣','黄色 黄 黄衣','白色 白 白衣',
    '棕色 棕 咖啡色 褐色','橙色 橙 橘色','粉色 粉红色','衣服 衣 上衣 衣裳','球拍 网球拍',
    '披萨 比萨 披萨饼 比萨饼','冰箱 电冰箱','停着 停放 停靠','前面 前方','旁边 附近 旁 边上',
    '骑 骑着 骑行','拿 拿着 手持','坐 坐着','站 站着 站立','穿 穿着 身穿','戴 戴着','打伞 撑伞',
)
SYN={w:s.split()[0] for s in SYNONYMS for w in s.split()[1:]}
SYNRX=re.compile('|'.join(sorted(SYN,key=len,reverse=True)))
STOP=re.compile(r'有一[个位张只头台辆条匹名架座棵把对]|一[个位张只头台辆条匹名架座棵把对]|请帮我|帮我|寻找|找一找|照片|画面|图片|请找|找出|找找|搜一下|有没有|正在|你能|给我|[的了呢啊吗吧]|[^\w]')
def grams(text):
    s=SYNRX.sub(lambda m:SYN[m[0]],STOP.sub('',text.lower()))
    return {s[i:i+n] for n in (1,2,3) for i in range(len(s)-n+1)}
def number(s):
    if not s:return 0
    if s.isdigit():return int(s)
    if '十' in s:
        a,b=s.split('十');return (number(a) or 1)*10+number(b)
    return '零一二三四五六七八九'.index(s.replace('两','二'))
def clean_stamp(s):
    if not s:return ''
    try:return datetime.strptime(s,'%Y-%m-%dT%H:%M').isoformat(timespec='minutes')
    except Exception:raise ValueError('时间请填写为 年-月-日 时:分')
TIME=re.compile(r'(凌晨|早上|上午|中午|下午|傍晚|晚上)?(\d{1,2}|[零一二三四五六七八九十两]{1,3})(?:点(半|\d{1,2}分?)?|[:：](\d{2})|时)(以后|之后|以前|之前|起|后|前)?')
def parse(params,cams,default_day=None):
    q=unicodedata.normalize('NFKC',str(params.get('q',''))).strip()
    if len(q)>120:raise ValueError('中文描述请控制在 120 字内')
    start=clean_stamp(params.get('start'));end=clean_stamp(params.get('end'))
    cam=params.get('cam','')
    if cam and cam not in cams:raise ValueError('点位不在本地图库中，请重新选择')
    mentions=[c for c in sorted(cams,key=len,reverse=True) if len(c)>1 and c in q]
    if mentions:
        c=mentions[0]
        if cam and cam!=c:raise ValueError('描述中的点位与筛选冲突，请移除一个条件')
        cam=c;q=q.replace(cam,'')
    if re.search(r'[0-9]+号摄像头|[一二三四五六七八九十]+号摄像头',q):raise ValueError('请用图库内的点位名称，或在筛选框选择摄像头')
    day=re.search(r'(\d{4})-(\d{2})-(\d{2})',q)
    base=day[0] if day else (start or end or default_day or datetime.now().date().isoformat())[:10]
    if day:q=q.replace(day[0],'')
    times=list(TIME.finditer(q))
    if len(times)>2:raise ValueError('请只填写一个时间段')
    timespan=''
    if times:
        prev=None
        for i,m in enumerate(times):
            period,h,a,b,mod=m.groups()
            if not period and prev and number(h)<=12:period=prev
            prev=period
            hour=number(h);minute=30 if a=='半' else number((a or b or '').rstrip('分'))
            if period in ('下午','晚上','傍晚') and hour<12:hour+=12
            if period in ('上午','凌晨') and hour==12:hour=0
            if period=='中午' and hour<8:hour+=12
            try:t=datetime.fromisoformat(base).replace(hour=hour,minute=minute)
            except Exception:raise ValueError('时间无效，请使用 24 小时制')
            if mod in ('后','以后','之后'):t+=timedelta(minutes=1)
            if mod in ('前','以前','之前'):t-=timedelta(minutes=1)
            stamp=t.isoformat(timespec='minutes')
            if i or mod in ('前','以前','之前'):end=min(end or stamp,stamp)
            else:
                start=max(start or stamp,stamp)
                if not mod and len(times)==1:
                    upper=(t+timedelta(minutes=59 if not a and not b else 0)).isoformat(timespec='minutes')
                    end=min(end or upper,upper)
        timespan=q[times[0].start():times[-1].end()]
        q=TIME.sub('',q)
        if not end:end=base+'T23:59'
        if not start:start=base+'T00:00'
    elif day:
        start=max(start or base+'T00:00',base+'T00:00')
        end=min(end or base+'T23:59',base+'T23:59')
    if start and end and start>end:raise ValueError('结束时间早于开始时间，或与文字条件无交集')
    if cam or timespan:
        q=re.sub(r'摄像头|点位|监控点|^从|^[的在至到，、\-\s]+','',q).strip().lstrip('的在至到，、- ').strip()
    return dict(q=q,start=start,end=end,cam=cam,scope=params.get('scope',''))
class Search:
    def __init__(self,rows,encoder):
        self.df=Counter()
        self.feats={}
        self.vector={}
        self.rows={}
        self.encoder=encoder
        self.rev={}
        self.lock=threading.RLock()
        for r in rows.values():self.add(r)
    def add(self,r):
        with self.lock:
            k=r['id']
            g=grams(r['caption'])
            self.feats[k]=g;self.df.update(g);self.rows[k]=r
    def refresh(self):
        if not self.encoder or not VECFILE.exists():return
        stamp=VECFILE.stat().st_mtime_ns
        if getattr(self,'updated',None)==stamp:return
        with db(VECFILE) as con:
            self.vector.update({k:np.frombuffer(v,'float32') for k,v in con.execute('select hash,v from image_vec')})
        self.updated=stamp
    def cameras(self):
        return list(dict.fromkeys(r['cam'] for r in self.rows.values()))
    def public(self,r,q):
        out={k:v for k,v in r.items() if k not in ('path','md5')}
        out['review']=self.rev.get((q,r['id']),'待复核')
        return out
    def query(self,params):
        t=time.perf_counter()
        with self.lock:
            # Unqualified clock times refer to the latest day in the selected collection.
            stamps=(r['stamp'] for r in self.rows.values() if
                    (params.get('scope')!='local' or not r['sim']) and
                    (not params.get('cam') or r['cam']==params['cam']))
            p=parse(params,self.cameras(),max(stamps,default='')[:10])
            self.refresh()
            q=p['q']
            selected=[r for r in self.rows.values() if
                (not p['cam'] or p['cam']==r['cam']) and
                (not p['start'] or r['stamp']>=p['start']) and
                (not p['end'] or r['stamp']<=p['end']) and
                (p['scope']!='local' or not r['sim']) and
                (p['scope']!='by' or r['license']=='CC-BY-2.0') and
                (p['scope']!='reviewed' or self.rev.get((q,r['id']))=='相关')]
            ranked=[];model_ms=0;sims={}
            if q and selected:
                features=grams(q)
                weights={g:(0.42,1.65,1.9)[len(g)-1]*math.log(1+len(self.rows)/(1+self.df[g])) for g in features}
                total=sum(weights.values()) or 1
                ids=[r['md5'] for r in selected if r['md5'] in self.vector]
                if ids and self.encoder:
                    tic=time.perf_counter();encoding=self.encoder.text(q);model_ms=round((time.perf_counter()-tic)*1000,1)
                    sims=dict(zip(ids,(np.stack([self.vector[k] for k in ids])@encoding).tolist()))
                for r in selected:
                    hits=self.feats[r['id']]&features
                    lex=sum(weights[g] for g in hits)/total
                    sim=sims.get(r['md5'])
                    if sim is None:
                        if not hits or (lex<.025 and all(len(g)==1 for g in hits)):continue
                        score=.215+min(.11,lex*.15)
                    else:
                        if sim<.16 and not hits:continue
                        score=sim+min(.074,lex*.108)
                    shown=[]
                    for term in sorted(hits,key=lambda x:(-len(x),-weights[x],x)):
                        if len(term)==1 and len(features)>2:continue
                        if not any(term in s for s in shown):shown.append(term)
                    ranked.append((score,r,shown[:4],sim))
            elif not q:
                ranked=[(0,r,[],None) for r in selected]
            ranked.sort(key=lambda x:(x[0],x[1]['stamp']),reverse=True)
            # A caption is optional. In a mixed result set, its lexical bonus
            # should not displace a visual top-five result that lacks a caption.
            # Preserve only the original cosine positions of these candidates.
            # Filters and the similarity threshold are applied before merging.
            if sims and any(not x[1]['caption'] for x in ranked) and any(x[1]['caption'] for x in ranked):
                visual=heapq.nlargest(5,(r for r in selected if sims.get(r['md5'],-1)>=.16),
                                      key=lambda r:(sims[r['md5']],r['stamp']))
                positions={i:r['id'] for i,r in enumerate(visual) if not r['caption']}
                if positions:
                    keep=set(positions.values())
                    anchor={x[1]['id']:x for x in ranked if x[1]['id'] in keep}
                    others=iter(x for x in ranked if x[1]['id'] not in keep)
                    ranked=[anchor[positions[i]] if i in positions else next(others) for i in range(len(ranked))]
            start=max(0,int(params.get('offset',0)))
            cards=[dict(self.public(r,q),terms=terms,simScore=round(sim,4) if sim is not None else None)
                   for _,r,terms,sim in ranked[start:start+20]]
            return dict(items=cards,model_ms=model_ms,filters=p,count=len(ranked),pool=len(selected),ms=round((time.perf_counter()-t)*1000,1),offset=start)
