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

// Ordinary interaction does not cancel dictation. Explicit dialog close and safety actions do.
export function isManualVoiceInterruption({type, key, closing, urgent, ownsDialog}) {
    if (urgent && (['pointerdown','click'].includes(type) || (type === 'keydown' && ['Enter',' '].includes(key)))) return true;
    if (ownsDialog && type === 'keydown' && key === 'Escape') return true;
    return Boolean(ownsDialog && closing && type === 'click');
}
