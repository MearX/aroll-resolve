"""Time in matched clauses is relative to the selected source slice, never the project clock."""
from takeplan import *
from align import align,groups
import wave,numpy as np

def describe(rows,vis,sound):
    for r in rows:
        faces=[z for z in vis if r['a']-.22<=z['time']<=r['b']+.22 and 'yaw' in z]
        voice=[z['speech'] for z in sound if r['a']-.6<=z['t']<=r['b']+.6]
        r.update(voice=float(np.mean(voice)) if voice else .5,pose=faces[-1]['centers'] if faces else None,
                 front=float(np.mean([abs(x['yaw'])<22 and abs(x['roll'])<22 for x in faces])) if faces else .5)

def contrast(a,b):
    # A numbered list, a comparison or a contrast can sound like a pickup.
    digit=r'[零〇一二两三四五六七八九十百千万0-9]+'
    x,y=(re.findall('第'+digit,t) for t in (a,b))
    if x and y and x!=y:return True
    if distance(a,b)<.68:return False
    for pat in (digit, r'不要|没有|不能|不|没|无法',r'左边|右边|前者|后者|优点|缺点|上升|下降|增加|减少'):
        x,y=(re.findall(pat,t) for t in (a,b))
        if (x or y) and x!=y and re.sub(pat,'',a)==re.sub(pat,'',b):return True
    return False

