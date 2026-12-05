import * as THREE from './assets/three.module.js';
import {showAndroidAuto} from './android-auto.js';
import {advance, buildPlan, floors, initialPose, places, requestStopOrder, requestTextStopOrder} from './navigation.js';
import {boundaryDecision, remainingTasks, validateTaskOrder} from './dynamic-navigation.js';
import {attachSpeech, speechControls} from './speech-ui.js';
import {mountWakeNavigation} from './wake-navigation.js';
import {interpretTaskText} from './speech-tasks.js';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
let toastTimer;function toast(t){$('#toast').textContent=t;$('#toast').classList.add('visible');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').classList.remove('visible'),3000)}
function clock(){const d=new Date();$('#clock').textContent=d.toLocaleTimeString('zh-TW',{hour:'2-digit',minute:'2-digit',hour12:false,timeZone:'Asia/Taipei'})}clock();setInterval(clock,10000);
const icons={sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',moon:'<path d="M20 14.3A8.5 8.5 0 0 1 9.7 4 8.5 8.5 0 1 0 20 14.3Z"/>',lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',sensor:'<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3"/>',camera:'<rect x="3" y="6" width="18" height="14" rx="3"/><path d="m8 6 2-3h4l2 3"/><circle cx="12" cy="13" r="3"/>',nav:'<path d="m12 2 8 19-8-5-8 5Z"/>',tasks:'<path d="M9 5h12M9 12h12M9 19h12M3 5h1m-1 7h1m-1 7h1"/>',energy:'<path d="m14 2-9 12h7l-2 8 9-12h-7Z"/>',media:'<path d="M9 18V5l12-2v13M9 8l12-2"/><ellipse cx="6" cy="18" rx="3" ry="2"/><ellipse cx="18" cy="16" rx="3" ry="2"/>',settings:'<path d="m9 3-1 3-3 1 1 4-2 2 2 3 3-1 2 3 4-1 1-3 3-1-1-4 2-2-2-3-3 1-2-3Z"/><circle cx="12" cy="11" r="3"/>',layers:'<path d="m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5"/>',search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',mic:'<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/>',rotate:'<path d="M3 12a9 9 0 1 0 3-7M3 3v6h6"/>'};
function icon(name){return `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`}
[['#lights>span','sun'],['#lock>span','lock'],['#sensors>span','sensor'],['#camera>span','camera'],['[data-panel="navigation"]>span','nav'],['[data-panel="tasks"]>span','tasks'],['[data-panel="energy"]>span','energy'],['[data-panel="media"]>span','media'],['[data-panel="settings"]>span','settings'],['#layers','layers'],['.search-box>span','search'],['#voice','mic'],['#reset-view','rotate']].forEach(([sel,n])=>$(sel).innerHTML=icon(n));
let dark=localStorage.getItem('limo-theme')==='dark';function theme(v){dark=v;document.body.classList.toggle('dark',v);$('#theme').innerHTML=icon(v?'sun':'moon');localStorage.setItem('limo-theme',v?'dark':'light');if(window.modelTheme)window.modelTheme(v)}theme(dark);$('#theme').onclick=()=>theme(!dark);
let disposeSpeech;
function modal(title,body){disposeSpeech?.();disposeSpeech=undefined;$('#modal-title').textContent=title;$('#modal-body').innerHTML=body;$('#modal').classList.remove('hidden');$('#modal-close').focus({preventScroll:true})}
function closeModal(){disposeSpeech?.();disposeSpeech=undefined;$('#modal').classList.add('hidden')}$('#modal-close').onclick=closeModal;$('#modal').onclick=e=>{if(e.target===$('#modal'))closeModal()};document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeModal();$('#destinations').classList.add('hidden')}});

// Safari can shrink only the visual viewport when the on-screen keyboard opens.
if (window.visualViewport) {
    const viewport = window.visualViewport;
    let restingHeight = window.innerHeight;
    let restingWidth = window.innerWidth;
    let scheduled = false;
    function fitKeyboardViewport() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(() => {
            scheduled = false;
            const field = document.activeElement;
            const editing = field?.matches('input[type="search"], input[type="text"], input:not([type]), textarea');
            if (!editing || window.innerWidth !== restingWidth) {
                restingHeight = window.innerHeight;
                restingWidth = window.innerWidth;
            }
            const keyboard = editing && viewport.scale === 1 && restingHeight - viewport.height >= 100;
            const height = keyboard ? `${Math.floor(viewport.height)}px` : '';
            if (document.body.style.getPropertyValue('--keyboard-viewport-height') === height) return;
            document.body.style.setProperty('--keyboard-viewport-height', height);
            document.body.classList.toggle('keyboard-open', keyboard);
            if (keyboard) field.scrollIntoView({block: 'nearest', inline: 'nearest'});
        });
    }
    viewport.addEventListener('resize', fitKeyboardViewport);
    window.addEventListener('resize', fitKeyboardViewport);
    document.addEventListener('focusin', fitKeyboardViewport);
    document.addEventListener('focusout', fitKeyboardViewport);
}
let selected = null;
let running = false;
let paused = false;
let estopped = false;
let locked = false;
const history = [];
let route = [];
let pendingPlan;
let taskUpdate = null;
let replanQueue = Promise.resolve();
let revision = 0;
let replanHolding = false;
let simulation = {index: 0, elapsed: 0, pose: initialPose};
let displayedFloor = initialPose.floor;
let zoom = 1, panX = 0, panY = 0;
const minZoom = .4;
const maxZoom = 2.2;
const zoomStep = .4;
let lastTick = performance.now();

const currentStep = () => running ? route[simulation.index] : undefined;
const isDriving = () => !paused && !estopped && !replanHolding && currentStep()?.type === 'drive';

function setText(selector, value) {
    const element = $(selector);
    if (element.textContent !== value) element.textContent = value;
}

function searchPlaces() {
    const query = $('#search').value.trim().toLowerCase();
    return [...places.values()].filter(p => [p.name, p.floor, p.description].some(text =>
        text.toLowerCase().includes(query)
    )).sort((a, b) => Number(b.floor === displayedFloor) - Number(a.floor === displayedFloor));
}

function showPlaces() {
    const container = $('#destinations');
    const matches = searchPlaces();
    container.innerHTML = matches.length ? matches.map(p =>
        `<button class="destination-option" data-stop-id="${p.id}"><span>⌖</span>
         <div><b>${p.name}</b><small>${p.floor} · ${p.description}</small></div></button>`
    ).join('') : '<p class="empty-state">找不到目的地，請試試樓層或地點名稱。</p>';
    container.classList.remove('hidden');
    container.querySelectorAll('[data-stop-id]').forEach(button => {
        button.onclick = () => selectPlace(places.get(button.dataset.stopId));
    });
}

$('#search').onfocus = $('#search').oninput = showPlaces;
$('#search').onkeydown = event => {
    if (event.key === 'Enter' && searchPlaces().length) selectPlace(searchPlaces()[0]);
};
$('#choose-destination').onclick = () => {
    if (running || estopped) {
        toggleNavigation();
        return;
    }
    setPhoneView(null);
    $('#search').focus();
    showPlaces();
};
document.addEventListener('pointerdown', event => {
    if (!event.target.closest('.destinations,.search-box,#choose-destination')) {
        $('#destinations').classList.add('hidden');
    }
});

function mapTransform() {
    $('#map-content').setAttribute('transform', `translate(${panX} ${panY}) scale(${zoom})`);
    setText('#map-zoom', `${zoom.toFixed(1)}×`);
    $('#zoom-out').disabled = zoom <= minZoom;
    $('#zoom-in').disabled = zoom >= maxZoom;
}

function mapCenter() {
    const {x, y, width, height} = $('#floor-map').viewBox.baseVal;
    return {x: x + width / 2, y: y + height / 2};
}

function changeMapZoom(delta) {
    const next = Math.max(minZoom, Math.min(maxZoom, Math.round((zoom + delta) * 10) / 10));
    const center = mapCenter();
    const anchor = displayedFloor === simulation.pose.floor ? simulation.pose : {
        x: (center.x - panX) / zoom,
        y: (center.y - panY) / zoom,
    };
    panX += (zoom - next) * anchor.x;
    panY += (zoom - next) * anchor.y;
    zoom = next;
    mapTransform();
}

