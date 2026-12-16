from phrases import *
import math
def simple(s):
    return re.sub(r'[啊哎呀呃嗯诶呢吧哦啦嘛哈]|^(那|所以|其实|然后|好|再者|那么|而)','',norm(s))
def grams(s):return set(s[i:i+2] for i in range(len(s)-1))
def head(a,b):
    return len(__import__('os').path.commonprefix([a,b]))
def score(a,b):
    if not a or not b:return 0
    size=min(len(a),len(b))
    if size<3:return 0
    s=difflib.SequenceMatcher(None,a,b,autojunk=False)
    return max(s.ratio(),sum(z.size for z in s.get_matching_blocks())/len(a) * min(1.,(size+1)/5))

def pairs(rows):
    u=[simple(r['text']) for r in rows]
    for i,x in enumerate(u):
        if not x:continue
        choices=[]
        for j in range(i+1,min(i+12,len(u))):
            if rows[j]['t']-rows[i]['t']>28:break
            y=u[j]
            if not y:continue
            a=''.join(u[i:j]);b=''.join(u[j:j+min(6,j-i+1)])
            match=score(a,b[:len(a)+6])
            pre=head(x,y)
            precision=score(x,y)
            if (len(x)>=3 and (precision>=.76 or pre>=3) or
                (min(len(x),len(y))>=4 and precision>=.6 and j==i+1) or
                (len(a)>=6 and match>=.68 and (pre>=2 or precision>=.58)) or
                (len(x)<=2 and y.startswith(x) and j==i+1 and len(y)>len(x))):
                choices.append((j,round(match,2),round(precision,2),pre))
        if choices:yield i,choices
if __name__=='__main__':
    rows=units(json.loads(Path(sys.argv[1]).read_bytes()))
    for r in rows:r['t']=r['a']
    for i,cs in pairs(rows):
        print(i+1,rows[i]['text'][:11],'->',' '.join(f"{j+1}"+rows[j]['text'][:9]+f'({m}/{v}/{h})' for j,m,v,h in cs))
