const point = (x, y) => ({x, y});

export const floors = {
    B1: {name: '後勤配送區', quick: ['b1-logistics', 'b1-supplies', 'b1-sterile']},
    '1F': {name: '門診大廳', quick: ['1f-nurse-a', '1f-pharmacy', '1f-charge']},
    '2F': {name: '住院病房', quick: ['2f-nurse-b', '2f-ward-east', '2f-ward-west']},
};

function place(id, floor, name, description, x, y, approach = point(x, y === 290 ? 315 : 475)) {
    return {id, floor, name, description, x, y, approach};
}

const elevator = point(230, 350);

export const places = new Map([
    place('b1-logistics', 'B1', '後勤收發站', '物資收發', 325, 290),
    place('b1-supplies', 'B1', '耗材庫', '醫療耗材', 645, 290),
    place('b1-sterile', 'B1', '消毒供應室', '器械配送', 660, 505),
    place('b1-mechanical', 'B1', '機電室', '機電設備', 500, 290),
    place('b1-elevator', 'B1', '電梯', '電梯口', elevator.x, elevator.y, null),
    place('b1-stairs', 'B1', '樓梯', '樓梯入口', 230, 475, null),
    place('b1-prep', 'B1', '整備區', '物資整備', 390, 450),
    place('b1-staging', 'B1', '暫存區', '物資暫存', 610, 450),
    place('b1-unloading', 'B1', '卸貨區', '卸貨入口', 330, 505),
    place('b1-storage', 'B1', '庫房', '一般倉儲', 510, 505),
    place('1f-nurse-a', '1F', '護理站 A', '護理服務區', 670, 290),
    place('1f-pharmacy', '1F', '藥局', '藥品配送', 330, 290),
    place('1f-lab', '1F', '檢驗中心', '檢體配送', 510, 290),
    place('1f-rehab', '1F', '復健中心', '門診復健', 510, 505),
    place('1f-charge', '1F', '充電站', '自動回充', 665, 505),
    place('1f-waiting-room', '1F', '門診候診區', '門診候診', 325, 505),
    place('1f-information', '1F', '服務台', '大廳服務', 440, 400, point(495, 400)),
    place('1f-atrium', '1F', '中庭', '大廳中庭', 550, 400, point(495, 400)),
    place('1f-elevator', '1F', '電梯', '電梯口', elevator.x, elevator.y, null),
    place('1f-stairs', '1F', '樓梯', '樓梯入口', 230, 475, null),
    place('1f-exam-1', '1F', '診間 1', '東側門診', 770, 337, point(748, 337)),
    place('1f-exam-2', '1F', '診間 2', '東側門診', 770, 500, point(748, 500)),
    place('2f-nurse-b', '2F', '護理站 B', '住院護理', 510, 290),
    place('2f-ward-east', '2F', '東側病房', '住院配送', 670, 290),
    place('2f-ward-west', '2F', '西側病房', '住院配送', 335, 290),
    place('2f-treatment', '2F', '治療室', '醫療物資', 630, 505),
    place('2f-elevator', '2F', '電梯', '電梯口', elevator.x, elevator.y, null),
    place('2f-stairs', '2F', '樓梯', '樓梯入口', 230, 475, null),
    place('2f-family-lounge', '2F', '家屬休息室', '家屬等候', 389, 450),
    place('2f-common-room', '2F', '交誼區', '病房交誼', 614, 450),
    place('2f-ward-prep', '2F', '病房準備室', '病房物資準備', 337, 505),
    place('2f-linen', '2F', '衛材間', '衛生材料', 512, 505),
    place('2f-duty-room', '2F', '值班室', '病房值班', 763, 337, point(748, 337)),
].map(destination => [destination.id, destination]));

export const initialPose = {floor: '1F', x: 495, y: 475, heading: 0};

const hallways = [
    [point(250, 315), point(748, 315)],
    [point(230, 475), point(748, 475)],
    [point(305, 315), point(305, 475)],
    [point(495, 315), point(495, 475)],
    [elevator, point(305, 350)],
];

