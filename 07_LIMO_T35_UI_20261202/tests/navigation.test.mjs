import assert from 'node:assert/strict';
import {test} from 'node:test';

import {advance, buildPlan, initialPose, places, requestStopOrder, resolveBridgeStops, sampleDrive} from '../site/navigation.js';

const begin = (pose = initialPose) => ({index: 0, elapsed: 0, pose});
const createPlan = (id, origin = initialPose) => buildPlan(origin, id, {stopIds: [id]});

test('marker rotates along each segment, including after a turn', () => {
    const [drive] = createPlan('1f-nurse-a');
    const atStart = sampleDrive(drive, 0, 0);
    const atTurn = sampleDrive(drive, (160 / drive.pixels) * drive.seconds, 0);
    const atEnd = sampleDrive(drive, drive.seconds, 0);
    assert.equal(atStart.heading, 0);
    assert.equal(atTurn.heading, 90);
    assert.equal(atEnd.heading, 0);
    assert.deepEqual([atEnd.x, atEnd.y], [670, 290]);
});

test('waiting holds the robot and riding transfers it only after the ride', () => {
    const route = createPlan('2f-nurse-b');
    const [drive, wait, ride, last] = route;
    assert.deepEqual(route.map(step => step.type), ['drive', 'wait', 'ride', 'drive']);
    let state = advance(route, begin(), drive.seconds);
    assert.equal(state.index, 1);
    const parked = state.pose;
    state = advance(route, state, wait.seconds - 1);
    assert.equal(state.elapsed, 11);
    assert.deepEqual(state.pose, parked);
    state = advance(route, state, 1 + ride.seconds - .5);
    assert.equal(state.index, 2);
    assert.equal(state.pose.floor, '1F');
    state = advance(route, state, .5);
    assert.equal(state.index, 3);
    assert.equal(state.pose.floor, '2F');
    state = advance(route, state, last.seconds);
    assert.deepEqual([state.pose.x, state.pose.y], [510, 290]);
    assert.equal(state.index, route.length);
});

test('preserves a provider’s stop order and allows replanning mid-segment', () => {
    const stopIds = ['b1-logistics', '1f-pharmacy', '2f-treatment'];
    const route = buildPlan(initialPose, stopIds.at(-1), {stopIds, elevatorWaitSeconds: 20});
    assert.deepEqual(route.filter(step => step.type === 'ride').map(step => step.toFloor), ['B1', '1F', '2F']);
    assert.deepEqual(route.filter(step => step.type === 'wait').map(step => step.seconds), [20, 20, 20]);
    for (const id of stopIds) {
        const place = places.get(id);
        assert.ok(route.some(step => step.label.endsWith(place.name)));
    }
    const state = advance(route, begin(), route[0].seconds / 2);
    assert.deepEqual(createPlan('1f-charge', state.pose)[0].points[0], {x: state.pose.x, y: state.pose.y});
});

test('rejects invalid or cancelled route replies', async () => {
    assert.throws(() => buildPlan(initialPose, '1f-charge', {stopIds: ['unknown', '1f-charge']}));
    assert.throws(() => buildPlan(initialPose, '1f-charge', {stopIds: ['1f-pharmacy']}));
    assert.throws(() => buildPlan(initialPose, '1f-charge', {stopIds: ['1f-charge'], elevatorWaitSeconds: -1}));
    const controller = new AbortController();
    controller.abort();
    await assert.rejects(requestStopOrder({destinationId: '1f-charge'}, controller), {name: 'AbortError'});
});

test('every room is reachable and can be used as the next route origin', () => {
    for (const stop of places.values()) {
        const route = createPlan(stop.id);
        const duration = route.reduce((seconds, step) => seconds + step.seconds, 0);
        const state = advance(route, begin(), duration + 1);
        assert.equal(state.index, route.length, stop.id);
        assert.deepEqual([state.pose.floor, state.pose.x, state.pose.y], [stop.floor, stop.x, stop.y], stop.id);
        const [departure] = createPlan('1f-pharmacy', state.pose);
        assert.deepEqual(departure.points[0], {x: stop.x, y: stop.y}, stop.id);
        for (const step of route.filter(item => item.type === 'drive')) {
            assert.ok(step.points.slice(1).every((p, index) =>
                p.x === step.points[index].x || p.y === step.points[index].y
            ), stop.id);
        }
    }
});

test('bridge names match case, spacing, optional floors and stable IDs in reply order', () => {
    assert.deepEqual(resolveBridgeStops(['藥局', '護理站 a', 'Ｂ１：樓梯', '2f-duty-room', '藥局']),
                     ['1f-pharmacy', '1f-nurse-a', 'b1-stairs', '2f-duty-room', '1f-pharmacy']);
    assert.throws(() => resolveBridgeStops(['樓梯']), /多個樓層/);
    assert.throws(() => resolveBridgeStops(['未知地點']), /地圖找不到/);
});
