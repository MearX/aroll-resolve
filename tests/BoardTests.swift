let boardTests="""
(()=>{
function ok(v,what){if(!v){host('err',{msg:what});throw new Error(what)}}
ok(cues.length>0,'empty');ok(els.length===w.length,'words');
const snapshot=()=>JSON.stringify([keep,cues.map(c=>[c.t,c.u,c.key])]),start=snapshot();
const runSearch=q=>{$('query').value=q;search()};
const send=(el,type)=>el.dispatchEvent(new MouseEvent(type,{bubbles:true,buttons:1}));
if(!subsOnly){
 let initial=total();
 tab(0);nextDrop();tab(1);
 runSearch('微波炉');ok(content(sel).replace('、','')==='微波炉','unit boundaries');
 change(false);ok(!cues.some(c=>c.text.includes('微波炉')),'delete');
 ok(cues.some(c=>c.text.includes('油烟机')),'neighbour');
 $('undo').click();ok(total()===initial,'restore');runSearch('');
 let atom=w.find(x=>x.txt&&!keep[x.i]);
 if(atom){
   send(els[atom.i],'mousedown');send(els[atom.i],'mouseup');
   ok(editing.deleted,'deleted selection');
   const id=editing.ids[0];$('captionInput').value='重录测试';$('applyText').click();
   ok(!cues.some(c=>c.text.includes('重录测试')),'deleted correction hidden');
   batch(editing.ids,true);ok(byWord[id]&&!byWord[id].deleted,'restored text');
   $('undo').click();$('undo').click()
 }
 let el=els[cues[0].ids[0]];send(el,'mousedown');send(el,'mouseup');send(el,'dblclick');
 ok(!$('pop').hidden&&editing===cues[0],'sentence selection');
 $('captionInput').value='单句测试';$('captionInput').oninput();
 ok($('sub').textContent==='单句测试','live preview');
 $('applyText').click();ok(cues[0].text==='单句测试','single correction');
 ok(cues[0].ids.map(i=>els[i].textContent).join('').includes('单句测试'),'transcript changes');
 tab(2);ok($('cap0').textContent.includes('单句测试'),'shared cue');$('undo').click();tab(1);
 select([...cues[0].ids,...cues[1].ids]);$('captionInput').value='第一句话';$('lineNext').click();
 ok(cues[0].text==='第一句话'&&editing===cues[1],'multiple selection');$('undo').click()
}
cue(0);$('captionInput').value='A.1测试a.1测试';correct();
$('replaceToggle').click();runSearch('a.1');ok(hit.length===2,'literal repeated hits');
$('replacement').value='新版';$('replaceOne').click();ok(cues[0].text==='新版测试a.1测试','single match only');
$('undo').click();$('replacement').value='加长型号';$('replaceAll').click();
ok(cues[0].text==='加长型号测试加长型号测试','all occurrences');
$('undo').click();ok(cues[0].text==='A.1测试a.1测试','group undo');$('redo').click();
ok(cues[0].text==='加长型号测试加长型号测试','redo');$('undo').click();$('undo').click();
ok(snapshot()===start,'timings preserved');
runSearch('油烟机');const n=hit.length;ok(n>0,'product name');
const original=cues.map(c=>c.text),deleted=w.filter(x=>!keep[x.i]).map(x=>shown(x.i)).join('');
$('replacement').value='测试型号';$('replaceAll').click();
ok(cues.every((c,i)=>c.text===original[i].replaceAll('油烟机','测试型号')),'bulk result');
ok(w.filter(x=>!keep[x.i]).map(x=>shown(x.i)).join('')===deleted,'protected deleted text');
ok(snapshot()===start,'bulk preserved timing');
if(!subsOnly){
 runSearch('微波炉');change(false);ok(cues.some(c=>c.text.includes('测试型号')),'correction survives recut');$('undo').click()
}
if(D.prior){tab(2);cue(0);$('captionInput').value='单句校对测试';finish('srt');return}
$('undo').click();ok(cues.every((c,i)=>c.text===original[i]),'all undone');
tab(2);cue(0);$('captionInput').value='字幕修改测试';correct();ok(cues[0].text==='字幕修改测试','correction');$('undo').click();ok(cues[0].text!=='字幕修改测试','undo');
const k=cues.findIndex(c=>c.last-c.first>F*1.8);mute();cue(k);audition(false,0);
setTimeout(()=>{if(!(playing&&current>cues[k].first))host('err',{msg:'playback',current,playing,k});ok(playing&&current>cues[k].first,'play');stop();finish('write')},1100)
})()
"""
