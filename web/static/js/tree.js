const viewport = document.getElementById("schoolsViewport");
const csrfToken = (viewport && viewport.dataset.csrf) || "";
const CHAT_URL = (viewport && viewport.dataset.chatUrl) || "/chat";
const dirtyCoords = {};
const pendingDeletes = new Set();
const deletedSnapshots = {};
const createdInSession = new Set();

const origCoordsSnapshot = {};
let isEditorDirty = false;

function hasUnsavedChanges() {
    return (
        isEditorDirty ||
        Object.keys(dirtyCoords).length > 0 ||
        pendingDeletes.size > 0 ||
        createdInSession.size > 0
    );
}

function revertAllUnsavedChanges() {
    // 0. Удаляем созданные в этой сессии, но не сохранённые узлы
    createdInSession.forEach((cid) => {
        delete NODES_BY_ID[cid];
        const el = document.querySelector('.da-node[data-node-id="' + cid + '"]');
        if (el) el.remove();
        fetch("/api/tree/ability/" + cid + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID), {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken}
        });
    });
    createdInSession.clear();

    // 1. Возвращаем удалённые узлы обратно в NODES_BY_ID и показываем их на холсте
    pendingDeletes.forEach((delId) => {
        const snap = deletedSnapshots[delId];
        if (snap) {
            NODES_BY_ID[delId] = snap.node;
            Object.entries(snap.brokenReqs).forEach(([peerId, reqs]) => {
                if (NODES_BY_ID[peerId]) {
                    NODES_BY_ID[peerId].req_1 = reqs.req_1;
                    NODES_BY_ID[peerId].req_2 = reqs.req_2;
                }
            });
            const el = document.querySelector('.da-node[data-node-id="' + delId + '"]');
            if (el) el.style.display = "";
        }
    });
    pendingDeletes.clear();
    Object.keys(deletedSnapshots).forEach((k) => delete deletedSnapshots[k]);

    // 2. Откатываем сдвинутые координаты
    Object.entries(origCoordsSnapshot).forEach(([nid, orig]) => {
        const nd = NODES_BY_ID[nid];
        if (nd) {
            nd.x = orig.x;
            nd.y = orig.y;
        }
        const nEl = document.querySelector('.da-node[data-node-id="' + nid + '"]');
        if (nEl) {
            delete nEl.dataset.dragX;
            delete nEl.dataset.dragY;
            setNodePosition(nEl, orig.x, orig.y);
        }

    });
    document.querySelectorAll(".da-school-card").forEach((card) => rebuildSchoolEdges(card));
    Object.keys(dirtyCoords).forEach((k) => delete dirtyCoords[k]);
    Object.keys(origCoordsSnapshot).forEach((k) => delete origCoordsSnapshot[k]);
    isEditorDirty = false;
}

async function saveAllPendingChanges() {
    const coordReqs = Object.entries(dirtyCoords).map(([nid, coords]) =>
        fetch("/api/tree/ability/" + nid, {
            method: "PUT",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({module_uid: ACTIVE_MODULE_UID, x: coords.x, y: coords.y})
        })
    );
    const deleteReqs = Array.from(pendingDeletes).map((delId) =>
        fetch("/api/tree/ability/" + delId + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID), {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken}
        })
    );
    const responses = await Promise.all([...coordReqs, ...deleteReqs]);
    if (responses.some((r) => !r.ok)) return false;

    pendingDeletes.forEach((delId) => {
        const el = document.querySelector('.da-node[data-node-id="' + delId + '"]');
        if (el) el.remove();
    });
    pendingDeletes.clear();
    Object.keys(deletedSnapshots).forEach((k) => delete deletedSnapshots[k]);
    Object.keys(dirtyCoords).forEach((k) => delete dirtyCoords[k]);
    Object.keys(origCoordsSnapshot).forEach((k) => delete origCoordsSnapshot[k]);
    createdInSession.clear();
    return true;
}

window.addEventListener("beforeunload", (e) => {
    if (hasUnsavedChanges()) {
        e.preventDefault();
        e.returnValue = "";
    }
});

