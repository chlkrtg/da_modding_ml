const viewport = document.getElementById("schoolsViewport");
const csrfToken = (viewport && viewport.dataset.csrf) || "";
const CHAT_URL = (viewport && viewport.dataset.chatUrl) || "/chat";

function openGothicDialog({title, message, fields = [], okText = "Подтвердить", danger = false}) {
    return new Promise((resolve) => {
        const modal = document.getElementById("daGothicModal");
        const titleEl = document.getElementById("daModalTitle");
        const msgEl = document.getElementById("daModalMessage");
        const inputsEl = document.getElementById("daModalInputs");
        const okBtn = document.getElementById("daModalOkBtn");
        const cancelBtn = document.getElementById("daModalCancelBtn");
        const closeBtn = document.getElementById("daModalCloseBtn");

        titleEl.textContent = title || "Архивариус Киркволла";
        msgEl.textContent = message || "";
        okBtn.textContent = okText;
        okBtn.style.color = danger ? "#f28b82" : "";

        inputsEl.innerHTML = "";
        const inputRefs = {};
        if (fields.length > 0) {
            inputsEl.style.display = "flex";
            fields.forEach((f) => {
                const wrap = document.createElement("div");
                const lbl = document.createElement("label");
                lbl.className = "da-gothic-label";
                lbl.textContent = f.label;
                const inp = document.createElement("input");
                inp.type = "text";
                inp.className = "da-gothic-input";
                inp.value = f.defaultValue || "";
                inp.placeholder = f.placeholder || "";
                wrap.appendChild(lbl);
                wrap.appendChild(inp);
                inputsEl.appendChild(wrap);
                inputRefs[f.name] = inp;
            });
        } else {
            inputsEl.style.display = "none";
        }

        modal.style.display = "flex";
        const firstInput = Object.values(inputRefs);
        if (firstInput) setTimeout(() => firstInput.focus(), 20);

        const cleanup = (result) => {
            modal.style.display = "none";
            okBtn.onclick = null;
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
            resolve(result);
        };

        okBtn.onclick = () => {
            if (fields.length === 0) {
                cleanup(true);
            } else {
                const values = {};
                Object.entries(inputRefs).forEach(([k, inp]) => {
                    values[k] = inp.value.trim();
                });
                cleanup(values);
            }
        };
        cancelBtn.onclick = () => cleanup(null);
        closeBtn.onclick = () => cleanup(null);
    });
}

const treeStage = document.querySelector(".da-tree-stage");
const schoolsGrid = document.getElementById("schoolsGrid");
const resetZoomBtn = document.getElementById("resetZoomBtn");
const inspectorContent = document.getElementById("nodeInspectorContent");
const balanceResultBox = document.getElementById("balanceResultBox");
const treeInspector = document.getElementById("treeInspector");
const inspectorHeaderTitle = document.getElementById("inspectorHeaderTitle");
const dragNodesToggle = document.getElementById("dragNodesToggle");
let selectedAbilityData = null;
const inspectorToolbar = document.getElementById("inspectorToolbar");
const topEditBtn = document.getElementById("topEditBtn");
const topDeleteBtn = document.getElementById("topDeleteBtn");
const topBalanceBtn = document.getElementById("topBalanceBtn");
const inspDragToggle = document.getElementById("inspDragToggle");

if (inspDragToggle && dragNodesToggle) {
    inspDragToggle.addEventListener("change", () => {
        dragNodesToggle.checked = inspDragToggle.checked;
    });
    dragNodesToggle.addEventListener("change", () => {
        inspDragToggle.checked = dragNodesToggle.checked;
    });
}
if (topEditBtn) {
    topEditBtn.addEventListener("click", () => {
        if (selectedAbilityData) openAbilityEditor(selectedAbilityData);
    });
}
if (topDeleteBtn) {
    topDeleteBtn.addEventListener("click", async () => {
        if (!selectedAbilityData) return;
        const ok = await openGothicDialog({
            title: "Удаление способности",
            message: "Удалить «" + selectedAbilityData.name + "» в модуле " + ACTIVE_MODULE_UID + "?",
            okText: "Удалить",
            danger: true
        });
        if (!ok) return;

        const url = "/api/tree/ability/" + selectedAbilityData.id + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID);
        const resp = await fetch(url, {method: "DELETE", headers: {"X-CSRFToken": csrfToken}});
        if (resp.ok) window.location.reload();
    });
}
if (topBalanceBtn) {
    topBalanceBtn.addEventListener("click", async () => {
        if (!selectedAbilityData) return;
        const upCheck = document.getElementById("withUpgradesCheck");
        const baseStats = buildBaseStats(selectedAbilityData);
        const upStats = selectedAbilityData.upgraded_stats || {};
        const activeStats = (upCheck && upCheck.checked) ? upStats : baseStats;
        const statsSummary = Object.entries(activeStats).map(([k, v]) => k + " " + v).join(", ");

        balanceResultBox.innerHTML = '<span class="text-da-muted">Запрос к локальной модели...</span>';
        const resp = await fetch(CHAT_URL, {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({message: selectedAbilityData.label + ": " + statsSummary})
        });
        const res = await resp.json();
        if (!resp.ok) {
            balanceResultBox.innerHTML = '<span class="text-danger">' + (res.error || "Ошибка оценки") + '</span>';
            return;
        }
        const p = res.prediction;
        balanceResultBox.innerHTML =
            '<div class="text-gold text-uppercase fw-bold mb-1">Вердикт локальной модели:</div>' +
            '<div>Баланс: <span class="text-gold text-uppercase fw-bold">' + p.balance_verdict + '</span></div>' +
            '<div>Соответствие лору: <strong>' + (p.lore_score * 100).toFixed(1) + '%</strong></div>';
    });
}