function showFloor(floor) {
    if (displayedFloor !== floor) {
        zoom = 1;
        panX = panY = 0;
        mapTransform();
    }
    displayedFloor = floor;
    $$('[data-map-floor]').forEach(group =>
        group.classList.toggle('hidden', group.dataset.mapFloor !== floor)
    );
    $$('[data-floor]').forEach(tab =>
        tab.setAttribute('aria-pressed', String(tab.dataset.floor === floor))
    );
    $('#floor-map').setAttribute('aria-label', `醫療中心 ${floor} ${floors[floor].name}導航示意圖`);
    const quick = $('.quick-places');
    quick.replaceChildren(...floors[floor].quick.map(id => {
        const stop = places.get(id);
        const button = document.createElement('button');
        button.textContent = stop.name;
        button.onclick = () => selectPlace(stop);
        return button;
    }));
    $('#destinations').classList.add('hidden');
    renderMapRoute();
    renderPose();
}

function renderMapRoute() {
    const path = route.slice(simulation.index)
        .filter(step => step.type === 'drive' && step.floor === displayedFloor && step.points.length > 1)
        .map(step => step.points.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join(' '))
        .join(' ');
    $('#route').setAttribute('d', path);
    $('#route-shadow').setAttribute('d', path);
    document.body.classList.toggle('route-visible', Boolean(path));
    const marker = $('#destination-marker');
    const showDestination = route.length && selected?.floor === displayedFloor;
    marker.classList.toggle('hidden', !showDestination);
    if (showDestination) marker.setAttribute('transform', `translate(${selected.x} ${selected.y})`);
}

function renderPose() {
    const {x, y, floor, heading} = simulation.pose;
    const marker = $('#robot-marker');
    marker.classList.toggle('hidden', floor !== displayedFloor);
    marker.setAttribute('transform', `translate(${x} ${y}) rotate(${heading})`);
    setText('#map-floor-info', `車輛在 ${floor}`);
}

function setRouteStatus(message = '') {
    setText('#route-status', message);
    $('#route-status').classList.toggle('hidden', !message);
}

function selectPlace(stop) {
    return prepareRoute(stop, (origin, signal) => requestStopOrder({origin, destinationId: stop.id}, {signal}));
}

let lastRouteText = '';
const speechNames = [...new Set([...places.values()].map(place => place.name))];
$('#text-route').onclick = () => {
    if (running) {
        openTaskUpdate();
        return;
    }
    $('#destinations').classList.add('hidden');
    modal('文字規劃路線', `<form id="text-route-form" class="text-route-form">
      <label for="text-route-input">想依序去哪裡？</label>
      <textarea id="text-route-input" rows="3" maxlength="300" required
                placeholder="例如：我要先去藥局，再去護理站 A"></textarea>
      ${speechControls}
      <div class="text-route-catalog">
        <label for="text-route-floor">點選地點加入文字</label>
        <select id="text-route-floor" aria-label="地點樓層">
          ${Object.entries(floors).map(([floor, data]) => `<option value="${floor}">${floor} · ${data.name}</option>`).join('')}
        </select>
        <div id="text-route-places" class="text-route-places" role="group" aria-label="可加入的地點"></div>
        <p id="text-route-place-status" class="hidden" role="status"></p>
      </div>
      <label class="text-route-reuse"><input id="text-route-reuse" type="checkbox" checked>同一句文字沿用上次回覆</label>
      <button class="primary" type="submit">送出規劃</button>
    </form>`);
    const input = $('#text-route-input');
    disposeSpeech = attachSpeech($('#text-route-form'), input, speechNames);
    const floorPicker = $('#text-route-floor');
    const placeList = $('#text-route-places');
    const placeStatus = $('#text-route-place-status');
    input.value = lastRouteText;
    floorPicker.value = displayedFloor;
    function renderPlaces() {
        const stops = [...places.values()];
        placeList.replaceChildren(...stops.filter(stop => stop.floor === floorPicker.value).map(stop => {
            const button = document.createElement('button');
            button.type = 'button';
            button.dataset.placeId = stop.id;
            button.textContent = stop.name;
            button.setAttribute('aria-label', `加入 ${stop.floor} ${stop.name}`);
            button.onclick = () => {
                const name = stops.some(other => other.id !== stop.id && other.name === stop.name)
                    ? `${stop.floor} ${stop.name}` : stop.name;
                const previous = input.value.trimEnd().replace(/[，,、。.!！?？；;]+$/u, '');
                const prefix = !previous ? '我要先去' : /(?:去|到|前往)$/.test(previous) ? previous :
                    /(?:我想|我要)$/.test(previous) ? `${previous}先去` : `${previous}，再去`;
                const text = prefix + name;
                if (text.length > input.maxLength) {
                    placeStatus.textContent = '文字已達長度上限，請先刪減再加入地點。';
                    placeStatus.classList.remove('hidden');
                    return;
                }
                input.value = text;
                input.setSelectionRange(text.length, text.length);
                input.scrollTop = input.scrollHeight;
                input.oninput();
            };
            return button;
        }));
        placeList.scrollTop = 0;
    }
    floorPicker.onchange = renderPlaces;
    renderPlaces();
    input.focus();
    $('#text-route-form').onsubmit = event => {
        event.preventDefault();
        const text = input.value.trim();
        if (!text || text.length > input.maxLength) {
            input.setCustomValidity(text ? '請將文字縮短到 300 字以內。' : '請輸入要去的地點。');
            input.reportValidity();
            return;
        }
        lastRouteText = text;
        const reuse = $('#text-route-reuse').checked;
        closeModal();
        prepareRoute(null, (_, signal) => requestTextStopOrder(text, {signal, reuse}));
    };
    input.oninput = () => {
        input.setCustomValidity('');
        placeStatus.classList.add('hidden');
    };
};

function renderRouteOrder() {
    $('#route-order').replaceChildren(...route.map(step => {
        const item = document.createElement('li');
        item.textContent = step.type === 'drive' ? step.label : `${step.label}（${Math.ceil(step.seconds)} 秒）`;
        return item;
    }));
}

function outstandingTaskIds() {
    return taskUpdate ? taskUpdate.ids.filter(id => !taskUpdate.completed.has(id)) :
        remainingTasks(route, simulation.index);
}