def decide(rows,readings,script=''):
    for x in rows:x.update(ratio=1.,ref=refline(x['text'],script),flag='转录待核对' if x['risk'] else '')
    for p in readings:
        try:align(rows,[p])
        except ValueError:
            for x in rows[p['first']:p['stop']]:x['flag']='模型与原声不一致'
    v=[norm(r['text']) for r in rows];n=len(v)
    def gap(i):return rows[i]['t']-rows[i-1]['end'] if 0<i<n else 0
    def text(i,j):return ''.join(v[max(0,i):min(n,j)])
    def evidence(i,j):return sum(x['ratio']<.45 for x in rows[i:j])
    edits=[]
    for i,j,why,c in merge(propose(rows)):
        if j<n:
            if i and v[i-1] in ('嗯','那','所以','所以啊','那么','啊','哎','然后','好') and not rows[i-1]['risk']:i-=1
            if j-i>=9 and j+2<n and len(v[j+1])>=7 and re.search('更容易|的时候|就会|所以|然后|但是|比如|这样的话|因为|那么|就是|为了|一个|上面|觉得$',v[j+1][-4:]):
                if any(distance(v[k],v[j+2])>.58 for k in range(i,j)):j+=2
            if j-i==1 and j+1<n and v[i]==v[j] and gap(j)<.8 and len(v[i])>=5:
                def quality(t):return t['front']*.45+t['voice']*.55
                if quality(rows[i])>quality(rows[j])+.28:
                    edits.append((j,j+1,'同文重录，前版正面和人声更好',3));continue
            if j-i>=2 and i>0 and len(v[i-1])>=4 and (re.match('^(每|一|两|三|四|五|六|七|八|九|十|[0-9])',v[i-1]) or len(v[i-1])<=6):
                for k in range(max(i-4,0),i):
                    if len(v[k])>=4 and v[k] in text(j,j+3) and len(grams(text(k,i))&grams(text(j,j+3)))>=5:
                        i=k;break
            if j-i==1 and len(v[i])>len(v[j])+1 and v[i].startswith(v[j].rstrip('啊')) and not evidence(i,j):
                rows[i]['flag']='重复开头含不同信息'; continue
        if i>0 and any(z['ref'] and norm(z['text']) in norm(z['ref']) and len(norm(z['text']))>9 and distance(z['text'],text(j,j+2))<.35 and not any(norm(z['text']) in norm(x['text']) for x in rows[j:j+5]) for z in rows[i:j]):
            rows[i]['flag']='原稿中有独立内容，已保留';continue
        edits.append((i,j,why,c))
    # A draft can suggest an omission, but only independent lexical/timing evidence permits cutting.
    for k,i,j,txt in groups(rows,lambda x:x['ratio']<.46):
        if not k or any(x['risk'] for x in rows[i:j]):continue
        if j<n and j-i<=5 and len(text(i,j))>=5:
            common=grams(text(i,j))&grams(text(j,j+3))
            if len(common)>=4 and ((len(common)/max(1,len(grams(text(i,j))))>.4 and head(simple(text(i,j)),simple(text(j,j+3)))>=2) or (j-i>=2 and sum(score(simple(x),simple(v[j]))>.65 for x in v[i:j])>=2)):
                edits.append((i,j,'审稿与原声均发现重说',2))
        if j-i<=4 and not any(a<j and b>i for a,b,*_ in edits):rows[i]['flag']='审稿有分歧，保留待听'
    # Disfluencies near a break: never skip on duration or face angle alone.
    for i in range(n-1):
        t=v[i]
        if rows[i]['risk']:continue
        if len(t)>=6 and t[:1]==t[1:2] and distance(t[1:],v[i+1])>=.59 and gap(i+1)>.18:
            edits.append((i,i+1,'卡壳后重说',2))
        restart=(len(t)>=6 and len(v[i+1])>=5 and head(t,v[i+1])>=2 and score(v[i+1],t[:10])>=.65)
        unfinished=re.search(r'(希望|会把|就会|想说|要把|原本想|是因为|然后就|还是要|我们就要)$',t)
        if gap(i+1)>=1.1 and (unfinished or restart or (len(t)<=4 and t.startswith(('不要','不是说','因为我')))):
            a=i-int(i>0 and simple(v[i-1]) in ('','所以','因此','然后','因为'))
            j=i+1
            while j<n and len(v[j])<=4 and (v[j].startswith(('因此','一个','所以','那么','然后','好','就')) or MARK.fullmatch(v[j])):j+=1
            if j<n and (len(v[i])<=5 or restart or j>i+2):edits.append((a,j,'停下后放弃的半句',2))
        if i and re.search(r'^(.)\1\1',t) and gap(i)>1 and len(t)<=10 and len(v[i-1])<12 and any(a<=i+2<b for a,b,*_ in edits):
            edits.append((i-1,i+1,'半句后连续卡壳',2))
        if i+3<n and gap(i+1)>1.15 and v[i+2].startswith(v[i+1]) and len(v[i+1])>=3:
            later=text(i+2,i+6)
            for a in range(max(i-6,0),i):
                if not any(a==z[0] for z in edits):continue
                long=[g for g in re.findall('[一二三四五六七八九十百0-9]{2,}',text(a,i+1)) if g in later]
                if long and len(grams(text(a,i+1))&grams(later))>=6:
                    edits.append((a,i+2,'停顿后重复了同一数据',2));break
    # A list of displaced, short fragments (numbers, subject, verb) before
    # the corrected full sentence, including cases where word order changed.
    for i,j,why,c in list(edits):
        if j>=n or len(v[j])<=2:continue
        tail=text(j,j+2)
        for k in range(max(0,i-4),i):
            if len(v[k])>=4 and v[k] in tail and len(grams(text(k,i)) & grams(tail))>=5 and all(len(z)<=6 for z in v[k:i]):
                edits.append((k,i,'倒序的残句已在后版说全',2));break
    for i,j,why,c in merge(edits):
        if any(r['risk'] for r in rows[i:j]) or any(END.search(s) for s in v[i:j]):continue
        if j<n and any(contrast(x,v[j]) for x in v[i:j]):
            rows[i]['flag']='疑似并列或数值不同，已保留';continue
        for r in rows[i:j]:r.update(drop=why,conf=c)
    # When a pickup starts on an unbroken syllable, keep the equivalent
    # lead-in from the first reading and switch in the following breath.
    for skip,i,j,_ in list(groups(rows,lambda r:bool(r.get('drop')))):
        if not skip or not i or j-i<2 or j+1>=n or gap(i)>.06:continue
        if rows[j+1].get('drop') or rows[j]['risk'] or rows[j+1]['risk']:continue
        if len({r['src'] for r in (rows[i-1],rows[i],rows[i+1],rows[j],rows[j+1])})!=1:continue
        a,b=[re.sub('[的啊呀嗯]','',x) for x in (v[i],v[j])]
        if len(a)<6 or a!=b or END.search(v[j]) or CUE.search(v[i]):continue
        if gap(i+1)<.26 or gap(j+1)<.18 or gap(j+1)>1:continue
        rows[i].pop('drop');rows[i].pop('conf',None)
        rows[j].update(drop='重复的引句，改在换气处衔接',conf=3)
        rows[j+1]['flag']=rows[j+1]['flag'] or '改在引句后的换气处衔接'
    if not any(not x.get('drop') for x in rows):raise ValueError('无可安全保留的语音片段，请检查转录。')

class Sound:
    def __init__(self,path):
        with wave.open(str(path)) as f:
            assert f.getframerate()==16000 and f.getnchannels()==1
            y=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype('float32')/32768
        y=np.pad(y,(0,160-len(y)%160))
        self.db=10*np.log10(1e-11+np.mean(y.reshape(-1,160)**2,axis=1))
        self.floor=np.clip(np.percentile(self.db,92)-25,-52,-36)
    def quiet(self,t,lo,hi):
        ids=np.arange(max(0,math.ceil(lo*100)),min(len(self.db),int(hi*100)+1))
        if len(ids)==0:return t,True
        noise=np.maximum.reduce([self.db[np.clip(ids+i,0,len(self.db)-1)] for i in [-1,0,1]])
        cost=np.maximum(noise-self.floor+4,0)+np.abs(ids-t*100)*.52
        k=np.argmin(cost)
        return float(ids[k]/100),bool(noise[k]>self.floor+5)

