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
            title: tTree("tree_cam_reset_title"),
            message: tTree("tree_cam_reset_msg"),
            okText: tTree("tree_cam_reset_ok"),
            danger: true
        });
        if (!ok) return;

        if (typeof window.daShowBusy === "function") {
            window.daShowBusy(tTree("tree_busy_reset"));
        }
        try {
            const resp = await fetch("/api/modules/campaign/reset", {
                method: "POST",
                headers: {"X-CSRFToken": csrfToken}
            });
            if (resp.ok) {
                window.location.reload();
                return;
            }
        } catch (err) {
            // Скроем шторку ниже при сетевой ошибке
        }
        if (typeof window.daHideBusy === "function") window.daHideBusy();
    });
}

if (toggleManifestDrawerBtn && manifestDrawer) {
    toggleManifestDrawerBtn.addEventListener("click", () => {
        if (manifestDrawer.style.display === "block" && manifestMode === "edit") {
            manifestDrawer.style.display = "none";
            return;
        }
        manifestMode = "edit";
        if (manifestHeaderTitle) manifestHeaderTitle.textContent = tTree("tree_man_edit_title");
        saveModuleBtn.textContent = tTree("tree_man_save_btn");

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
        if (manifestHeaderTitle) manifestHeaderTitle.textContent = tTree("tree_man_new_title");
        saveModuleBtn.textContent = tTree("tree_man_create_btn");
        document.getElementById("modUidInput").value = "";
        document.getElementById("modTitleInput").value = "";
        document.getElementById("modDescInput").value = "";
        document.getElementById("modVersionInput").value = "1.0";
        document.getElementById("modImageInput").value = "";
        document.getElementById("modDateInput").value = "";
        manifestStatusMsg.innerHTML = `<span class="da-tree-info-text">${tTree("tree_man_new_hint")}</span>`;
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
            exportStatusMsg.innerHTML = `<span class="text-danger">${tTree("tree_exp_pick_one")}</span>`;
            return;
        }
        const strrefMode = document.getElementById("exportStrrefMode").value;
        exportStatusMsg.innerHTML = `<span class="text-da-muted">${tTree("tree_exp_building")}</span>`;

        const resp = await fetch(openExportModalBtn.dataset.url, {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({parts, strref_mode: strrefMode})
        });
        if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            exportStatusMsg.innerHTML = `<span class="text-danger">${err.error || tTree("tree_exp_err")}</span>`;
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

        exportStatusMsg.innerHTML = `<span class="da-tree-info-text">${tTree("tree_exp_downloaded")} ${escAttr(filename)}</span>`;
    });
}

