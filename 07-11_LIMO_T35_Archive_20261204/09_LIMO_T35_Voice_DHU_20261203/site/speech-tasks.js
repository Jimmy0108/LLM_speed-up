import {resolveBridgeStops} from './navigation.js';

// Interpret only explicit commands. Applying the resulting draft is a separate UI action.
export function interpretTaskText(text, currentTaskId) {
    const command = text.normalize('NFKC').trim()
        .replace(/^\s*(?:請(?:幫我)?|我想(?:要)?|我要)\s*/, '');
    const markers = [...command.matchAll(/取消|移除|刪除|新增|加上|加入/g)];
    if (!markers.length || markers[0].index !== 0) {
        throw new Error('請明確說出「取消」或「新增」，也可直接勾選下面的任務。');
    }
    const add = [];
    const cancel = [];
    for (let i = 0; i < markers.length; i++) {
        const marker = markers[i];
        const list = command.slice(marker.index + marker[0].length, markers[i + 1]?.index)
            .trim().replace(/[，,。；;\s]+$/, '')
            .replace(/(?:然後|接著|並且|並|以及|再|和|與)\s*$/, '')
            .replace(/[，,。；;\s]+$/, '').trim();
        if (!list || /不|不要|改成|換成|全部|除了|如果/.test(list)) {
            throw new Error('取消或新增的地點不夠明確，請修正文字或使用勾選。');
        }
        const ids = list.split(/[，,、及與和]+/).map(name => {
            const alias = name.trim().replace(/^地下一樓/, 'B1').replace(/^一樓/, '1F').replace(/^二樓/, '2F');
            if (alias === '目前目的地' && currentTaskId) return currentTaskId;
            return resolveBridgeStops([alias])[0];
        });
        const target = /取消|移除|刪除/.test(marker[0]) ? cancel : add;
        target.push(...ids);
    }
    if (cancel.some(id => add.includes(id))) {
        throw new Error('同一地點同時有取消與新增指令，請先確認。');
    }
    return {cancel: [...new Set(cancel)], add: [...new Set(add)]};
}