def cut(rows,source,data,path):
    s=Sound(path);fps=source['fps'];length=source['stop']-source['first']; duration=length/fps
    pieces=[];words=[w for block in data['blocks'] for w in block['words']]
    def write(a,b,reason,txt='',flag='',evidence='',ref=''):
        a=max(0,min(length,round(a*fps)));b=max(0,min(length,round(b*fps)))
        if b<=a:return
        r=dict(first=a+source['first'],stop=b+source['first'],text=txt,suggest=bool(reason),reason=reason or flag,kind='重录' if reason else '',evidence=evidence,reference=ref,repeat=0,source=rows[0]['src'])
        if pieces and pieces[-1]['suggest']==r['suggest'] and (reason or not flag and not pieces[-1]['reason'] and len(pieces[-1]['text'])<45):
            z=pieces[-1];z['stop']=r['stop'];z['text']+=txt
            if reason and (len(txt)>0 or not z['reason']):z['reason']=reason
        else:pieces.append(r)
    cursor=0;waste='';because=''
    for k,r in enumerate(rows):
        if r.get('drop'):
            waste+=r['text'];because=r['drop'];continue
        a,b=r['a'],r['b'];flag=r['flag'];txt=r['text']
        prev=rows[k-1] if k else None
        nxt=rows[k+1] if k+1<len(rows) else None
        # At a join prefer an intact word onset. Remove only a literal repeated bridge.
        if waste and pieces:
            old=norm(pieces[-1]['text']);new=norm(txt)
            overlap=max([0]+[n for n in range(3,min(10,len(new)-2)+1) if old.endswith(new[:n])])
            # Short false starts inside a pickup such as a doubled first syllable.
            if not overlap and len(new)>6 and new[0]==new[1] and new[0] in '而但因所那我就':overlap=1
            if not overlap and len(new)>5 and new[:2] in new[2:6] and len(set(new[:2]))>1:overlap=new.find(new[:2],2)
            if overlap:
                local=[z for z in words if a-.001<=z[0]<b-.001]
                for ix in range(1,len(local)):
                    if norm(''.join(w[2] for w in local[:ix]))==new[:overlap]:
                        a=local[ix][0];waste+=txt[:overlap];txt=txt[overlap:];flag='重合词接缝';break
        # Resolve a short aborted copula before it restarts within one ASR clause.
        if len(norm(txt))>9 and norm(txt)[0] in '是但而' and norm(txt)[0] in norm(txt)[2:5]:
            local=[z for z in words if a-.001<=z[0]<b-.001]
            for ix in range(2,min(5,len(local))):
                if local[ix][2]==local[0][2] and local[ix][0]-local[ix-1][0]>.42 and local[ix][0]-a<1.6:
                    a=local[ix][0];waste+=txt[:ix];txt=txt[ix:];because='句内重新起头';flag='句内接缝';break
        resume=not prev or bool(waste) or a-prev['b']>.58
        if resume:
            lo=prev['b'] if prev and prev.get('drop') else cursor
            pre=.12 if a-lo>.22 else max(.015,(a-lo)*.43)
            start,hard=s.quiet(a-pre,max(cursor,a-.21,min(lo,a)-.035),a+.035)
            start=max(start,cursor)
            uncertain=not waste and prev and a-cursor>1 and np.mean(s.db[int(100*(cursor+.08)):int(100*(a-.12))]>s.floor+7)>.18
            if uncertain:start=cursor;flag='转录间隙仍有人声'
            if hard:flag='入点靠近发声'
            write(cursor,start,because or ('压缩停顿' if prev else '片头留白'),waste)
            cursor=start
        waste='';because=''
        if nxt is None or nxt.get('drop') or nxt['a']-b>.58:
            right=nxt['a'] if nxt else duration
            post=.16 if right-b>.3 else max(.015,(right-b)*.48)
            if not nxt:post=.24
            end,hard=s.quiet(b+post,min(b+.045,right),min(b+.26,right+.025,duration))
            if hard and nxt and nxt.get('drop') and right-b<.06:
                end,_=s.quiet(b+.045,b-.018,min(duration,b+.095))
            if hard:flag=flag or '出点靠近发声'
        else:end=(b+nxt['a'])/2
        if end<=cursor:continue
        if prev and prev.get('drop') and pieces and r['pose']:
            before=next((z for z in reversed(rows[:k]) if not z.get('drop')),None)
            if before and before['pose'] and math.dist(before['pose'],r['pose'])>.085:flag=flag or '人物位置跳变'
        evidence='正面出镜' if r['front']>.7 else '注意视线' if r['front']<.35 else ''
        if r['voice']>.68:evidence+='  ·  人声清楚'
        write(cursor,end,'',txt,flag,evidence.strip(' ·'),r['ref'])
        cursor=end
    write(cursor,duration,because or '片尾留白',waste)
    if not pieces or pieces[0]['first']!=source['first'] or pieces[-1]['stop']!=source['stop'] or any(x['stop']!=y['first'] for x,y in zip(pieces,pieces[1:])):raise ValueError('剪辑单不连续')
    return pieces
