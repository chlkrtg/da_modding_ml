/* Инициализация сессии заставки и кинематографичных переходов между страницами */
document.documentElement.classList.add("da-page-loading");

if (sessionStorage.getItem("da2_menu_entered") === "1") {
    document.documentElement.classList.add("da2-already-entered");
}

document.addEventListener("DOMContentLoaded", () => {
    const revealPage = () => {
        requestAnimationFrame(() => {
            document.documentElement.classList.remove("da-page-loading");
        });
    };

    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(revealPage);
    } else {
        window.addEventListener("load", revealPage, {once: true});
    }
    setTimeout(revealPage, 600);

    const curtain = document.getElementById("daPageCurtain");
    if (!curtain) return;

    const curtainTitle = document.getElementById("daCurtainTitle");
    const curtainStep = document.getElementById("daCurtainStep");

    document.addEventListener("click", (e) => {
        const link = e.target.closest("a[href]");
        if (!link || e.ctrlKey || e.metaKey) return;
        const href = link.getAttribute("href");
        if (
            !href || href.startsWith("#") || href.startsWith("http") ||
            href.startsWith("blob:") || href.startsWith("data:") ||
            link.hasAttribute("download") || link.dataset.noLoader === "1" ||
            link.target === "_blank"
        ) return;

        const labels = JSON.parse(curtain.dataset.i18n || "{}");
        const routeMessages = {
            "/gear": [
                labels.curtain_gear_s1 || "Индексация каталога предметов .uti...",
                labels.curtain_gear_s2 || "Загрузка формул скейлинга от уровня героя...",
                labels.curtain_gear_s3 || "Расчёт пассивных бонусов и рун..."
            ],
            "/profile": [
                labels.curtain_prof_s1 || "Чтение профилей героев и 59 характеристик...",
                labels.curtain_prof_s2 || "Проверка изученных умений и снаряжения...",
                labels.curtain_prof_s3 || "Сборка хроник Киркволла..."
            ]
        };

        e.preventDefault();
        curtain.classList.add("active");

        if (href.includes("/gear") || href.includes("/profile")) {
            const route = href.includes("/gear") ? "/gear" : "/profile";
            const steps = routeMessages[route];
            if (curtainTitle) {
                curtainTitle.textContent = route === "/gear"
                    ? (labels.curtain_gear || "Оружейная Киркволла...")
                    : (labels.curtain_profile || "Хроники героев...");
            }
            if (curtainStep) {
                curtainStep.textContent = steps[0];
                setTimeout(() => {
                    curtainStep.textContent = steps[1];
                }, 600);
                setTimeout(() => {
                    curtainStep.textContent = steps[2];
                }, 1500);
            }
        } else {
            if (curtainTitle) curtainTitle.textContent = labels.curtain_opening || "Открытие хроник...";
            if (curtainStep) curtainStep.textContent = "";
        }

        setTimeout(() => {
            window.location.href = href;
        }, 280);
    });

    window.addEventListener("pageshow", () => {
        curtain.classList.remove("active");
        document.documentElement.classList.remove("da-page-loading");
    });
});

window.daShowBusy = function (titleText, stepText) {
    const curtain = document.getElementById("daPageCurtain");
    const titleEl = document.getElementById("daCurtainTitle");
    const stepEl = document.getElementById("daCurtainStep");
    if (!curtain) return;
    if (titleEl && titleText) titleEl.textContent = titleText;
    if (stepEl) stepEl.textContent = stepText || "";
    curtain.classList.add("active");
};

window.daHideBusy = function () {
    const curtain = document.getElementById("daPageCurtain");
    if (!curtain) return;
    curtain.classList.remove("active");
};