if (deleteModuleBtn) {
    deleteModuleBtn.addEventListener("click", async () => {
        const uid = deleteModuleBtn.dataset.uid;
        if (!uid) return;
        const ok = await openGothicDialog({
            title: tTree("tree_mod_del_title"),
            message: tTree("tree_mod_del_msg", {uid}),
            okText: tTree("tree_btn_delete"),
            danger: true
        });
        if (!ok) return;

        if (typeof window.daShowBusy === "function") {
            window.daShowBusy(tTree("tree_busy_delete"));
        }
        try {
            const resp = await fetch("/api/modules/" + encodeURIComponent(uid), {
                method: "DELETE",
                headers: {"X-CSRFToken": csrfToken}
            });
            if (resp.ok) {
                const url = new URL(window.location.href);
                url.searchParams.set("module", "campaign");
                window.location.href = url.toString();
                return;
            }
        } catch (err) {
            // Скроем шторку ниже при сетевой ошибке
        }
        if (typeof window.daHideBusy === "function") window.daHideBusy();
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
        manifestStatusMsg.innerHTML = `<span class="text-da-muted">${tTree("tree_mod_saving")}</span>`;
        const resp = await fetch("/api/modules", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify(payload)
        });
        const data = await resp.json();
        if (!resp.ok) {
            manifestStatusMsg.innerHTML = `<span class="text-danger">${data.error || tTree("tree_mod_save_err")}</span>`;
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
            manifestStatusMsg.innerHTML = `<span class="da-tree-info-text">${tTree("tree_mod_updated")}</span>`;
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
            title: tTree("tree_sch_new_title"),
            message: tTree("tree_sch_new_msg"),
            fields: [
                {
                    name: "title",
                    label: tTree("tree_sch_name_lbl"),
                    defaultValue: tTree("tree_sch_name_def"),
                    placeholder: tTree("tree_sch_name_def")
                },
                {name: "code", label: tTree("tree_sch_code_lbl"), defaultValue: "USURPER", placeholder: "USURPER"},
                {name: "is_spec", label: tTree("tree_sch_type_lbl"), defaultValue: "1", placeholder: "1"}
            ],
            okText: tTree("tree_sch_create_btn")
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

        const hdr = document.createElement("div");
        hdr.className = "da-school-header d-flex justify-content-between align-items-center px-2";

        const titleSpan = document.createElement("span");
        titleSpan.className = "da-school-title";
        titleSpan.textContent = rootNode.name;

        const btnBox = document.createElement("div");
        btnBox.className = "d-flex align-items-center gap-1";

        const addAbBtn = document.createElement("button");
        addAbBtn.type = "button";
        addAbBtn.className = "da-add-ability-btn add-ability-to-school-btn";
        addAbBtn.dataset.school = rootNode.school_prefix;
        addAbBtn.dataset.rootId = String(rootNode.id);
        addAbBtn.textContent = tTree("tree_btn_add_ab");

        const delSchBtn = document.createElement("button");
        delSchBtn.type = "button";
        delSchBtn.className = "da-nav-btn py-0 px-2 text-danger delete-school-btn";
        delSchBtn.dataset.school = rootNode.school_prefix;
        delSchBtn.dataset.title = rootNode.name;
        delSchBtn.textContent = "✕";

        btnBox.appendChild(addAbBtn);
        btnBox.appendChild(delSchBtn);
        hdr.appendChild(titleSpan);
        hdr.appendChild(btnBox);

        const canvas = document.createElement("div");
        canvas.className = "da-branch-canvas";

        const svgEl = document.createElementNS("http://w3.org", "svg");
        svgEl.setAttribute("class", "da-branch-lines");
        svgEl.setAttribute("viewBox", "-60 0 520 600");
        svgEl.setAttribute("preserveAspectRatio", "none");
        canvas.appendChild(svgEl);

        const rEl = document.createElement("div");
        rEl.className = "da-node shape-root is-in-module";
        rEl.dataset.nodeId = String(rootNode.id);
        rEl.dataset.school = rootNode.school_prefix;
        rEl.title = rootNode.name + " (" + rootNode.label + ")";
        setNodePosition(rEl, rootNode.x, rootNode.y);
        const rImg = document.createElement("img");
        rImg.src = "/static/img/" + (rootNode.icon || "ico_attack") + ".png";
        rImg.alt = rootNode.name;
        rEl.appendChild(rImg);
        canvas.appendChild(rEl);

        card.appendChild(hdr);
        card.appendChild(canvas);
        bindNodeInteractions(rEl);

        schoolsGrid.appendChild(card);
        card.addEventListener("click", () => {
            if (hasDragged || isLocked) return;
            focusOnSchool(card);
        });
        bindAddAbilityButton(addAbBtn);
        bindDeleteSchoolButton(delSchBtn);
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
            title: tTree("tree_ab_new_title"),
            message: tTree("tree_ab_new_msg"),
            fields: [{
                name: "name",
                label: tTree("tree_ab_name_lbl"),
                defaultValue: tTree("tree_ab_new_title"),
                placeholder: tTree("tree_ab_name_ph")
            }],
            okText: tTree("tree_ab_create_btn")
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
            title: tTree("tree_sch_del_title"),
            message: tTree("tree_sch_del_msg", {title: schoolTitle}),
            okText: tTree("tree_sch_del_btn"),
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

function populateExportPreview() {
    const modNodes = Object.values(NODES_BY_ID).filter((n) => n && n.in_module_db);
    const customRoots = modNodes.filter((n) => n.is_custom && n.shape === "root");
    const customPassives = Object.values(PASSIVES_MAP).filter((p) => p && p.is_custom);
    const customPersistent = Object.values(PERSISTENT_MAP).filter((p) => p && p.is_custom);

    const abiBox = document.getElementById("exportPreviewAbi");
    if (abiBox) {
        abiBox.textContent = modNodes.length
            ? tTree("tree_exp_abi_cnt", {
                count: modNodes.length,
                list: modNodes.map((n) => n.name + " (" + n.id + ")").join(", ")
            })
            : tTree("tree_exp_abi_empty");
    }

    const guiBox = document.getElementById("exportPreviewGuitypes");
    if (guiBox) {
        guiBox.textContent = customRoots.length
            ? tTree("tree_exp_gui_cnt", {
                count: customRoots.length,
                list: customRoots.map((n) => n.name + " [" + n.label + "]").join(", ")
            })
            : tTree("tree_exp_gui_empty");
    }

    const pasBox = document.getElementById("exportPreviewPassives");
    if (pasBox) {
        pasBox.textContent = customPassives.length
            ? tTree("tree_exp_pas_cnt", {
                count: customPassives.length,
                list: customPassives.map((p) => p.summary + " [ID " + p.id + "]").join(", ")
            })
            : tTree("tree_exp_pas_empty");
    }

    const persBox = document.getElementById("exportPreviewPersistent");
    if (persBox) {
        const totalRows = Object.keys(PERSISTENT_MAP).length;
        persBox.textContent = customPersistent.length
            ? tTree("tree_exp_per_custom", {
                total: totalRows,
                custom: customPersistent.length,
                list: customPersistent.map((p) => p.summary + " [ID " + p.id + "]").join(", ")
            })
            : tTree("tree_exp_per_base", {total: totalRows});
    }

    const strBox = document.getElementById("exportPreviewStrings");
    if (strBox) {
        strBox.textContent = modNodes.length
            ? tTree("tree_exp_str_cnt", {strings: modNodes.length * 2, nodes: modNodes.length})
            : tTree("tree_exp_str_empty");
    }
}