function rebuildSchoolEdges(card) {
    if (!card) return;
    const svg = card.querySelector("svg.da-branch-lines");
    if (!svg) return;

    const schoolNodes = [];
    card.querySelectorAll(".da-node").forEach((nEl) => {
        const nd = NODES_BY_ID[nEl.dataset.nodeId];
        if (nd) schoolNodes.push(nd);
    });
    const byId = Object.fromEntries(schoolNodes.map((n) => [Number(n.id), n]));

    while (svg.firstChild) {
        svg.removeChild(svg.firstChild);
    }

    const svgNs = svg.namespaceURI;
    schoolNodes.forEach((n) => {
        if (n.is_upgrade) return;
        [Number(n.req_1 || 0), Number(n.req_2 || 0)].forEach((reqId) => {
            const parent = byId[reqId];
            if (!parent) return;

            ["edge-outer", "edge-inner"].forEach((cls) => {
                const line = document.createElementNS(svgNs, "line");
                line.setAttribute("class", cls);
                line.setAttribute("x1", String(Number(parent.x)));
                line.setAttribute("y1", String(Number(parent.y)));
                line.setAttribute("x2", String(Number(n.x)));
                line.setAttribute("y2", String(Number(n.y)));
                svg.appendChild(line);
            });
        });
    });
}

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
    topDeleteBtn.addEventListener("click", () => {
        if (!selectedAbilityData) return;
        const delId = Number(selectedAbilityData.id);
        const brokenReqs = {};
        Object.values(NODES_BY_ID).forEach((nd) => {
            if (Number(nd.req_1) === delId || Number(nd.req_2) === delId) {
                brokenReqs[nd.id] = {req_1: nd.req_1, req_2: nd.req_2};
                if (Number(nd.req_1) === delId) nd.req_1 = 0;
                if (Number(nd.req_2) === delId) nd.req_2 = 0;
            }
        });

        deletedSnapshots[delId] = {node: {...selectedAbilityData}, brokenReqs};
        pendingDeletes.add(delId);
        delete NODES_BY_ID[delId];
        delete dirtyCoords[delId];

        const delEl = document.querySelector('.da-node[data-node-id="' + delId + '"]');
        const card = delEl ? delEl.closest(".da-school-card") : null;
        if (delEl) delEl.style.display = "none";
        if (card) rebuildSchoolEdges(card);

        selectedAbilityData = null;
        if (inspectorToolbar) inspectorToolbar.style.display = "none";
        inspectorContent.innerHTML =
            '<div class="text-da-muted small">Способность помечена на удаление. Сохраните изменения при выходе или в редакторе.</div>';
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

const PROPERTIES_CATALOG = JSON.parse(viewport.dataset.properties || "[]");
const PASSIVES_MAP = JSON.parse(viewport.dataset.passives || "{}");

// Инициализация позиций узлов
document.querySelectorAll(".da-node").forEach((el) => {
    el.style.left = el.dataset.left + "%";
    el.style.top = el.dataset.top + "%";
    const img = el.querySelector("img");
    if (img) {
        img.draggable = false;
        img.addEventListener("dragstart", (ev) => ev.preventDefault());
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
const exportModal = document.getElementById("daExportModal");
const openExportModalBtn = document.getElementById("openExportModalBtn");
const closeExportModalBtn = document.getElementById("closeExportModalBtn");
const cancelExportModalBtn = document.getElementById("cancelExportModalBtn");
const runExportBtn = document.getElementById("runExportBtn");
const exportStatusMsg = document.getElementById("exportStatusMsg");
const lastExportedLabel = document.getElementById("lastExportedLabel");

function closeExportModal() {
    if (exportModal) exportModal.style.display = "none";
}

if (openExportModalBtn && exportModal) {
    openExportModalBtn.addEventListener("click", () => {
        if (exportStatusMsg) exportStatusMsg.innerHTML = "";
        exportModal.style.display = "flex";
    });
}
if (closeExportModalBtn) closeExportModalBtn.addEventListener("click", closeExportModal);
if (cancelExportModalBtn) cancelExportModalBtn.addEventListener("click", closeExportModal);

if (runExportBtn && openExportModalBtn) {
    runExportBtn.addEventListener("click", async () => {
        const parts = Array.from(document.querySelectorAll(".da-export-part:checked")).map((cb) => cb.value);
        if (!parts.length) {
            exportStatusMsg.innerHTML = '<span class="text-danger">Выберите хотя бы один файл.</span>';
            return;
        }
        const strrefMode = document.getElementById("exportStrrefMode").value;
        exportStatusMsg.innerHTML = '<span class="text-da-muted">Сборка файлов...</span>';

        const resp = await fetch(openExportModalBtn.dataset.url, {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({parts, strref_mode: strrefMode})
        });
        if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            exportStatusMsg.innerHTML = '<span class="text-danger">' + (err.error || "Ошибка экспорта") + '</span>';
            return;
        }

        const rawFilename = resp.headers.get("X-Export-Filename") || "";
        const filename = rawFilename ? decodeURIComponent(rawFilename) : (ACTIVE_MODULE_UID + "_export.zip");

        const exportedAt = resp.headers.get("X-Last-Exported-At");
        if (exportedAt && lastExportedLabel) {
            lastExportedLabel.textContent = exportedAt;
        }

        const blob = await resp.blob();
        const blobUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = blobUrl;
        link.download = filename;
        link.dataset.noLoader = "1";
        link.style.display = "none";
        link.addEventListener("click", (ev) => ev.stopPropagation());
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);

        exportStatusMsg.innerHTML = '<span style="color:#8ecae6;">Скачано: ' + escAttr(filename) + '</span>';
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
        if (manifestMode === "edit" && data.module.uid === ACTIVE_MODULE_UID) {
            manifestDrawer.dataset.origUid = data.module.uid;
            manifestDrawer.dataset.origTitle = data.module.title;
            manifestDrawer.dataset.origDesc = data.module.description || "";
            manifestDrawer.dataset.origVersion = data.module.version || "1.0";
            manifestDrawer.dataset.origImage = data.module.image || "";
            manifestDrawer.dataset.origDate = data.module.release_date || "";

            const activeOpt = moduleSelect ? moduleSelect.querySelector('option[value="' + ACTIVE_MODULE_UID + '"]') : null;
            if (activeOpt) {
                activeOpt.textContent = data.module.title + " [" + data.module.uid + "]";
            }
            manifestStatusMsg.innerHTML = '<span style="color:#8ecae6;">Паспорт модуля обновлён</span>';
            setTimeout(closeManifestDrawer, 650);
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
                {name: "code", label: "Системный код (латиницей)", defaultValue: "USURPER", placeholder: "USURPER"},
                {
                    name: "is_spec",
                    label: "Тип ветки (1 — Специализация, 0 — Обычная ветка)",
                    defaultValue: "1",
                    placeholder: "1"
                }
            ],
            okText: "Создать древо"
        });
        if (!form || !form.title) return;

        const resp = await fetch("/api/tree/school", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({
                module_uid: ACTIVE_MODULE_UID,
                class_key: ACTIVE_CLASS_KEY,
                title: form.title,
                code: form.code,
                is_spec: form.is_spec
            })
        });

        const resData = await resp.json();
        if (!resp.ok || !resData.node) return;

        const rootNode = resData.node;
        NODES_BY_ID[rootNode.id] = rootNode;

        const card = document.createElement("div");
        card.className = "da-school-card";
        card.dataset.school = rootNode.school_prefix;
        card.dataset.rootId = String(rootNode.id);

        card.innerHTML =
            '<div class="da-school-header d-flex justify-content-between align-items-center px-2">' +
            '<span class="da-school-title">' + escAttr(rootNode.name) + '</span>' +
            '<button type="button" class="da-add-ability-btn add-ability-to-school-btn" style="font-size: 1rem;" ' +
            'data-school="' + escAttr(rootNode.school_prefix) + '" data-root-id="' + rootNode.id + '">+ Способность</button>' +
            '</div>' +
            '<div class="da-branch-canvas">' +
            '<svg class="da-branch-lines" viewBox="-60 0 520 600" preserveAspectRatio="none"></svg>' +
            '</div>';

        const canvas = card.querySelector(".da-branch-canvas");

        const rEl = document.createElement("div");
        rEl.className = "da-node shape-root";
        rEl.dataset.nodeId = String(rootNode.id);
        rEl.dataset.school = rootNode.school_prefix;
        rEl.title = rootNode.name + " (" + rootNode.label + ")";
        setNodePosition(rEl, rootNode.x, rootNode.y);
        rEl.innerHTML = '<img src="/static/img/' + escAttr(rootNode.icon || "ico_attack") + '.png" alt="' + escAttr(rootNode.name) + '">';
        canvas.appendChild(rEl);
        bindNodeInteractions(rEl);

        schoolsGrid.appendChild(card);
        card.addEventListener("click", () => {
            if (hasDragged || isLocked) return;
            focusOnSchool(card);
        });
        const newAddBtn = card.querySelector(".add-ability-to-school-btn");
        if (newAddBtn) bindAddAbilityButton(newAddBtn);
        focusOnSchool(card);
    });
}

