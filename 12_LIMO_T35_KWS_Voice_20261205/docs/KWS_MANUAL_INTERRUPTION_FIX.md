# 語音流程誤判為手動操作的修正（2026-12-05）

> 後續已依要求改成窗口生命週期策略；一般編輯不再直接取消收音。現行行為見 [窗口生命週期規則](KWS_DIALOG_LIFECYCLE.md)。以下為先前修正紀錄。

使用者回報：喚醒後說導航地點時出現「已切換手動操作，語音確認失效」。本次從程式找到可重現的過度取消條件：原監聽器對整份 document 的所有 pointerdown、keydown 事件都撤銷語音 session。因此 Shift、Tab、音量鍵，或只是點進文字框也會中斷。不過尚未取得使用者當下實際事件來源，不能斷言就是某一顆按鍵。

## 修正方式

`site/voice-policy.js` 新增 `isManualVoiceInterruption()`，`site/wake-navigation.js` 以 DOM 目標與事件用途分類。

| 事件 | 現在的處理 |
|---|---|
| 單純聚焦輸入框、一般觸碰文字框、Shift、Tab、音量鍵 | 保留語音流程 |
| 麥克風／ASR 程式填字、程式開啟文字規劃框 | 保留語音流程 |
| 真人鍵盤或輸入法造成的 input/change 編輯 | 取消語音授權，保留編輯內容供手動確認 |
| 點擊按鈕、連結、房間／目的地等操作 | 取消語音授權後，繼續原本手動操作 |
| 急停、鎖定、手動移動按鈕或地圖 pointerdown | 立即取消，不等到 click |
| Escape、搜尋 Enter、地圖／按鈕 Enter 或 Space | 取消語音授權 |
| 切背景頁、關閉頁面 | 沿用停止收音與取消 |

ASR 程式填字使用非 trusted 的 input event，不當成真人輸入；其同步開啟／填字操作也有局部 `applyingDraft` 保護。保護只涵蓋同步操作，不跨越 await，因此網路等待時真正的使用者操作仍可取消。

取消事件另將「事件類型:目標 id／tag」存入 `#wake-controls` 的 `data-last-interruption`，方便後續定位。不保存輸入內容或音訊。如果現場還遇到中斷，可在瀏覽器開發工具查：

```javascript
document.querySelector('#wake-controls').dataset.lastInterruption
```

此欄位表示最近一次被判定為手動介入的事件；一般流程錯誤或背景頁停止不一定會更新它。

## 驗證

- 修正前，以真正的 UI 流程啟動至 command 狀態，再派發 Shift，確實重現 `REGRESSION: Shift interrupted voice command`。保存在 `data/kws-20261205/manual-interruption-fix/before-fix.txt`。
- 修正後，同一組事件在 command／confirmation 狀態不再取消，ASR 自動填字與內部開框也維持正常。
- 透過 Chrome CDP `Input.insertText` 產生實際 trusted 輸入事件，確認會取消，且沒有開始導航。
- 地圖樓層操作、急停仍能取消；肯定出發、否定重錄、歧義阻擋及手機版確認通過。
- JS 16 項通過；Python 26 項，24 通過、2 因系統 Python 語音依賴而略過。本次沒有變更 ASR／KWS 模型、NX 通訊、辨識門檻或排程參數。

瀏覽器測試的音訊／KWS／ASR／TTS／NX 回覆使用替身；可信任文字輸入由 Chrome CDP 產生。這次驗證的是事件處理與授權流程，不是新的真人聲學準確率測試。

## 截圖與結果

| 情境 | 圖片 |
|---|---|
| 喚醒後文字框仍保持收音 | ![喚醒後輸入](../data/kws-20261205/manual-interruption-fix/02-awake-text-input.png) |
| 無害按鍵與聚焦後仍等待確認 | ![確認仍有效](../data/kws-20261205/manual-interruption-fix/03-route-awaits-confirmation.png) |
| 真正手動輸入取消語音 | ![手動文字編輯](../data/kws-20261205/manual-interruption-fix/08-real-text-edit-cancels.png) |
| 手動地圖操作取消語音 | ![地圖操作](../data/kws-20261205/manual-interruption-fix/09-manual-map-control-cancels.png) |

完整機器可讀結果：[browser-results.json](../data/kws-20261205/manual-interruption-fix/browser-results.json)。

更新後需重新整理車機網頁，才能載入新版事件處理 JS。已開著的頁面仍使用舊版記憶體內的程式。