const ACTIVE_CLASS_KEY = viewport.dataset.classKey || "mage";
const ACTIVE_MODULE_UID = viewport.dataset.moduleUid || "campaign";
const NODES_BY_ID = JSON.parse(viewport.dataset.nodes || "{}");

// Инициализация позиций узлов
document.querySelectorAll(".da-node").forEach((el) => {
    el.style.left = el.dataset.left + "%";
    el.style.top = el.dataset.top + "%";
    const img = el.querySelector("img");
    if (img) {
        img.addEventListener("error", () => {
            if (img.src !== img.dataset.fallback) img.src = img.dataset.fallback;
        });
    }
});

// Элементы управления модулем
const moduleSelect = document.getElementById("moduleSelect");
const manifestDrawer = document.getElementById("manifestDrawer");
const toggleManifestDrawerBtn = document.getElementById("toggleManifestDrawerBtn");
const closeManifestDrawerBtn = document.getElementById("closeManifestDrawerBtn");
const newModuleBtn = document.getElementById("newModuleBtn");
const saveModuleBtn = document.getElementById("saveModuleBtn");
const manifestStatusMsg = document.getElementById("manifestStatusMsg");
const downloadManifestBtn = document.getElementById("downloadManifestBtn");
const deleteModuleBtn = document.getElementById("deleteModuleBtn");
const addSchoolBtn = document.getElementById("addSchoolBtn");
let manifestMode = "edit";
const manifestHeaderTitle = manifestDrawer ? manifestDrawer.querySelector("span") : null;
const resetCampaignBtn = document.getElementById("resetCampaignBtn");

if (resetCampaignBtn) {
    resetCampaignBtn.addEventListener("click", async () => {
        const ok = await openGothicDialog({
            title: "Восстановление кампании",
            message: "Сбросить все локальные изменения способностей в основной кампании (campaign) до исходных значений игры?",
            okText: "Восстановить",
            danger: true
        });
        if (!ok) return;

        const resp = await fetch("/api/modules/campaign/reset", {
            method: "POST",
            headers: {"X-CSRFToken": csrfToken}
        });
        if (resp.ok) window.location.reload();
    });
}

function closeManifestDrawer() {
    if (manifestDrawer) manifestDrawer.style.display = "none";
}

