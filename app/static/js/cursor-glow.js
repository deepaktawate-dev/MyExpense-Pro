/* ==========================================
   MYEXPENSE PRO
   CURSOR FOLLOWING GLASS GLOW ENGINE
========================================== */

(() => {
    "use strict";

    const supportsHover = window.matchMedia(
        "(hover: hover) and (pointer: fine)"
    ).matches;

    if (!supportsHover) {
        return;
    }

    const targetSelector = [
        ".dashboard-stat-card",
        ".monthly-overview-card",
        ".dashboard-budget-card",
        ".budget-alert-item",
        ".dashboard-clickable-card",
        ".dashboard-transaction-row",
        ".transaction-filter-card",
        ".report-filter-card",
        ".report-summary-card",
        ".report-section",
        ".report-export-card",
        ".budget-card",
        ".stat-card",
        ".sidebar-link",
        ".sidebar-brand",
        ".tx-add-button",
        ".dashboard-text-link",
        "a[href]",
        "button:not(:disabled)",
        "[role='button']",
        "input:not([type='hidden']):not(:disabled)",
        "select:not(:disabled)",
        "textarea:not(:disabled)"
    ].join(",");

    const controlSelector = [
        "input:not([type='hidden'])",
        "select",
        "textarea"
    ].join(",");

    const targets = document.querySelectorAll(targetSelector);

    targets.forEach((element) => {

        const isFormControl = element.matches(controlSelector);

        element.classList.add("cursor-glow-host");

        if (!isFormControl) {

            const glowLayer = document.createElement("span");

            glowLayer.className = "cursor-glow-layer";

            glowLayer.setAttribute("aria-hidden", "true");

            element.prepend(glowLayer);

        } else {

            element.classList.add("cursor-glow-control");

        }

        element.addEventListener("pointerenter", (event) => {

            if (event.pointerType === "touch") {
                return;
            }

            element.dataset.glowActive = "true";

        });

        element.addEventListener("pointermove", (event) => {

            if (event.pointerType === "touch") {
                return;
            }

            const rect = element.getBoundingClientRect();

            if (!rect.width || !rect.height) {
                return;
            }

            const x = (
                (event.clientX - rect.left) / rect.width
            ) * 100;

            const y = (
                (event.clientY - rect.top) / rect.height
            ) * 100;

            element.style.setProperty(
                "--cursor-glow-x",
                `${Math.max(0, Math.min(100, x))}%`
            );

            element.style.setProperty(
                "--cursor-glow-y",
                `${Math.max(0, Math.min(100, y))}%`
            );

        });

        element.addEventListener("pointerleave", () => {

            element.dataset.glowActive = "false";

            element.style.setProperty("--cursor-glow-x", "50%");
            element.style.setProperty("--cursor-glow-y", "50%");

        });

    });

})();