function openTaskUpdate() {
    if (!running) return;
    modal('更新模擬導航任務', `<form id="update-task-form" class="text-route-form">
      <p class="modal-note">取消勾選可移除地點。車輛會在背景規劃期間保留仍可執行的路段。</p>
      <label for="speech-task-input">語音或文字指令</label>
      <textarea id="speech-task-input" rows="2" maxlength="300"
                placeholder="例如：取消護理站 A，新增藥局"></textarea>
      ${speechControls}
      <button class="task-review-button" id="review-task-text" type="button">預覽指令變更</button>
      <p id="speech-task-result" class="hidden" role="status"></p>
      <div id="update-task-list" role="group" aria-label="保留的地點"></div>
      <label for="update-task-add">新增地點</label>
      <select id="update-task-add"><option value="">選擇地點</option>
        ${[...places.values()].map(p => `<option value="${p.id}">${p.floor} · ${p.name}</option>`).join('')}
      </select>
      <button class="primary" type="submit">套用更新</button>
    </form>`);
    const list = $('#update-task-list');
    const add = $('#update-task-add');
    const additions = new Set();
    const input = $('#speech-task-input');
    const result = $('#speech-task-result');
    let reviewedText;
    let previousDraft;
    function showReview(message) {
        result.textContent = message;
        result.classList.toggle('hidden', !message);
    }
    function restoreSpeechDraft() {
        if (!previousDraft) return;
        for (const box of list.querySelectorAll('input')) {
            if (previousDraft.entries.has(box.value)) box.checked = previousDraft.entries.get(box.value);
            else box.closest('label').remove();
        }
        additions.clear();
        for (const id of previousDraft.additions) additions.add(id);
        previousDraft = undefined;
    }
    disposeSpeech = attachSpeech($('#update-task-form'), input, speechNames, () => {
        restoreSpeechDraft();
        reviewedText = undefined;
        showReview('');
    });
    function appendStop(id) {
        const place = places.get(id);
        const label = document.createElement('label');
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = true;
        box.value = id;
        label.append(box, `${place.floor} · ${place.name}`);
        list.append(label);
    }
    outstandingTaskIds().forEach(appendStop);
    function addStop(id) {
        const existing = [...list.querySelectorAll('input')].find(box => box.value === id);
        if (existing) existing.checked = true;
        else appendStop(id);
        additions.add(id);
    }
    add.onchange = () => {
        if (!add.value) return;
        addStop(add.value);
        add.value = '';
    };
    $('#review-task-text').onclick = () => {
        const text = input.value.trim();
        try {
            restoreSpeechDraft();
            const changes = interpretTaskText(text, currentStep()?.taskId);
            const outstanding = outstandingTaskIds();
            if (changes.cancel.some(id => !outstanding.includes(id))) {
                throw new Error('要取消的地點已完成或不在目前任務中。');
            }
            previousDraft = {
                entries: new Map([...list.querySelectorAll('input')].map(box => [box.value, box.checked])),
                additions: new Set(additions),
            };
            for (const box of list.querySelectorAll('input')) {
                if (changes.cancel.includes(box.value)) box.checked = false;
            }
            changes.add.forEach(addStop);
            const names = ids => ids.map(id => {
                const place = places.get(id);
                return `${place.floor} ${place.name}`;
            }).join('、');
            showReview([`已更新下方勾選，請確認後套用。`,
                        changes.cancel.length ? `取消 ${names(changes.cancel)}` : '',
                        changes.add.length ? `新增 ${names(changes.add)}` : ''].filter(Boolean).join(' · '));
            reviewedText = text;
        } catch (error) {
            reviewedText = undefined;
            showReview(error.message);
        }
    };
    $('#update-task-form').onsubmit = event => {
        event.preventDefault();
        if (input.value.trim() && input.value.trim() !== reviewedText) {
            showReview('請先預覽指令並確認下方勾選，再套用更新。');
            return;
        }
        const outstanding = outstandingTaskIds();
        const stops = [...list.querySelectorAll('input:checked')].map(box => box.value)
            .filter(id => additions.has(id) || outstanding.includes(id));
        closeModal();
        if (running) scheduleReplan(stops);
    };
}
$('#update-task').onclick = openTaskUpdate;

function showReplanStatus(message = '') {
    setText('#replan-status', message);
    $('#replan-status').classList.toggle('hidden', !message);
}

function scheduleReplan(ids) {
    const update = {version: ++revision, ids, completed: new Set(), phase: 'planning'};
    taskUpdate = update;
    const cancelled = currentStep()?.taskId && !ids.includes(currentStep().taskId);
    showReplanStatus(`V${update.version} 背景規劃中${cancelled ? ' · 目前路段僅作過渡' : ''}`);
    if (!ids.length) {
        update.phase = 'ready';
        showReplanStatus(`V${update.version} 已取消所有剩餘任務，等待停在路段交接點`);
        return;
    }
    replanQueue = replanQueue.then(async () => {
        if (taskUpdate !== update) return;
        const names = ids.map(id => {
            const {name, floor} = places.get(id);
            return `${floor} ${name}`;
        });
        try {
            const response = await requestTextStopOrder(`請規劃以下全部地點，每個地點各去一次：${names.join('、')}`,
                {signal: new AbortController().signal, reuse: false});
            if (taskUpdate !== update) return;
            update.candidate = validateTaskOrder(ids, response.stopIds);
            update.phase = 'ready';
            showReplanStatus(`V${update.version} 候選順序已驗證，等待路段交接`);
        } catch {
            if (taskUpdate !== update) return;
            update.phase = 'fallback';
            showReplanStatus(`V${update.version} 候選規劃失敗，等待驗證備用順序`);
        }
    });
}

function considerReplan() {
    if (!taskUpdate || simulation.elapsed !== 0 || currentStep()?.type === 'ride') return false;
    if (taskUpdate.phase === 'unsafe') return true;
    const {action, steps, destinationId, fallback} = boundaryDecision(taskUpdate, simulation.pose, currentStep());
    if (action === 'keep') {
        if (replanHolding) {
            replanHolding = false;
            updateNav();
        }
        return false;
    }
    if (action === 'finish') {
        clearRoute();
        setText('#mission-title', '剩餘導航任務已結束');
        return true;
    }
    if (action === 'hold') {
        const planning = taskUpdate.phase === 'planning';
        if (!planning) taskUpdate.phase = 'unsafe';
        const wasHolding = replanHolding;
        replanHolding = true;
        showReplanStatus(planning ? `V${taskUpdate.version} 停等規劃回覆` :
            `V${taskUpdate.version} 沒有可達備用路線 · 已停等`);
        if (!wasHolding || !planning) updateNav();
        return true;
    }
    const version = taskUpdate.version;
    taskUpdate = null;
    replanHolding = false;
    route = steps;
    simulation = {index: 0, elapsed: 0, pose: simulation.pose};
    selected = places.get(destinationId);
    $('#search').value = selected.name;
    setText('#destination-name', `${selected.name} · ${selected.floor}`);
    $('#route-timing').classList.add('hidden');
    renderRouteOrder();
    renderMapRoute();
    showReplanStatus(`V${version} 已切換 · ${fallback ? '使用已驗證的備用順序' : '採用新規劃順序'}`);
    updateNav();
    return true;
}

async function prepareRoute(stop, loadPlan) {
    setPhoneView(null);
    if (running) {
        toast('請先結束當前任務，再設定新目的地');
        return;
    }

    pendingPlan?.abort();
    const request = new AbortController();
    pendingPlan = request;
    selected = stop;
    route = [];
    simulation = {index: 0, elapsed: 0, pose: simulation.pose};
    $('#search').value = stop?.name ?? '';
    $('#destinations').classList.add('hidden');
    $('#route-card').classList.remove('hidden');
    $('#route-order').replaceChildren();
    $('#route-timing').classList.add('hidden');
    setText('#destination-name', stop ? `${stop.name} · ${stop.floor}` : '文字規劃路線');
    setRouteStatus(stop ? '正在規劃路線…' : '已送出文字，等待規劃回覆…');
    renderMapRoute();
    updateNav();
    $('#route-card').scrollIntoView({block: 'nearest'});

    try {
        const origin = {...simulation.pose};
        const response = await loadPlan(origin, request.signal);
        if (pendingPlan !== request) return;
        const target = stop ?? places.get(response.stopIds.at(-1));
        route = buildPlan(origin, target.id, response);
        selected = target;
        $('#search').value = target.name;
        setText('#destination-name', `${target.name} · ${target.floor}`);
        renderRouteOrder();
        setRouteStatus();
        if (Number.isFinite(response.browserRoundTripMs)) {
            const timing = [`網頁端到端 ${response.browserRoundTripMs.toFixed(1)} ms`];
            if (response.cached) timing.push('沿用上次回覆，本次未送 ROS 2');
            if (Number.isFinite(response.rosRoundTripMs)) {
                timing.push(`${response.cached ? '原始 ' : ''}ROS 2 往返 ${response.rosRoundTripMs.toFixed(1)} ms`);
            }
            if (response.requestId) timing.push(`ID ${response.requestId}`);
            setText('#route-timing', timing.join(' · '));
            $('#route-timing').classList.remove('hidden');
        }
        renderMapRoute();
    } catch (error) {
        if (pendingPlan !== request) return;
        setRouteStatus(stop ? '無法取得路線，請重新選擇目的地。' : error.message || '文字規劃失敗。');
        console.warn('導航規劃失敗', error);
    } finally {
        if (pendingPlan === request) {
            pendingPlan = undefined;
            updateNav();
            $('#route-card').scrollIntoView({block: 'nearest'});
        }
    }
}

