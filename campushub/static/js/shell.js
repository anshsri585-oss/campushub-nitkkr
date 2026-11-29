/* Shared UI Shell Scripts for CampusHub */
(function () {
    const menuButton = document.getElementById("menuButton");
    const menuDrawer = document.getElementById("menuDrawer");
    const menuOverlay = document.getElementById("menuOverlay");
    const drawerNoticesToggle = document.getElementById("drawerNoticesToggle");
    const drawerNoticesSubmenu = document.getElementById("drawerNoticesSubmenu");

    function openDrawer() {
        if (!menuDrawer || !menuOverlay || !menuButton) return;
        menuDrawer.classList.add("is-open");
        menuOverlay.classList.add("is-open");
        menuDrawer.setAttribute("aria-hidden", "false");
        menuButton.setAttribute("aria-expanded", "true");
        menuButton.setAttribute("aria-label", "Close navigation menu");
        document.body.classList.add("menu-open");
    }

    function closeDrawer() {
        if (!menuDrawer || !menuOverlay || !menuButton) return;
        menuDrawer.classList.remove("is-open");
        menuOverlay.classList.remove("is-open");
        menuDrawer.setAttribute("aria-hidden", "true");
        menuButton.setAttribute("aria-expanded", "false");
        menuButton.setAttribute("aria-label", "Open navigation menu");
        document.body.classList.remove("menu-open");
    }

    if (menuButton) {
        menuButton.addEventListener("click", function () {
            const isOpen = menuButton.getAttribute("aria-expanded") === "true";
            if (isOpen) closeDrawer();
            else openDrawer();
        });
    }

    if (menuOverlay) {
        menuOverlay.addEventListener("click", closeDrawer);
    }

    if (drawerNoticesToggle && drawerNoticesSubmenu) {
        drawerNoticesToggle.addEventListener("click", function () {
            const isExpanded = drawerNoticesToggle.getAttribute("aria-expanded") === "true";
            drawerNoticesToggle.setAttribute("aria-expanded", String(!isExpanded));
            drawerNoticesSubmenu.classList.toggle("is-expanded", !isExpanded);
        });
    }

    // Top Notifications dropdown (click/tap support in addition to hover)
    const topNoticesToggle = document.getElementById("topNoticesToggle");
    const topNoticesNav = document.querySelector(".nav-dropdown");
    if (topNoticesToggle && topNoticesNav) {
        topNoticesToggle.addEventListener("click", function (event) {
            event.stopPropagation();
            const isOpen = topNoticesNav.classList.toggle("is-open");
            topNoticesToggle.setAttribute("aria-expanded", String(isOpen));
        });
    }

    // Profile dropdown
    const profileButton = document.getElementById("profileButton");
    const profileDropdown = document.getElementById("profileDropdown");
    if (profileButton && profileDropdown) {
        profileButton.addEventListener("click", function (event) {
            event.stopPropagation();
            profileDropdown.classList.toggle("show");
            if (notifDialog) {
                notifDialog.hidden = true;
                if (notifBellBtn) notifBellBtn.setAttribute("aria-expanded", "false");
            }
        });
    }

    // Header Notification Bell Dialog
    const notifBellBtn = document.getElementById("notifBellBtn");
    const notifDialog = document.getElementById("notifDialog");
    const notifDialogClose = document.getElementById("notifDialogClose");
    const notifClearBtn = document.getElementById("notifClearBtn");

    function closeNotifDialog() {
        if (!notifDialog) return;
        notifDialog.hidden = true;
        if (notifBellBtn) notifBellBtn.setAttribute("aria-expanded", "false");
    }

    if (notifBellBtn && notifDialog) {
        notifBellBtn.addEventListener("click", function (event) {
            event.stopPropagation();
            const willOpen = notifDialog.hidden;
            notifDialog.hidden = !willOpen;
            notifBellBtn.setAttribute("aria-expanded", String(willOpen));
            if (willOpen && profileDropdown) profileDropdown.classList.remove("show");
        });
    }
    if (notifDialogClose) {
        notifDialogClose.addEventListener("click", closeNotifDialog);
    }
    if (notifClearBtn && notifDialog) {
        notifClearBtn.addEventListener("click", function (event) {
            event.stopPropagation();
            const items = notifDialog.querySelectorAll("[data-uid]");
            const uids = Array.from(items).map(el => el.getAttribute("data-uid")).filter(Boolean);

            const listEl = document.getElementById("notifDialogList");
            if (listEl) {
                const empty = document.createElement("div");
                empty.className = "notif-dialog-empty";
                empty.textContent = "All caught up for today! New updates will appear here automatically.";
                listEl.replaceWith(empty);
            }
            notifClearBtn.style.display = "none";
            if (notifBellBtn) {
                const badge = notifBellBtn.querySelector(".bell-badge");
                if (badge) badge.remove();
            }

            fetch("/notifications/header/clear", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ uids: uids }),
            }).catch(function () {});
        });
    }

    document.addEventListener("click", function (event) {
        if (topNoticesNav && !topNoticesNav.contains(event.target)) {
            topNoticesNav.classList.remove("is-open");
            if (topNoticesToggle) topNoticesToggle.setAttribute("aria-expanded", "false");
        }
        if (profileDropdown && profileButton && !profileButton.contains(event.target) && !profileDropdown.contains(event.target)) {
            profileDropdown.classList.remove("show");
        }
        if (notifDialog && notifBellBtn && !notifBellBtn.contains(event.target) && !notifDialog.contains(event.target)) {
            closeNotifDialog();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeDrawer();
            closeNotifDialog();
            if (profileDropdown) profileDropdown.classList.remove("show");
            if (topNoticesNav) topNoticesNav.classList.remove("is-open");
        }
    });

    // Reusable password visibility toggle
    window.togglePasswordField = function (inputId, button) {
        const input = document.getElementById(inputId);
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        button.setAttribute("aria-label", showing ? "Show password" : "Hide password");
        button.title = showing ? "Show password" : "Hide password";
        button.innerHTML = showing
            ? '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 10.6a2 2 0 0 0 2.8 2.8"/><path d="M9.9 5.2A10.5 10.5 0 0 1 12 5c6.4 0 10 7 10 7a15.5 15.5 0 0 1-3 3.8"/><path d="M6.6 6.6C3.7 8.4 2 12 2 12s3.6 7 10 7a10 10 0 0 0 4-.8"/></svg>'
            : '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/></svg>';
    };
})();
