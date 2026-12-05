/* Логика страницы Профиля и Героев (/profile) */
document.addEventListener("DOMContentLoaded", () => {
    const stage = document.getElementById("profileStage");
    if (!stage) return;

    const CSRF_TOKEN = stage.dataset.csrf || "";
    let characters = JSON.parse(stage.dataset.characters || "[]");
    const CLASS_LABELS = {warrior: "Воин", mage: "Маг", rogue: "Разбойник"};
    let activeCharId = characters.length ? characters[0].id : null;

    // 1. Вкладки категорий характеристик
    document.querySelectorAll("#profileStatTabs .da-stat-tab").forEach((tabBtn) => {
        tabBtn.addEventListener("click", () => {
            const idx = tabBtn.dataset.tabIdx;
            document.querySelectorAll("#profileStatTabs .da-stat-tab").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".da-stat-tab-pane").forEach((p) => p.classList.remove("active"));
            tabBtn.classList.add("active");
            const pane = document.querySelector(`.da-stat-tab-pane[data-pane-idx="${idx}"]`);
            if (pane) pane.classList.add("active");
        });
    });

    // 2. Отображение имени выбранного .das файла
    const dasInput = document.getElementById("dasFileInput");
    const dasLabel = document.getElementById("dasFileNameLabel");
    if (dasInput && dasLabel) {
        dasInput.addEventListener("change", () => {
            dasLabel.textContent = dasInput.files.length ? dasInput.files[0].name : "Файл не выбран";
        });
    }

    // 3. Переключатель сцены видеофона с сохранением в localStorage
    const bgSelect = document.getElementById("bgSceneSelect");
    const bgVideo = document.getElementById("profileBgVideo");
    const videoBase = stage.dataset.videoBase || "/static/video/";

    function applyBgScene(sceneVal) {
        if (!bgVideo) return;
        if (!sceneVal || sceneVal === "none") {
            bgVideo.pause();
            bgVideo.style.opacity = "0";
            return;
        }
        bgVideo.style.opacity = "0.62";
        const targetSrc = videoBase + sceneVal;
        if (!bgVideo.currentSrc.endsWith(sceneVal)) {
            bgVideo.src = targetSrc;
            bgVideo.load();
        }
        bgVideo.play().catch(() => {
        });
    }

    if (bgSelect && bgVideo) {
        const savedScene = localStorage.getItem("da2_profile_bg_scene") || "ls_cave.mp4";
        bgSelect.value = savedScene;
        applyBgScene(savedScene);
        bgSelect.addEventListener("change", () => {
            localStorage.setItem("da2_profile_bg_scene", bgSelect.value);
            applyBgScene(bgSelect.value);
        });
    }

    function renderHeroList() {
        const box = document.getElementById("heroListContainer");
        if (!characters.length) {
            box.innerHTML = '<div class="text-da-muted small">Список героев пока пуст.</div>';
            document.getElementById("heroEditorEmpty").style.display = "";
            document.getElementById("heroEditorCard").style.display = "none";
            return;
        }
        box.innerHTML = characters.map((ch) => {
            const clsName = CLASS_LABELS[ch.class_key] || ch.class_key;
            const isAct = ch.id === activeCharId ? " active" : "";
            return `<div class="da-char-item${isAct}" data-char-id="${ch.id}">
                <div>
                    <strong class="text-gold">${ch.name}</strong>
                    <div class="small text-da-muted">${clsName} · Ур. ${ch.level}</div>
                </div>
                <span class="small text-da-muted">${(ch.learned_abilities || []).length} ум.</span>
            </div>`;
        }).join("");

        box.querySelectorAll("[data-char-id]").forEach((el) => {
            el.addEventListener("click", () => {
                activeCharId = Number(el.dataset.charId);
                renderHeroList();
                loadHeroIntoEditor();
            });
        });
    }

    function loadHeroIntoEditor() {
        const ch = characters.find((c) => c.id === activeCharId);
        if (!ch) return;
        const emblemEl = document.getElementById("heroClassEmblem");
        if (emblemEl) {
            emblemEl.textContent = {warrior: "В", mage: "М", rogue: "Р"}[ch.class_key] || "Г";
        }
        document.getElementById("heroEditorEmpty").style.display = "none";
        document.getElementById("heroEditorCard").style.display = "";

        document.getElementById("heroNameInput").value = ch.name || "";
        document.getElementById("heroClassSelect").value = ch.class_key || "mage";
        document.getElementById("heroLevelInput").value = ch.level || 1;
        document.getElementById("openInGearBtn").href = "/gear?char=" + ch.id;
        document.getElementById("heroMetaInfo").textContent =
            "Источник: " + (ch.source_save || "вручную") +
            " · Изучено умений: " + (ch.learned_abilities || []).length;

        const withEffectsToggle = document.getElementById("includeEffectsToggle");
        const withEffects = withEffectsToggle ? withEffectsToggle.checked : true;
        const attrs = ch.attributes || {};
        document.querySelectorAll("[data-stat-key]").forEach((inp) => {
            const k = inp.dataset.statKey;
            const entry = attrs[k];
            let val = 0;
            if (entry && typeof entry === "object") {
                const baseV = Number(entry.base ?? 0);
                const modV = Number(entry.modifier ?? 0);
                val = withEffects ? (baseV + modV) : baseV;
            } else {
                val = Number(entry ?? 0);
            }
            inp.value = Math.round(val * 100) / 100;
        });
    }

    async function createHero() {
        const resp = await fetch("/api/profile/characters", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN},
            body: JSON.stringify({name: "Новый Хоук", class_key: "mage", level: 1})
        });
        const data = await resp.json();
        if (resp.ok && data.character) {
            characters.unshift(data.character);
            activeCharId = data.character.id;
            renderHeroList();
            loadHeroIntoEditor();
        }
    }

    document.getElementById("newHeroBtn").addEventListener("click", createHero);
    document.getElementById("emptyCreateHeroBtn").addEventListener("click", createHero);

    const effectsToggle = document.getElementById("includeEffectsToggle");
    if (effectsToggle) {
        effectsToggle.addEventListener("change", loadHeroIntoEditor);
    }

    document.getElementById("saveHeroBtn").addEventListener("click", async () => {
        if (!activeCharId) return;
        const statsPayload = {};
        document.querySelectorAll("[data-stat-key]").forEach((inp) => {
            statsPayload[inp.dataset.statKey] = parseFloat(inp.value) || 0;
        });
        const resp = await fetch("/api/profile/characters/" + activeCharId, {
            method: "PUT",
            headers: {"Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN},
            body: JSON.stringify({
                name: document.getElementById("heroNameInput").value,
                class_key: document.getElementById("heroClassSelect").value,
                level: parseInt(document.getElementById("heroLevelInput").value, 10) || 1,
                stats: statsPayload
            })
        });
        const data = await resp.json();
        if (resp.ok && data.character) {
            const idx = characters.findIndex((c) => c.id === activeCharId);
            if (idx >= 0) characters[idx] = data.character;
            renderHeroList();
            const btn = document.getElementById("saveHeroBtn");
            btn.textContent = "Сохранено";
            setTimeout(() => {
                btn.textContent = "Сохранить";
            }, 1400);
        }
    });

    document.getElementById("deleteHeroBtn").addEventListener("click", async () => {
        if (!activeCharId) return;
        const resp = await fetch("/api/profile/characters/" + activeCharId, {
            method: "DELETE",
            headers: {"X-CSRFToken": CSRF_TOKEN}
        });
        if (resp.ok) {
            characters = characters.filter((c) => c.id !== activeCharId);
            activeCharId = characters.length ? characters[0].id : null;
            renderHeroList();
            if (activeCharId) loadHeroIntoEditor();
        }
    });

    document.getElementById("dasImportForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fileInp = document.getElementById("dasFileInput");
        const statusEl = document.getElementById("dasImportStatus");
        if (!fileInp.files.length) return;
        statusEl.textContent = "Чтение бинарного сохранения...";
        const fd = new FormData();
        fd.append("save_file", fileInp.files[0]);
        fd.append("include_companions", document.getElementById("dasIncludeCompanions").checked ? "1" : "0");

        const resp = await fetch("/api/profile/characters/import-das", {
            method: "POST",
            headers: {"X-CSRFToken": CSRF_TOKEN},
            body: fd
        });
        const data = await resp.json();
        if (!resp.ok) {
            statusEl.innerHTML = '<span class="text-danger">' + (data.error || "Ошибка импорта") + "</span>";
            return;
        }
        characters = [...(data.characters || []), ...characters];
        if (characters.length) activeCharId = characters[0].id;
        renderHeroList();
        loadHeroIntoEditor();
        statusEl.innerHTML = '<span class="text-gold">Импортировано героев: ' + (data.characters || []).length + "</span>";
        fileInp.value = "";
    });

    renderHeroList();
    if (activeCharId) loadHeroIntoEditor();
});