const eastHallways = {
    '1F': [point(748, 315), point(748, 500)],
    '2F': [point(748, 315), point(748, 337)],
};

const pixelsPerMeter = 18;
const simulatedMetersPerSecond = 0.4;
const driveTimeScale = 5;
const floorsInOrder = Object.keys(floors);
const distance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
const between = (value, a, b) => value >= Math.min(a, b) && value <= Math.max(a, b);

function onSegment(p, [a, b]) {
    return a.x === b.x
        ? Math.abs(p.x - a.x) < 1e-6 && between(p.y, a.y, b.y)
        : Math.abs(p.y - a.y) < 1e-6 && between(p.x, a.x, b.x);
}

function hallwayRoute(floor, from, to) {
    const segments = [...hallways];
    if (eastHallways[floor]) segments.push(eastHallways[floor]);
    for (const stop of places.values()) {
        if (stop.floor === floor && stop.approach) segments.push([stop, stop.approach]);
    }

    const nodes = new Map();
    const key = p => `${p.x},${p.y}`;
    for (const p of [from, to, ...segments.flat()]) nodes.set(key(p), point(p.x, p.y));
    for (const vertical of segments.filter(([a, b]) => a.x === b.x)) {
        for (const horizontal of segments.filter(([a, b]) => a.y === b.y)) {
            const crossing = point(vertical[0].x, horizontal[0].y);
            if (onSegment(crossing, vertical) && onSegment(crossing, horizontal)) {
                nodes.set(key(crossing), crossing);
            }
        }
    }

    const neighbors = new Map([...nodes.values()].map(p => [p, new Set()]));
    for (const segment of segments) {
        const onHallway = [...nodes.values()].filter(p => onSegment(p, segment));
        for (const fromNode of onHallway) {
            for (const toNode of onHallway) {
                if (fromNode !== toNode) neighbors.get(fromNode).add(toNode);
            }
        }
    }

    const start = nodes.get(key(from));
    const end = nodes.get(key(to));
    const costs = new Map([[start, 0]]);
    const previous = new Map();
    const unvisited = new Set(nodes.values());
    while (unvisited.size) {
        const current = [...unvisited].filter(p => costs.has(p)).sort((a, b) => costs.get(a) - costs.get(b))[0];
        if (!current || current === end) break;
        unvisited.delete(current);
        for (const next of neighbors.get(current)) {
            const cost = costs.get(current) + distance(current, next);
            if (cost < (costs.get(next) ?? Infinity)) {
                costs.set(next, cost);
                previous.set(next, current);
            }
        }
    }
    if (!costs.has(end)) throw new Error('無法從目前位置連上示範走廊');
    const path = [];
    for (let p = end; p; p = previous.get(p)) path.push(p);
    return path.reverse();
}

export async function requestStopOrder({destinationId}, {signal}) {
    signal.throwIfAborted();
    return {stopIds: [destinationId], elevatorWaitSeconds: 12};
}

const stopKey = value => value.normalize('NFKC').toLowerCase().replace(/[\s·:]+/g, '');

export function resolveBridgeStops(stops) {
    if (!Array.isArray(stops) || stops.length === 0) throw new Error('回覆未提供地點順序。');
    return stops.map(name => {
        if (typeof name !== 'string' || !name.trim()) throw new Error('回覆包含無效的地點。');
        const key = stopKey(name);
        const matches = [...places.values()].filter(place => [
            place.id, place.name, `${place.floor}${place.name}`, `${place.name}${place.floor}`,
        ].some(alias => stopKey(alias) === key));
        if (!matches.length) throw new Error(`地圖找不到「${name}」，請使用地圖上的名稱重新送出。`);
        if (matches.length > 1) throw new Error(`「${name}」有多個樓層，請在文字中註明樓層再送出。`);
        return matches[0].id;
    });
}

