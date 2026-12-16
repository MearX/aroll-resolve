"""Local-only process started from Resolve; cached artifacts are never timeline mutations."""
import json,sys,tempfile,os,subprocess,hashlib,wave
from pathlib import Path
from cutter import *
from phrases import units
ROOT=Path(__file__).resolve().parent
TOOLS=ROOT/'work'
CACHE=Path.home()/'Library/Caches/ARollV2'
def say(s):
    print(s,flush=True)
def filekey(s):
    st=Path(s['path']).stat()
    return hashlib.sha256(json.dumps([s['path'],st.st_size,st.st_mtime_ns,s['first'],s['stop'],round(s['fps'],5),'asr1']).encode()).hexdigest()
def save(path,d):
    tmp=path.with_suffix('.'+str(os.getpid())+'.tmp')
    tmp.write_text(json.dumps(d,ensure_ascii=False));os.replace(tmp,path)
def load(path):
    return json.loads(Path(path).read_bytes())
def process(source,cache,subs=False):
    fp=source['fps'];offset=source['first']/fp;dur=(source['stop']-source['first'])/fp
    if dur<.4 and not subs: raise ValueError('存在不足 0.4 秒的片段，请从原片轨道运行。')
    cache.mkdir(mode=0o700,parents=True,exist_ok=True)
    wav=cache/'sound.wav';result=cache/'sound.asr.json';sig=cache/'signals.json'
    if not wav.exists():
        info=json.loads(subprocess.check_output(['/opt/homebrew/bin/ffprobe','-v','error','-show_entries','stream=codec_type,avg_frame_rate,start_time','-of','json',source['path']]))['streams']
        v=next(x for x in info if x['codec_type']=='video')
        aud=[x for x in info if x['codec_type']=='audio']
        num,den=map(float,v['avg_frame_rate'].split('/'))
        if len(aud)!=1 or not den or abs(num/den-fp)>.02 or abs(float(v.get('start_time',0))-float(aud[0].get('start_time',0)))>.02:
            raise ValueError('仅支持原始帧率、单路同步机内音频，请检查 '+source['name'])
        tmp=cache/(str(os.getpid())+'.wav')
        subprocess.run(['/opt/homebrew/bin/ffmpeg','-v','error','-y','-nostdin','-ss',str(offset),'-i',source['path'],'-t',str(dur),'-map','0:a:0','-ac','1','-ar','16000',str(tmp)],check=True)
        with wave.open(str(tmp)) as stream:
            if abs(stream.getnframes()/16000-dur)>.15:raise ValueError('声音时长与画面不一致，已停止。')
        os.replace(tmp,wav)
    if subs and dur<.4:return dict(blocks=[]),wav,None
    if not result.exists():
        subprocess.run([sys.executable,str(ROOT/'transcribe.py'),str(wav)],check=True)
    if subs:return load(result),wav,None
    if not sig.exists():
        say('检查画面朝向和语音')
        def signals(cmd):
            return [json.loads(line) for line in subprocess.check_output(cmd).splitlines()]
        vis=signals([str(TOOLS/'ARollVision'),source['path'],str(offset),str(offset+dur),'-'])
        for v in vis:v['time']-=offset
        snd=signals([str(TOOLS/'ARollSound'),str(wav)])
        if not vis or not snd:raise ValueError('本次画面或声音分析失败，请确认原片在线')
        save(sig,[vis,snd])
    return load(result),wav,load(sig)
def review(req,temp):
    os.umask(0o077)
    sources=req['sources'];script=req.get('script','')
    rows=[];records=[];t=0;keys=[];subs=req.get('mode')=='subs';plain=[]
    for k,s in enumerate(sources):
        say(f"{k+1} / {len(sources)}   {s['name']}   读取同期声")
        key=filekey(s); keys.append(key)
        d,wav,sig=process(s,CACHE/key,subs)
        if subs:
            try:part=units(d,k)
            except ValueError:part=[]
            plain.append(dict(source=k,first=s['first'],stop=s['stop'],text=''.join(x['text'] for x in part),suggest=False,reason=''))
            continue
        part=units(d,k)
        for r in part:r.update(t=t+r['a'],end=t+r['b'])
        describe(part,*sig)
        t+=(s['stop']-s['first'])/s['fps']
        rows.extend(part);records.append((part,s,d,wav))
    if subs:
        if not any(x['text'] for x in plain):raise ValueError('未识别到口播语音。')
        return dict(sources=sources,presets=[dict(rows=plain)],warning='')
    if len(rows)<2:
        raise ValueError('可用语句不足，未生成初剪。')
    payload=dict(rows=[{k:v for k,v in x.items() if k in ('src','a','b','t','end','text','risk')} for x in rows],script=script)
    draft=hashlib.sha256(json.dumps([keys,script,'draft3']).encode()).hexdigest()
    out=CACHE/(draft+'.json')
    if not out.is_file():
        save(temp/'lines.json',payload)
        model=next((TOOLS/'hf/hub/models--mlx-community--Qwen3.5-4B-4bit/snapshots').glob('*/model.safetensors')).parent
        subprocess.run([str(TOOLS/'lm/bin/python'),str(ROOT/'selection.py'),str(temp/'lines.json'),str(model),str(temp/'selected.json')],check=True)
        save(out,load(temp/'selected.json'))
    say('检查重录与停顿，定位剪点')
    decide(rows,load(out),script)
    pieces=[]
    for part,s,d,wav in records:
        pieces.extend(cut(part,s,d,wav))
    if not any(not x['suggest'] for x in pieces):raise ValueError('没有保留内容，请核对素材。')
    for k,r in enumerate(pieces[:-1]):
        if r['suggest'] and r['text'] and not pieces[k+1]['suggest']:
            r['repeat']=k+2;r['kind']='对照'
    flagged=sum(1 for r in rows if r['risk'])
    warn=f'{flagged} 处转录有疑问，已保留，请试听。' if flagged else ''
    return dict(sources=sources,presets=[dict(rows=pieces,name='自然',minimum=.58)],warning=warn,hasScript=bool(script.strip()),mode='local')
if __name__=='__main__':
    temp=Path(sys.argv[1])
    try:save(temp/'review.json',review(load(temp/'request.json'),temp))
    except Exception as exc:
        import traceback
        traceback.print_exc()
        (temp/'error').write_text(str(exc)[:550]);sys.exit(1)