function toggleNavigation() {
    if (estopped) {
        toast('請先解除緊急停止');
        return;
    }
    if (locked) {
        toast('請先解除車輛鎖定');
        return;
    }
    if (!route.length) return;
    if (running) {
        paused = !paused;
    } else {
        running = true;
        paused = false;
        revision = 1;
        showFloor(simulation.pose.floor);
        toast('模擬導航已啟動');
    }
    lastTick = performance.now();
    updateNav();
}
$('#start-nav').onclick = toggleNavigation;

function clearRoute() {
    pendingPlan?.abort();
    pendingPlan = undefined;
    taskUpdate = null;
    replanHolding = false;
    showReplanStatus();
    running = paused = false;
    selected = null;
    route = [];
    simulation = {index: 0, elapsed: 0, pose: simulation.pose};
    $('#route-card').classList.add('hidden');
    $('#search').value = '';
    renderMapRoute();
    updateNav();
}
$('#close-route').onclick = () => {
    if (running) toast('導航任務已結束');
    clearRoute();
};

function renderElevator(step, remaining) {
    const riding = step?.type === 'ride';
    const waiting = step?.type === 'wait';
    const nextWait = riding ? undefined : remaining.find(item => item.type === 'wait');
    $('#elevator-notice').classList.toggle('hidden', !nextWait && !riding);
    $('#elevator-wait').classList.toggle('hidden', !nextWait);
    $('#elevator-ride').classList.toggle('hidden', !riding);
    const suffix = paused ? '（已暫停）' : replanHolding ? '（停等規劃）' : '';
    if (nextWait) {
        const seconds = Math.max(0, Math.ceil(nextWait.seconds - (waiting ? simulation.elapsed : 0)));
        const approaching = step?.type === 'drive' && remaining[1] === nextWait;
        const status = waiting ? '剩餘時間' : approaching ? '前往電梯 · 預估等候' : '預估等候';
        setText('#elevator-phase', `${nextWait.floor} · ${status}${suffix}`);
        setText('#elevator-countdown', `${seconds} 秒`);
    }
    if (riding) {
        const seconds = Math.max(0, Math.ceil(step.seconds - simulation.elapsed));
        setText('#elevator-ride-phase', `${step.floor} → ${step.toFloor} · 剩餘時間${suffix}`);
        setText('#elevator-ride-countdown', `${seconds} 秒`);
    }
}

function updateProgress() {
    const step = currentStep();
    const remaining = route.slice(simulation.index);
    renderElevator(step, remaining);
    if (!route.length) {
        setText('#eta', '');
        setText('#distance', '');
        return;
    }
    const fraction = step?.type === 'drive' && step.seconds ? simulation.elapsed / step.seconds : 0;
    const meters = remaining.reduce((sum, item) => sum + (item.meters ?? 0), 0) -
        (step?.meters ?? 0) * fraction;
    const seconds = remaining.reduce((sum, item) => sum + item.seconds, 0) - simulation.elapsed;
    const eta = Math.max(0, Math.ceil(seconds));
    setText('#eta', eta >= 60 ? `約 ${Math.ceil(eta / 60)} 分鐘` : `約 ${eta} 秒`);
    setText('#distance', `${Math.max(0, Math.round(meters))} m`);
}

function updateNav() {
    const moving = isDriving();
    const step = currentStep();
    const drivingState = replanHolding || !step ? '停等規劃' : step.type === 'drive' ? '自主行駛' :
        step?.type === 'wait' ? '等候電梯' : '搭乘電梯';
    $('#update-task').classList.toggle('hidden', !running);
    setText('#start-nav', estopped ? '急停鎖定中' :
        running ? (paused ? '繼續導航' : '暫停導航') : '確認並開始導航');
    $('#start-nav').disabled = !route.length || estopped;
    setText('#mission-tag', estopped ? '已急停' : running ? (paused ? '已暫停' : drivingState) :
        pendingPlan ? '規劃中' : selected ? (route.length ? '待確認' : '需重選') : '待命中');
    setText('#mission-title', selected ? `${running ? '前往' : '目的地'} ${selected.name}` :
        pendingPlan ? '文字規劃路線' : '選擇下一個目的地');
    setText('#mission-desc', estopped ? '先解除急停，再繼續配送任務。' :
        running ? (paused ? '任務已暫停，點擊繼續導航。' :
            replanHolding ? '目前停駐在路段交接點。' : step?.label ?? '等待更新任務。') :
        pendingPlan ? '正在取得導航順序。' :
        selected ? (route.length ? '確認導航順序後開始。' : '請重新選擇目的地。') :
        'LIMO 已停駐，等待配送任務。');
    $('#choose-destination').innerHTML = estopped ? '急停鎖定中' :
        running ? (paused ? '繼續任務' : '暫停任務') : '設定目的地 <span>⌕</span>';
    setText('#speed', moving ? '0.4' : '0.0');
    setText('#gear', moving ? 'D' : 'P');
    document.body.classList.toggle('is-moving', moving);
    $('.gear-selector').setAttribute('aria-label', `目前檔位 ${moving ? 'D' : 'P'}`);
    setText('#drive-state', estopped ? '緊急停止' : running ? (paused ? '已暫停' : drivingState) : '已停駐');

    [...$('#route-order').children].forEach((item, index) => {
        if (running && simulation.index === index) item.setAttribute('aria-current', 'step');
        else item.removeAttribute('aria-current');
    });
    const list = $('#route-order');
    const active = list.querySelector('[aria-current]');
    if (active) {
        const bounds = list.getBoundingClientRect();
        const item = active.getBoundingClientRect();
        if (item.top < bounds.top) list.scrollTop += item.top - bounds.top;
        else if (item.bottom > bounds.bottom) list.scrollTop += item.bottom - bounds.bottom;
    }
    updateProgress();
}

setInterval(() => {
    const now = performance.now();
    const seconds = (now - lastTick) / 1000;
    lastTick = now;
    if (!running || paused || estopped) return;
    if (taskUpdate && considerReplan()) return;

    const previous = simulation;
    simulation = advance(route, simulation, seconds, Boolean(taskUpdate));
    if (simulation.pose.floor !== previous.pose.floor) showFloor(simulation.pose.floor);
    else renderPose();

    if (taskUpdate && simulation.index !== previous.index) {
        const completed = route[previous.index]?.stopId;
        if (completed && taskUpdate.ids.includes(completed)) taskUpdate.completed.add(completed);
        if (considerReplan()) return;
    }

    if (simulation.index === route.length) {
        const {name, floor} = selected;
        history.unshift({name, floor, time: new Date().toLocaleTimeString('zh-TW', {hour: '2-digit', minute: '2-digit'})});
        clearRoute();
        setText('#mission-title', `已抵達 ${name}`);
        setText('#mission-desc', '配送任務已完成，等待下一個指令。');
        toast(`已抵達 ${name} · 任務完成`);
    } else if (simulation.index !== previous.index) {
        renderMapRoute();
        updateNav();
    } else {
        updateProgress();
    }
}, 80);

$$('[data-floor]').forEach(button => {
    button.onclick = () => showFloor(button.dataset.floor);
});
for (const label of $$('[data-room-label]')) {
    const stop = places.get(label.dataset.roomLabel);
    label.setAttribute('role', 'button');
    label.setAttribute('tabindex', '0');
    label.setAttribute('aria-label', `導航至 ${stop.floor} ${stop.name}`);
    label.onclick = () => selectPlace(stop);
    label.onkeydown = event => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            selectPlace(stop);
        }
    };
}
for (const room of $$('[data-room-id]')) {
    room.onclick = () => selectPlace(places.get(room.dataset.roomId));
}