if (toggleManifestDrawerBtn && manifestDrawer) {
    toggleManifestDrawerBtn.addEventListener("click", () => {
        if (manifestDrawer.style.display === "block" && manifestMode === "edit") {
            manifestDrawer.style.display = "none";
            return;
        }
        manifestMode = "edit";
        if (manifestHeaderTitle) manifestHeaderTitle.textContent = "Паспорт модуля (manifest.xml)";
        saveModuleBtn.textContent = "Сохранить изменения";

        document.getElementById("modUidInput").value = manifestDrawer.dataset.origUid || "";
        document.getElementById("modTitleInput").value = manifestDrawer.dataset.origTitle || "";
        document.getElementById("modDescInput").value = manifestDrawer.dataset.origDesc || "";
        document.getElementById("modVersionInput").value = manifestDrawer.dataset.origVersion || "1.0";
        document.getElementById("modImageInput").value = manifestDrawer.dataset.origImage || "";
        document.getElementById("modDateInput").value = manifestDrawer.dataset.origDate || "";

        manifestStatusMsg.innerHTML = "";
        manifestDrawer.style.display = "block";
    });
}
if (closeManifestDrawerBtn) {
    closeManifestDrawerBtn.addEventListener("click", closeManifestDrawer);
}
if (newModuleBtn && manifestDrawer) {
    newModuleBtn.addEventListener("click", () => {
        if (manifestDrawer.style.display === "block" && manifestMode === "create") {
            manifestDrawer.style.display = "none";
            return;
        }
        manifestMode = "create";
        if (manifestHeaderTitle) manifestHeaderTitle.textContent = "Создание нового модуля";
        saveModuleBtn.textContent = "Создать модуль";
        document.getElementById("modUidInput").value = "";
        document.getElementById("modTitleInput").value = "";
        document.getElementById("modDescInput").value = "";
        document.getElementById("modVersionInput").value = "1.0";
        document.getElementById("modImageInput").value = "";
        document.getElementById("modDateInput").value = "";
        manifestStatusMsg.innerHTML = '<span style="color:#8ecae6;">Укажите уникальный UID и название нового модуля.</span>';
        manifestDrawer.style.display = "block";
    });
}
if (moduleSelect) {
    moduleSelect.addEventListener("change", () => {
        const url = new URL(window.location.href);
        url.searchParams.set("module", moduleSelect.value);
        window.location.href = url.toString();
    });
}
if (downloadManifestBtn) {
    downloadManifestBtn.addEventListener("click", async () => {
        const resp = await fetch(downloadManifestBtn.dataset.url);
        if (!resp.ok) return;
        const blob = await resp.blob();
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = "manifest.xml";
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(link.href);
    });
}
if (deleteModuleBtn) {
    deleteModuleBtn.addEventListener("click", async () => {
        const uid = deleteModuleBtn.dataset.uid;
        if (!uid) return;
        const ok = await openGothicDialog({
            title: "Удаление модуля",
            message: "Удалить модуль «" + uid + "» и все созданные в нём способности?",
            okText: "Удалить",
            danger: true
        });
        if (!ok) return;

        const resp = await fetch("/api/modules/" + encodeURIComponent(uid), {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken}
        });
        if (resp.ok) {
            const url = new URL(window.location.href);
            url.searchParams.set("module", "campaign");
            window.location.href = url.toString();
        }
    });
}
if (saveModuleBtn) {
    saveModuleBtn.addEventListener("click", async () => {
        const payload = {
            mode: manifestMode,
            original_uid: ACTIVE_MODULE_UID,
            uid: document.getElementById("modUidInput").value.trim(),
            title: document.getElementById("modTitleInput").value.trim(),
            description: document.getElementById("modDescInput").value.trim(),
            version: document.getElementById("modVersionInput").value.trim() || "1.0",
            image: document.getElementById("modImageInput").value.trim(),
            release_date: document.getElementById("modDateInput").value.trim()
        };
        manifestStatusMsg.innerHTML = '<span class="text-da-muted">Сохранение модуля...</span>';
        const resp = await fetch("/api/modules", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify(payload)
        });
        const data = await resp.json();
        if (!resp.ok) {
            manifestStatusMsg.innerHTML = '<span class="text-danger">' + (data.error || "Ошибка сохранения") + '</span>';
            return;
        }
        const url = new URL(window.location.href);
        url.searchParams.set("module", data.module.uid);
        window.location.href = url.toString();
    });
}

if (addSchoolBtn) {
    addSchoolBtn.addEventListener("click", async () => {
        const form = await openGothicDialog({
            title: "Новое древо специализации",
            message: "Укажите название новой ветки и её системный код в стиле DA2:",
            fields: [
                {
                    name: "title",
                    label: "Название специализации",
                    defaultValue: "Узурпатор",
                    placeholder: "Узурпатор"
                },
                {name: "code", label: "Системный код (латиницей)", defaultValue: "USURPER", placeholder: "USURPER"}
            ],
            okText: "Создать ветку"
        });
        if (!form || !form.title) return;
        const title = form.title;
        const code = form.code || "CUSTOM_SPEC";

        const resp = await fetch("/api/tree/school", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({
                module_uid: ACTIVE_MODULE_UID,
                class_key: ACTIVE_CLASS_KEY,
                title: title,
                code: code
            })
        });
        if (resp.ok) window.location.reload();
    });
}

document.querySelectorAll(".add-ability-to-school-btn").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const form = await openGothicDialog({
            title: "Новая способность",
            message: "Введите название способности для добавления в выбранную школу:",
            fields: [
                {
                    name: "name",
                    label: "Название способности",
                    defaultValue: "Новая способность",
                    placeholder: "Удар титана"
                }
            ],
            okText: "Создать"
        });
        if (!form || !form.name) return;
        const name = form.name;

        const resp = await fetch("/api/tree/ability", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({
                module_uid: ACTIVE_MODULE_UID,
                class_key: ACTIVE_CLASS_KEY,
                school_prefix: btn.dataset.school,
                name: name,
                x: 200,
                y: 240,
                req_1: parseInt(btn.dataset.rootId || "0", 10)
            })
        });
        if (resp.ok) window.location.reload();
    });
});

