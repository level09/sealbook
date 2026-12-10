// The case film: the page shows its poster with one drawn play control, and playing
// opens a theater over the page, as wide as the screen allows, with media-chrome's
// controls. The storyboard's stills open it at their moment, and the still for the
// moment playing is marked. A start comes from the figure's data-start or, on the home
// page, from a #t=<seconds> link (a case page's "Watch this case in the film"). Playing
// waits for a tap, so phones play with sound; fullscreen stays the viewer's choice.
(() => {
  const fig = document.querySelector(".walkthrough");
  if (!fig) return;
  const video = fig.querySelector("video");
  const play = fig.querySelector(".wt-play");
  const cc = fig.querySelector(".wt-cc");
  const stills = [...document.querySelectorAll(".board button")];
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const vendor = new URL("vendor/media-chrome.min.js?v=0a4beb6d", document.currentScript.src);
  let start = Number(fig.dataset.start || 0);

  // The poster stays in the page; the film moves into the theater before it ever loads.
  // A figure may show a screen from the app instead of the film's own poster.
  const poster = document.createElement("img");
  const cover = fig.dataset.cover;
  poster.className = "wt-poster";
  poster.src = cover || video.poster;
  poster.alt = cover ? fig.dataset.coverAlt || "" : "";
  poster.width = Number(fig.dataset.coverWidth || 1920);
  poster.height = Number(fig.dataset.coverHeight || 1080);
  video.replaceWith(poster);
  cc.remove();

  const theater = document.createElement("dialog");
  theater.className = "theater";
  theater.setAttribute("aria-label", "The case film");
  theater.innerHTML = `
    <button class="th-close" type="button" aria-label="Close the film">
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15"/></svg>
    </button>
    <media-controller class="th-player" autohide="2">
      <media-loading-indicator slot="centered-chrome" noautohide></media-loading-indicator>
      <media-control-bar>
        <media-play-button></media-play-button>
        <media-seek-backward-button seekoffset="10"></media-seek-backward-button>
        <media-seek-forward-button seekoffset="10"></media-seek-forward-button>
        <media-time-range></media-time-range>
        <media-time-display showduration></media-time-display>
        <media-mute-button></media-mute-button>
        <button class="th-cc" type="button" aria-pressed="false" aria-label="Captions">CC</button>
        <media-fullscreen-button></media-fullscreen-button>
      </media-control-bar>
    </media-controller>`;
  const player = theater.querySelector(".th-player");
  video.slot = "media";
  player.prepend(video);
  player.append(cc);
  document.body.append(theater);

  // The controls are loaded when the page is idle, not before it has drawn.
  const load = () => {
    if (document.querySelector(`script[src="${vendor}"]`)) return;
    const s = document.createElement("script");
    s.src = vendor;
    document.head.append(s);
  };
  (window.requestIdleCallback || ((f) => setTimeout(f, 1500)))(load);

  const open = (t) => {
    load();
    if (!theater.open) theater.showModal();
    // Phones play only inside the tap itself, so play() is called now and the seek
    // waits for the film's length to be known.
    if (video.readyState >= 1) video.currentTime = t;
    else if (t) video.addEventListener("loadedmetadata", () => { video.currentTime = t; }, { once: true });
    video.play().catch((e) => { if (e.name !== "AbortError") failed(`play refused, ${e.name}: ${e.message}`); });
  };
  const close = () => theater.close();
  theater.addEventListener("close", () => video.pause());
  theater.querySelector(".th-close").addEventListener("click", close);
  // A click on the dark around the film closes it.
  theater.addEventListener("click", (e) => { if (e.target === theater) close(); });

  const fromHash = () => {
    const m = /^#t=(\d+(?:\.\d+)?)$/.exec(location.hash);
    if (!m) return;
    start = Number(m[1]);
    play.querySelector(".wt-len").textContent = `from ${clock(start)}`;
    fig.scrollIntoView({ block: "center" });
  };
  fromHash();
  addEventListener("hashchange", fromHash);
  if (start) play.querySelector(".wt-len").textContent = `from ${clock(start)}`;
  play.addEventListener("click", () => open(start));
  poster.addEventListener("click", () => open(start));
  stills.forEach((b) => b.addEventListener("click", () => open(Number(b.dataset.seek))));

  // If the page cannot play it, say why and offer the film on its own, which plays
  // in the browser's own player.
  const failed = (why) => {
    if (theater.open) close();
    const cap = fig.querySelector("figcaption");
    if (cap.querySelector(".wt-fail")) return;
    const p = document.createElement("p");
    p.className = "wt-fail";
    p.append(`The film could not play on this page (${why}). `);
    const a = document.createElement("a");
    a.href = video.currentSrc || video.src;
    a.textContent = "Open the film on its own";
    p.append(a, ".");
    cap.prepend(p);
  };
  video.addEventListener("error", () => failed(`error ${video.error?.code}: ${video.error?.message || "no message"}, network state ${video.networkState}`));

  // Captions are drawn over the film from its WebVTT file, not with a <track>: an
  // iPhone refuses to play this film inline at all when it has one (docs/lessons.md).
  const ccBtn = theater.querySelector(".th-cc");
  let cues = null, ccOn = false;
  const stamp = (v) => v.split(":").reduce((a, n) => a * 60 + Number(n), 0);
  const showCue = () => {
    const now = video.currentTime;
    const cue = ccOn && cues?.find((c) => c.start <= now && now < c.end);
    cc.hidden = !cue;
    if (cue && cc.textContent !== cue.text) cc.textContent = cue.text;
  };
  // The film's own screens carry most of its words, so captions start off and their
  // file is read the first time someone turns them on.
  const loadCues = () => {
    if (cues) return;
    cues = [];
    fetch(video.dataset.captions).then((r) => r.text()).then((text) => {
      for (const block of text.split(/\r?\n\r?\n/)) {
        const m = /([\d:.]+) --> ([\d:.]+)[^\n]*\n([\s\S]+)/.exec(block);
        if (m) cues.push({ start: stamp(m[1]), end: stamp(m[2]), text: m[3].trim() });
      }
      showCue();
    }).catch(() => {});
  };
  video.addEventListener("timeupdate", showCue);
  ccBtn.addEventListener("click", () => {
    ccOn = !ccOn;
    if (ccOn) loadCues();
    ccBtn.setAttribute("aria-pressed", String(ccOn));
    showCue();
  });
  video.addEventListener("timeupdate", () => {
    const now = video.currentTime;
    let on = -1;
    stills.forEach((b, i) => { if (Number(b.dataset.seek) <= now) on = i; });
    stills.forEach((b, i) => b.parentElement.classList.toggle("on", i === on));
  });
})();
