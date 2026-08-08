// GHL Workflow API Capture — ISOLATED-world bridge.
// Receives captures from the MAIN-world recorder (via window.postMessage) and
// persists them to chrome.storage so the popup can export them.

(function () {
  window.addEventListener("message", function (event) {
    try {
      if (event.source !== window) return;
      var data = event.data;
      if (!data) return;
      if (data.__ghlRefresh && data.refreshToken) {
        chrome.storage.local.set({
          ghlRefresh: { refreshToken: data.refreshToken, apiKey: data.apiKey || null, at: Date.now() },
        });
        return;
      }
      if (data.__ghlTokens && data.authorization) {
        chrome.storage.local.set({
          ghlTokens: { authorization: data.authorization, tokenId: data.tokenId || null, at: Date.now() },
        });
        return;
      }
      if (!data.__ghlCapture || !data.rec) return;
      chrome.storage.local.get({ ghlCaptures: [] }, function (store) {
        var arr = store.ghlCaptures;
        arr.push(data.rec);
        while (arr.length > 500) arr.shift();
        chrome.storage.local.set({ ghlCaptures: arr });
      });
    } catch (e) {}
  });
})();