// Камера и зум
let scale = 0.68;
let panX = 20;
let panY = 10;
let isDragging = false;
let hasDragged = false;
let isLocked = false;
let startX = 0;
let startY = 0;

function applyTransform(animated) {
    schoolsGrid.style.transition = animated
        ? "transform 0.42s cubic-bezier(0.22, 1, 0.36, 1)"
        : "";
    schoolsGrid.style.transform = "translate3d(" + panX + "px, " + panY + "px, 0) scale(" + scale + ")";
    if (treeStage) {
        const bgX = 50 - panX * 0.015;
        const bgY = 50 - panY * 0.015;
        treeStage.style.backgroundPosition = bgX + "% bottom, " + bgX + "% " + bgY + "%";
    }
}

function resetCamera(animated) {
    isLocked = false;
    isDragging = false;
    viewport.classList.remove("locked", "dragging");
    schoolsGrid.classList.remove("locked-mode");
    document.querySelectorAll(".da-school-card").forEach((c) => c.classList.remove("focused"));
    resetZoomBtn.textContent = "Сбросить вид";

    const rightWrap = document.getElementById("rightModuleWrapper");
    if (rightWrap) rightWrap.style.display = "flex";
    const modBar = document.getElementById("moduleToolbarPanel");
    if (modBar) modBar.style.display = "flex";

    const inspCol = document.getElementById("inspectorColumn");
    if (inspCol) inspCol.style.display = "none";
    if (treeInspector) treeInspector.classList.add("is-hidden");
    if (inspectorToolbar) inspectorToolbar.style.display = "none";


    const vpW = viewport.clientWidth;
    const gridW = schoolsGrid.offsetWidth || 1520;
    scale = Math.min(0.85, Math.max(0.52, (vpW - 40) / gridW));
    panX = Math.max(10, (vpW - gridW * scale) / 2);
    panY = 10;
    applyTransform(Boolean(animated));
}

function focusOnSchool(card) {
    closeManifestDrawer();
    isLocked = true;
    isDragging = false;
    viewport.classList.add("locked");
    viewport.classList.remove("dragging");
    schoolsGrid.classList.add("locked-mode");
    document.querySelectorAll(".da-school-card").forEach((c) => c.classList.remove("focused"));
    card.classList.add("focused");
    resetZoomBtn.textContent = "← Назад";

    const inspCol = document.getElementById("inspectorColumn");
    if (inspCol) inspCol.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");

    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = "Инспектор умения";
    if (inspectorToolbar) inspectorToolbar.style.display = "none";

    balanceResultBox.innerHTML = "";
    inspectorContent.innerHTML =
        '<div class="text-da-muted small">' +
        'Нажмите на любой узел способности в выбранной ветке, чтобы изучить его характеристики или открыть редактор.' +
        '</div>';

    closeManifestDrawer();
    const rightWrap = document.getElementById("rightModuleWrapper");
    if (rightWrap) rightWrap.style.display = "none";

    const vpW = viewport.clientWidth;
    const vpH = viewport.clientHeight;
    const cardW = card.offsetWidth || 460;
    const cardH = card.offsetHeight || 450;

    const targetScale = Math.min(1.45, Math.max(1.05, (vpH * 0.82) / cardH));
    scale = targetScale;
    panX = vpW * 0.30 - (card.offsetLeft + cardW / 2) * targetScale;
    panY = vpH / 2 - (card.offsetTop + cardH / 2) * targetScale;
    applyTransform(true);
}

resetCamera(false);
window.addEventListener("resize", () => {
    if (!isLocked) resetCamera(false);
});
resetZoomBtn.addEventListener("click", () => resetCamera(true));
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
        closeManifestDrawer();
        resetCamera(true);
    }
});
viewport.addEventListener("mousedown", (e) => {
    if (isLocked || e.button !== 0) return;
    isDragging = true;
    hasDragged = false;
    startX = e.clientX - panX;
    startY = e.clientY - panY;
    viewport.classList.add("dragging");
});
window.addEventListener("mousemove", (e) => {
    if (isLocked || !isDragging) return;
    const dx = (e.clientX - startX) - panX;
    const dy = (e.clientY - startY) - panY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) hasDragged = true;
    panX = e.clientX - startX;
    panY = e.clientY - startY;
    applyTransform(false);
});
window.addEventListener("mouseup", () => {
    isDragging = false;
    viewport.classList.remove("dragging");
});
viewport.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (isLocked) return;
    const rect = viewport.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;
    const zoomFactor = e.deltaY < 0 ? 1.12 : 0.89;
    const nextScale = Math.min(1.6, Math.max(0.45, scale * zoomFactor));
    panX = mouseX - (mouseX - panX) * (nextScale / scale);
    panY = mouseY - (mouseY - panY) * (nextScale / scale);
    scale = nextScale;
    applyTransform(false);
}, {passive: false});
document.querySelectorAll(".da-school-card").forEach((card) => {
    card.addEventListener("click", () => {
        if (hasDragged || isLocked) return;
        focusOnSchool(card);
    });
});

