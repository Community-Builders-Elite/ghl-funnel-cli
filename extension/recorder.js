// GHL Workflow API Capture — MAIN-world recorder.
// Runs in the PAGE's JS world (world:MAIN) so it patches the SAME XMLHttpRequest/fetch
// the GHL app actually uses. Posts each capture to the isolated-world bridge via postMessage.

(function () {
  if (window.__ghlCaptureInstalled) return;
  window.__ghlCaptureInstalled = true;

  var FRAME = location.host;
  var isInteresting = function (url) {
    return (
      typeof url === "string" &&
      /leadconnectorhq\.com/.test(url) &&
      /(workflow|automation|trigger|funnel)/i.test(url)
    );
  };
  var trim = function (s, n) {
    n = n || 20000;
    return typeof s === "string" ? s.slice(0, n) : null;
  };
  var emit = function (rec) {
    try {
      window.postMessage({ __ghlCapture: true, rec: rec }, "*");
    } catch (e) {}
  };
  // Grab the freshest auth tokens off ANY backend call (for .env refresh).
  var emitTokens = function (auth, tokenId) {
    try {
      if (!auth) return;
      window.postMessage({ __ghlTokens: true, authorization: auth, tokenId: tokenId || null }, "*");
    } catch (e) {}
  };
  var anyBackend = function (url) {
    return typeof url === "string" && /(backend|services)\.leadconnectorhq\.com/.test(url);
  };

  // Pull the Firebase refresh token (for set-once auto-refresh) out of IndexedDB.
  // Firebase Auth (firebaseLocalStorageDb) stores a record whose value contains
  // stsTokenManager.refreshToken + the apiKey. We read it once and emit it.
  var grabRefreshToken = function () {
    try {
      var req = indexedDB.open("firebaseLocalStorageDb");
      req.onsuccess = function () {
        try {
          var db = req.result;
          var tx = db.transaction("firebaseLocalStorage", "readonly");
          var store = tx.objectStore("firebaseLocalStorage");
          var all = store.getAll();
          all.onsuccess = function () {
            try {
              (all.result || []).forEach(function (row) {
                var v = row && row.value;
                if (v && v.stsTokenManager && v.stsTokenManager.refreshToken) {
                  window.postMessage({
                    __ghlRefresh: true,
                    refreshToken: v.stsTokenManager.refreshToken,
                    apiKey: v.apiKey || null,
                  }, "*");
                }
              });
            } catch (e) {}
          };
        } catch (e) {}
      };
    } catch (e) {}
  };

  // ---- XHR ----
  var X = XMLHttpRequest.prototype;
  var origOpen = X.open;
  var origSetH = X.setRequestHeader;
  var origSend = X.send;

  X.open = function (method, url) {
    this.__cap = { method: method, url: String(url), headers: {} };
    return origOpen.apply(this, arguments);
  };
  X.setRequestHeader = function (k, v) {
    try {
      if (this.__cap) this.__cap.headers[k.toLowerCase()] = v;
    } catch (e) {}
    return origSetH.apply(this, arguments);
  };
  X.send = function (body) {
    var self = this;
    try {
      if (self.__cap && anyBackend(self.__cap.url)) {
        emitTokens(self.__cap.headers["authorization"],
                   self.__cap.headers["token-id"]);
      }
      if (self.__cap && isInteresting(self.__cap.url)) {
        self.addEventListener("loadend", function () {
          emit({
            t: new Date().toISOString(),
            frame: FRAME,
            transport: "xhr",
            method: self.__cap.method,
            url: self.__cap.url,
            status: self.status,
            authorization: self.__cap.headers["authorization"] || null,
            tokenId: self.__cap.headers["token-id"] || null,
            reqBody: trim(typeof body === "string" ? body : null),
            respBody: trim(self.responseText),
          });
        });
      }
    } catch (e) {}
    return origSend.apply(this, arguments);
  };

  // ---- fetch ----
  var origFetch = window.fetch;
  window.fetch = async function (input, init) {
    var url = typeof input === "string" ? input : input && input.url;
    var method =
      (init && init.method) ||
      (typeof input === "object" && input && input.method) ||
      "GET";
    var reqBody = null;
    try {
      if (init && typeof init.body === "string") reqBody = init.body;
    } catch (e) {}
    var headers = {};
    try {
      var h = (init && init.headers) || {};
      if (h.forEach) h.forEach(function (v, k) { headers[k.toLowerCase()] = v; });
      else Object.keys(h).forEach(function (k) { headers[k.toLowerCase()] = h[k]; });
    } catch (e) {}

    var resp = await origFetch.apply(this, arguments);
    try {
      if (isInteresting(url)) {
        var clone = resp.clone();
        var txt = await clone.text();
        emit({
          t: new Date().toISOString(),
          frame: FRAME,
          transport: "fetch",
          method: method,
          url: String(url),
          status: resp.status,
          authorization: headers["authorization"] || null,
          tokenId: headers["token-id"] || null,
          reqBody: trim(reqBody),
          respBody: trim(txt),
        });
      }
    } catch (e) {}
    return resp;
  };

  // Grab the refresh token shortly after load (IndexedDB is ready by then).
  try { setTimeout(grabRefreshToken, 1500); } catch (e) {}

  try { console.log("[GHL Capture] MAIN-world recorder installed in frame:", FRAME); } catch (e) {}
})();
