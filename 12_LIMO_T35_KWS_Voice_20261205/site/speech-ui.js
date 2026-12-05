const sampleRate = 16000;
const maximumSamples = sampleRate * 15;
const firstPreviewSamples = sampleRate * 1.6;
const nextPreviewSamples = sampleRate * 1.4;

export const speechControls = `
    <div class="speech-actions">
      <button type="button" data-speech-record>開始錄音</button>
      <button type="button" data-speech-cancel class="hidden">取消錄音</button>
      <span data-speech-status role="status"></span>
    </div>
    <p class="speech-preview hidden" data-speech-preview></p>
    <div class="speech-suggestions hidden" data-speech-suggestions></div>`;

export function encodeWav(chunks, count) {
    const data = new DataView(new ArrayBuffer(44 + count * 2));
    const word = (offset, text) => [...text].forEach((letter, i) => data.setUint8(offset + i, letter.charCodeAt(0)));
    word(0, 'RIFF');
    data.setUint32(4, data.byteLength - 8, true);
    word(8, 'WAVEfmt ');
    data.setUint32(16, 16, true);
    data.setUint16(20, 1, true);
    data.setUint16(22, 1, true);
    data.setUint32(24, sampleRate, true);
    data.setUint32(28, sampleRate * 2, true);
    data.setUint16(32, 2, true);
    data.setUint16(34, 16, true);
    word(36, 'data');
    data.setUint32(40, count * 2, true);
    let offset = 44;
    for (const chunk of chunks) {
        for (const sample of chunk) {
            data.setInt16(offset, Math.max(-1, Math.min(1, sample)) * 32767, true);
            offset += 2;
        }
    }
    const bytes = new Uint8Array(data.buffer);
    const parts = [];
    for (let i = 0; i < bytes.length; i += 8192) {
        parts.push(String.fromCharCode(...bytes.subarray(i, i + 8192)));
    }
    return btoa(parts.join(''));
}