// Логика инспектора и редактора
const STAT_LABELS = {
    cost: "Стоимость",
    cooldown: "Перезарядка",
    float_1: "Урон (float_1)",
    float_2: "Сила (float_2)",
    float_3: "Длительность (float_3)",
    float_4: "Интервал (float_4)",
    float_5: "Модификатор (float_5)",
    float_6: "Параметр float_6",
    float_7: "Параметр float_7",
    float_8: "Параметр float_8",
    float_9: "Параметр float_9",
    float_10: "Параметр float_10",
    float_11: "Параметр float_11",
    float_12: "Параметр float_12",
    int_1: "Параметр int_1",
    int_2: "Параметр int_2",
    int_3: "Параметр int_3"
};
for (let idx = 1; idx <= 12; idx++) {
    STAT_LABELS["passive_" + idx] = "Пассивный эффект passive_" + idx;
}
const STAT_ORDER = Object.keys(STAT_LABELS);

function formatStatValue(key, val) {
    if (key === "cooldown") return val + " с";
    if (key === "float_1" || key === "float_2") return val + "x";
    return String(val);
}

function buildBaseStats(d) {
    if (d.base_stats && Object.keys(d.base_stats).length > 0) return d.base_stats;
    const fallback = {};
    STAT_ORDER.forEach((k) => {
        if (d[k] !== undefined && Number(d[k]) !== 0) fallback[k] = d[k];
    });
    return fallback;
}

function renderStatsHtml(currentStats, baseStats, isUpgradedMode) {
    const entries = STAT_ORDER
        .filter((k) => currentStats[k] !== undefined && Number(currentStats[k]) !== 0)
        .map((k) => [k, currentStats[k]]);

    if (!entries.length) return "";
    return '<div class="da-insp-stats-grid">' +
        entries.map(([k, v]) => {
            const changed = isUpgradedMode && (baseStats[k] === undefined || Number(baseStats[k]) !== Number(v));
            const label = STAT_LABELS[k] || k;
            return '<div class="da-stat-cell">' +
                '<span class="da-stat-label" style="font-size: 1.05rem;">' + label + '</span>' +
                '<span class="da-stat-val' + (changed ? ' upgraded-highlight' : '') + '">' + formatStatValue(k, v) + '</span>' +
                '</div>';
        }).join("") +
        '</div>';
}