$('#zoom-in').onclick = () => changeMapZoom(zoomStep);
$('#zoom-out').onclick = () => changeMapZoom(-zoomStep);
$('#locate').onclick = () => {
    showFloor(simulation.pose.floor);
    const center = mapCenter();
    zoom = 1;
    panX = center.x - simulation.pose.x;
    panY = center.y - simulation.pose.y;
    mapTransform();
    toast(`已回到車輛所在樓層 ${simulation.pose.floor}`);
};
$('#compass').onclick = () => { panX = panY = 0; mapTransform(); };
let mapDrag;
$('#floor-map').onpointerdown = event => {
    if (!event.isPrimary || event.button !== 0) return;
    const matrix = event.currentTarget.getScreenCTM();
    if (!matrix?.a || !matrix.d) return;
    mapDrag = {x: event.clientX, y: event.clientY, px: panX, py: panY,
               scaleX: matrix.a, scaleY: matrix.d, pointerId: event.pointerId};
};
$('#floor-map').onpointermove = event => {
    if (mapDrag?.pointerId !== event.pointerId) return;
    const dx = event.clientX - mapDrag.x;
    const dy = event.clientY - mapDrag.y;
    if (!mapDrag.active) {
        if (!(event.buttons & 1) || Math.hypot(dx, dy) < 5) return;
        mapDrag.active = true;
        event.currentTarget.setPointerCapture(event.pointerId);
    }
    panX = mapDrag.px + dx / mapDrag.scaleX;
    panY = mapDrag.py + dy / mapDrag.scaleY;
    mapTransform();
};
$('#floor-map').onpointerup = $('#floor-map').onpointercancel = event => {
    if (mapDrag?.pointerId === event.pointerId) mapDrag = null;
};

$('#layers').onclick = () => {
    modal('地圖圖層', '<label class="setting-row">場域標籤<input id="layer-label" type="checkbox"></label><label class="setting-row">設施與家具<input id="layer-furniture" type="checkbox"></label><label class="setting-row">地圖格線<input id="layer-grid" type="checkbox"></label>');
    for (const id of ['label', 'furniture', 'grid']) {
        const map = $('#floor-map');
        const layer = `hide-${id}`;
        const control = $(`#layer-${id}`);
        control.checked = !map.classList.contains(layer);
        control.onchange = () => map.classList.toggle(layer, !control.checked);
    }
};

showFloor(initialPose.floor);
mapTransform();
$('#voice').onclick = () => $('#text-route').click();
$('#profile').onclick=()=>modal('操作員','<div class="setting-row">操作員 <b>Jinyu</b></div><div class="setting-row">設備名稱 <span>LIMO 01</span></div><div class="setting-row">工作模式 <span>互動模擬</span></div>');$('#connection').onclick=()=>modal('連線狀態','<div class="setting-row">車機介面 <span>● 正常運作</span></div><div class="setting-row">機器人後端 <span>尚未連接</span></div><div class="setting-row">文字規劃 <span>從地圖開啟「文字規劃」</span></div><p class="modal-note">目前車況、電量與導航皆為示範數據，操作不會傳送至實體車輛。</p>');
$('#lock').onclick=()=>{if(running){toast('請先停止導航再鎖定');return}locked=!locked;$('#lock').classList.toggle('selected',locked);$('#lock').lastChild.textContent=locked?'已鎖定':'鎖定';toast(locked?'車輛已鎖定':'車輛已解鎖')};
$('#sensors').onclick=()=>modal('感測器狀態','<div class="setting-row">2D LiDAR <span>10 Hz · 模擬正常</span></div><div class="setting-row">深度攝影機 <span>30 FPS · 模擬正常</span></div><div class="setting-row">IMU <span>100 Hz · 模擬正常</span></div><div class="setting-row">輪式里程計 <span>50 Hz · 模擬正常</span></div><p class="modal-note">以上為介面示範數據，尚未接收實際感測器訊息。</p>');
$('#camera').onclick=()=>modal('前方攝影機','<div class="camera-placeholder">▣<br>等待攝影機影像<br>尚未連接 ROS 2 影像串流</div>');
let volume=40,mediaPlaying=false;const settings=()=>{modal('車機設定',`<div class="setting-row">顯示模式<button id="modal-theme">${dark?'切換白天模式':'切換夜間模式'}</button></div><label class="setting-row">提示音量<input id="volume" type="range" min="0" max="100" value="${volume}"></label><div class="setting-row">介面語言<span>繁體中文</span></div><div class="setting-row">iPhone / CarPlay<button id="settings-carplay">連線設定</button></div><div class="setting-row">Android Auto<button id="settings-android-auto">USB 連線</button></div><div class="setting-row">軟體版本<span>LIMO OS 1.1 · Prototype</span></div><button id="reference" class="primary" style="margin-top:20px">查看車體參考照片</button>`);$('#modal-theme').onclick=()=>{theme(!dark);settings()};$('#settings-carplay').onclick=()=>{closeModal();setPhoneView('carplay')};$('#settings-android-auto').onclick=()=>{closeModal();setPhoneView('android')};$('#volume').oninput=e=>volume=+e.target.value;$('#reference').onclick=()=>modal('LIMO · 車體參考','<img class="reference" src="assets/reference.webp" alt="使用者提供的 LIMO 車體參考照片"><p class="modal-note">3D 車體依單張照片重建，為外觀近似模型；尺寸與背面細節尚待 CAD 或多視角照片確認。</p>')};
$$('.dock-item').forEach(b=>b.onclick=()=>{const p=b.dataset.panel;if(p==='navigation'){setPhoneView(null);closeModal();$('.map-toolbar').scrollIntoView({block:'nearest'});return}if(p==='settings')settings();if(p==='tasks'){modal('配送任務',`${running?`<div class="setting-row">前往${selected.name}<span>${paused?'已暫停':'執行中'}</span></div><button class="primary" id="cancel-mission" style="margin-top:15px">結束當前任務</button>`:'<div class="empty-state">☷<br>目前沒有進行中的任務<br>在地圖上選擇目的地，開始新的配送。</div>'}${history.length?'<h2>已完成</h2>'+history.map(h=>`<div class="setting-row">${h.name}<span>${h.floor} · ${h.time} · 已完成</span></div>`).join(''):''}`);if($('#cancel-mission'))$('#cancel-mission').onclick=()=>{clearRoute();closeModal()}}if(p==='energy'){modal('能源',`<span class="eyebrow">BATTERY LEVEL</span><div class="energy-big">86<small>%</small></div><div class="energy-bar"></div><div class="setting-row">預估續航<span>3.4 小時</span></div><div class="setting-row">電池溫度<span>28°C · 正常</span></div><div class="setting-row">充電狀態<span>未充電</span></div><button class="primary" id="go-charge" style="margin-top:24px">導航至充電站</button><p class="modal-note">電量與溫度為示範數據。</p>`);$('#go-charge').onclick=()=>{closeModal();selectPlace(places.get('1f-charge'))}}if(p==='media'){modal('媒體',`<div class="empty-state">♫<br>專注旅途，輕鬆配送<br><small>環境提示音 · 本地合成音效</small></div><button id="play-sound" class="primary">${mediaPlaying?'停止提示音':'試聽提示音'}</button><label class="setting-row">音量<input id="media-volume" type="range" value="${volume}" min="0" max="100"></label>`);$('#media-volume').oninput=e=>volume=+e.target.value;$('#play-sound').onclick=()=>{const ctx=new AudioContext(),osc=ctx.createOscillator(),g=ctx.createGain();osc.type='sine';osc.frequency.setValueAtTime(660,ctx.currentTime);osc.frequency.setValueAtTime(880,ctx.currentTime+.15);g.gain.setValueAtTime(volume/100*.12,ctx.currentTime);g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.6);osc.connect(g);g.connect(ctx.destination);osc.start();osc.stop(ctx.currentTime+.65);osc.onended=()=>ctx.close();toast('正在播放提示音')}}});
mountWakeNavigation({
    names: speechNames,
    canStart: () => !running && !estopped && !locked && !pendingPlan && $('#modal').classList.contains('hidden'),
    openDraft: () => { $('#text-route').click(); $('#text-route-input')?.blur();
        const note = document.createElement('p'); note.dataset.wakeMessage = ''; note.setAttribute('role','status');
        $('#text-route-input')?.before(note); return $('#text-route-input'); },
    captureContext: () => ({route, selected}),
    canPlan: context => context?.route === route && context?.selected === selected && !pendingPlan && !running && !estopped && !locked,
    showTranscript: (text, input) => {
        if (!input?.isConnected) return;
        const note = document.createElement('p'); note.textContent = `語音辨識（未覆蓋手動內容）：${text}`;
        note.setAttribute('role','status'); input.after(note);
        const adopt = document.createElement('button'); adopt.type = 'button'; adopt.textContent = '採用這段語音文字';
        adopt.onclick = () => { input.value = text; input.dispatchEvent(new Event('input', {bubbles:true})); adopt.remove(); };
        note.after(adopt);
    },
    setDraft: (text, owner) => { const input = $('#text-route-input'); if (!input || input !== owner) throw new Error('輸入框已關閉');
        input.value = text; input.dispatchEvent(new Event('input', {bubbles:true})); },
    plan: async (text, signal, context) => {
        closeModal();
        const response = await requestTextStopOrder(text, {signal, reuse:false});
        if (signal.aborted || running || estopped || locked || pendingPlan || route !== context.route || selected !== context.selected || !$('#modal').classList.contains('hidden')) throw new Error('路線或操作狀態已改變，請重新規劃');
        await prepareRoute(null, () => Promise.resolve(response));
        if (signal.aborted || !route.length || running || estopped || locked) throw new Error('路線不可執行');
        return {route, description:response.stopIds.map(id => `${places.get(id).floor} ${places.get(id).name}`).join('，再去')};
    },
    commit: snapshot => {
        if (!snapshot || snapshot.route !== route || !route.length || running || estopped || locked || pendingPlan || !$('#modal').classList.contains('hidden')) return false;
        toggleNavigation(); return running && !paused;
    },
    reject: snapshot => { if (snapshot?.route === route && !running) clearRoute(); },
});

