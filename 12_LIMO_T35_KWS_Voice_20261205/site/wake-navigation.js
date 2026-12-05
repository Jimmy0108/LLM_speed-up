import {encodeWav} from './speech-ui.js';
import {confirmationIntent, Endpoint, isManualVoiceInterruption} from './voice-policy.js';

export function mountWakeNavigation(adapter) {
    const panel = document.createElement('section');
    panel.id = 'wake-controls';
    panel.innerHTML = `<button id="wake-enable" type="button" aria-pressed="false">啟用「小蔣」喚醒</button>
      <span id="wake-status" role="status" aria-live="polite">喚醒已關閉</span>`;
    document.querySelector('.map-search-area').append(panel);
    const button = panel.querySelector('button');
    const label = panel.querySelector('span');
    let session, phase = 'off', generation = 0, applyingDraft = false;
    function applyDraft(action) {
        applyingDraft = true;
        try { return action(); } finally { applyingDraft = false; }
    }
    function state(value, text) { phase = value; panel.dataset.state = value; label.textContent = text;
        document.querySelectorAll('[data-wake-message]').forEach(el => el.textContent = text); }
    function stop(message = '喚醒已關閉') {
        generation++;
        const old = session; session = undefined;
        old?.abort.abort();
        old?.stream?.getTracks().forEach(t => t.stop());
        old?.context?.close().catch(() => {});
        old?.utteranceCancel?.();
        if (old?.speaking) speechSynthesis.cancel();
        button.textContent = '啟用「小蔣」喚醒'; button.setAttribute('aria-pressed', 'false');
        state('off', message);
    }
    function valid(s) { return session === s && !s.abort.signal.aborted; }
    async function post(s, url, body) {
        const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
            signal:s.abort.signal, ...(body ? {body:JSON.stringify(body)} : {})});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '語音服務不可用');
        if (!valid(s)) throw new DOMException('Cancelled', 'AbortError');
        return data;
    }
    async function speak(s, text) {
        state('prompt', text);
        if (!('speechSynthesis' in window)) throw new Error('瀏覽器沒有語音朗讀，請使用文字規劃確認。');
        await new Promise((resolve, reject) => {
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = 'zh-TW'; utterance.rate = 0.95;
            const timer = setTimeout(() => { speechSynthesis.cancel(); reject(new Error('朗讀逾時，請改用文字確認。')); }, 20000);
            const finish = error => {clearTimeout(timer); s.speaking = false; s.utteranceCancel = undefined; error ? reject(error) : resolve();};
            s.utteranceCancel = () => finish(new DOMException('Cancelled','AbortError'));
            utterance.onend = () => finish();
            utterance.onerror = () => finish(new Error('朗讀失敗，請使用文字確認。'));
            s.speaking = true; speechSynthesis.speak(utterance);
        });
        // Ignore speaker tail so our own question cannot authorize a route.
        await new Promise(resolve => setTimeout(resolve, 600));
        if (!valid(s)) throw new DOMException('Cancelled','AbortError');
    }
    function listen(s, kind) {
        s.chunks = []; s.count = 0; s.endpoint = new Endpoint();
        state(kind, kind === 'command' ? '請說導航地點；停頓 1.2 秒後送出' : '請回答「正確」或「重新輸入」');
    }
    async function onWake(s) {
        state('warming', '已聽到「小蔣」，正在準備語音…');
        await post(s, '/api/speech/warmup');
        applyDraft(() => adapter.openDraft());
        await speak(s, '我在，請說出要導航的地點。');
        listen(s, 'command');
    }
    async function finishUtterance(s, kind, endpoint) {
        state('recognizing', '正在辨識，請稍候…');
        if (endpoint === 'empty' || s.endpoint.voiced < 4000) throw new Error('沒有清楚人聲，請重新喚醒。');
        const result = await post(s, '/api/speech/transcribe', {wav:encodeWav(s.chunks, s.count), names:kind === 'command' ? adapter.names : []});
        if (kind === 'command') {
            applyDraft(() => adapter.setDraft(result.text));
            state('planning', `辨識：${result.text}；等待導航順序…`);
            s.snapshot = await adapter.plan(result.text, s.abort.signal);
            if (!valid(s)) return;
            state('confirming', '路線已驗證，等待語音確認');
            await speak(s, `導航順序是${s.snapshot.description}。這些地點正確嗎？請回答正確，或重新輸入。`);
            s.retries = 0;
            listen(s, 'confirmation');
        } else {
            const intent = confirmationIntent(result.text);
            if (intent === 'yes') {
                if (!adapter.commit(s.snapshot)) throw new Error('路線或安全狀態已改變，請重新規劃。');
                stop('已確認，模擬導航開始；喚醒已關閉');
            } else if (intent === 'no') {
                adapter.reject(s.snapshot); s.snapshot = undefined;
                applyDraft(() => adapter.openDraft());
                await speak(s, '好的，請重新說出導航地點。');
                listen(s, 'command');
            } else {
                if (++s.retries > 1) throw new Error('未收到明確確認，沒有開始導航。');
                await speak(s, '沒有聽清楚，請回答正確，或重新輸入。');
                listen(s, 'confirmation');
            }
        }
    }
    function append(s, chunk) {
        if (!valid(s)) return;
        if (phase === 'command' || phase === 'confirmation') {
            const kind = phase;
            s.chunks.push(chunk); s.count += chunk.length;
            const end = s.endpoint.push(chunk);
            if (end) finishUtterance(s, kind, end).catch(e => fail(s,e));
        } else if (phase === 'listening') {
            s.kwsChunks.push(chunk); s.kwsCount += chunk.length;
            // One in-flight request and at most one second queued; never accumulate an unbounded audio queue.
            if (s.kwsCount > 16000) { s.kwsChunks = []; s.kwsCount = 0; stop('KWS 處理落後，已停止聆聽，請重試'); return; }
            if (s.kwsCount >= 8000 && !s.busy) {
                const count = s.kwsCount, chunks = s.kwsChunks;
                s.kwsChunks = []; s.kwsCount = 0; s.busy = true;
                // WAV header is omitted for the bounded PCM streaming KWS endpoint.
                const pcm = atob(encodeWav(chunks,count)).slice(44);
                post(s, '/api/kws', {session:s.id, pcm:btoa(pcm)}).then(result => {
                    if (result.detected && phase === 'listening') {
                        s.kwsChunks = []; s.kwsCount = 0;
                        return onWake(s);
                    }
                }).catch(e => fail(s,e)).finally(() => {s.busy = false;});
            }
        }
    }
    function fail(s,e) { if (valid(s)) { adapter.reject(s.snapshot); stop(e.message || '語音流程已停止，請使用文字輸入'); } }
    button.onclick = async () => {
        if (session) {adapter.reject(session.snapshot); stop(); return;}
        if (!adapter.canStart()) {label.textContent = '請先關閉對話框並結束當前任務，再啟用喚醒'; return;}
        const epoch = ++generation;
        const s = {abort:new AbortController(), id:crypto.randomUUID(), kwsChunks:[], kwsCount:0};
        session = s; button.textContent = '停止聆聽'; button.setAttribute('aria-pressed','true');
        state('starting','準備麥克風；僅在本頁開啟期間聆聽');
        try {
            if (!navigator.mediaDevices?.getUserMedia) throw new Error('喚醒需要本機頁面或受信任 HTTPS 與麥克風權限');
            s.context = new AudioContext({sampleRate:16000}); await s.context.resume();
            if (s.context.sampleRate !== 16000) throw new Error('音訊裝置無法提供 16 kHz，請改用手動錄音');
            s.stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
            if (!valid(s) || epoch !== generation) {s.stream.getTracks().forEach(t=>t.stop());return;}
            await s.context.audioWorklet.addModule('./speech-capture.js');
            if (!valid(s)) return;
            const node = new AudioWorkletNode(s.context,'limo-microphone',{channelCount:1,channelCountMode:'explicit'});
            node.port.onmessage = e => append(s,e.data);
            s.context.createMediaStreamSource(s.stream).connect(node).connect(s.context.destination);
            state('listening','正在聆聽「小蔣」；請先喚醒，等提示後說地點');
        } catch(e) {fail(s,e);}
    };
    const interrupt = e => {
        if (!session || applyingDraft || panel.contains(e.target)) return;
        const target = e.target?.closest ? e.target : null;
        if (!target) return;
        const edit = target.closest('input,textarea,select,[contenteditable="true"]');
        const manual = isManualVoiceInterruption({
            type: e.type, key: e.key, trusted: e.isTrusted,
            editable: Boolean(edit), search: Boolean(target.closest('#search')),
            action: Boolean(target.closest('button,a,[role="button"],[data-room-id],[data-motion]')),
            urgent: Boolean(target.closest('#estop,#lock,[data-motion]')),
            map: Boolean(target.closest('#floor-map')), backdrop: target.id === 'modal',
        });
        if (!manual) return;
        panel.dataset.lastInterruption = `${e.type}:${target.id || target.tagName}`;
        adapter.reject(session.snapshot);
        stop(e.type === 'input' || e.type === 'change'
            ? '已手動修改輸入，語音確認已取消，請核對後送出文字'
            : '已操作其他控制，語音確認已取消');
    };
    for (const type of ['pointerdown','keydown','click','input','change']) {
        document.addEventListener(type,interrupt,true);
    }
    document.addEventListener('visibilitychange',()=>{if(document.hidden && session) {adapter.reject(session.snapshot);stop('頁面移至背景，已停止聆聽');}});
    window.addEventListener('pagehide',()=>stop());
    return {stop};
}