function bindAddAbilityButton(btn) {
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

        const resp = await fetch("/api/tree/ability", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({
                module_uid: ACTIVE_MODULE_UID,
                class_key: ACTIVE_CLASS_KEY,
                school_prefix: btn.dataset.school,
                name: form.name,
                x: 200,
                y: 240,
                req_1: parseInt(btn.dataset.rootId || "0", 10)
            })
        });
        const resData = await resp.json();
        if (!resp.ok || !resData.node) return;

        const created = resData.node;
        NODES_BY_ID[created.id] = created;

        const card = btn.closest(".da-school-card");
        const canvas = card ? card.querySelector(".da-branch-canvas") : null;
        if (canvas) {
            const nodeEl = document.createElement("div");
            nodeEl.className = "da-node shape-" + created.shape + (created.is_upgrade ? " is-upgrade" : "");
            nodeEl.dataset.nodeId = String(created.id);
            nodeEl.dataset.school = created.school_prefix;
            nodeEl.title = created.name + " (" + created.label + ")";
            setNodePosition(nodeEl, created.x, created.y);

            const img = document.createElement("img");
            img.src = "/static/img/" + (created.icon || "ico_attack") + ".png";
            img.dataset.fallback = "/static/img/ico_attack.png";
            img.alt = created.name;
            img.draggable = false;
            img.addEventListener("dragstart", (ev) => ev.preventDefault());
            img.addEventListener("error", () => {
                if (img.src !== img.dataset.fallback) img.src = img.dataset.fallback;
            });

            nodeEl.appendChild(img);
            canvas.appendChild(nodeEl);
            bindNodeInteractions(nodeEl);
            rebuildSchoolEdges(card);

            if (!isLocked && card) focusOnSchool(card);
            document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
            nodeEl.classList.add("selected");
            openAbilityEditor(created);
        }
    });
}

document.querySelectorAll(".add-ability-to-school-btn").forEach(bindAddAbilityButton);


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
    if (inspDragToggle) inspDragToggle.checked = false;
    if (dragNodesToggle) dragNodesToggle.checked = false;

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