$('#controls').onclick=()=>{modal('車輛控制',`<div class="setting-row">駕駛模式<select id="drive-mode"><option>自主導航</option><option>手動遙控（模擬）</option></select></div><div class="setting-row">速度上限<span id="speed-limit-value">0.4 m/s</span></div><input id="speed-limit" type="range" min="1" max="8" value="4" style="width:100%"><div class="manual-buttons hidden" id="manual"><button data-motion="前進">△</button><button data-motion="左轉">◁</button><button data-motion="停止">■</button><button data-motion="右轉">▷</button><button data-motion="後退" style="grid-column:2">▽</button></div><p class="modal-note">手動控制為按住移動、放開停止的模擬操作。尚未連接實體車輛。</p>`);$('#speed-limit').oninput=e=>$('#speed-limit-value').textContent=(e.target.value/10).toFixed(1)+' m/s';$('#drive-mode').onchange=e=>{$('#manual').classList.toggle('hidden',e.target.selectedIndex===0);if(e.target.selectedIndex&&running){paused=true;updateNav()}};$$('[data-motion]').forEach(b=>{b.onpointerdown=e=>{e.currentTarget.setPointerCapture(e.pointerId);if(estopped||locked){toast('車輛已鎖定，無法移動');return}$('#speed').textContent=b.dataset.motion==='停止'?'0.0':($('#speed-limit').value/10).toFixed(1);$('#drive-state').textContent=b.dataset.motion;$('#gear').textContent=b.dataset.motion==='後退'?'R':'D'};b.onpointerup=b.onpointercancel=()=>updateNav()})};
$('#estop').onclick=()=>{if(!estopped){estopped=true;paused=running;updateNav();$('#estop').innerHTML='■ <span>解除急停</span>';toast('模擬緊急停止已啟動 · 車輛停止')}else{modal('解除緊急停止','<p class="modal-note">請確認周遭環境安全。解除後任務會保持暫停，需手動繼續。</p><button class="primary" id="release-estop">確認環境安全，解除急停</button>');$('#release-estop').onclick=()=>{estopped=false;$('#estop').innerHTML='■ <span>緊急停止</span>';updateNav();closeModal();toast('已解除急停，車輛保持停止')}}};

const phoneViews = {
    carplay: {panel: $('#phone-panel'), entry: $('#carplay-entry')},
    android: {panel: $('#android-auto-panel'), entry: $('#android-auto-entry')},
};
let phoneView = null;
let navigationScroll = 0;

function setPhoneView(view) {
    if (view === phoneView) return;
    const main = $('main');
    if (!phoneView) navigationScroll = main.scrollTop;
    phoneView = view;
    document.body.classList.toggle('phone-open', Boolean(view));
    $('.map-panel').classList.toggle('hidden', Boolean(view));
    for (const [name, {panel, entry}] of Object.entries(phoneViews)) {
        const active = name === view;
        panel.classList.toggle('hidden', !active);
        entry.classList.toggle('active', active);
        entry.setAttribute('aria-pressed', String(active));
    }
    $('[data-panel="navigation"]').classList.toggle('active', !view);
    $('#destinations').classList.add('hidden');
    main.scrollTop = view ? 0 : navigationScroll;
    showAndroidAuto(view === 'android');
}

