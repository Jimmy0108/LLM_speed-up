const panel = document.querySelector('#android-auto-panel');
const toggle = document.querySelector('#android-auto-toggle');
const state = document.querySelector('#android-auto-state');
const message = document.querySelector('#android-auto-message');
const endpoint = '/api/android-auto';

const errors = {
    missing: ['接收端尚未安裝', '請先安裝 Google DHU 2.x，再重新啟動 LIMO。'],
    no_display: ['找不到圖形桌面', '請從 T35 的圖形桌面開啟終端機後重新啟動 LIMO。'],
    launch_failed: ['無法啟動接收端', '請檢查 DHU 執行檔和終端機訊息，再試一次。'],
};

let status;
let request;
let polling;

function render() {
    const {installed, running, exit_code, error} = status;
    let label = '接收端已就緒';
    let detail = '請接上手機後啟動接收端。';
    if (error) {
        [label, detail] = errors[error];
    } else if (running) {
        label = '接收端執行中';
        detail = '請確認獨立視窗是否出現手機投影。Alt+Tab 可切回 LIMO。';
    } else if (exit_code !== null) {
        label = exit_code === 0 ? '接收端已關閉' : `接收端已退出（代碼 ${exit_code}）`;
        detail = '如需重連，請確認 USB 和手機授權，再啟動接收端。';
    }
    if (state.textContent !== label) state.textContent = label;
    if (message.textContent !== detail) message.textContent = detail;
    panel.classList.toggle('receiver-running', running);
    toggle.textContent = running ? '停止接收端' : '啟動接收端';
    toggle.disabled = !installed;
}

async function update(action) {
    if (request) {
        if (!action) return;
        await request;
    }
    if (action) toggle.disabled = true;
    request = loadStatus(action);
    await request;
    request = null;
}

async function loadStatus(action) {
    try {
        const response = await fetch(action ? `${endpoint}/${action}` : endpoint, {
            method: action ? 'POST' : 'GET',
            cache: 'no-store',
        });
        if (response.status === 403) {
            state.textContent = '接收端在 T35 本機執行';
            message.textContent = '請在 T35 的瀏覽器操作手機投影。';
            toggle.disabled = true;
            clearInterval(polling);
            return;
        }
        if (!response.ok && response.status !== 409) throw new Error('Android Auto API');
        const result = await response.json();
        // Keep a launch error visible until the next explicit attempt.
        result.error = result.error || (!action && !result.running && status?.installed && status.error)
            || (!result.installed ? 'missing' : null);
        status = result;
        render();
    } catch {
        status = undefined;
        state.textContent = '無法取得接收端狀態';
        message.textContent = '請確認本機 LIMO 啟動器仍在執行。';
        panel.classList.remove('receiver-running');
        toggle.disabled = true;
    }
}

toggle.addEventListener('click', () => {
    if (status) update(status.running ? 'stop' : 'start');
});

export function showAndroidAuto(visible) {
    clearInterval(polling);
    if (visible) {
        update();
        polling = setInterval(update, 1500);
    }
}
