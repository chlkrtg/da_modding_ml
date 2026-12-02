/** Управление модулями (manifest.xml), экспортом, школами и добавлением способностей */

const moduleSelect = document.getElementById("moduleSelect");
const manifestDrawer = document.getElementById("manifestDrawer");
const toggleManifestDrawerBtn = document.getElementById("toggleManifestDrawerBtn");
const closeManifestDrawerBtn = document.getElementById("closeManifestDrawerBtn");
const newModuleBtn = document.getElementById("newModuleBtn");
const saveModuleBtn = document.getElementById("saveModuleBtn");
const manifestStatusMsg = document.getElementById("manifestStatusMsg");
const deleteModuleBtn = document.getElementById("deleteModuleBtn");
const addSchoolBtn = document.getElementById("addSchoolBtn");
const resetCampaignBtn = document.getElementById("resetCampaignBtn");
const manifestHeaderTitle = manifestDrawer ? manifestDrawer.querySelector("span") : null;
let manifestMode = "edit";

function closeManifestDrawer() {
    if (manifestDrawer) manifestDrawer.style.display = "none";
}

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
        populateExportPreview();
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
        if (exportedAt && lastExportedLabel) lastExportedLabel.textContent = exportedAt;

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
            if (activeOpt) activeOpt.textContent = data.module.title + " [" + data.module.uid + "]";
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
                {name: "title", label: "Название специализации", defaultValue: "Узурпатор", placeholder: "Узурпатор"},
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
            '<div class="d-flex align-items-center gap-1">' +
            '<button type="button" class="da-add-ability-btn add-ability-to-school-btn" ' +
            'data-school="' + escAttr(rootNode.school_prefix) + '" data-root-id="' + rootNode.id + '">+ Способность</button>' +
            '<button type="button" class="da-nav-btn py-0 px-2 text-danger delete-school-btn" ' +
            'data-school="' + escAttr(rootNode.school_prefix) + '" data-title="' + escAttr(rootNode.name) + '">✕</button>' +
            '</div>' +
            '</div>' +
            '<div class="da-branch-canvas">' +
            '<svg class="da-branch-lines" viewBox="-60 0 520 600" preserveAspectRatio="none"></svg>' +
            '</div>';

        const canvas = card.querySelector(".da-branch-canvas");
        const rEl = document.createElement("div");
        rEl.className = "da-node shape-root is-in-module";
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
        const newDelBtn = card.querySelector(".delete-school-btn");
        if (newDelBtn) bindDeleteSchoolButton(newDelBtn);
        focusOnSchool(card);
        document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
        rEl.classList.add("selected");
        openAbilityInspector(rootNode);
    });
}


function bindAddAbilityButton(btn) {
    btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const form = await openGothicDialog({
            title: "Новая способность",
            message: "Введите название способности для добавления в выбранную школу:",
            fields: [{
                name: "name",
                label: "Название способности",
                defaultValue: "Новая способность",
                placeholder: "Удар титана"
            }],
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
            nodeEl.className = "da-node shape-" + created.shape + (created.is_upgrade ? " is-upgrade" : "") + " is-in-module";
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

function bindDeleteSchoolButton(btn) {
    btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const schoolPrefix = btn.dataset.school;
        const schoolTitle = btn.dataset.title || schoolPrefix;
        if (!schoolPrefix) return;

        const ok = await openGothicDialog({
            title: "Удаление ветки специализации",
            message: "Удалить пользовательскую ветку «" + schoolTitle + "» и все способности внутри неё?",
            okText: "Удалить ветку",
            danger: true
        });
        if (!ok) return;

        const resp = await fetch("/api/tree/school", {
            method: "DELETE",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({
                module_uid: ACTIVE_MODULE_UID,
                school_prefix: schoolPrefix
            })
        });
        if (!resp.ok) return;

        Object.keys(NODES_BY_ID).forEach((nid) => {
            if (NODES_BY_ID[nid] && NODES_BY_ID[nid].school_prefix === schoolPrefix) {
                delete NODES_BY_ID[nid];
            }
        });
        const card = btn.closest(".da-school-card");
        if (card) card.remove();
        if (typeof resetCamera === "function") resetCamera(true);
    });
}

document.querySelectorAll(".delete-school-btn").forEach(bindDeleteSchoolButton);

function pluralRu(n, one, few, many) {
    const mod10 = n % 10;
    const mod100 = n % 100;
    if (mod10 === 1 && mod100 !== 11) return one;
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
    return many;
}

function populateExportPreview() {
    const modNodes = Object.values(NODES_BY_ID).filter((n) => n && n.in_module_db);
    const customRoots = modNodes.filter((n) => n.is_custom && n.shape === "root");
    const customPassives = Object.values(PASSIVES_MAP).filter((p) => p && p.is_custom);
    const customPersistent = Object.values(PERSISTENT_MAP).filter((p) => p && p.is_custom);

    const abiBox = document.getElementById("exportPreviewAbi");
    if (abiBox) {
        abiBox.textContent = modNodes.length
            ? (modNodes.length + " шт.: " + modNodes.map((n) => n.name + " (" + n.id + ")").join(", "))
            : "0 записей (в текущем классе нет изменённых или новых способностей)";
    }

    const guiBox = document.getElementById("exportPreviewGuitypes");
    if (guiBox) {
        guiBox.textContent = customRoots.length
            ? (customRoots.length + " " + pluralRu(customRoots.length, "ветка", "ветки", "веток") + ": " +
                customRoots.map((n) => n.name + " [" + n.label + "]").join(", "))
            : "0 веток (пустая таблица guitypes)";
    }

    const pasBox = document.getElementById("exportPreviewPassives");
    if (pasBox) {
        pasBox.textContent = customPassives.length
            ? (customPassives.length + " шт.: " + customPassives.map((p) => p.summary + " [ID " + p.id + "]").join(", "))
            : "0 пользовательских пассивок";
    }

    const persBox = document.getElementById("exportPreviewPersistent");
    if (persBox) {
        const totalRows = Object.keys(PERSISTENT_MAP).length;
        persBox.textContent = customPersistent.length
            ? ("Полная таблица (" + totalRows + " строк, включая " + customPersistent.length + " новых: " +
                customPersistent.map((p) => p.summary + " [ID " + p.id + "]").join(", ") + ")")
            : ("Полная таблица (" + totalRows + " базовых строк; отметьте при создании/правке областей)");
    }

    const strBox = document.getElementById("exportPreviewStrings");
    if (strBox) {
        const strCount = modNodes.length * 2;
        strBox.textContent = modNodes.length
            ? (strCount + " " + pluralRu(strCount, "строка", "строки", "строк") +
                " (названия и описания для " + modNodes.length + " " +
                pluralRu(modNodes.length, "способности", "способностей", "способностей") + ")")
            : "0 строк";
    }
}


