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
