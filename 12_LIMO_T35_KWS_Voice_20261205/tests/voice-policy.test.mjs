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

test('dictation survives ordinary input; only its dialog close and safety controls cancel',async()=>{
    const {isManualVoiceInterruption: check}=await import('../site/voice-policy.js');
    for(const key of ['Shift','Tab','Control','Alt','AudioVolumeUp','a','Enter']) {
        assert.equal(check({type:'keydown',key,ownsDialog:true}),false,key);
    }
    for (const type of ['input','change','pointerdown','click']) {
        assert.equal(check({type,trusted:true,editable:true,action:true,map:true,ownsDialog:true}),false);
    }
    assert.equal(check({type:'click',closing:true,ownsDialog:true}),true);
    assert.equal(check({type:'keydown',key:'Escape',ownsDialog:true}),true);
    assert.equal(check({type:'keydown',key:'Escape',ownsDialog:false}),false);
    assert.equal(check({type:'pointerdown',urgent:true}),true);
    assert.equal(check({type:'click',urgent:true}),true);
    assert.equal(check({type:'keydown',key:'Enter',urgent:true}),true);
});
