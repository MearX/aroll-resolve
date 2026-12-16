"""Stable integer IDs map every language decision back to source speech."""
import re,unicodedata,json,sys,difflib
from pathlib import Path

def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKC',x).lower() if c.isalnum())

def units(data,source=0):
    tokens=[]
    for chunk in data['blocks']:
        text=chunk['text'].lower()
        j=0
        for a,b,t in chunk['words']:
            if not norm(t): continue
            k=text.find(t.lower().strip(),j,j+len(t)+8)
            tail=''
            if k>=0:
                j=k+len(t.strip())
                while j<len(text) and not text[j].isalnum():
                    if text[j] in '，。！？；：…!?,;': tail+=text[j]
                    j+=1
            tokens.append([a,b,t.strip()+tail,chunk['risk']])
    if not tokens:raise ValueError("没有得到可定位的语音，请检查素材的第一路音频")
    # Consecutive false starts can occur without punctuation or even a breath.
    cuts={0,len(tokens)}
    for i,(a,b,w,r) in enumerate(tokens[:-1]):
        if tokens[i+1][0]-b>=.245 or w[-1] in '，。！？；：…!?,;':cuts.add(i+1)
    for i in range(len(tokens)):
        for j in range(i+2,min(i+13,len(tokens))):
            if any(k in cuts for k in range(i+1,j)):break
            head=norm(''.join(z[2] for z in tokens[i:j]))
            if len(head)<3 or len(set(head))==1:continue
            if norm(''.join(z[2] for z in tokens[j:j+len(head)+1])).startswith(head):
                cuts.add(j)
                if i not in cuts and i-max(c for c in cuts if c<=i)>=3:cuts.add(i)
                break
    rows=[]
    for i,j in zip(sorted(cuts),sorted(cuts)[1:]):
        word=tokens[i:j]
        a,b=word[0][0],word[-1][1]
        rows.append(dict(src=source,a=a,b=max(b,a+.02),text=''.join(t[2] for t in word),risk=any(t[3] for t in word)))
    return rows

def distance(x,y):
    return difflib.SequenceMatcher(None,norm(x),norm(y),autojunk=False).ratio()

def refline(line,script):
    lines=[x.strip() for x in re.split(r'[。？！!?\n]',script) if len(norm(x))>=4]
    if not lines or len(norm(line))<4:return ''
    def overlap(s):
        n=norm(line);t=norm(s)
        return sum(n[i:i+2] in t for i in range(len(n)-1))/(len(n)-1)
    result=max(lines,key=overlap)
    return result[:110] if overlap(result)>=.53 else ''

if __name__=='__main__':
    for f in sys.argv[1:]:
        data=json.loads(Path(f).read_bytes())
        print('重试',data['retries'])
        rows=units(data)
        print(' '.join(f'{i+1}{r["text"]}' for i,r in enumerate(rows)))