document.addEventListener("DOMContentLoaded", () => {
    const revokeForm = document.getElementById("revokeConsentForm");
    const modal = document.getElementById("daPrivacyConfirmModal");
    if (!revokeForm || !modal) return;

    const cancelTop = document.getElementById("daPrivCancelTopBtn");
    const cancelBtn = document.getElementById("daPrivCancelBtn");
    const confirmBtn = document.getElementById("daPrivConfirmBtn");
    let confirmed = false;

    const closeModal = () => {
        modal.style.display = "none";
    };

    revokeForm.addEventListener("submit", (e) => {
        if (confirmed) return;
        e.preventDefault();
        modal.style.display = "flex";
    });

    if (cancelTop) cancelTop.addEventListener("click", closeModal);
    if (cancelBtn) cancelBtn.addEventListener("click", closeModal);
    modal.addEventListener("click", (e) => {
        if (e.target === modal) closeModal();
    });

    if (confirmBtn) {
        confirmBtn.addEventListener("click", () => {
            confirmed = true;
            closeModal();
            const msg = revokeForm.dataset.busyTitle || "";
            if (typeof window.daShowBusy === "function") {
                window.daShowBusy(msg);
            }
            revokeForm.submit();
        });
    }
});

document.addEventListener("DOMContentLoaded", () => {
    const banner = document.getElementById("daCookieBanner");
    if (!banner) return;

    const STORAGE_KEY = "da2_cookie_consent";
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (!saved) {
        banner.hidden = false;
    }

    const acceptBtn = document.getElementById("daCookieAcceptBtn");
    const declineBtn = document.getElementById("daCookieDeclineBtn");

    const saveChoice = (value) => {
        window.localStorage.setItem(STORAGE_KEY, value);
        if (value === "accepted") {
            document.cookie = "da2_cookie_consent=accepted; path=/; max-age=31536000; SameSite=Lax";
        } else {
            document.cookie = "da2_cookie_consent=; path=/; max-age=0; SameSite=Lax";
        }
        banner.hidden = true;
    };

    if (acceptBtn) acceptBtn.addEventListener("click", () => saveChoice("accepted"));
    if (declineBtn) declineBtn.addEventListener("click", () => saveChoice("declined"));
});

function closeAllGothicSelects(exceptEl = null) {
    document.querySelectorAll("select.da-gothic-select[size]").forEach((s) => {
        if (s !== exceptEl) {
            s.removeAttribute("size");
        }
    });
}

document.addEventListener("focusin", (e) => {
    const sel = e.target;
    if (sel && sel.matches && sel.matches("select.da-gothic-select") && sel.options.length > 7) {
        closeAllGothicSelects(sel);
        if (!sel.parentElement || !sel.parentElement.classList.contains("da-select-anchor")) {
            const wrap = document.createElement("span");
            wrap.className = "da-select-anchor";
            wrap.style.width = `${sel.offsetWidth}px`;
            wrap.style.minHeight = `${sel.offsetHeight}px`;
            sel.parentNode.insertBefore(wrap, sel);
            wrap.appendChild(sel);
        }
        sel.size = 7;
    }
});

document.addEventListener("focusout", (e) => {
    const sel = e.target;
    if (sel && sel.matches && sel.matches("select.da-gothic-select") && sel.hasAttribute("size")) {
        delete sel.dataset.wasOpen;
        sel.removeAttribute("size");
    }
});

document.addEventListener("change", (e) => {
    const sel = e.target;
    if (sel && sel.matches && sel.matches("select.da-gothic-select") && sel.hasAttribute("size")) {
        sel.removeAttribute("size");
        sel.blur();
    }
});

document.addEventListener("click", (e) => {
    const target = e.target;
    const sel = target && target.tagName === "OPTION" ? target.parentElement : target;
    if (sel && sel.matches && sel.matches("select.da-gothic-select") && sel.hasAttribute("size")) {
        if (target.tagName === "OPTION" || sel.dataset.wasOpen === "1") {
            delete sel.dataset.wasOpen;
            sel.removeAttribute("size");
            sel.blur();
        } else {
            sel.dataset.wasOpen = "1";
        }
    } else {
        closeAllGothicSelects();
    }
});
