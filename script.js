/*
 * Ibrahim Hassan — portfolio interactions.
 * Vanilla JavaScript. No framework, no build step, GitHub Pages ready.
 * All effects degrade gracefully if JS is disabled: content is still visible.
 */

(function () {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------------
     1. Count-up metrics — animate from 0 to data-to when visible
     --------------------------------------------------------------- */
  const counters = document.querySelectorAll(".count");

  function animateCount(el) {
    const target = Number(el.dataset.to || 0);
    if (reduceMotion || target === 0) {
      el.textContent = String(target);
      return;
    }
    const duration = 1300;
    const start = performance.now();

    function step(now) {
      const progress = Math.min((now - start) / duration, 1);
      // easeOutCubic — fast start, smooth finish
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = String(Math.round(target * eased));
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        el.textContent = String(target);
      }
    }
    requestAnimationFrame(step);
  }

  if ("IntersectionObserver" in window) {
    const counterObserver = new IntersectionObserver(
      (entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            animateCount(entry.target);
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.6 }
    );
    counters.forEach((el) => counterObserver.observe(el));
  } else {
    counters.forEach((el) => {
      el.textContent = el.dataset.to || "0";
    });
  }

  /* ---------------------------------------------------------------
     2. Scroll reveal — sections fade up as they enter the viewport
     --------------------------------------------------------------- */
  const revealTargets = document.querySelectorAll(
    ".section-head, .stage, .principle, .skill-group, .project-card"
  );

  if (!reduceMotion && "IntersectionObserver" in window) {
    revealTargets.forEach((el) => el.classList.add("js-reveal"));

    const revealObserver = new IntersectionObserver(
      (entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    revealTargets.forEach((el) => revealObserver.observe(el));
  }

  /* ---------------------------------------------------------------
     3. Terminal typing effect in the hero
     --------------------------------------------------------------- */
  const terminal = document.querySelector(".hero-card pre code");
  if (terminal && !reduceMotion) {
    const raw = terminal.textContent;
    terminal.textContent = "";
    let index = 0;
    const speed = 14; // ms per character

    function typeChar() {
      if (index < raw.length) {
        terminal.textContent += raw.charAt(index);
        index += 1;
        setTimeout(typeChar, speed);
      }
    }
    setTimeout(typeChar, 400);
  }

  /* ---------------------------------------------------------------
     4. Pipeline packet dynamics — pause when tab is hidden
     --------------------------------------------------------------- */
  const packets = document.querySelectorAll(".packet, .pipe-track");
  document.addEventListener("visibilitychange", () => {
    const paused = document.hidden ? "paused" : "running";
    packets.forEach((el) => {
      el.style.animationPlayState = paused;
    });
  });

  /* ---------------------------------------------------------------
     5. Sticky nav — add shadow after scrolling
     --------------------------------------------------------------- */
  const topnav = document.getElementById("topnav");
  if (topnav) {
    const onScroll = () => {
      topnav.classList.toggle("scrolled", window.scrollY > 30);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* ---------------------------------------------------------------
     6. Smooth anchor scrolling with offset for the sticky nav
     --------------------------------------------------------------- */
  document.querySelectorAll('a[href^="#"]').forEach((link) => {
    link.addEventListener("click", (event) => {
      const id = link.getAttribute("href");
      if (!id || id === "#") return;
      const target = document.querySelector(id);
      if (!target) return;
      event.preventDefault();
      const navHeight = topnav ? topnav.offsetHeight : 0;
      const top = target.getBoundingClientRect().top + window.scrollY - navHeight - 12;
      window.scrollTo({ top, behavior: reduceMotion ? "auto" : "smooth" });
    });
  });
})();
