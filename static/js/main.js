/* ==========================================================================
   SMART MESS PLANNER — FRONTEND INTERACTIONS
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  initAlertDismiss();
  initPasswordToggles();
  initConfirmPasswordCheck();
  initMealAvailabilityToggles();
  initStarRatings();
  initPlatesCalculator();
  initReviewTabs();
  initFormLoadingStates();
  init3DCardTilt();
});

/* Auto-dismiss flash alerts + manual close */
function initAlertDismiss() {
  document.querySelectorAll(".alert").forEach((alert) => {
    const closeBtn = alert.querySelector(".alert-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => {
        alert.style.opacity = "0";
        alert.style.transform = "translateY(-8px)";
        setTimeout(() => alert.remove(), 220);
      });
    }
    setTimeout(() => {
      if (document.body.contains(alert) && alert.classList.contains("alert-success")) {
        alert.style.opacity = "0";
        alert.style.transform = "translateY(-8px)";
        setTimeout(() => alert.remove(), 280);
      }
    }, 6000);
  });
}

/* Password visibility toggle */
function initPasswordToggles() {
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.textContent = isHidden ? "Hide" : "Show";
    });
  });
}

/* Live confirm-password match indicator on registration pages */
function initConfirmPasswordCheck() {
  const pw = document.getElementById("password");
  const confirmPw = document.getElementById("confirm_password");
  const hint = document.getElementById("password-match-hint");
  if (!pw || !confirmPw || !hint) return;

  const check = () => {
    if (!confirmPw.value) {
      hint.textContent = "";
      hint.className = "field-hint";
      return;
    }
    if (pw.value === confirmPw.value) {
      hint.textContent = "Passwords match";
      hint.className = "field-hint match-ok";
    } else {
      hint.textContent = "Passwords do not match";
      hint.className = "field-hint match-err";
    }
  };

  pw.addEventListener("input", check);
  confirmPw.addEventListener("input", check);
}

/* Independent YES / NO toggle for each meal card on Student Dashboard */
function initMealAvailabilityToggles() {
  document.querySelectorAll("[data-meal-form]").forEach((form) => {
    const yesRadio = form.querySelector('input[name="is_available"][value="yes"]');
    const noRadio = form.querySelector('input[name="is_available"][value="no"]');
    const yesPanel = form.querySelector("[data-panel-yes]");
    const noPanel = form.querySelector("[data-panel-no]");
    const reasonInput = form.querySelector('textarea[name="absence_reason"]');
    const foodRadios = form.querySelectorAll('input[name="selected_food"]');

    const syncPanels = () => {
      const isYes = Boolean(yesRadio && yesRadio.checked);
      const isNo = Boolean(noRadio && noRadio.checked);

      if (yesPanel) yesPanel.classList.toggle("is-open", isYes);
      if (noPanel) noPanel.classList.toggle("is-open", isNo);

      if (reasonInput) {
        reasonInput.required = isNo;
      }
      if (foodRadios.length > 0) {
        foodRadios.forEach((r, idx) => {
          r.required = isYes && idx === 0;
        });
      }
    };

    if (yesRadio) yesRadio.addEventListener("change", syncPanels);
    if (noRadio) noRadio.addEventListener("change", syncPanels);
    syncPanels();
  });
}

/* Animated 5-star rating label feedback */
function initStarRatings() {
  const labels = {
    1: "1 / 5 — Poor",
    2: "2 / 5 — Fair",
    3: "3 / 5 — Good",
    4: "4 / 5 — Very Good",
    5: "5 / 5 — Excellent",
  };

  document.querySelectorAll("[data-rating-group]").forEach((group) => {
    const display = group.closest("form")?.querySelector("[data-rating-display]");
    group.querySelectorAll('input[type="radio"]').forEach((input) => {
      input.addEventListener("change", () => {
        if (display) {
          display.textContent = labels[input.value] || `${input.value} / 5`;
        }
      });
    });
  });
}

/* Live Plates Used calculation preview on Cook Dashboard */
function initPlatesCalculator() {
  document.querySelectorAll("[data-record-form]").forEach((form) => {
    const preparedInput = form.querySelector('input[name="plates_prepared"]');
    const wastedInput = form.querySelector('input[name="plates_wasted"]');
    const output = form.querySelector("[data-plates-used-preview]");
    if (!preparedInput || !wastedInput || !output) return;

    const recalc = () => {
      const prepared = parseInt(preparedInput.value, 10);
      const wasted = parseInt(wastedInput.value, 10);
      if (Number.isNaN(prepared) || Number.isNaN(wasted)) {
        output.textContent = "—";
        output.style.color = "";
        return;
      }
      const used = prepared - wasted;
      if (used < 0) {
        output.textContent = "Invalid (wasted > prepared)";
        output.style.color = "#e11d48";
      } else {
        output.textContent = `${used} plates`;
        output.style.color = "";
      }
    };

    preparedInput.addEventListener("input", recalc);
    wastedInput.addEventListener("input", recalc);
    recalc();
  });
}

/* Cook Dashboard: filter student reviews by meal tab */
function initReviewTabs() {
  const buttons = document.querySelectorAll("[data-review-tab]");
  const cards = document.querySelectorAll("[data-review-meal]");
  const emptyMsg = document.getElementById("reviews-empty-filter");
  if (!buttons.length) return;

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-review-tab");
      buttons.forEach((b) => b.classList.toggle("is-active", b === btn));

      let visibleCount = 0;
      cards.forEach((card) => {
        const match = target === "all" || card.getAttribute("data-review-meal") === target;
        card.style.display = match ? "" : "none";
        if (match) visibleCount += 1;
      });

      if (emptyMsg) {
        emptyMsg.style.display = visibleCount === 0 ? "block" : "none";
      }
    });
  });
}

/* Submit button loading spinner */
function initFormLoadingStates() {
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector('button[type="submit"]');
      if (!btn || btn.classList.contains("is-loading") || form.getAttribute("method") === "get") {
        return;
      }
      if (!form.checkValidity()) return;
      btn.classList.add("is-loading");
      const label = btn.getAttribute("data-loading-text") || "Saving...";
      btn.innerHTML = `<span class="btn-spinner" aria-hidden="true"></span><span>${label}</span>`;
    });
  });
}

/* Subtle 3D perspective hover tilt on desktop */
function init3DCardTilt() {
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const isTouch = window.matchMedia("(hover: none)").matches;
  if (prefersReduced || isTouch) return;

  document.querySelectorAll("[data-tilt]").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width - 0.5;
      const y = (e.clientY - rect.top) / rect.height - 0.5;
      card.style.transform = `perspective(1000px) rotateX(${(-y * 3).toFixed(2)}deg) rotateY(${(x * 3).toFixed(2)}deg) translateY(-3px)`;
    });
    card.addEventListener("mouseleave", () => {
      card.style.transform = "";
    });
  });
}
