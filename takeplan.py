"""Propose bounded alternatives. All intervals use [first, stop)."""
from candidates import *
from collections import Counter
CUE=re.compile('提词器|往[上下]翻|重来一遍|重新来|再录一次|重录|要念|怎么说|太啰嗦|我操|他妈|镜头开|试一下音|开录|删掉这|这段剪|光可以吗|先别录|等我一下')
MARK=re.compile('^(?:好|好了|好好|行|ok|可以|可以吗|嗯|来|开始|走|行吗|好嘞|好吧|好来|好ok|咔|停|再来|再来一次|啊|对|准备)+$')
END=re.compile('下期.{0,6}见|拜拜|再见|感谢观看|下次.{0,5}见|谢谢大家')
def propose(rows):
    u=[simple(r['text']) for r in rows]
    v=[norm(r['text']) for r in rows]
    n=len(u)
    def join(i,j):return ''.join(u[max(0,i):min(n,j)])
    def gap(i):return rows[i]['t']-rows[i-1]['end'] if 0<i<n else 0
    suggestions=[]
    def add(i,j,why,confidence=2):
        if 0<=i<j<=n and not any(x['risk'] for x in rows[i:j]):
            suggestions.append((i,j,why,confidence))
    # Center a new recording around a run of start cues after rehearsal.
    for j in range(1,min(n,55)):
        if rows[j]['t']>78:break
        if MARK.fullmatch(v[j-1]) and not MARK.fullmatch(v[j]) and len(v[j])>=5:
            run=j-1
            while run>0 and MARK.fullmatch(v[run-1]):run-=1
            if run==0 or (j-run>=3 and (CUE.search(''.join(v[:run])) or sum(gap(k)>1 for k in range(run))>=3)):
                add(0,j,'开拍前的交流和口令',3)
    for i in range(max(n-12,0),n):
        if END.search(v[i]) and i+1<n and all(MARK.fullmatch(x) for x in v[i+1:]):
            add(i+1,n,'结束语后的交流',3)
    # Pickup after a conversation or a direction to the prompter.
    for i,x in enumerate(v):
        if not CUE.search(x):continue
        if re.fullmatch('往[上下]翻.{0,3}',x):
            j=i+1
            while j<n and (MARK.fullmatch(v[j]) or len(v[j])<=6 and (gap(j)>1 or v[j].startswith(('所以','因此')))):j+=1
            add(i,j,'提词口令',3)
        for j in range(i+1,min(n,i+16)):
            if not (MARK.fullmatch(v[j-1]) or gap(j)>=1.3) or len(v[j])<2 or MARK.fullmatch(v[j]):continue
            for h in range(max(0,i-8),i):
                if len(u[h])>=2 and len(u[j])>=2 and (head(u[h],u[j])>=min(4,len(u[h])) and len(u[h])>=3 or head(join(h,h+2),join(j,j+2))>=5):
                    add(h,j,'场外交流后重新起句',3);break
    # Longer restarts must repeat several distinct anchors, in order, following a reset.
    for j,y in enumerate(u):
        if len(y)<5 or j<10:continue
        for i in range(max(0,j-52),j-9):
            if rows[j]['t']-rows[i]['t']>98 or len(u[i])<5:continue
            if distance(u[i],y)<.69 and head(u[i],y)<6:continue
            earlier=join(i,j)
            if not (CUE.search(earlier) or max(gap(k) for k in range(i+1,j+1))>=2.6):continue
            later=join(j,j+10)
            shared=grams(later)&grams(earlier)
            if len(shared)>=17 and len(shared)/max(1,len(grams(later)))>.26:
                # Only remove the preparation immediately preceding a true duplicate.
                k=i
                while k and len(v[k-1])<=3 and v[k-1] in ('那么','所以','那','嗯','比如说'): k-=1
                if j+1<n and len(v[j])<=10 and any(distance(y,u[h])>.8 for h in range(j+1,min(n,j+8))):continue
                add(k,j,'多次重录后整段重讲',2)
    # Compare neighboring, overlapping restarts before considering distant echoes.
    for i,choices in pairs(rows):
        x=u[i]
        for j,m,vv,h in choices:
            y=u[j]
            if j==i+1:
                tiny=len(x)<=2 and y.startswith(x) and (len(x)==2 or gap(j)>.08) and len(y)>len(x)+1
                ok=(len(x)>=3 and (y.startswith(x) or vv>=.84 and len(y)>=.73*len(x) or
                    (vv>=.69 and (min(len(x),len(y))>=7 or h>=3 or gap(j)>.45) and len(y)>=len(x)*.65) or
                    (h>=5 and vv>=.62) or (h>=3 and len(x)<=7 and len(y)>len(x))))
                if tiny or ok:
                    if x==y and len(x)<4 and gap(j)<.22:continue
                    if len(y)+2<len(x) and x.startswith(y) and not y==x:continue
                    if not tiny and vv<.7 and h<4:continue
                    a=i
                    if i>0 and len(v[i-1])<=2 and v[i-1] in v[i] and v[i-1] in v[j]:a-=1
                    add(a,j,'相邻重说，后版更完整',3 if vv>.84 or x==y else 2)
                continue
            if len(x)<3:continue
            similar=sum(score(z,join(j,j+4))>=.73 for z in u[i+1:j] if len(z)>=3)
            compact=len(join(i+1,j))<=8
            restart=(h>=1 or vv>=.75) and m>=.6 and (vv>=.58 or h>=3) and (j-i<=4 or similar>=1)
            variants=j-i<=6 and (h>=4 and vv>.66 or h>=5 and len(x)>8) and (compact or similar>=1 or m>=.48)
            series=h>=3 and all(len(z)<3 or score(z,join(j,j+3))>=.65 or head(x,z)>=3 for z in u[i+1:j])
            if restart or variants or series:
                if j-i>4 and not (similar or series):continue
                add(i,j,'多次试讲，保留连贯版本',2)
    # Track stanza starts separated by interjections, corrections and short questions.
    for i in range(n-1):
        x=u[i];z=v[i]
        if not x:continue
        for j in range(i+2,min(n,i+12)):
            if rows[j]['t']-rows[i]['t']>19:break
            y=u[j]
            if not y:continue
            a=join(i,j); b=join(j,j+4)
            if len(x)>=4 and head(x,y)>=2 and j-i<=6 and score(x,y)>=.7 and any(score(w,b)>.79 for w in u[i+1:j] if len(w)>4):
                add(i,j,'起句和下文同时重录',2)
            if len(x)>=3 and x in y and y.find(x)<=3 and len(y)>len(x) and len(join(i+1,j))<=15 and sum(len(w)>=3 and w in b for w in u[i:j])>=2:
                add(i,j,'前段未完，后段已补齐',2)
            if len(x)>=3 and len(y)>=4 and hamming_restart(x,y) and re.search('问|说|怎么|哪|为什么',x+y) and j-i>=4 and sum(head(w,x)>=2 for w in u[i+1:j])>=2 and len(grams(a)&grams(b))>=5:
                add(i,j,'多次改口后重新提问',2)
            if re.search(r'什么|哪|怎么',a) and len(x)>=4 and distance(x,y)>=.7 and (mids:=u[i+1:j]) and sum(gap(k)>.8 for k in range(i+1,j+1))>=2 and len(a)<38 and len(grams(a)&grams(b))>=6:
                add(i,j,'中断对话后重说',2)
        # Restart where the later take repeats the end of the previous sentence.
        if i+2<n and len(x)>=5 and len(u[i+1])<=5 and len(u[i+2])>=6:
            if len(grams(x)&grams(u[i+2]))>=3 and re.search('不再|就是|然后|所以|是因为|只要|那个|我就|就会',v[i+1]):
                add(i,i+2,'前句被打断，后版接续',2)
    # Parallel retellings have several linked matches. Cut only up to the first
    # phrase in the later telling, or we would erase that telling as well.
    chosen=[]
    for start in sorted(set(z[0] for z in suggestions)):
        group=[z for z in suggestions if z[0]==start]
        if any(a<start<b for a,b,_,_ in chosen):continue
        winner=max(group,key=lambda z:(z[1],z[3]))
        a,b,why,c=winner
        if b<n and len(v[b])<5 and b+1<n and v[b] in v[b+1] and gap(b+1)>.3:b+=1
        chosen.append((a,b,why,c))
    return chosen

def hamming_restart(x,y):
    return head(x,y)>=2 or (len(x)>=4 and x[:2] in y[:4])

def merge(proposals):
    out=[]
    for i,j,label,conf in sorted(proposals):
        if out and i<=out[-1][1]:
            a,b,reason,c=out.pop()
            out.append((a,max(b,j),label if conf>c or j-i>b-a else reason,max(c,conf)))
        else:out.append((i,j,label,conf))
    return out