function renderDescriptionHtml(rawDesc) {
    if (!rawDesc) return "";
    let html = String(rawDesc)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");

    html = html.replace(
        /\[\[ICON:(ico_[a-z0-9_]+)\]\]/gi,
        '<img src="/static/img/$1.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">'
    );

    const wordIcons = [
        {re: /(^|[\s(])(ОШЕЛОМЛ[ЕЁ]Н+[А-ЯЁ]*)/g, icon: "ico_stagger"},
        {re: /(^|[\s(])(ХРУПК[А-ЯЁ]*)/g, icon: "ico_brittle"},
        {re: /(^|[\s(])(ДЕЗОРИЕНТИРОВАН+[А-ЯЁ]*)/g, icon: "ico_disorient"}
    ];
    wordIcons.forEach(({re, icon}) => {
        html = html.replace(
            re,
            '$1<img src="/static/img/' + icon + '.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt=""><strong>$2</strong>'
        );
    });
    return html;
}

function escAttr(val) {
    return String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/"/g, "&quot;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

function setNodePosition(nodeEl, x, y) {
    if (!nodeEl) return;
    nodeEl.style.left = ((x + 60) / 520 * 100).toFixed(2) + "%";
    nodeEl.style.top = (y / 600 * 100).toFixed(2) + "%";
}

function openAbilityInspector(data) {
    selectedAbilityData = data;
    if (inspectorToolbar) inspectorToolbar.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");
    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = "Инспектор умения";
    balanceResultBox.innerHTML = "";

    const baseStats = buildBaseStats(data);
    const upStats = data.upgraded_stats || {};

    const reqItems = [];
    if (data.prereq_level > 0) {
        reqItems.push('<span class="da-req-pill">Уровень: <strong>' + data.prereq_level + '</strong></span>');
    }
    if (data.prereq_investment > 0) {
        reqItems.push('<span class="da-req-pill">Вложено очков: <strong>' + data.prereq_investment + '</strong></span>');
    }

    const hasUpgrades = Boolean(data.has_upgrades || (upStats && Object.keys(upStats).length > 0));
    const upgradeToggleHtml = hasUpgrades
        ? '<label class="da-upgrade-toggle">' +
        '<input type="checkbox" id="withUpgradesCheck">' +
        '<span>С учётом улучшений</span>' +
        '</label>'
        : "";

    const metaRowHtml = (reqItems.length || upgradeToggleHtml)
        ? '<div class="da-insp-reqs">' +
        (reqItems.length ? '<div class="da-insp-req-pills">' + reqItems.join("") + '</div>' : '<div></div>') +
        upgradeToggleHtml +
        '</div>'
        : "";

    const descHtml = data.description
        ? '<div id="abilityDescBox" class="da-insp-desc">' + renderDescriptionHtml(data.description) + '</div>'
        : "";

    inspectorContent.innerHTML =
        '<div class="da-insp-header">' +
        '<div class="da-insp-icon-wrap shape-' + data.shape + '">' +
        '<img src="/static/img/' + data.icon + '.png" onerror="this.src=\'/static/img/ico_attack.png\'" alt="">' +
        '</div>' +
        '<div>' +
        '<div class="da-insp-title">' + escAttr(data.name) + '</div>' +
        '<div class="da-insp-code">' + escAttr(data.label) + ' · ID ' + data.id + '</div>' +
        '</div>' +
        '</div>' +
        metaRowHtml +
        descHtml +
        '<div id="inspStatsContainer">' + renderStatsHtml(baseStats, baseStats, false) + '</div>' +
        '<div class="d-flex gap-2 mt-2">' +
        '</div>';

    const upCheck = document.getElementById("withUpgradesCheck");
    if (upCheck) {
        upCheck.addEventListener("change", () => {
            const descBox = document.getElementById("abilityDescBox");
            const statsBox = document.getElementById("inspStatsContainer");
            if (upCheck.checked) {
                if (descBox) descBox.innerHTML = renderDescriptionHtml(data.upgraded_description || data.description);
                if (statsBox) statsBox.innerHTML = renderStatsHtml(upStats, baseStats, true);
            } else {
                if (descBox) descBox.innerHTML = renderDescriptionHtml(data.description);
                if (statsBox) statsBox.innerHTML = renderStatsHtml(baseStats, baseStats, false);
            }
        });
    }
}

function openAbilityEditor(data, pendingX, pendingY) {
    selectedAbilityData = data;
    if (inspectorToolbar) inspectorToolbar.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");
    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = "Редактор (abi_base)";
    balanceResultBox.innerHTML = "";

    const origX = data.x;
    const origY = data.y;
    const curX = pendingX !== undefined ? pendingX : origX;
    const curY = pendingY !== undefined ? pendingY : origY;

    const base = data.base_stats || {};
    const raw = data.raw_fields || {};
    const pickStat = (k) => (base[k] !== undefined ? base[k] : (raw[k] !== undefined ? raw[k] : 0));

    // Динамически собираем сетку всех float_1..12 (по 3 в ряд)
    const floatGridHtml = ['<div class="da-editor-grid-3">'];
    for (let idx = 1; idx <= 12; idx++) {
        const key = "float_" + idx;
        const val = idx <= 2 ? (data[key] ?? pickStat(key)) : pickStat(key);
        floatGridHtml.push(
            '<div><label class="da-gothic-label">' + key + '</label>' +
            '<input type="number" step="0.1" id="edFloat' + idx + '" class="da-gothic-input" value="' + val + '"></div>'
        );
    }
    floatGridHtml.push('</div>');

    // Сетка всех int_1..3
    const intGridHtml = ['<div class="da-editor-grid-3">'];
    for (let idx = 1; idx <= 3; idx++) {
        const key = "int_" + idx;
        intGridHtml.push(
            '<div><label class="da-gothic-label">' + key + '</label>' +
            '<input type="number" step="1" id="edInt' + idx + '" class="da-gothic-input" value="' + pickStat(key) + '"></div>'
        );
    }
    intGridHtml.push('</div>');

    // Сетка всех passive_1..12 (по 3 в ряд)
    const passiveGridHtml = ['<div class="da-editor-grid-3">'];
    for (let idx = 1; idx <= 12; idx++) {
        const key = "passive_" + idx;
        passiveGridHtml.push(
            '<div><label class="da-gothic-label">' + key + '</label>' +
            '<input type="number" step="1" id="edPassive' + idx + '" class="da-gothic-input" value="' + pickStat(key) + '"></div>'
        );
    }
    passiveGridHtml.push('</div>');

    inspectorContent.innerHTML = [
        '<div class="da-editor-form">',
        '<div class="da-editor-section-title">Основные сведения</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Название (string_name)</label>',
        '<input type="text" id="edName" class="da-gothic-input" value="' + escAttr(data.name) + '"></div>',
        '<div><label class="da-gothic-label">Системный Label</label>',
        '<input type="text" id="edLabel" class="da-gothic-input" value="' + escAttr(data.label) + '"></div>',
        '</div>',

        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Иконка (icon)</label>',
        '<input type="text" id="edIcon" class="da-gothic-input" value="' + escAttr(data.icon) + '"></div>',
        '<div><label class="da-gothic-label">Форма (type_use)</label>',
        '<select id="edShape" class="da-gothic-select">',
        '<option value="active"' + (data.shape === "active" ? " selected" : "") + '>Ромб (активная)</option>',
        '<option value="passive"' + (data.shape === "passive" ? " selected" : "") + '>Круг (пассивная)</option>',
        '<option value="modal"' + (data.shape === "modal" ? " selected" : "") + '>Многоугольник (модальная)</option>',
        '<option value="upgrade"' + (data.shape === "upgrade" ? " selected" : "") + '>Улучшение</option>',
        '<option value="root"' + (data.shape === "root" ? " selected" : "") + '>Корень школы</option>',
        '</select></div>',
        '</div>',

        '<div class="da-editor-section-title">Позиция и требования в древе</div>',
        '<div class="da-editor-grid-3">',
        '<div><label class="da-gothic-label">Координата X</label>',
        '<input type="number" id="edX" class="da-gothic-input" value="' + curX + '"></div>',
        '<div><label class="da-gothic-label">Координата Y</label>',
        '<input type="number" id="edY" class="da-gothic-input" value="' + curY + '"></div>',
        '<div><label class="da-gothic-label">Треб. ID (req_1)</label>',
        '<input type="number" id="edReq1" class="da-gothic-input" value="' + (data.req_1 || 0) + '"></div>',
        '</div>',

        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Треб. уровень</label>',
        '<input type="number" id="edLvl" class="da-gothic-input" value="' + (data.prereq_level || 0) + '"></div>',
        '<div><label class="da-gothic-label">Вложено очков</label>',
        '<input type="number" id="edInv" class="da-gothic-input" value="' + (data.prereq_investment || 0) + '"></div>',
        '</div>',

        '<div class="da-editor-section-title">Параметры механики (abi_base)</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Cost (Мана / Выносл.)</label>',
        '<input type="number" step="0.1" id="edCost" class="da-gothic-input" value="' + pickStat("cost") + '"></div>',
        '<div><label class="da-gothic-label">Cooldown (сек)</label>',
        '<input type="number" step="0.1" id="edCd" class="da-gothic-input" value="' + pickStat("cooldown") + '"></div>',
        '</div>',

        floatGridHtml.join(""),
        intGridHtml.join(""),
        passiveGridHtml.join("",),

        '<div><label class="da-gothic-label">Описание (string_description)</label>',
        '<textarea id="edDesc" rows="3" class="da-gothic-textarea">' + escAttr(data.description) + '</textarea></div>',

        '<div style="display: flex; gap: 10px; margin-top: 6px;">',
        '<button type="button" id="saveAbilityBtn" class="da-nav-btn" style="flex: 1;">Сохранить в БД</button>',
        '<button type="button" id="cancelEditBtn" class="da-nav-btn" style="flex: 1;">Отмена</button>',
        '</div>',
        '</div>'
    ].join("");

    // Добавляем кастомные тёмно-золотые кнопки +/- ко всем числовым полям редактора
    inspectorContent.querySelectorAll('input[type="number"]').forEach((inp) => {
        const wrap = document.createElement("div");
        wrap.className = "da-num-wrap";

        const minusBtn = document.createElement("button");
        minusBtn.type = "button";
        minusBtn.className = "da-num-btn minus";
        minusBtn.textContent = "−";

        const plusBtn = document.createElement("button");
        plusBtn.type = "button";
        plusBtn.className = "da-num-btn plus";
        plusBtn.textContent = "+";

        inp.parentNode.insertBefore(wrap, inp);
        wrap.appendChild(minusBtn);
        wrap.appendChild(inp);
        wrap.appendChild(plusBtn);

        const stepVal = parseFloat(inp.step) || 1;
        const decimals = (String(stepVal).split(".")[1] || "").length;

        const adjust = (dir) => {
            const cur = parseFloat(inp.value) || 0;
            const next = Number((cur + dir * stepVal).toFixed(decimals));
            inp.value = String(next);
            inp.dispatchEvent(new Event("input", {bubbles: true}));
        };

        minusBtn.addEventListener("click", () => adjust(-1));
        plusBtn.addEventListener("click", () => adjust(1));
    });

    const nodeEl = document.querySelector('.da-node[data-node-id="' + data.id + '"]');
    const edXInput = document.getElementById("edX");
    const edYInput = document.getElementById("edY");

    const syncPreview = () => {
        setNodePosition(nodeEl, parseFloat(edXInput.value) || 0, parseFloat(edYInput.value) || 0);
    };

    edXInput.addEventListener("input", syncPreview);
    edYInput.addEventListener("input", syncPreview);

    document.getElementById("cancelEditBtn").addEventListener("click", () => {
        setNodePosition(nodeEl, origX, origY);
        openAbilityInspector(data);
    });

    document.getElementById("saveAbilityBtn").addEventListener("click", async () => {
        const shapeVal = document.getElementById("edShape").value;
        const typeUseMap = {active: 1, modal: 2, passive: 3, upgrade: 4, root: 3};

        const extraRaw = {};
        for (let idx = 1; idx <= 12; idx++) {
            const el = document.getElementById("edFloat" + idx);
            extraRaw["float_" + idx] = el ? (parseFloat(el.value) || 0) : 0;
        }
        for (let idx = 1; idx <= 10; idx++) {
            const el = document.getElementById("edPassive" + idx);
            extraRaw["passive_" + idx] = el ? (parseInt(el.value, 10) || 0) : 0;
        }
        for (let idx = 1; idx <= 3; idx++) {
            const el = document.getElementById("edInt" + idx);
            extraRaw["int_" + idx] = el ? (parseInt(el.value, 10) || 0) : 0;
        }

        const body = {
            module_uid: ACTIVE_MODULE_UID,
            name: document.getElementById("edName").value.trim(),
            label: document.getElementById("edLabel").value.trim().toUpperCase(),
            icon: document.getElementById("edIcon").value.trim() || "ico_attack",
            shape: shapeVal,
            type_use: typeUseMap[shapeVal] || 1,
            x: parseFloat(edXInput.value) || 0,
            y: parseFloat(edYInput.value) || 0,
            req_1: parseInt(document.getElementById("edReq1").value, 10) || 0,
            cost: parseFloat(document.getElementById("edCost").value) || 0,
            cooldown: parseFloat(document.getElementById("edCd").value) || 0,
            float_1: extraRaw.float_1,
            float_2: extraRaw.float_2,
            prereq_level: parseInt(document.getElementById("edLvl").value, 10) || 0,
            prereq_investment: parseInt(document.getElementById("edInv").value, 10) || 0,
            description: document.getElementById("edDesc").value,
            raw_fields: extraRaw
        };

        balanceResultBox.innerHTML = '<span class="text-da-muted">Сохранение в БД...</span>';
        const resp = await fetch("/api/tree/ability/" + data.id, {
            method: "PUT",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify(body)
        });
        const res = await resp.json();
        if (!resp.ok) {
            balanceResultBox.innerHTML = '<span class="text-danger">' + (res.error || "Ошибка") + '</span>';
            return;
        }
        window.location.reload();
    });

}

// Drag & Drop узлов
document.querySelectorAll(".da-node").forEach((nodeEl) => {
    let nodeDragging = false;
    let nodeMoved = false;

    nodeEl.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || !inspDragToggle || !inspDragToggle.checked) return;
        e.stopPropagation();
        nodeDragging = true;
        nodeMoved = false;
    });

    window.addEventListener("mousemove", (e) => {
        if (!nodeDragging) return;
        nodeMoved = true;
        const canvas = nodeEl.closest(".da-branch-canvas");
        if (!canvas) return;
        const rect = canvas.getBoundingClientRect();
        const gameX = Math.round(((e.clientX - rect.left) / rect.width) * 520 - 60);
        const gameY = Math.round(((e.clientY - rect.top) / rect.height) * 600);
        setNodePosition(nodeEl, gameX, gameY);
        nodeEl.dataset.dragX = String(gameX);
        nodeEl.dataset.dragY = String(gameY);
    });

    window.addEventListener("mouseup", () => {
        if (!nodeDragging) return;
        nodeDragging = false;
        if (!nodeMoved) return;
        const nodeId = nodeEl.dataset.nodeId;
        const data = NODES_BY_ID[nodeId];
        if (!data) return;
        const newX = Number(nodeEl.dataset.dragX ?? data.x);
        const newY = Number(nodeEl.dataset.dragY ?? data.y);
        openAbilityEditor(data, newX, newY);
    });

    nodeEl.addEventListener("click", (e) => {
        if (hasDragged || nodeMoved) return;
        const parentCard = nodeEl.closest(".da-school-card");
        if (!isLocked && parentCard) focusOnSchool(parentCard);
        e.stopPropagation();
        document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
        nodeEl.classList.add("selected");
        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (!data) return;
        if (inspDragToggle && inspDragToggle.checked) {
            openAbilityEditor(data);
        } else {
            openAbilityInspector(data);
        }
    });
});