async function requestExitTree() {
    if (!isLocked || !hasUnsavedChanges()) {
        resetCamera(true);
        return;
    }

    const choice = await new Promise((resolve) => {
        const modal = document.getElementById("daGothicModal");
        const titleEl = document.getElementById("daModalTitle");
        const msgEl = document.getElementById("daModalMessage");
        const inputsEl = document.getElementById("daModalInputs");
        const okBtn = document.getElementById("daModalOkBtn");
        const cancelBtn = document.getElementById("daModalCancelBtn");
        const closeBtn = document.getElementById("daModalCloseBtn");

        titleEl.textContent = "Несохранённые изменения";
        msgEl.textContent = "В дереве остались несохранённые правки параметров, удалений или координат (X/Y).";
        inputsEl.style.display = "flex";
        inputsEl.innerHTML =
            '<button type="button" id="daDiscardExitBtn" class="da-nav-btn" style="width:100%;color:#e07a5f;">Выйти без сохранения</button>';

        okBtn.textContent = "Сохранить и выйти";
        okBtn.style.color = "";
        cancelBtn.textContent = "Отмена (остаться)";

        modal.style.zIndex = "20000";
        modal.style.display = "flex";

        const cleanup = (res) => {
            modal.style.display = "none";
            cancelBtn.textContent = "Отмена";
            inputsEl.innerHTML = "";
            inputsEl.style.display = "none";
            okBtn.onclick = null;
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
            resolve(res);
        };

        okBtn.onclick = () => cleanup("save");
        document.getElementById("daDiscardExitBtn").onclick = () => cleanup("discard");
        cancelBtn.onclick = () => cleanup("stay");
        closeBtn.onclick = () => cleanup("stay");
    });

    if (choice === "stay") {
        return;
    }

    if (choice === "save") {
        const activeSaveBtn = document.getElementById("saveAbilityBtn");
        if (activeSaveBtn && isEditorDirty) {
            await new Promise((resolve) => {
                const origDone = balanceResultBox.innerHTML;
                activeSaveBtn.click();
                const timer = setInterval(() => {
                    if (!isEditorDirty || balanceResultBox.innerHTML !== origDone) {
                        clearInterval(timer);
                        setTimeout(resolve, 250);
                    }
                }, 80);
            });
        } else {
            await saveAllPendingChanges();
        }
        isEditorDirty = false;
        resetCamera(true);
        return;
    }

    revertAllUnsavedChanges();
    resetCamera(true);
}

