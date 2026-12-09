/* Логика стартовой заставки и главного меню Dragon Age II */
document.addEventListener("DOMContentLoaded", () => {
    const stage = document.getElementById("daStage");
    const overlay = document.getElementById("splashOverlay");
    if (!stage || !overlay) return;

    let opened = false;

    function openMenuStage() {
        if (opened) return;
        opened = true;
        stage.classList.add("cracking");
        stage.classList.add("opened");
        sessionStorage.setItem("da2_menu_entered", "1");
    }

    function preloadAndDecode(urls) {
        return Promise.all(
            urls.map((src) => {
                const img = new Image();
                img.src = src;
                return img.decode ? img.decode().catch(() => {}) : new Promise((r) => {
                    img.onload = r;
                    img.onerror = r;
                });
            })
        );
    }

    if (sessionStorage.getItem("da2_menu_entered") !== "1") {
        const assets = JSON.parse(overlay.dataset.assets || "[]");
        preloadAndDecode(assets).then(() => {
            requestAnimationFrame(() => {
                overlay.classList.add("ready");
            });
        });

        overlay.addEventListener("click", openMenuStage);
        window.addEventListener("keydown", openMenuStage, {once: true});
    }

        const switcher = document.getElementById("langSwitcher");
    const allDicts = switcher ? JSON.parse(switcher.dataset.dicts || "{}") : {};
    const langButtons = document.querySelectorAll("#langSwitcher [data-lang]");

    langButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            const targetLang = btn.dataset.lang || "ru";
            if (btn.classList.contains("active")) return;

            langButtons.forEach((pill) => {
                pill.classList.toggle("active", pill.dataset.lang === targetLang);
            });

            const dict = allDicts[targetLang] || {};
            document.documentElement.lang = targetLang;
            document.querySelectorAll("[data-i18n]").forEach((el) => {
                const key = el.dataset.i18n;
                if (key && dict[key]) {
                    el.textContent = dict[key];
                }
            });

            const curtain = document.getElementById("daPageCurtain");
            if (curtain && Object.keys(dict).length) {
                curtain.dataset.i18n = JSON.stringify(dict);
            }

            fetch(`/lang/${targetLang}?ajax=1`, {
                headers: {"Accept": "application/json"}
            }).catch(() => {});
        });
    });
});
