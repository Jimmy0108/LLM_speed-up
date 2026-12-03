import {buildPlan, places} from './navigation.js';

export function remainingTasks(route, index) {
    return [...new Set(route.slice(index).flatMap(step => step.stopId ? [step.stopId] : []))];
}

export function validateTaskOrder(expected, proposed) {
    if (new Set(expected).size !== expected.length || !expected.every(id => places.has(id)) ||
        !Array.isArray(proposed) || proposed.length !== expected.length ||
        new Set(proposed).size !== expected.length || !proposed.every(id => expected.includes(id))) {
        throw new Error('規劃回覆有遺漏、重複或已取消的地點');
    }
    return [...proposed];
}

export function boundaryDecision(update, pose, nextStep) {
    const outstanding = update.ids.filter(id => !update.completed.has(id));
    if (!outstanding.length) return {action: 'finish'};
    if (update.phase === 'planning') {
        return {action: nextStep && outstanding.includes(nextStep.taskId) ? 'keep' : 'hold'};
    }

    const proposed = update.candidate?.filter(id => !update.completed.has(id));
    for (const order of proposed ? [proposed, outstanding] : [outstanding]) {
        try {
            validateTaskOrder(outstanding, order);
            const destinationId = order.at(-1);
            const steps = buildPlan(pose, destinationId, {stopIds: order});
            return {action: 'switch', steps, destinationId, fallback: order === outstanding};
        } catch {
            // Try the requested order with the current simulation pose before holding.
        }
    }
    return {action: 'hold'};
}