resetZoomBtn.addEventListener("click", () => requestExitTree());
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
        closeManifestDrawer();
        requestExitTree();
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
    if (key.startsWith("passive_") && Number(val) > 0) {
        const pInfo = PASSIVES_MAP[String(val)];
        return pInfo ? (val + " (" + pInfo.summary + ")") : String(val);
    }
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

    const rawF = data.raw_fields || {};
    const linkedUpgrades = [];
    for (let uIdx = 1; uIdx <= 4; uIdx++) {
        const upId = Number(rawF["upgrade_" + uIdx] || 0);
        if (upId > 0) {
            const upNode = NODES_BY_ID[String(upId)];
            linkedUpgrades.push(
                '<div class="da-stat-cell" style="cursor:' + (upNode ? "pointer" : "default") + ';" ' +
                (upNode ? ('data-jump-node="' + upId + '"') : "") + '>' +
                '<span class="da-stat-label" style="font-size: 0.95rem;">Улучшение ' + uIdx + '</span>' +
                '<span class="da-stat-val">' + escAttr(upNode ? upNode.name : ("ID " + upId)) + '</span>' +
                '</div>'
            );
        }
    }
    const upgradesBlockHtml = linkedUpgrades.length
        ? '<div class="da-insp-stats-grid mt-2">' + linkedUpgrades.join("") + '</div>'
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
        upgradesBlockHtml +
        '<div class="d-flex gap-2 mt-2">' +
        '</div>';

    inspectorContent.querySelectorAll("[data-jump-node]").forEach((chip) => {
        chip.addEventListener("click", () => {
            const targetId = chip.dataset.jumpNode;
            const targetNode = NODES_BY_ID[targetId];
            const targetEl = document.querySelector('.da-node[data-node-id="' + targetId + '"]');
            if (targetNode && targetEl) {
                document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
                targetEl.classList.add("selected");
                openAbilityInspector(targetNode);
            }
        });
    });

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

    // Список базовых способностей этой ветки (без самой способности и без узлов улучшений)
    const curSelfId = String(data.id);
    const schoolPeers = Object.values(NODES_BY_ID)
        .filter((n) => (
            n.school_prefix === data.school_prefix &&
            String(n.id) !== curSelfId &&
            !n.is_upgrade &&
            Number(n.type_use) !== 4
        ))
        .sort((a, b) => Number(a.id) - Number(b.id));


    const buildReqOptions = (selectedId) => {
        const cur = Number(selectedId || 0);
        const opts = ['<option value="0"' + (cur === 0 ? " selected" : "") + '>— Нет зависимости —</option>'];
        schoolPeers.forEach((peer) => {
            const sel = Number(peer.id) === cur ? " selected" : "";
            opts.push(
                '<option value="' + peer.id + '"' + sel + '>' +
                escAttr(peer.name) + ' (' + escAttr(peer.label) + ' · ID ' + peer.id + ')' +
                '</option>'
            );
        });
        return opts.join("");
    };

    const upgradePeers = Object.values(NODES_BY_ID)
        .filter((n) => (
            n.school_prefix === data.school_prefix &&
            String(n.id) !== curSelfId &&
            (n.is_upgrade || Number(n.type_use) === 4)
        ))
        .sort((a, b) => Number(a.id) - Number(b.id));

    const buildUpgradeOptions = (selectedId) => {
        const cur = Number(selectedId || 0);
        const opts = ['<option value="0"' + (cur === 0 ? " selected" : "") + '>— Нет улучшения —</option>'];
        upgradePeers.forEach((up) => {
            const sel = Number(up.id) === cur ? " selected" : "";
            opts.push(
                '<option value="' + up.id + '"' + sel + '>' +
                escAttr(up.name) + ' (ID ' + up.id + ')' +
                '</option>'
            );
        });
        return opts.join("");
    };

    const upgradeSlotsHtml = [];
    if (!data.is_upgrade && (data.shape === "active" || data.shape === "modal")) {
        upgradeSlotsHtml.push(
            '<div class="da-editor-section-title" style="display:flex;justify-content:space-between;align-items:center;">' +
            '<span>Улучшения способности (upgrade_1..4)</span>' +
            '<button type="button" id="createUpgradeBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">+ Создать улучшение</button>' +
            '</div>',
            '<div class="da-editor-grid-2">'
        );
        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            const curUpId = Number(raw["upgrade_" + uIdx] || 0);
            upgradeSlotsHtml.push(
                '<div><label class="da-gothic-label">upgrade_' + uIdx + '</label>' +
                '<select id="edUpgrade' + uIdx + '" class="da-gothic-select">' + buildUpgradeOptions(curUpId) + '</select></div>'
            );
        }
        upgradeSlotsHtml.push('</div>');
    }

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

    // Сетка всех passive_1..10 с расшифровкой и кнопкой создания своей пассивки
    const passiveGridHtml = [
        '<div class="da-editor-section-title" style="display:flex;justify-content:space-between;align-items:center;">' +
        '<span>Пассивные эффекты (passive_1..10)</span>' +
        '<button type="button" id="createCustomPassiveBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">+ Своя пассивка</button>' +
        '</div>',
        '<div class="da-editor-grid-2">'
    ];
    for (let idx = 1; idx <= 10; idx++) {
        const key = "passive_" + idx;
        const pVal = Number(pickStat(key) || 0);
        const pInfo = pVal > 0 ? PASSIVES_MAP[String(pVal)] : null;
        const hint = pInfo ? escAttr(pInfo.summary) : "—";
        passiveGridHtml.push(
            '<div><label class="da-gothic-label">' + key + ' <span id="edPassiveHint' + idx + '" style="color:#8ecae6;">(' + hint + ')</span></label>' +
            '<input type="number" step="1" id="edPassive' + idx + '" data-pidx="' + idx + '" class="da-gothic-input" value="' + pVal + '"></div>'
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
        '<option value="active"' + ((!data.is_upgrade && Number(data.type_use) !== 4 && data.shape === "active") ? " selected" : "") + '>Ромб (активная)</option>',
        '<option value="passive"' + ((!data.is_upgrade && Number(data.type_use) !== 4 && data.shape === "passive") ? " selected" : "") + '>Круг (пассивная)</option>',
        '<option value="modal"' + ((!data.is_upgrade && Number(data.type_use) !== 4 && data.shape === "modal") ? " selected" : "") + '>Многоугольник (модальная)</option>',
        '<option value="upgrade"' + ((data.is_upgrade || Number(data.type_use) === 4 || data.shape === "upgrade") ? " selected" : "") + '>Улучшение</option>',
        '<option value="root"' + ((!data.is_upgrade && Number(data.type_use) !== 4 && data.shape === "root") ? " selected" : "") + '>Корень школы</option>',
        '</select></div>',
        '</div>',

        '<div class="da-editor-section-title">Позиция и связи в древе</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Координата X</label>',
        '<input type="number" id="edX" class="da-gothic-input" value="' + curX + '"></div>',
        '<div><label class="da-gothic-label">Координата Y</label>',
        '<input type="number" id="edY" class="da-gothic-input" value="' + curY + '"></div>',
        '</div>',

        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Зависит от способности 1 (req_1)</label>',
        '<select id="edReq1" class="da-gothic-select">' + buildReqOptions(data.req_1) + '</select></div>',
        '<div><label class="da-gothic-label">Зависит от способности 2 (req_2)</label>',
        '<select id="edReq2" class="da-gothic-select">' + buildReqOptions(data.req_2) + '</select></div>',
        '</div>',

        ...upgradeSlotsHtml,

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
        '<textarea id="edDesc" rows="3" class="da-gothic-textarea" style = "resize: vertical; min-height: 250px;">' + escAttr(data.description) + '</textarea></div>',

        '<div style="display: flex; gap: 10px; margin-top: 6px;">',
        '<button type="button" id="saveAbilityBtn" class="da-nav-btn" style="flex: 1;">Сохранить в БД</button>',
        '<button type="button" id="cancelEditBtn" class="da-nav-btn" style="flex: 1;">Отмена</button>',
        '</div>',
        '</div>'
    ].join("");

    for (let idx = 1; idx <= 10; idx++) {
        const pInp = document.getElementById("edPassive" + idx);
        const pHint = document.getElementById("edPassiveHint" + idx);
        if (pInp && pHint) {
            pInp.addEventListener("input", () => {
                const info = PASSIVES_MAP[String(parseInt(pInp.value, 10) || 0)];
                pHint.textContent = info ? ("(" + info.summary + ")") : "(—)";
            });
        }
    }

    const createPassiveBtn = document.getElementById("createCustomPassiveBtn");
    if (createPassiveBtn) {
        createPassiveBtn.addEventListener("click", async () => {
            const modal = document.getElementById("daGothicModal");
            const titleEl = document.getElementById("daModalTitle");
            const msgEl = document.getElementById("daModalMessage");
            const inputsEl = document.getElementById("daModalInputs");
            const okBtn = document.getElementById("daModalOkBtn");
            const cancelBtn = document.getElementById("daModalCancelBtn");
            const closeBtn = document.getElementById("daModalCloseBtn");

            titleEl.textContent = "Новая пассивная способность";
            msgEl.textContent = "Выберите характеристику (properties.gda) и значение модификатора:";
            okBtn.textContent = "Создать и назначить";
            okBtn.style.color = "";

            const optionsHtml = PROPERTIES_CATALOG.map(
                (p) => '<option value="' + p.id + '">' + escAttr(p.label) + '</option>'
            ).join("");

            inputsEl.style.display = "flex";
            inputsEl.innerHTML =
                '<div><label class="da-gothic-label">Характеристика (property)</label>' +
                '<select id="newPassivePropSelect" class="da-gothic-select">' + optionsHtml + '</select></div>' +
                '<div><label class="da-gothic-label">Модификатор (напр. 5 или 0.25 для +25%)</label>' +
                '<input type="number" step="0.05" id="newPassiveModInput" class="da-gothic-input" value="5"></div>' +
                '<div><label class="da-gothic-label">Назначить в слот способности</label>' +
                '<select id="newPassiveSlotSelect" class="da-gothic-select">' +
                Array.from({length: 10}, (_, i) => '<option value="' + (i + 1) + '">passive_' + (i + 1) + '</option>').join("") +
                '</select></div>';

            modal.style.zIndex = "20000";
            modal.style.display = "flex";

            const closeCustom = () => {
                modal.style.display = "none";
                okBtn.onclick = null;
                cancelBtn.onclick = null;
                closeBtn.onclick = null;
            };
            cancelBtn.onclick = closeCustom;
            closeBtn.onclick = closeCustom;

            okBtn.onclick = async () => {
                const propId = parseInt(document.getElementById("newPassivePropSelect").value, 10) || 0;
                const modVal = parseFloat(document.getElementById("newPassiveModInput").value) || 0;
                const slotIdx = parseInt(document.getElementById("newPassiveSlotSelect").value, 10) || 1;

                const resp = await fetch("/api/modules/" + encodeURIComponent(ACTIVE_MODULE_UID) + "/passives", {
                    method: "POST",
                    headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                    body: JSON.stringify({property_id: propId, modifier: modVal})
                });
                const res = await resp.json();
                closeCustom();
                if (!resp.ok || !res.passive) return;

                PASSIVES_MAP[String(res.passive.id)] = res.passive;
                const targetInp = document.getElementById("edPassive" + slotIdx);
                const targetHint = document.getElementById("edPassiveHint" + slotIdx);
                if (targetInp) {
                    targetInp.value = String(res.passive.id);
                    isEditorDirty = true;
                }
                if (targetHint) {
                    targetHint.textContent = "(" + res.passive.summary + ")";
                }
            };
        });
    }

    const createUpgradeBtn = document.getElementById("createUpgradeBtn");
    if (createUpgradeBtn) {
        const updateCreateUpgradeState = () => {
            let hasFreeSlot = false;
            for (let uIdx = 1; uIdx <= 4; uIdx++) {
                const sEl = document.getElementById("edUpgrade" + uIdx);
                if (sEl && Number(sEl.value) === 0) {
                    hasFreeSlot = true;
                    break;
                }
            }
            createUpgradeBtn.disabled = !hasFreeSlot;
            createUpgradeBtn.style.opacity = hasFreeSlot ? "1" : "0.45";
            createUpgradeBtn.style.cursor = hasFreeSlot ? "pointer" : "not-allowed";
            createUpgradeBtn.title = hasFreeSlot ? "" : "Заняты все 4 слота улучшений (upgrade_1..4)";
        };
        updateCreateUpgradeState();
        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            const sEl = document.getElementById("edUpgrade" + uIdx);
            if (sEl) sEl.addEventListener("change", updateCreateUpgradeState);
        }

        createUpgradeBtn.addEventListener("click", async () => {
            let targetSlot = 0;
            for (let uIdx = 1; uIdx <= 4; uIdx++) {
                const sEl = document.getElementById("edUpgrade" + uIdx);
                if (sEl && Number(sEl.value) === 0) {
                    targetSlot = uIdx;
                    break;
                }
            }
            if (targetSlot === 0) return;

            const form = await openGothicDialog({
                title: "Новое улучшение способности (" + targetSlot + "/4)",
                message: "Улучшение будет привязано к «" + data.name + "» и размещено вдоль её грани:",
                fields: [
                    {
                        name: "name",
                        label: "Название улучшения",
                        defaultValue: data.name + " II",
                        placeholder: "Усиленный удар"
                    }
                ],
                okText: "Создать улучшение"
            });
            if (!form || !form.name) return;

            const existingUps = Object.values(NODES_BY_ID).filter(
                (n) => (n.is_upgrade || Number(n.type_use) === 4) && Number(n.req_1) === Number(data.id)
            );
            const occupiedDirs = new Set(
                existingUps.map((u) => {
                    const sx = Number(u.x) >= Number(data.x) ? 1 : -1;
                    const sy = Number(u.y) >= Number(data.y) ? 1 : -1;
                    return sx + ":" + sy;
                })
            );
            const offsets = [
                {sx: 1, sy: -1},
                {sx: 1, sy: 1},
                {sx: -1, sy: -1},
                {sx: -1, sy: 1}
            ];
            const freeDir = offsets.find((d) => !occupiedDirs.has(d.sx + ":" + d.sy)) || offsets[(targetSlot - 1) % 4];
            const offX = data.shape === "modal" ? 26.5 : 38.0;
            const offY = 52.0;
            const upX = Math.round((Number(data.x) + freeDir.sx * offX) * 10) / 10;
            const upY = Math.round((Number(data.y) + freeDir.sy * offY) * 10) / 10;

            const resp = await fetch("/api/tree/ability", {
                method: "POST",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                body: JSON.stringify({
                    module_uid: ACTIVE_MODULE_UID,
                    class_key: ACTIVE_CLASS_KEY,
                    school_prefix: data.school_prefix,
                    name: form.name,
                    shape: "upgrade",
                    type_use: 4,
                    icon: data.icon,
                    x: upX,
                    y: upY,
                    req_1: Number(data.id),
                    cost: 0,
                    cooldown: 0
                })
            });
            const resData = await resp.json();
            if (!resp.ok || !resData.node) return;

            const createdUp = resData.node;
            createdUp.is_upgrade = true;
            createdUp.shape = data.shape;
            NODES_BY_ID[createdUp.id] = createdUp;
            createdInSession.add(Number(createdUp.id));

            const card = nodeEl ? nodeEl.closest(".da-school-card") : null;
            const canvas = card ? card.querySelector(".da-branch-canvas") : null;
            if (canvas) {
                const upEl = document.createElement("div");
                upEl.className = "da-node shape-" + createdUp.shape + " is-upgrade";
                upEl.dataset.nodeId = String(createdUp.id);
                upEl.dataset.school = createdUp.school_prefix;
                upEl.title = createdUp.name + " (" + createdUp.label + ")";
                setNodePosition(upEl, createdUp.x, createdUp.y);
                upEl.innerHTML = '<img src="/static/img/' + escAttr(createdUp.icon || "ico_attack") + '.png" alt="' + escAttr(createdUp.name) + '">';
                canvas.appendChild(upEl);
                bindNodeInteractions(upEl);
            }

            for (let uIdx = 1; uIdx <= 4; uIdx++) {
                const sEl = document.getElementById("edUpgrade" + uIdx);
                if (sEl) {
                    const opt = document.createElement("option");
                    opt.value = String(createdUp.id);
                    opt.textContent = createdUp.name + " (ID " + createdUp.id + ")";
                    if (uIdx === targetSlot) opt.selected = true;
                    sEl.appendChild(opt);
                }
            }
            isEditorDirty = true;
            updateCreateUpgradeState()
        });
    }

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

    inspectorContent.querySelectorAll("input, select, textarea").forEach((el) => {
        el.addEventListener("input", () => {
            isEditorDirty = true;
        });
        el.addEventListener("change", () => {
            isEditorDirty = true;
        });
    });

    const nodeEl = document.querySelector('.da-node[data-node-id="' + data.id + '"]');
    const edXInput = document.getElementById("edX");
    const edYInput = document.getElementById("edY");
    const origReq1 = Number(data.req_1 || 0);
    const origReq2 = Number(data.req_2 || 0);
    const edReq1Select = document.getElementById("edReq1");
    const edReq2Select = document.getElementById("edReq2");

    const syncPreview = () => {
        const nx = parseFloat(edXInput.value) || 0;
        const ny = parseFloat(edYInput.value) || 0;
        data.x = nx;
        data.y = ny;
        data.req_1 = parseInt(edReq1Select.value, 10) || 0;
        data.req_2 = parseInt(edReq2Select.value, 10) || 0;
        setNodePosition(nodeEl, nx, ny);
        if (nodeEl) {
            rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        }
    };

    edXInput.addEventListener("input", syncPreview);
    edYInput.addEventListener("input", syncPreview);
    edReq1Select.addEventListener("change", syncPreview);
    edReq2Select.addEventListener("change", syncPreview);

    document.getElementById("cancelEditBtn").addEventListener("click", () => {
        isEditorDirty = false;
        delete dirtyCoords[data.id];
        delete origCoordsSnapshot[data.id];
        data.x = origX;
        data.y = origY;
        setNodePosition(nodeEl, origX, origY);
        if (nodeEl) {
            rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        }
        data.req_1 = origReq1;
        data.req_2 = origReq2;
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
        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            const uSel = document.getElementById("edUpgrade" + uIdx);
            if (uSel) {
                extraRaw["upgrade_" + uIdx] = parseInt(uSel.value, 10) || 0;
            }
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
            req_2: parseInt(edReq2Select.value, 10) || 0,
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
        delete dirtyCoords[data.id];

        const [resp, pendingOk] = await Promise.all([
            fetch("/api/tree/ability/" + data.id, {
                method: "PUT",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                body: JSON.stringify(body)
            }),
            saveAllPendingChanges()
        ]);
        const res = await resp.json();
        if (!resp.ok || !pendingOk) {
            balanceResultBox.innerHTML = '<span class="text-danger">' + (res.error || "Ошибка сохранения") + '</span>';
            return;
        }

        isEditorDirty = false;
        const updatedNode = res.node;

        NODES_BY_ID[updatedNode.id] = updatedNode;

        if (nodeEl) {
            const isUp = Boolean(updatedNode.is_upgrade || updatedNode.shape === "upgrade" || Number(updatedNode.type_use) === 4);
            const parentNode = isUp ? NODES_BY_ID[String(updatedNode.req_1)] : null;
            const visualShape = isUp ? (parentNode ? parentNode.shape : "active") : (updatedNode.shape || "active");
            nodeEl.className = "da-node shape-" + visualShape + (isUp ? " is-upgrade" : "") + " selected";
            setNodePosition(nodeEl, updatedNode.x, updatedNode.y);
            nodeEl.title = updatedNode.name + " (" + updatedNode.label + ")";
            const imgEl = nodeEl.querySelector("img");
            if (imgEl && updatedNode.icon) {
                imgEl.src = "/static/img/" + updatedNode.icon + ".png";
            }
            if (!isUp) {
                Object.values(NODES_BY_ID).forEach((child) => {
                    if ((child.is_upgrade || Number(child.type_use) === 4) && Number(child.req_1) === Number(updatedNode.id)) {
                        child.shape = visualShape;
                        const childEl = document.querySelector('.da-node[data-node-id="' + child.id + '"]');
                        if (childEl) {
                            childEl.className = "da-node shape-" + visualShape + " is-upgrade";
                        }
                    }
                });
            }
            rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        }

        openAbilityInspector(updatedNode);
        balanceResultBox.innerHTML = '<span style="color:#8ecae6;">Изменения сохранены в БД</span>';
    });
}

