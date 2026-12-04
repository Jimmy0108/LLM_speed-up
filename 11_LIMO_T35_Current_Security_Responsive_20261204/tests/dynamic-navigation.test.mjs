import assert from 'node:assert/strict';
import {test} from 'node:test';
import {advance, buildPlan, initialPose} from '../site/navigation.js';
import {boundaryDecision, remainingTasks, validateTaskOrder} from '../site/dynamic-navigation.js';

const pharmacy = '1f-pharmacy';
const nurse = '1f-nurse-a';
const rehab = '1f-rehab';
const b1 = 'b1-logistics';
const job = (ids, phase = 'planning', candidate) => ({ids, phase, candidate, completed: new Set()});
const plan = ids => buildPlan(initialPose, ids.at(-1), {stopIds: ids});

test('candidate order preserves every intended stop exactly once', () => {
    assert.deepEqual(validateTaskOrder([pharmacy, nurse], [nurse, pharmacy]), [nurse, pharmacy]);
    for (const invalid of [[pharmacy], [nurse, nurse], [nurse, rehab], ['unmapped', nurse]]) {
        assert.throws(() => validateTaskOrder([pharmacy, nurse], invalid));
    }
});

test('pending update permits a still-valid next leg and holds before a cancelled leg', () => {
    const old = plan([pharmacy, nurse]);
    const update = job([nurse, rehab]);
    assert.equal(boundaryDecision(update, initialPose, old[0]).action, 'hold');
    assert.equal(boundaryDecision(update, initialPose, old[1]).action, 'keep');
    assert.equal(boundaryDecision(update, initialPose).action, 'hold');
});

test('boundary advancement does not consume a cancelled next leg after a delayed tick', () => {
    const old = plan([pharmacy, nurse]);
    const arrived = advance(old, {index: 0, elapsed: 0, pose: initialPose}, 100, true);
    assert.equal(arrived.index, 1);
    assert.equal(arrived.elapsed, 0);
    assert.deepEqual(remainingTasks(old, arrived.index), [nurse]);
});

test('commit starts from live pose and excludes stops completed while planning', () => {
    const old = plan([pharmacy, nurse]);
    const state = advance(old, {index: 0, elapsed: 0, pose: initialPose}, 100, true);
    const update = job([pharmacy, b1, rehab], 'ready', [rehab, pharmacy, b1]);
    update.completed.add(pharmacy);
    const outcome = boundaryDecision(update, state.pose, old[1]);
    assert.equal(outcome.action, 'switch');
    assert.equal(outcome.fallback, false);
    assert.deepEqual(remainingTasks(outcome.steps, 0), [rehab, b1]);
    assert.deepEqual(outcome.steps[0].points[0], {x: state.pose.x, y: state.pose.y});
});

test('planner failure uses a freshly verified local order or holds for invalid pose', () => {
    const update = job([nurse, b1], 'fallback');
    const outcome = boundaryDecision(update, initialPose);
    assert.equal(outcome.action, 'switch');
    assert.equal(outcome.fallback, true);
    assert.deepEqual(remainingTasks(outcome.steps, 0), [nurse, b1]);
    assert.equal(boundaryDecision(update, {...initialPose, x: -200}).action, 'hold');
    assert.equal(boundaryDecision(job([]), initialPose).action, 'finish');
});