for (const [name, {entry}] of Object.entries(phoneViews)) {
    entry.setAttribute('aria-pressed', 'false');
    entry.onclick = () => setPhoneView(phoneView === name ? null : name);
}
$('#back-to-map').onclick = $('#phone-return').onclick = $('#android-auto-back').onclick = () => {
    setPhoneView(null);
    $('#search').scrollIntoView({block: 'nearest'});
    $('[data-panel="navigation"]').focus({preventScroll: true});
};
$('#carplay-icon').innerHTML='<svg viewBox="0 0 24 24" width="25" height="25" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><rect x="5" y="2" width="14" height="20" rx="3"/><path d="M10 5h4M10 19h4"/><path d="m10 13 2-4 2 4-2-1Z"/></svg>';
$('#phone-setup').onclick=()=>{modal('CarPlay 連線設定',`<div class="setup-intro">你的車機</div><div class="host-card"><b>ADLINK T35</b><span>Ubuntu 22.04 · 接收端待設定與實機確認</span></div><div class="setup-step"><b>1</b><div><h3>準備相容的接收端</h3><p>需要支援 CarPlay 的接收器／認證硬體，以及能在 Ubuntu 運作的接收軟體。一般藍牙配對無法取代這一步。</p></div></div><div class="setup-step"><b>2</b><div><h3>先驗證 iPhone 真實投影</h3><p>在 T35 上確認畫面、觸控、聲音與麥克風都正常，再整合到車機畫面。Ubuntu 22.04 相容性仍需實機測試。</p></div></div><div class="setup-step"><b>3</b><div><h3>保留 LIMO 車況與急停操作</h3><p>手機畫面安排在右側；院內目的地與機器人導航仍由 LIMO 處理。</p></div></div><div class="setup-links"><a href="https://developer.apple.com/carplay/" target="_blank" rel="noopener noreferrer">Apple CarPlay 說明</a><a href="https://github.com/f-io/LIVI" target="_blank" rel="noopener noreferrer">Linux 接收端研究參考</a></div><p class="modal-note">本頁不提供 USB／藍牙裝置偵測，尚未建立 CarPlay 連線。此網頁不能單獨接收 iPhone 的 CarPlay 畫面。</p>`)};
$$('[data-view]').forEach(b=>b.onclick=()=>{$$('[data-view]').forEach(v=>{v.classList.toggle('selected',v===b);v.setAttribute('aria-pressed',v===b?'true':'false')});document.dispatchEvent(new CustomEvent('limo-view',{detail:b.dataset.view}))});
$('#audio-control').innerHTML='<svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9h4l5-4v14l-5-4H4ZM17 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/></svg>';$('#audio-control').onclick=()=>{modal('提示音量',`<div class="volume-value" id="volume-readout">${volume}<small>%</small></div><label class="volume-slider">調整音量<input aria-label="提示音量" id="dock-volume" type="range" min="0" max="100" value="${volume}"></label>`);$('#dock-volume').oninput=e=>{volume=+e.target.value;$('#volume-readout').innerHTML=volume+'<small>%</small>'}};
// CPU painter renderer keeps orbit controls usable on WebGL-disabled kiosks.
class SoftwareRenderer{
 constructor(canvas){this.canvas=canvas;this.ctx=canvas.getContext('2d');this.shadowMap={};this.software=true;this.ratio=1;this.cache=new WeakMap()}
 setPixelRatio(v){this.ratio=Math.min(v,1.5)}setClearColor(){}setSize(w,h){this.w=w;this.h=h;this.canvas.width=w*this.ratio;this.canvas.height=h*this.ratio}
 render(scene,camera){const ctx=this.ctx,w=this.w,h=this.h;if(!w||!h)return;ctx.setTransform(this.ratio,0,0,this.ratio,0,0);ctx.clearRect(0,0,w,h);scene.updateMatrixWorld(true);camera.updateMatrixWorld(true);const vp=new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse),v=new THREE.Vector3(),nm=new THREE.Matrix3(),faces=[],light=new THREE.Vector3(-.4,.8,-.5).normalize();
 const floor=new THREE.Vector3(0,0,0).project(camera);const sx=(floor.x+1)*w/2,sy=(1-floor.y)*h/2;ctx.save();ctx.translate(sx,sy);ctx.scale(1,.30);const gradient=ctx.createRadialGradient(0,0,2,0,0,w*.29);gradient.addColorStop(0,'rgba(0,0,0,.19)');gradient.addColorStop(1,'rgba(0,0,0,0)');ctx.fillStyle=gradient;ctx.fillRect(-w/2,-w/2,w,w);ctx.restore();
 scene.traverse(o=>{if(!o.isMesh||!o.visible||o.material.isShadowMaterial)return;const geo=o.geometry;let data=this.cache.get(geo);if(!data){const p=geo.attributes.position,index=geo.index;data={p,index,count:index?index.count:p.count};this.cache.set(geo,data)}const m=o.material;if(Array.isArray(m))return;const transform=new THREE.Matrix4().multiplyMatrices(vp,o.matrixWorld);nm.getNormalMatrix(o.matrixWorld);const verts=[];for(let k=0;k<data.p.count;k++){v.fromBufferAttribute(data.p,k).applyMatrix4(transform);verts.push({x:(v.x+1)*w/2,y:(1-v.y)*h/2,z:v.z})}const normal=geo.attributes.normal,uv=geo.attributes.uv;if(m.map||o.renderOrder){const facing=new THREE.Vector3(0,o.renderOrder?1:0,o.renderOrder?0:1).applyMatrix3(nm).normalize(),center=new THREE.Vector3().setFromMatrixPosition(o.matrixWorld);if(facing.dot(camera.position.clone().sub(center))<=0)return}for(let k=0;k<data.count;k+=3){const ia=data.index?data.index.getX(k):k,ib=data.index?data.index.getX(k+1):k+1,ic=data.index?data.index.getX(k+2):k+2;const a=verts[ia],b=verts[ib],c=verts[ic];if(a.z>1||a.z<0)continue;const area=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);if(m.side!==THREE.DoubleSide&&area>=0)continue;if(Math.abs(area)<.05)continue;v.fromBufferAttribute(normal,ia).applyMatrix3(nm).normalize();const shade=.52+Math.max(0,v.dot(light))*.60;const color=m.color?m.color.clone():new THREE.Color('#888');if(!m.isMeshBasicMaterial)color.multiplyScalar(shade);if(m.emissive)color.add(m.emissive.clone().multiplyScalar((m.emissiveIntensity||0)*.3));faces.push({a,b,c,order:m.map?3:(o.renderOrder||0),z:(a.z+b.z+c.z)/3,color:'#'+color.getHexString(),tex:m.map?.image,uv:uv?[[uv.getX(ia),uv.getY(ia)],[uv.getX(ib),uv.getY(ib)],[uv.getX(ic),uv.getY(ic)]]:null})}});
 faces.sort((a,b)=>a.order-b.order||b.z-a.z);for(const f of faces){ctx.beginPath();ctx.moveTo(f.a.x,f.a.y);ctx.lineTo(f.b.x,f.b.y);ctx.lineTo(f.c.x,f.c.y);ctx.closePath();if(f.tex&&f.uv){const img=f.tex,u=f.uv.map(p=>[p[0]*img.width,(1-p[1])*img.height]);const [a,b,c]=u,den=(b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1]);if(Math.abs(den)<.01)continue;const ax=((f.b.x-f.a.x)*(c[1]-a[1])-(f.c.x-f.a.x)*(b[1]-a[1]))/den,ay=((f.b.y-f.a.y)*(c[1]-a[1])-(f.c.y-f.a.y)*(b[1]-a[1]))/den,bx=((f.c.x-f.a.x)*(b[0]-a[0])-(f.b.x-f.a.x)*(c[0]-a[0]))/den,by=((f.c.y-f.a.y)*(b[0]-a[0])-(f.b.y-f.a.y)*(c[0]-a[0]))/den;ctx.save();ctx.clip();ctx.transform(ax,ay,bx,by,f.a.x-ax*a[0]-bx*a[1],f.a.y-ay*a[0]-by*a[1]);ctx.drawImage(img,0,0);ctx.restore()}else{ctx.fillStyle=f.color;ctx.fill();ctx.strokeStyle=f.color;ctx.lineWidth=.45;ctx.stroke()}}}
}
// A locally rendered, fully orbitable reconstruction from the supplied photograph.
try {
    initModel();
} catch (error) {
    console.error(error);
    const photo = new Image();
    photo.src = 'assets/reference.webp';
    photo.alt = 'LIMO 車體參考';
    photo.className = 'model-reference';
    $('#robot').replaceWith(photo);
    $('.model-controls').classList.add('hidden');
    $('.model-hint').textContent = '目前顯示車體參考照片';
}
function initModel(){let canvas=$('#robot');const stage=$('#model-stage');let renderer;try{renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:true})}catch(e){const replacement=canvas.cloneNode();canvas.replaceWith(replacement);canvas=replacement;renderer=new SoftwareRenderer(canvas)}renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;renderer.setClearColor(0x000000,0);renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.35;const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(34,1,.1,100);const robot=new THREE.Group();scene.add(robot);
const mat=(c,metal=.0,rough=.5)=>new THREE.MeshStandardMaterial({color:c,metalness:metal,roughness:rough});const white=mat('#e4e6e6',.4,.35),black=mat('#282b2d',.25,.5),rubber=mat('#16191b',.05,.88),rim=mat('#303537',.6,.4),silver=mat('#b5babc',.75,.28),glass=mat('#0e1519',.4,.25),red=mat('#c72e2b',.2,.4),green=new THREE.MeshStandardMaterial({color:'#52e87a',emissive:'#25ed61',emissiveIntensity:.65,roughness:.3});
function mesh(geo,m,x=0,y=0,z=0,parent=robot){const o=new THREE.Mesh(geo,m);o.position.set(x,y,z);o.castShadow=true;o.receiveShadow=true;parent.add(o);return o}function box(w,h,d,m,x,y,z,p){return mesh(new THREE.BoxGeometry(w,h,d),m,x,y,z,p)}function cyl(r1,r2,h,m,x,y,z,p){return mesh(new THREE.CylinderGeometry(r1,r2,h,48),m,x,y,z,p)}
// Chassis, raised equipment deck, and sloping front cowling. Front is -Z.
box(1.38,.20,2.02,white,0,.42,0);box(1.13,.16,1.63,black,0,.58,.03);box(.92,.13,1.18,silver,0,.69,.18);box(.98,.4,.85,white,0,.92,.32);box(1.05,.055,.93,white,0,1.14,.29);box(.38,.2,.015,glass,.20,.91,-.115);for(let x=-.42;x<.42;x+=.065)box(.024,.17,.017,black,x,.74,-.122);
const shape=new THREE.Shape();shape.moveTo(-.92,.64);shape.lineTo(-.92,.88);shape.lineTo(-.62,1.35);shape.lineTo(-.03,1.35);shape.lineTo(.19,1.12);shape.lineTo(.19,.64);shape.closePath();const geom=new THREE.ExtrudeGeometry(shape,{depth:1.08,bevelEnabled:true,bevelSegments:1,steps:1,bevelSize:.015,bevelThickness:.015});const cowling=mesh(geom,black);cowling.rotation.y=-Math.PI/2;cowling.position.x=.54; // local shape X becomes world Z.
// Face display on the inclined front, top sensor housing.
const face=box(.65,.015,.37,glass,0,1.164,-.754);face.rotation.x=-1.003;face.renderOrder=1;for(const x of [-.12,.12]){const eye=box(.065,.024,.16,new THREE.MeshStandardMaterial({color:'#ffffff',emissive:'#e9ffff',emissiveIntensity:.7}),x,1.177,-.766);eye.rotation.x=-1.003;eye.renderOrder=2}
box(.84,.22,.29,silver,0,1.48,-.36);box(.75,.15,.018,glass,0,1.48,-.517);for(const x of [-.27,0,.27]){const lens=cyl(x===0?.054:.039,x===0?.054:.039,.012,rim,x,1.48,-.535);lens.rotation.x=Math.PI/2;const gl=cyl(.026,.026,.014,glass,x,1.48,-.547);gl.rotation.x=Math.PI/2}
// Antennas, support frame, emergency stop, status button and headlights.
for(const x of [-.44,.44]){cyl(.027,.033,.79,black,x,1.69,.05);cyl(.037,.037,.10,rubber,x,1.29,.05);mesh(new THREE.SphereGeometry(.027,16,8),black,x,2.085,.05)}
box(1.23,.055,.56,white,0,1.39,.82);box(1.11,.46,.04,black,0,1.12,1.075);for(const x of [-.59,.59]){const strut=box(.055,.66,.08,white,x,1.08,.89);strut.rotation.x=-.28;for(let i=0;i<3;i++)box(.045,.045,.28,white,x,.91+i*.19,.97-i*.055)}
box(1.04,.28,.24,black,0,.66,-.93);box(1.35,.19,.24,white,0,.39,-1.03);for(const x of [-.52,.52])box(.17,.10,.014,green,x,.40,-1.158);cyl(.055,.055,.11,red,.48,.63,-.81);cyl(.085,.085,.045,red,.48,.70,-.81);cyl(.075,.075,.02,rim,.48,.537,.36);cyl(.05,.05,.027,green,.48,.553,.36);
// Four chunky tyres with chevron tread and detailed wheel hubs.
const wheels=[];for(const x of [-.77,.77])for(const z of [-.69,.69]){const wheel=new THREE.Group();wheel.position.set(x,.37,z);robot.add(wheel);wheels.push(wheel);const tire=cyl(.36,.36,.27,rubber,0,0,0,wheel);tire.rotation.z=Math.PI/2;const outer=x<0?-.15:.15;const hub=cyl(.267,.267,.018,rim,outer,0,0,wheel);hub.rotation.z=Math.PI/2;const ring=mesh(new THREE.TorusGeometry(.275,.012,8,48),black,outer*1.07,0,0,wheel);ring.rotation.y=Math.PI/2;const hubcap=cyl(.17,.17,.024,black,outer*1.1,0,0,wheel);hubcap.rotation.z=Math.PI/2;for(let j=0;j<6;j++){const a=j/6*Math.PI*2;const bolt=cyl(.014,.014,.027,silver,outer*1.14,Math.cos(a)*.215,Math.sin(a)*.215,wheel);bolt.rotation.z=Math.PI/2}for(let j=0;j<28;j++){const a=j/28*Math.PI*2;for(let side of [-1,1]){const tread=box(.135,.032,.070,rubber,side*.068,Math.cos(a)*.357,Math.sin(a)*.357,wheel);tread.rotation.x=a;tread.rotation.y=side*.25}}}
// Branding printed on the body.
function decal(text,w,h,x,y,z,ry=0,rx=0,color='#fafafa',size=75){const c=document.createElement('canvas');c.width=512;c.height=160;const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.font=`700 ${size}px Arial`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,256,80);const texture=new THREE.CanvasTexture(c);texture.colorSpace=THREE.SRGBColorSpace;const o=mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map:texture,transparent:true,side:THREE.DoubleSide}),x,y,z);o.rotation.set(rx,ry,0);return o}decal('LIMO',.63,.21,0,.69,-1.09,Math.PI);decal('LM-00001',.75,.13,0,.36,-1.18,Math.PI,0,'#292d30',52);decal('01',.56,.26,.699,.42,.05,Math.PI/2,0,'#25292b',110);decal('01',.56,.26,-.699,.42,.05,-Math.PI/2,0,'#25292b',110);decal('AGILE X',.60,.15,.501,.99,.39,Math.PI/2,0,'#242b2e',65);decal('AGILE X',.60,.15,-.501,.99,.39,-Math.PI/2,0,'#242b2e',65);
const plane=mesh(new THREE.PlaneGeometry(200,200),new THREE.ShadowMaterial({opacity:.16}),0,.005,0,scene);plane.rotation.x=-Math.PI/2;plane.castShadow=false;const ambient=new THREE.HemisphereLight(0xffffff,0x999ca1,2.7);scene.add(ambient);const sun=new THREE.DirectionalLight(0xffffff,4.5);sun.position.set(-3,6,-4);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);sun.shadow.camera.left=-4;sun.shadow.camera.right=4;sun.shadow.camera.top=4;sun.shadow.camera.bottom=-4;sun.shadow.bias=-.0003;scene.add(sun);const fill=new THREE.DirectionalLight(0xc5d9ff,1.5);fill.position.set(4,3,2);scene.add(fill);
let azimuth=-.82,elevation=.42,radius=5.3,drag=null;function position(){camera.position.set(Math.sin(azimuth)*Math.cos(elevation)*radius,.8+Math.sin(elevation)*radius,-Math.cos(azimuth)*Math.cos(elevation)*radius);camera.lookAt(0,.82,0)}position();function resize(){const r=canvas.getBoundingClientRect();if(!r.width||!r.height)return;renderer.setSize(r.width,r.height,false);renderer.dirty=true;camera.aspect=r.width/r.height;camera.updateProjectionMatrix()}new ResizeObserver(resize).observe(canvas);resize();canvas.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY};canvas.setPointerCapture(e.pointerId)});canvas.addEventListener('pointermove',e=>{if(!drag)return;$$('[data-view]').forEach(b=>{b.classList.remove('selected');b.setAttribute('aria-pressed','false')});azimuth-=(e.clientX-drag.x)*.008;elevation=Math.max(.07,Math.min(1.25,elevation+(e.clientY-drag.y)*.006));drag={x:e.clientX,y:e.clientY};position()});canvas.addEventListener('pointerup',()=>drag=null);canvas.addEventListener('pointercancel',()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();radius=Math.min(8,Math.max(3.5,radius+e.deltaY*.004));position()},{passive:false});$('#reset-view').onclick=()=>{azimuth=-.82;elevation=.42;radius=5.3;position();$$('[data-view]').forEach(b=>{b.classList.toggle('selected',b.dataset.view==='three-quarter');b.setAttribute('aria-pressed',b.dataset.view==='three-quarter'?'true':'false')})};let lights=true;$('#lights').classList.add('selected');$('#lights').onclick=()=>{lights=!lights;green.emissiveIntensity=lights?.65:0;green.color.set(lights?'#52e87a':'#27412e');$('#lights').classList.toggle('selected',lights);toast(lights?'車燈已開啟':'車燈已關閉')};window.modelTheme=v=>{ambient.intensity=v?1.5:2.7;sun.intensity=v?3.3:4.5;renderer.toneMappingExposure=v?1.1:1.35};window.modelTheme(dark);let lastRender=0,lastState='';function animate(t){requestAnimationFrame(animate);if(t-lastRender<(renderer.software?70:32))return;lastRender=t;const state=[azimuth,elevation,radius,dark,lights,stage.clientWidth,stage.clientHeight].join(',');if(state===lastState&&!renderer.dirty&&!isDriving())return;lastState=state;renderer.dirty=false;if(isDriving())wheels.forEach(w=>w.rotation.x-=.025);renderer.render(scene,camera)}requestAnimationFrame(animate);window.limoModel={scene,camera,renderer,robot};document.addEventListener('limo-view',e=>{const views={'three-quarter':[-.82,.42],front:[0,.20],side:[-Math.PI/2,.25],rear:[Math.PI,.30]};[azimuth,elevation]=views[e.detail];radius=5.3;position()});}