export async function requestTextStopOrder(text, {signal, reuse = true}) {
    const sentAt = performance.now();
    let response;
    try {
        response = await fetch('/api/navigation/plan', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text, reuse}),
            signal,
        });
    } catch (error) {
        if (signal.aborted) throw error;
        throw new Error('無法呼叫本機規劃服務，請確認 LIMO 服務正在執行。');
    }
    if (!response.headers.get('Content-Type')?.includes('application/json')) {
        throw new Error('本機文字規劃服務無法使用，請重新啟動 LIMO。');
    }
    const result = await response.json();
    const browserRoundTripMs = performance.now() - sentAt;
    if (!response.ok) throw new Error(result.error || '文字規劃失敗，請再試一次。');
    return {
        stopIds: resolveBridgeStops(result.stops),
        browserRoundTripMs,
        rosRoundTripMs: result.ros_round_trip_ms,
        requestId: result.request_id,
        cached: result.cached === true,
    };
}

export function buildPlan(origin, destinationId, response) {
    const {stopIds, elevatorWaitSeconds = 12} = response;
    if (!Array.isArray(stopIds) || stopIds.at(-1) !== destinationId ||
        !stopIds.every(id => places.has(id)) || !Number.isFinite(elevatorWaitSeconds) ||
        elevatorWaitSeconds < 0) {
        throw new Error('路線回覆包含無效的地點或電梯時間');
    }

    const steps = [];
    let current = origin;
    function drive(floor, target, label, taskId) {
        const points = hallwayRoute(floor, current, target);
        const pixels = points.slice(1).reduce((total, p, i) => total + distance(points[i], p), 0);
        const meters = pixels / pixelsPerMeter;
        steps.push({type: 'drive', floor, points, pixels, meters, label, taskId, stopId: target.id,
                    seconds: meters / (simulatedMetersPerSecond * driveTimeScale)});
        current = {...target, floor};
    }
    for (const id of stopIds) {
        const stop = places.get(id);
        if (current.floor !== stop.floor) {
            const fromFloor = current.floor;
            drive(fromFloor, elevator, `${fromFloor} · 前往電梯`, id);
            steps.push({type: 'wait', floor: fromFloor, seconds: elevatorWaitSeconds, taskId: id,
                        label: `${fromFloor} · 等候電梯`});
            const floorCount = Math.abs(floorsInOrder.indexOf(fromFloor) - floorsInOrder.indexOf(stop.floor));
            steps.push({type: 'ride', floor: fromFloor, toFloor: stop.floor, seconds: floorCount * 6, taskId: id,
                        label: `搭乘電梯 · ${fromFloor} → ${stop.floor}`});
            current = {...elevator, floor: stop.floor};
        }
        drive(stop.floor, stop, `${stop.floor} · 前往${stop.name}`, id);
    }
    return steps;
}

export function sampleDrive(step, elapsed, heading) {
    let remaining = step.seconds ? step.pixels * Math.min(1, elapsed / step.seconds) : 0;
    const {floor, points} = step;
    for (let i = 1; i < points.length; i++) {
        const from = points[i - 1];
        const to = points[i];
        const length = distance(from, to);
        if (!length) continue;
        if (remaining < length || i === points.length - 1) {
            const fraction = Math.min(1, remaining / length);
            return {floor, x: from.x + (to.x - from.x) * fraction,
                    y: from.y + (to.y - from.y) * fraction,
                    heading: Math.atan2(to.x - from.x, from.y - to.y) * 180 / Math.PI};
        }
        remaining -= length;
    }
    return {...points[0], floor, heading};
}

export function advance(steps, state, seconds, stopAtBoundary = false) {
    let {index, elapsed, pose} = state;
    while (index < steps.length) {
        const step = steps[index];
        const consumed = Math.min(seconds, Math.max(0, step.seconds - elapsed));
        elapsed += consumed;
        seconds -= consumed;
        if (step.type === 'drive') pose = sampleDrive(step, elapsed, pose.heading);
        if (elapsed < step.seconds) break;
        if (step.type === 'ride') pose = {...pose, ...elevator, floor: step.toFloor};
        index++;
        elapsed = 0;
        if (stopAtBoundary) break;
    }
    return {index, elapsed, pose};
}
