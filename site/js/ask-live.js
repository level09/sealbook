// The live Ask card (#work): a source number lights its source, a source lights every
// number that cites it, and the checks that would settle it arrive once in view.
(() => {
  const card = document.querySelector("[data-ask-live]");
  if (!card) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let pinned = null;

  const light = (n) => {
    card.classList.toggle("lighting", n != null);
    card.querySelectorAll("[data-src]").forEach((el) => el.classList.toggle("lit", el.dataset.src === n));
  };
  const at = (e) => e.target.closest("[data-src]");

  card.addEventListener("pointerover", (e) => { const el = at(e); if (el) light(el.dataset.src); });
  card.addEventListener("pointerout", (e) => { if (at(e) && !card.contains(e.relatedTarget?.closest?.("[data-src]"))) light(pinned); });
  card.addEventListener("focusin", (e) => { const el = at(e); if (el) light(el.dataset.src); });
  card.addEventListener("focusout", () => light(pinned));
  // A tap pins its source, so touch can read it; a second tap or Escape lets go.
  card.addEventListener("click", (e) => {
    const el = e.target.closest("button[data-src]");
    if (!el) return;
    pinned = pinned === el.dataset.src ? null : el.dataset.src;
    light(pinned);
  });
  card.addEventListener("keydown", (e) => { if (e.key === "Escape") { pinned = null; light(null); } });

  const checks = card.querySelectorAll(".al-settle li");
  checks.forEach((li, i) => li.style.setProperty("--i", i));
  if (reduced || !("IntersectionObserver" in window)) return;
  const box = card.getBoundingClientRect();
  if (box.top < innerHeight && box.bottom > 0) return; // already in view: no staged entrance
  card.classList.add("armed");
  new IntersectionObserver((entries, io) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    card.classList.add("in");
    io.disconnect();
  }, { rootMargin: "0px 0px -25% 0px" }).observe(card.querySelector(".al-settle"));
})();
