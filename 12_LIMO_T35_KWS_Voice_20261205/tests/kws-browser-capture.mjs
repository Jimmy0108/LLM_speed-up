// Run against a dedicated Chrome --remote-debugging-port=9223 and preview server on 8877.
// Media, KWS, ASR, TTS and NX replies are deterministic test doubles; production modules remain unmodified.
import fs from 'node:fs/promises';
const out=process.argv[2] || '/tmp/limo-kws-evidence/screenshots';
await fs.mkdir(out,{recursive:true});
const tabs=await(await fetch('http://127.0.0.1:9223/json')).json();
const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let id=0;const pending=new Map();
ws.onmessage=e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){pending.get(m.id)(m);pending.delete(m.id)}};
const call=(method,params={})=>new Promise((r,j)=>{const n=++id;pending.set(n,m=>m.error?j(Error(m.error.message)):r(m.result));ws.send(JSON.stringify({id:n,method,params}))});
const ev=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result?.value};
const wait=async(expr)=>{for(let i=0;i<200;i++){if(await ev(expr))return;await new Promise(r=>setTimeout(r,100))}throw Error('Timeout '+expr+' '+await ev("document.querySelector('#wake-status')?.textContent"))};
const shot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});await fs.writeFile(out+'/'+name+'.png',Buffer.from(r.data,'base64'))};
await call('Page.enable');await call('Runtime.enable');
const setup=async(width=1440,height=960)=>{
 await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<500});
 await call('Page.navigate',{url:'http://127.0.0.1:8877/'});await wait("document.querySelector('#wake-enable')");
 await ev(`(()=>{
  const original=window.fetch;window.__confirm='正確';window.__calls=[];window.__spoken=[];
  window.fetch=async(url,opts)=>{
   window.__calls.push(url);
   const reply=data=>new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}});
   if(url==='/api/kws')return reply({detected:window.__trigger===true});
   if(url==='/api/speech/warmup')return reply({ready:true});
   if(url==='/api/speech/transcribe') {const text=document.querySelector('#wake-controls').dataset.state==='recognizing'&&window.__saidCommand?window.__confirm:'我要先去藥局，再去檢驗中心';window.__saidCommand=true;return reply({text,original_text:text,suggestions:[]});}
   if(url==='/api/navigation/plan')return reply({stops:['藥局','檢驗中心'],request_id:'ui-fixture',cached:false,ros_round_trip_ms:1});
   return original(url,opts);
  };
  navigator.mediaDevices.getUserMedia=async()=>{const ctx=new AudioContext({sampleRate:16000});await ctx.resume();const osc=ctx.createOscillator(),gain=ctx.createGain(),dest=ctx.createMediaStreamDestination();gain.gain.value=0;osc.frequency.value=200;osc.connect(gain).connect(dest);osc.start();window.__gain=gain;window.__fixtureCtx=ctx;return dest.stream;};
  speechSynthesis.speak=u=>{window.__spoken.push(u.text);setTimeout(()=>u.onend?.(),200)};
 })()`);
 await ev("document.querySelector('#wake-enable').click()");await wait("document.querySelector('#wake-controls').dataset.state==='listening'");
};
const say=async()=>{await ev('window.__gain.gain.value=.15');await new Promise(r=>setTimeout(r,650));await ev('window.__gain.gain.value=0')};
const harmless = async () => {
 const before=await ev("document.querySelector('#wake-controls').dataset.state");
 await ev(`(()=>{const input=document.querySelector('#text-route-input') || document.querySelector('#search');
   for(const key of ['Shift','Tab','AudioVolumeUp']) input.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true}));
   input.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true})); input.click(); input.focus();
 })()`);
 if(await ev("document.querySelector('#wake-controls').dataset.state")!==before)throw Error('harmless focus/key/pointer cancelled voice');
};
const wakeAndCommand=async()=>{
 await ev('window.__trigger=true');await wait("document.querySelector('#wake-controls').dataset.state==='command'");
 await harmless();await shot('02-awake-text-input');await say();await wait("document.querySelector('#wake-controls').dataset.state==='confirmation'");
};
try {
 await setup();await shot('01-kws-listening');await wakeAndCommand();
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('started without confirmation');
 await harmless();await shot('03-route-awaits-confirmation');await say();await wait("document.querySelector('#wake-controls').dataset.state==='off'");
 if(!await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('positive confirmation failed');await shot('04-confirmed-simulation');
 const yes=await ev('({spoken:window.__spoken,calls:window.__calls})');
 await setup();await ev('window.__trigger=true');await wait("document.querySelector('#wake-controls').dataset.state==='command'");
 await ev("document.querySelector('#text-route-input').focus()");await call('Input.insertText',{text:'手動修改'});
 await wait("document.querySelector('#wake-controls').dataset.state==='off'");await shot('08-real-text-edit-cancels');
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('manual edit started route');
 await setup();await wakeAndCommand();await ev("document.querySelector('[data-floor=\"B1\"]').click()");
 await wait("document.querySelector('#wake-controls').dataset.state==='off'");await shot('09-manual-map-control-cancels');
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('manual route control started route');

 await setup();await ev("window.__confirm='重新輸入'");await wakeAndCommand();await say();await wait("document.querySelector('#wake-controls').dataset.state==='command'");await shot('05-rejected-rerecord');
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('negative confirmation started route');
 await setup();await ev("window.__confirm='正確但是取消'");await wakeAndCommand();await say();await wait("document.querySelector('#wake-controls').dataset.state==='confirmation'");await say();await wait("document.querySelector('#wake-controls').dataset.state==='off'");
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('ambiguous confirmation started route');
 await setup(390,844);await wakeAndCommand();await shot('06-mobile-confirmation');
 // Real pointer interruption invalidates any pending voice authorization, including emergency stop.
 await ev("document.querySelector('#estop').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));document.querySelector('#estop').click()");
 await wait("document.querySelector('#wake-controls').dataset.state==='off'");await shot('07-estop-cancels-voice');
 if(await ev("document.querySelector('#drive-state').textContent==='自主行駛'"))throw Error('estop failed');
 await fs.writeFile(out+'/browser-results.json',JSON.stringify({passed:true,positive:yes,negativeBlocked:true,ambiguousBlocked:true,manualInterruptBlocked:true,harmlessInteractionsPreserved:true,trustedEditCancelled:true,manualMapCancelled:true,fixtures:'all audio/service/TTS responses mocked',viewports:[[1440,960],[390,844]]},null,2));
 console.log('PASS wake UI -> plan -> explicit yes; no -> re-record; mobile and emergency interruption');
} finally {ws.close()}
