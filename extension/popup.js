function refresh() {
  chrome.storage.local.get({ ghlCaptures: [], ghlTokens: null }, (data) => {
    document.getElementById("count").textContent =
      "Captured: " + data.ghlCaptures.length + " calls";
    const t = data.ghlTokens;
    const tokEl = document.getElementById("tok");
    if (t && t.authorization) {
      const ageMin = Math.round((Date.now() - (t.at || 0)) / 60000);
      tokEl.textContent = "Tokens: captured " + ageMin + " min ago (expire ~60 min)";
    } else {
      tokEl.textContent = "Tokens: none yet — load a GHL page to capture";
    }
  });
}

document.getElementById("copytok").addEventListener("click", () => {
  chrome.storage.local.get({ ghlTokens: null }, (data) => {
    const t = data.ghlTokens;
    if (!t || !t.authorization) {
      alert("No tokens captured yet. Open/refresh a GHL page first.");
      return;
    }
    const bearer = t.authorization.replace(/^Bearer\s+/i, "");
    const lines =
      "GHL_INTERNAL_BEARER=" + bearer + "\n" +
      "GHL_INTERNAL_TOKEN_ID=" + (t.tokenId || "");
    navigator.clipboard.writeText(lines).then(
      () => alert("Copied .env token lines to clipboard. Paste into .env (replace old values)."),
      () => alert("Copy failed — here are the lines:\n\n" + lines)
    );
  });
});

document.getElementById("copyrefresh").addEventListener("click", () => {
  chrome.storage.local.get({ ghlRefresh: null }, (data) => {
    const r = data.ghlRefresh;
    if (!r || !r.refreshToken) {
      alert("No refresh token captured yet. Refresh a GHL page and wait ~2 sec, then try again.");
      return;
    }
    const lines =
      "GHL_FIREBASE_REFRESH_TOKEN=" + r.refreshToken + "\n" +
      "GHL_FIREBASE_API_KEY=" + (r.apiKey || "");
    navigator.clipboard.writeText(lines).then(
      () => alert("Copied refresh config to clipboard. Paste into .env ONCE. The engine auto-renews after this."),
      () => alert("Copy failed. Lines:\n\n" + lines)
    );
  });
});

document.getElementById("export").addEventListener("click", () => {
  chrome.storage.local.get({ ghlCaptures: [] }, (data) => {
    const blob = new Blob([JSON.stringify(data.ghlCaptures, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    chrome.downloads.download({
      url,
      filename: "ghl-workflow-captures.json",
      saveAs: true,
    });
  });
});

document.getElementById("clear").addEventListener("click", () => {
  chrome.storage.local.set({ ghlCaptures: [] }, refresh);
});

refresh();