let dragNodeMoved = false;

function bindNodeInteractions(nodeEl) {
    nodeEl.style.touchAction = "none";
    nodeEl.style.userSelect = "none";
    nodeEl.style.webkitUserDrag = "none";
    nodeEl.draggable = false;

    const innerImg = nodeEl.querySelector("img");
    if (innerImg) {
        innerImg.style.pointerEvents = "none";
    }

    const finishNodeDrag = (e, cancelled) => {
        if (nodeEl.dataset.isPointerDragging !== "1") return;
        delete nodeEl.dataset.isPointerDragging;
        nodeEl.style.zIndex = "";
        if (e && e.pointerId !== undefined && nodeEl.hasPointerCapture(e.pointerId)) {
            nodeEl.releasePointerCapture(e.pointerId);
        }

        const wasMoved = dragNodeMoved;
        setTimeout(() => {
            dragNodeMoved = false;
        }, 0);

        if (cancelled || !wasMoved) return;
        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (!data) return;

        const newX = Number(nodeEl.dataset.dragX ?? data.x);
        const newY = Number(nodeEl.dataset.dragY ?? data.y);
        data.x = newX;
        data.y = newY;
        dirtyCoords[data.id] = {x: newX, y: newY};

        rebuildSchoolEdges(nodeEl.closest(".da-school-card"));

        document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
        nodeEl.classList.add("selected");
        openAbilityEditor(data, newX, newY);
    };

    nodeEl.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 || !inspDragToggle || !inspDragToggle.checked) return;
        e.preventDefault();
        e.stopPropagation();
        dragNodeMoved = false;
        nodeEl.dataset.isPointerDragging = "1";
        nodeEl.style.zIndex = "50";
        nodeEl.setPointerCapture(e.pointerId);

        const d0 = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (d0 && !origCoordsSnapshot[d0.id]) {
            origCoordsSnapshot[d0.id] = {x: Number(d0.x), y: Number(d0.y)};
        }
    });

    nodeEl.addEventListener("pointermove", (e) => {
        if (nodeEl.dataset.isPointerDragging !== "1") return;
        dragNodeMoved = true;
        const canvas = nodeEl.closest(".da-branch-canvas");
        if (!canvas) return;
        const rect = canvas.getBoundingClientRect();
        const gameX = Math.round(((e.clientX - rect.left) / rect.width) * 520 - 60);
        const gameY = Math.round(((e.clientY - rect.top) / rect.height) * 600);
        setNodePosition(nodeEl, gameX, gameY);
        nodeEl.dataset.dragX = String(gameX);
        nodeEl.dataset.dragY = String(gameY);

        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (data) {
            data.x = gameX;
            data.y = gameY;
            rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        }
    });

    nodeEl.addEventListener("pointerup", (e) => finishNodeDrag(e, false));
    nodeEl.addEventListener("pointercancel", (e) => finishNodeDrag(e, true));

    nodeEl.addEventListener("click", (e) => {
        if (hasDragged || dragNodeMoved) {
            dragNodeMoved = false;
            return;
        }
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
}

document.querySelectorAll(".da-node").forEach(bindNodeInteractions);