export function attachSpeech(container, input, names, onChange = () => {}) {
    const record = container.querySelector('[data-speech-record]');
    const cancel = container.querySelector('[data-speech-cancel]');
    const status = container.querySelector('[data-speech-status]');
    const preview = container.querySelector('[data-speech-preview]');
    const suggestions = container.querySelector('[data-speech-suggestions]');
    let session;
    let disposed = false;

    function showPreview(text = '') {
        preview.textContent = text;
        preview.classList.toggle('hidden', !text);
    }

    function closeMedia(current) {
        clearTimeout(current.timer);
        current.stream?.getTracks().forEach(track => track.stop());
        if (current.context && current.context.state !== 'closed') {
            current.context.close().catch(() => {});
        }
    }

    function reset(current) {
        closeMedia(current);
        current.request.abort();
        if (session !== current) return;
        session = undefined;
        record.disabled = false;
        record.textContent = '開始錄音';
        cancel.classList.add('hidden');
    }

    function renderSuggestions(text, matches = []) {
        suggestions.replaceChildren();
        suggestions.classList.toggle('hidden', !matches.length);
        for (const item of matches) {
            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = `「${item.text}」改為「${item.replacement}」`;
            button.onclick = () => {
                if (input.value !== text) {
                    suggestions.classList.add('hidden');
                    return;
                }
                const characters = [...text];
                input.value = characters.slice(0, item.start).join('') + item.replacement +
                    characters.slice(item.end).join('');
                input.dispatchEvent(new Event('input', {bubbles: true}));
                const delta = [...item.replacement].length - (item.end - item.start);
                renderSuggestions(input.value, matches.filter(match => match !== item).map(match =>
                    match.start < item.start ? match : {...match, start: match.start + delta, end: match.end + delta}));
                status.textContent = '已採用地點建議，請再核對完整文字。';
            };
            suggestions.append(button);
        }
    }

    async function transcribe(current, vocabulary) {
        const response = await fetch('/api/speech/transcribe', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            signal: current.request.signal,
            body: JSON.stringify({wav: encodeWav(current.chunks, current.count), names: vocabulary}),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        return result;
    }

    async function previewRecording(current) {
        try {
            const result = await transcribe(current, []);
            if (session === current && current.recording) showPreview(`暫定辨識｜${result.text}`);
        } catch {
            // Short clips may contain only silence. Keep collecting audio for the next pass.
        } finally {
            current.pendingPreview = undefined;
        }
    }

    async function finish(current) {
        if (session !== current || !current.recording) return;
        current.recording = false;
        closeMedia(current);
        record.disabled = true;
        record.textContent = '辨識中';
        status.textContent = '正在本機辨識語音…';
        try {
            if (!current.count) throw new Error('沒有錄到聲音，請重新錄音。');
            const started = performance.now();
            // The worker accepts one call at a time. Let the pending preview finish first.
            await current.pendingPreview;
            if (session !== current || disposed) return;
            const result = await transcribe(current, names);
            if (session !== current || disposed) return;
            if (current.edited) {
                showPreview(`語音辨識｜${result.text}`);
                status.textContent = '辨識已完成，已保留你錄音期間修改的文字。';
                return;
            }
            if (input.maxLength > 0 && result.text.length > input.maxLength) {
                showPreview(`語音辨識｜${result.text}`);
                status.textContent = '辨識文字超過輸入上限，請縮短指令後重錄。';
                return;
            }
            input.value = result.text;
            input.dispatchEvent(new Event('input', {bubbles: true}));
            renderSuggestions(result.text, result.suggestions);
            showPreview(result.original_text === result.text ? '' : `校正前｜${result.original_text || result.text}`);
            const seconds = ((performance.now() - started) / 1000).toFixed(2);
            status.textContent = `本機辨識 ${seconds} 秒，請核對文字後再送出。`;
        } catch (error) {
            if (session === current && !disposed) {
                showPreview();
                status.textContent = error.message || '語音辨識失敗。';
            }
        } finally {
            reset(current);
        }
    }

    record.onclick = async () => {
        if (disposed) return;
        if (session) {
            if (session.recording) finish(session);
            return;
        }
        const current = {request: new AbortController(), chunks: [], count: 0,
            nextPreview: firstPreviewSamples, edited: false};
        session = current;
        record.disabled = true;
        cancel.classList.remove('hidden');
        suggestions.classList.add('hidden');
        showPreview();
        status.textContent = '正在準備本機語音模型，請等候錄音提示…';
        try {
            if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
                throw new Error('請使用 T35 本機頁面或受信任的區網 HTTPS 網址錄音。');
            }
            current.context = new AudioContext({sampleRate});
            // Start under the button's user gesture before waiting for model warmup.
            current.context.resume().catch(() => {});
            const response = await fetch('/api/speech/warmup', {method: 'POST', signal: current.request.signal});
            if (response.status === 403) throw new Error('請使用 T35 本機頁面或區網 HTTPS 網址錄音。');
            const readiness = await response.json();
            if (!response.ok) throw new Error(readiness.error);
            if (session !== current) return;
            status.textContent = '正在開啟麥克風…';
            current.stream = await navigator.mediaDevices.getUserMedia({
                audio: {channelCount: 1, noiseSuppression: true, echoCancellation: true},
            });
            if (session !== current) return closeMedia(current);
            await current.context.audioWorklet.addModule('./speech-capture.js');
            await current.context.resume();
            if (session !== current) return closeMedia(current);
            const source = current.context.createMediaStreamSource(current.stream);
            const capture = new AudioWorkletNode(current.context, 'limo-microphone', {
                channelCount: 1, channelCountMode: 'explicit',
            });
            capture.port.onmessage = ({data}) => {
                if (session !== current || !current.recording) return;
                const chunk = data.subarray(0, maximumSamples - current.count);
                current.chunks.push(chunk);
                current.count += chunk.length;
                if (current.count >= maximumSamples) {
                    finish(current);
                } else if (current.count >= current.nextPreview && !current.pendingPreview) {
                    current.nextPreview = current.count + nextPreviewSamples;
                    current.pendingPreview = previewRecording(current);
                }
            };
            current.recording = true;
            source.connect(capture).connect(current.context.destination);
            current.timer = setTimeout(() => finish(current), 15000);
            record.disabled = false;
            record.textContent = '結束錄音';
            status.textContent = '錄音中，辨識文字會持續更新。最多 15 秒。';
        } catch (error) {
            if (session === current) {
                status.textContent = error.name === 'NotFoundError' ? '找不到麥克風，請先接上麥克風。' :
                    error.name === 'NotAllowedError' ? '麥克風權限未允許，可改用文字。' : error.message;
            }
            reset(current);
        }
    };
    const clearSuggestions = () => {
        if (session) session.edited = true;
        suggestions.classList.add('hidden');
        onChange();
    };
    input.addEventListener('input', clearSuggestions);
    cancel.onclick = () => {
        if (session) reset(session);
        showPreview();
        status.textContent = '已取消語音輸入。';
    };
    return () => {
        disposed = true;
        if (session) reset(session);
        input.removeEventListener('input', clearSuggestions);
    };
}
