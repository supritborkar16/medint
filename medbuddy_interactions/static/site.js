// Shared motion for both pages: scroll reveals and number counters. Everything is visible without it.
(() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.documentElement.classList.add("js");
  const count = (el) => {
    const end = +el.dataset.count, t0 = performance.now(), dur = 1400;
    const step = (t) => {
      const k = Math.min(1, (t - t0) / dur);
      el.textContent = Math.round(end * (1 - Math.pow(1 - k, 3))).toLocaleString("en-IN");
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  const io = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.classList.add("in");
    if (e.target.dataset.count && !still) count(e.target);
    io.unobserve(e.target);
  }), {rootMargin: "0px 0px -12% 0px"});
  document.querySelectorAll("[data-reveal], [data-count]").forEach((el) => io.observe(el));
})();
