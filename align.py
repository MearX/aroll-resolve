from candidates import *

def align(rows,readings):
    for part in readings:
        left,right=part['left'],part['right']
        words=[norm(x['text']) for x in rows[left:right]]
        s=''.join(words); t=norm(part['text'])
        match=difflib.SequenceMatcher(None,s[::-1],t[::-1],autojunk=False)
        mask=[0]*len(s)
        for i,j,n in match.get_matching_blocks():
            if n>=2:mask[len(s)-i-n:len(s)-i]=[1]*n
        ok=sum(mask)>=.72*len(t) and len(t)>.12*len(s)
        if not ok:raise ValueError('选句结果与原声差别过大，已停止自动剪辑')
        pos=0
        for i,w in enumerate(words,left):
            if part['first']<=i<part['stop']:
                rows[i]['ratio']=sum(mask[pos:pos+len(w)])/max(1,len(w))
            pos+=len(w)

def groups(rows,key):
    import itertools
    offset=0
    for k,g in itertools.groupby(rows,key):
        members=list(g)
        yield k,offset,offset+len(members),''.join(r['text'] for r in members)
        offset+=len(members)
if __name__=='__main__':
    p=sys.argv[1]
    rows=json.loads(Path('work/'+p+'.input').read_bytes())['rows']
    readings=json.loads(Path('work/'+p+'.select').read_bytes())
    align(rows,readings)
    for k,i,j,txt in groups(rows,lambda x:x['ratio']<.48):
        print('-' if k else '+',i+1,j,txt if len(txt)<44 else txt[:18]+'…'+txt[-15:])
