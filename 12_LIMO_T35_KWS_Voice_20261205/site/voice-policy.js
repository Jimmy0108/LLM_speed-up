// Exact confirmation grammar. Negation, mixed intent and extra text never authorize motion.
export function confirmationIntent(text) {
    const value = text.normalize('NFKC').replace(/[\s，。！？、,.!?；;：:]/gu, '');
    if (['正確', '對', '對的', '是', '是的', '沒錯', '確認'].includes(value)) return 'yes';
    if (['不對', '錯誤', '錯了', '不是', '不正確', '重新輸入', '重來', '取消', '不要'].includes(value)) return 'no';
    return 'unknown';
}

// Conservative acoustic endpoint; RMS is an endpoint heuristic, not speaker identification.
export class Endpoint {
    constructor(rate = 16000) { this.rate = rate; this.count = 0; this.voiced = 0; this.quiet = 0; }
    push(samples) {
        this.count += samples.length;
        const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
        if (rms > 0.015) { this.voiced += samples.length; this.quiet = 0; }
        else this.quiet += samples.length;
        if (this.count >= this.rate * 15) return 'limit';
        if (this.voiced >= this.rate * 0.25 && this.quiet >= this.rate * 1.2) return 'done';
        if (!this.voiced && this.count >= this.rate * 7) return 'empty';
        return null;
    }
}

// Focus, modifier/media keys and incidental touches do not transfer control.
// Actual edits and actions still invalidate a pending voice authorization.
export function isManualVoiceInterruption({type, key, trusted, editable, search, action, urgent, map, backdrop}) {
    if (type === 'input' || type === 'change') return Boolean(trusted && editable);
    if (type === 'pointerdown') return Boolean(urgent || map);
    if (type === 'click') return Boolean(action || backdrop);
    if (type === 'keydown') return key === 'Escape' ||
        (key === 'Enter' && Boolean(action || search || map)) ||
        (key === ' ' && Boolean(action || map));
    return false;
}
