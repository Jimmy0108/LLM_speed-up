import test from 'node:test';
import assert from 'node:assert/strict';
import {confirmationIntent, Endpoint} from '../site/voice-policy.js';
test('only explicit unmixed confirmation authorizes a route',()=>{
    for(const text of ['正確。','是的','沒錯','確認']) assert.equal(confirmationIntent(text),'yes');
    for(const text of ['不正確','不是','重新輸入','取消']) assert.equal(confirmationIntent(text),'no');
    for(const text of ['不要開始導航','正確但是取消','對嗎','正確的話再去藥局','','藥局']) assert.equal(confirmationIntent(text),'unknown');
});
test('endpoint waits for speech and sustained silence, has a bounded no-speech timeout',()=>{
    const e=new Endpoint();const voice=new Float32Array(800).fill(.1),quiet=new Float32Array(800);
    for(let i=0;i<8;i++) assert.equal(e.push(voice),null);
    for(let i=0;i<23;i++) assert.equal(e.push(quiet),null);
    assert.equal(e.push(quiet),'done');
    const empty=new Endpoint();let end;for(let i=0;i<140;i++)end=empty.push(quiet);
    assert.equal(end,'empty');
});

test('voice takeover ignores focus keys and incidental touches, but blocks edits and control actions',async()=>{
    const {isManualVoiceInterruption: check}=await import('../site/voice-policy.js');
    for(const key of ['Shift','Tab','Control','Alt','AudioVolumeUp','a']) {
        assert.equal(check({type:'keydown',key,editable:true}),false,key);
    }
    assert.equal(check({type:'pointerdown',editable:true}),false);
    assert.equal(check({type:'click',editable:true}),false);
    assert.equal(check({type:'input',editable:true,trusted:false}),false,'ASR fill is not manual editing');
    assert.equal(check({type:'input',editable:true,trusted:true}),true);
    assert.equal(check({type:'change',editable:true,trusted:true}),true);
    assert.equal(check({type:'keydown',key:'Escape'}),true);
    assert.equal(check({type:'keydown',key:'Enter',search:true}),true);
    assert.equal(check({type:'keydown',key:' ',map:true}),true);
    assert.equal(check({type:'pointerdown',urgent:true}),true);
    assert.equal(check({type:'pointerdown',map:true}),true);
    assert.equal(check({type:'click',action:true}),true);
    assert.equal(check({type:'click',backdrop:true}),true);
});
