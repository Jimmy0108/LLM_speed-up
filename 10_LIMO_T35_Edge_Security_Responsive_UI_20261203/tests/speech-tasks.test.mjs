import assert from 'node:assert/strict';
import {test} from 'node:test';
import {interpretTaskText} from '../site/speech-tasks.js';

test('explicit cancel and add commands resolve to map IDs, including spoken floors', () => {
    assert.deepEqual(interpretTaskText('請幫我取消護理站 A，新增藥局、二樓值班室。'), {
        cancel: ['1f-nurse-a'], add: ['1f-pharmacy', '2f-duty-room'],
    });
    assert.deepEqual(interpretTaskText('取消目前目的地，加入地下一樓電梯', '1f-lab'), {
        cancel: ['1f-lab'], add: ['b1-elevator'],
    });
});

test('ambiguous speech never returns partial edits', () => {
    for (const text of ['不要取消護理站 A', '取消未知房間，再新增藥局',
                        '取消電梯', '取消藥局，再新增藥局', '先去藥局再去護理站 A',
                        '取消藥局，不要新增護理站 A', '如果很忙就取消藥局']) {
        assert.throws(() => interpretTaskText(text));
    }
});
