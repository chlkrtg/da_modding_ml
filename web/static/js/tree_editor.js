/** Редактор способностей (abi_base, связи, улучшения upgrade_1..4, сброс и сохранение) */

/* global bindPassivesEditorTools, bindPersistentEditorTools, bindFillByAnalogyTool */

function openAbilityEditor(data, pendingX, pendingY) {
    selectedAbilityData = data;
    if (inspectorToolbar) inspectorToolbar.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");
    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = tTree("tree_ed_title");
    balanceResultBox.innerHTML = "";

    const origX = data.x;
    const origY = data.y;
    const curX = pendingX !== undefined ? pendingX : origX;
    const curY = pendingY !== undefined ? pendingY : origY;

    const base = data.base_stats || {};
    const raw = data.raw_fields || {};
    const pickStat = (k) => (base[k] !== undefined ? base[k] : (raw[k] !== undefined ? raw[k] : 0));

    const nameStrref = Number(raw.string_name || data.name_strref || 0);
    const descStrref = Number(raw.string_description || data.desc_strref || 0);
    const autoWord = tTree("tree_ed_auto");
    const nameStrrefHint = nameStrref > 0 ? ("string_name = " + nameStrref) : ("string_name = " + autoWord);
    const descStrrefHint = descStrref > 0 ? ("string_description = " + descStrref) : ("string_description = " + autoWord);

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
        const opts = ['<option value="0"' + (cur === 0 ? " selected" : "") + '>' + escAttr(tTree("tree_ed_no_req")) + '</option>'];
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
        const opts = ['<option value="0"' + (cur === 0 ? " selected" : "") + '>' + escAttr(tTree("tree_ed_no_up")) + '</option>'];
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
            '<div class="da-editor-section-title da-editor-sec-row">' +
            '<span>' + escAttr(tTree("tree_ed_up_sec")) + '</span>' +
            '<button type="button" id="createUpgradeBtn" class="da-nav-btn py-0 px-2 da-editor-mini-btn">' + escAttr(tTree("tree_ed_up_new_btn")) + '</button>' +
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

    const intGridHtml = ['<div class="da-editor-grid-3">'];
    for (let idx = 1; idx <= 3; idx++) {
        const key = "int_" + idx;
        intGridHtml.push(
            '<div><label class="da-gothic-label">' + key + '</label>' +
            '<input type="number" step="1" id="edInt' + idx + '" class="da-gothic-input" value="' + pickStat(key) + '"></div>'
        );
    }
    intGridHtml.push('</div>');

    const passiveGridHtml = [
        '<div class="da-editor-section-title da-editor-sec-row">' +
        '<span>' + escAttr(tTree("tree_ed_pas_sec")) + '</span>' +
        '<div class="d-flex gap-2">' +
        '<button type="button" id="browsePassivesBtn" class="da-nav-btn py-0 px-2 da-editor-mini-btn">' + escAttr(tTree("tree_ed_browse_btn")) + '</button>' +
        '<button type="button" id="createCustomPassiveBtn" class="da-nav-btn py-0 px-2 da-editor-mini-btn">' + escAttr(tTree("tree_ed_pas_new_btn")) + '</button>' +
        '</div>' +
        '</div>',
        '<div class="da-editor-grid-2">'
    ];
    for (let idx = 1; idx <= 10; idx++) {
        const key = "passive_" + idx;
        const pVal = Number(pickStat(key) || 0);
        const pInfo = pVal > 0 ? PASSIVES_MAP[String(pVal)] : null;
        const hint = pInfo ? escAttr(pInfo.summary) : "—";
        passiveGridHtml.push(
            '<div><label class="da-gothic-label">' + key + ' <span id="edPassiveHint' + idx + '" class="da-tree-info-text">(' + hint + ')</span></label>' +
            '<input type="number" step="1" id="edPassive' + idx + '" data-pidx="' + idx + '" class="da-gothic-input" value="' + pVal + '"></div>'
        );
    }
    passiveGridHtml.push('</div>');

    const aoePriVal = Number(raw.aoe_primary || 0);
    const aoeSecVal = Number(raw.aoe_secondary || 0);
    const describeAoe = (val) => {
        if (!val) return "—";
        const info = PERSISTENT_MAP[String(val)];
        return info ? info.summary : ("ID " + val);
    };
    const aoeGridHtml = [
        '<div class="da-editor-section-title da-editor-sec-row">' +
        '<span>' + escAttr(tTree("tree_ed_aoe_sec")) + '</span>' +
        '<div class="d-flex gap-2">' +
        '<button type="button" id="browsePersistentBtn" class="da-nav-btn py-0 px-2 da-editor-mini-btn">' + escAttr(tTree("tree_ed_browse_btn")) + '</button>' +
        '<button type="button" id="createCustomPersistentBtn" class="da-nav-btn py-0 px-2 da-editor-mini-btn">' + escAttr(tTree("tree_ed_aoe_new_btn")) + '</button>' +
        '</div>' +
        '</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">aoe_primary <span id="edAoePriHint" class="da-tree-info-text">(' + escAttr(describeAoe(aoePriVal)) + ')</span></label>' +
        '<input type="number" step="1" id="edAoePrimary" class="da-gothic-input" value="' + aoePriVal + '"></div>',
        '<div><label class="da-gothic-label">aoe_secondary <span id="edAoeSecHint" class="da-tree-info-text">(' + escAttr(describeAoe(aoeSecVal)) + ')</span></label>' +
        '<input type="number" step="1" id="edAoeSecondary" class="da-gothic-input" value="' + aoeSecVal + '"></div>',
        '</div>'
    ];

        inspectorContent.innerHTML = "";
    const formRoot = document.createElement("div");
    formRoot.className = "da-editor-form";

    const addSectionHeader = (titleKey, buttons = []) => {
        const sec = document.createElement("div");
        sec.className = "da-editor-section-title" + (buttons.length ? " da-editor-sec-row" : "");
        const sp = document.createElement("span");
        sp.textContent = tTree(titleKey);
        sec.appendChild(sp);
        if (buttons.length === 1) {
            sec.appendChild(buttons[0]);
        } else if (buttons.length > 1) {
            const grp = document.createElement("div");
            grp.className = "d-flex gap-2";
            buttons.forEach((b) => grp.appendChild(b));
            sec.appendChild(grp);
        }
        formRoot.appendChild(sec);
    };

    const makeMiniBtn = (id, textKey) => {
        const b = document.createElement("button");
        b.type = "button";
        b.id = id;
        b.className = "da-nav-btn py-0 px-2 da-editor-mini-btn";
        b.textContent = tTree(textKey);
        return b;
    };

    const makeGrid = (cols, cells) => {
        const g = document.createElement("div");
        g.className = "da-editor-grid-" + cols;
        cells.forEach((c) => g.appendChild(c));
        formRoot.appendChild(g);
    };

    const makeField = (labelText, controlEl, hintId = "", hintText = "") => {
        const wrap = document.createElement("div");
        const lbl = document.createElement("label");
        lbl.className = "da-gothic-label";
        lbl.textContent = labelText + " ";
        if (hintId) {
            const hSpan = document.createElement("span");
            hSpan.id = hintId;
            hSpan.className = "da-tree-info-text";
            hSpan.textContent = "(" + hintText + ")";
            lbl.appendChild(hSpan);
        }
        wrap.appendChild(lbl);
        wrap.appendChild(controlEl);
        return wrap;
    };

    const makeInput = (id, type, val, step = "") => {
        const inp = document.createElement("input");
        inp.type = type;
        inp.id = id;
        inp.className = "da-gothic-input";
        if (step) inp.step = step;
        inp.value = String(val);
        return inp;
    };

    const makeSelect = (id, optionsList, selectedVal) => {
        const sel = document.createElement("select");
        sel.id = id;
        sel.className = "da-gothic-select";
        optionsList.forEach(([v, txt, disabled = false]) => {
            const opt = document.createElement("option");
            opt.value = String(v);
            opt.textContent = txt;
            if (disabled) opt.disabled = true;
            if (String(v) === String(selectedVal)) opt.selected = true;
            sel.appendChild(opt);
        });
        return sel;
    };

    addSectionHeader("tree_ed_main_sec", [makeMiniBtn("fillByAnalogyBtn", "tree_ed_analogy_btn")]);
    makeGrid(2, [
        makeField(tTree("tree_ed_name_lbl") + " (" + nameStrrefHint + ")", makeInput("edName", "text", data.name || "")),
        makeField(tTree("tree_ed_label_lbl"), makeInput("edLabel", "text", data.label || ""))
    ]);

    const curShapeVal = (data.is_upgrade || Number(data.type_use) === 4 || data.shape === "upgrade")
        ? "upgrade"
        : (data.shape || "active");
    makeGrid(2, [
        makeField(tTree("tree_ed_icon_lbl"), makeInput("edIcon", "text", data.icon || "")),
        makeField(tTree("tree_ed_shape_lbl"), makeSelect("edShape", [
            ["active", tTree("tree_ed_shape_active"), false],
            ["passive", tTree("tree_ed_shape_passive"), false],
            ["modal", tTree("tree_ed_shape_modal"), false],
            ["upgrade", tTree("tree_ed_shape_upgrade"), false],
            ["root", tTree("tree_ed_shape_root"), true]
        ], curShapeVal))
    ]);

    addSectionHeader("tree_ed_pos_sec");
    makeGrid(2, [
        makeField(tTree("tree_ed_x_lbl"), makeInput("edX", "number", curX)),
        makeField(tTree("tree_ed_y_lbl"), makeInput("edY", "number", curY))
    ]);

    const reqOpts = [["0", tTree("tree_ed_no_req"), false]];
    schoolPeers.forEach((p) => reqOpts.push([p.id, p.name + " (" + p.label + " · ID " + p.id + ")", false]));
    makeGrid(2, [
        makeField(tTree("tree_ed_req1_lbl"), makeSelect("edReq1", reqOpts, data.req_1 || 0)),
        makeField(tTree("tree_ed_req2_lbl"), makeSelect("edReq2", reqOpts, data.req_2 || 0))
    ]);

    if (!data.is_upgrade && (data.shape === "active" || data.shape === "modal")) {
        addSectionHeader("tree_ed_up_sec", [makeMiniBtn("createUpgradeBtn", "tree_ed_up_new_btn")]);
        const upOpts = [["0", tTree("tree_ed_no_up"), false]];
        upgradePeers.forEach((u) => upOpts.push([u.id, u.name + " (ID " + u.id + ")", false]));
        const upCells = [];
        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            upCells.push(makeField("upgrade_" + uIdx, makeSelect("edUpgrade" + uIdx, upOpts, raw["upgrade_" + uIdx] || 0)));
        }
        makeGrid(2, upCells);
    }

    makeGrid(2, [
        makeField(tTree("tree_ed_lvl_lbl"), makeInput("edLvl", "number", data.prereq_level || 0)),
        makeField(tTree("tree_ed_inv_lbl"), makeInput("edInv", "number", data.prereq_investment || 0))
    ]);

    addSectionHeader("tree_ed_mech_sec");
    makeGrid(2, [
        makeField(tTree("tree_ed_cost_lbl"), makeInput("edCost", "number", pickStat("cost"), "0.1")),
        makeField(tTree("tree_ed_cd_lbl"), makeInput("edCd", "number", pickStat("cooldown"), "0.1"))
    ]);

    const fCells = [];
    for (let idx = 1; idx <= 12; idx++) {
        const key = "float_" + idx;
        const val = idx <= 2 ? (data[key] ?? pickStat(key)) : pickStat(key);
        fCells.push(makeField(key, makeInput("edFloat" + idx, "number", val, "0.1")));
    }
    makeGrid(3, fCells);

    const iCells = [];
    for (let idx = 1; idx <= 3; idx++) {
        const key = "int_" + idx;
        iCells.push(makeField(key, makeInput("edInt" + idx, "number", pickStat(key), "1")));
    }
    makeGrid(3, iCells);

    addSectionHeader("tree_ed_pas_sec", [
        makeMiniBtn("browsePassivesBtn", "tree_ed_browse_btn"),
        makeMiniBtn("createCustomPassiveBtn", "tree_ed_pas_new_btn")
    ]);
    const pCells = [];
    for (let idx = 1; idx <= 10; idx++) {
        const key = "passive_" + idx;
        const pVal = Number(pickStat(key) || 0);
        const pInfo = pVal > 0 ? PASSIVES_MAP[String(pVal)] : null;
        const inp = makeInput("edPassive" + idx, "number", pVal, "1");
        inp.dataset.pidx = String(idx);
        pCells.push(makeField(key, inp, "edPassiveHint" + idx, pInfo ? pInfo.summary : "—"));
    }
    makeGrid(2, pCells);

    addSectionHeader("tree_ed_aoe_sec", [
        makeMiniBtn("browsePersistentBtn", "tree_ed_browse_btn"),
        makeMiniBtn("createCustomPersistentBtn", "tree_ed_aoe_new_btn")
    ]);
    makeGrid(2, [
        makeField("aoe_primary", makeInput("edAoePrimary", "number", aoePriVal, "1"), "edAoePriHint", describeAoe(aoePriVal)),
        makeField("aoe_secondary", makeInput("edAoeSecondary", "number", aoeSecVal, "1"), "edAoeSecHint", describeAoe(aoeSecVal))
    ]);

    const descArea = document.createElement("textarea");
    descArea.id = "edDesc";
    descArea.rows = 3;
    descArea.className = "da-gothic-textarea da-editor-desc-area";
    descArea.value = data.description || "";
    formRoot.appendChild(makeField(tTree("tree_ed_desc_lbl") + " (" + descStrrefHint + ")", descArea));

    const actionsRow = document.createElement("div");
    actionsRow.className = "da-editor-actions-row";
    const mkActionBtn = (id, textKey, extraCls = "") => {
        const b = document.createElement("button");
        b.type = "button";
        b.id = id;
        b.className = ("da-nav-btn flex-fill " + extraCls).trim();
        b.textContent = tTree(textKey);
        return b;
    };
    actionsRow.appendChild(mkActionBtn("saveAbilityBtn", "tree_ed_save_db"));
    if (!data.is_custom && data.in_module_db) {
        actionsRow.appendChild(mkActionBtn("resetBaseAbilityBtn", "tree_ed_reset_base", "text-danger"));
    }
    actionsRow.appendChild(mkActionBtn("cancelEditBtn", "tree_modal_cancel"));
    formRoot.appendChild(actionsRow);

    inspectorContent.appendChild(formRoot);

    const nodeEl = document.querySelector('.da-node[data-node-id="' + data.id + '"]');

    bindPassivesEditorTools();
    bindPersistentEditorTools(data);

    const createUpgradeBtn = document.getElementById("createUpgradeBtn");
    const edShapeSelect = document.getElementById("edShape");

    const syncShapeAndUpgradesState = () => {
        const selfIsUpgrade = Boolean(data.is_upgrade || Number(data.type_use) === 4);
        const selfIsRoot = Boolean(
            data.shape === "root" ||
            String(data.label || "").endsWith("_ROOT") ||
            Number((data.raw_fields || {}).gui_type_id || 0) > 0
        );
        if ((selfIsUpgrade || selfIsRoot) && edShapeSelect) {
            edShapeSelect.value = selfIsUpgrade ? "upgrade" : "root";
            edShapeSelect.disabled = true;
            edShapeSelect.style.opacity = "0.65";
            edShapeSelect.title = selfIsUpgrade
                ? tTree("tree_ed_lock_up")
                : tTree("tree_ed_lock_root");
        }
        let hasAnyUpgrade = false;
        let hasFreeSlot = false;
        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            const sEl = document.getElementById("edUpgrade" + uIdx);
            if (!sEl) continue;
            if (Number(sEl.value) > 0) hasAnyUpgrade = true;
            else hasFreeSlot = true;
        }
        if (!hasAnyUpgrade) {
            hasAnyUpgrade = Object.values(NODES_BY_ID).some(
                (n) => (n.is_upgrade || Number(n.type_use) === 4) && Number(n.req_1) === Number(data.id)
            );
        }

        const currentShape = edShapeSelect ? edShapeSelect.value : data.shape;
        const canHoldUpgrades = currentShape === "active" || currentShape === "modal";

        if (!selfIsUpgrade && !selfIsRoot && edShapeSelect) {
            Array.from(edShapeSelect.options).forEach((opt) => {
                if (opt.value === "upgrade" || opt.value === "root") {
                    opt.disabled = true;
                } else if (opt.value === "passive") {
                    opt.disabled = hasAnyUpgrade;
                }
            });
            edShapeSelect.title = hasAnyUpgrade ? tTree("tree_ed_lock_pas") : "";
        }

        for (let uIdx = 1; uIdx <= 4; uIdx++) {
            const sEl = document.getElementById("edUpgrade" + uIdx);
            if (sEl) {
                sEl.disabled = !canHoldUpgrades;
                sEl.style.opacity = canHoldUpgrades ? "1" : "0.45";
            }
        }
        if (createUpgradeBtn) {
            const allowCreate = canHoldUpgrades && hasFreeSlot;
            createUpgradeBtn.disabled = !allowCreate;
            createUpgradeBtn.style.opacity = allowCreate ? "1" : "0.45";
            createUpgradeBtn.style.cursor = allowCreate ? "pointer" : "not-allowed";
            createUpgradeBtn.title = !canHoldUpgrades
                ? tTree("tree_ed_up_pas_deny")
                : (hasFreeSlot ? "" : tTree("tree_ed_up_full"));
        }
    };

    bindFillByAnalogyTool(data, () => syncShapeAndUpgradesState());
    syncShapeAndUpgradesState();
    if (edShapeSelect) edShapeSelect.addEventListener("change", syncShapeAndUpgradesState);
    for (let uIdx = 1; uIdx <= 4; uIdx++) {
        const sEl = document.getElementById("edUpgrade" + uIdx);
        if (sEl) sEl.addEventListener("change", syncShapeAndUpgradesState);
    }

    if (createUpgradeBtn) {
        createUpgradeBtn.addEventListener("click", async () => {
            if (edShapeSelect && edShapeSelect.value !== "active" && edShapeSelect.value !== "modal") return;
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
                title: tTree("tree_ed_up_dlg_title", {slot: targetSlot}),
                message: tTree("tree_ed_up_dlg_msg", {name: data.name}),
                fields: [{
                    name: "name",
                    label: tTree("tree_ed_up_dlg_lbl"),
                    defaultValue: data.name + " II",
                    placeholder: tTree("tree_ed_up_dlg_ph")
                }],
                okText: tTree("tree_ed_up_new_btn")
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
            const offsets = [{sx: 1, sy: -1}, {sx: 1, sy: 1}, {sx: -1, sy: -1}, {sx: -1, sy: 1}];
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
                const upImg = document.createElement("img");
                upImg.src = "/static/img/" + (createdUp.icon || "ico_attack") + ".png";
                upImg.alt = createdUp.name;
                upEl.appendChild(upImg);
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

            const updatedRaw = {...(data.raw_fields || {})};
            for (let uIdx = 1; uIdx <= 4; uIdx++) {
                const sEl = document.getElementById("edUpgrade" + uIdx);
                if (sEl) updatedRaw["upgrade_" + uIdx] = parseInt(sEl.value, 10) || 0;
            }
            data.raw_fields = updatedRaw;
            NODES_BY_ID[data.id] = data;

            await fetch("/api/tree/ability/" + data.id, {
                method: "PUT",
                headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                body: JSON.stringify({
                    module_uid: ACTIVE_MODULE_UID,
                    raw_fields: updatedRaw
                })
            });

            isEditorDirty = true;
            syncShapeAndUpgradesState();
        });
    }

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
            inp.value = String(Number((cur + dir * stepVal).toFixed(decimals)));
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
        if (nodeEl) rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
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
        if (nodeEl) rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        data.req_1 = origReq1;
        data.req_2 = origReq2;
        openAbilityInspector(data);
    });

    const resetBaseBtn = document.getElementById("resetBaseAbilityBtn");
    if (resetBaseBtn) {
        resetBaseBtn.addEventListener("click", async () => {
            const ok = await openGothicDialog({
                title: tTree("tree_ed_reset_dlg_title"),
                message: tTree("tree_ed_reset_dlg_msg", {name: data.name}),
                okText: tTree("tree_ed_reset_dlg_btn"),
                danger: true
            });
            if (!ok) return;
            const resp = await fetch(
                "/api/tree/ability/" + data.id + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID) + "&reset=1",
                {method: "DELETE", headers: {"X-CSRFToken": csrfToken}}
            );
            const resData = await resp.json().catch(() => ({}));
            if (!resp.ok || !resData.node) return;

            isEditorDirty = false;
            delete dirtyCoords[data.id];
            delete origCoordsSnapshot[data.id];

            const restored = resData.node;
            NODES_BY_ID[restored.id] = restored;

            if (nodeEl) {
                const isUp = Boolean(restored.is_upgrade || restored.shape === "upgrade" || Number(restored.type_use) === 4);
                const parentNode = isUp ? NODES_BY_ID[String(restored.req_1)] : null;
                const visualShape = isUp ? (parentNode ? parentNode.shape : "active") : (restored.shape || "active");
                nodeEl.className = "da-node shape-" + visualShape + (isUp ? " is-upgrade" : "") + " selected";
                setNodePosition(nodeEl, restored.x, restored.y);
                nodeEl.title = restored.name + " (" + restored.label + ")";
                const imgEl = nodeEl.querySelector("img");
                if (imgEl && restored.icon) imgEl.src = "/static/img/" + restored.icon + ".png";
                rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
            }

            openAbilityInspector(restored);
            balanceResultBox.innerHTML = `<span class="da-tree-info-text">${tTree("tree_ed_reset_done")}</span>`;
        });
    }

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
            const uid = uSel ? (parseInt(uSel.value, 10) || 0) : 0;
            extraRaw["upgrade_" + uIdx] = (uid > 0 && NODES_BY_ID[String(uid)] && !pendingDeletes.has(uid)) ? uid : 0;
        }

        const edAoePri = document.getElementById("edAoePrimary");
        const edAoeSec = document.getElementById("edAoeSecondary");
        extraRaw.aoe_primary = edAoePri ? (parseInt(edAoePri.value, 10) || 0) : 0;
        extraRaw.aoe_secondary = edAoeSec ? (parseInt(edAoeSec.value, 10) || 0) : 0;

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

        balanceResultBox.innerHTML = `<span class="text-da-muted">${tTree("tree_ed_saving_db")}</span>`;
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
            balanceResultBox.innerHTML = `<span class="text-danger">${res.error || tTree("tree_mod_save_err")}</span>`;
            return;
        }

        isEditorDirty = false;
        const updatedNode = res.node;
        NODES_BY_ID[updatedNode.id] = updatedNode;

        if (nodeEl) {
            const isUp = Boolean(updatedNode.is_upgrade || updatedNode.shape === "upgrade" || Number(updatedNode.type_use) === 4);
            const parentNode = isUp ? NODES_BY_ID[String(updatedNode.req_1)] : null;
            const visualShape = isUp ? (parentNode ? parentNode.shape : "active") : (updatedNode.shape || "active");
            nodeEl.className = "da-node shape-" + visualShape + (isUp ? " is-upgrade" : "") + " is-in-module selected";
            setNodePosition(nodeEl, updatedNode.x, updatedNode.y);
            nodeEl.title = updatedNode.name + " (" + updatedNode.label + ")";
            const imgEl = nodeEl.querySelector("img");
            if (imgEl && updatedNode.icon) imgEl.src = "/static/img/" + updatedNode.icon + ".png";
            if (!isUp) {
                Object.values(NODES_BY_ID).forEach((child) => {
                    if ((child.is_upgrade || Number(child.type_use) === 4) && Number(child.req_1) === Number(updatedNode.id)) {
                        child.shape = visualShape;
                        const childEl = document.querySelector('.da-node[data-node-id="' + child.id + '"]');
                        if (childEl) childEl.className = "da-node shape-" + visualShape + " is-upgrade";
                    }
                });
            }
            const cardEl = nodeEl.closest(".da-school-card");
            if (updatedNode.shape === "root" && cardEl) {
                const schoolTitleEl = cardEl.querySelector(".da-school-title");
                if (schoolTitleEl) {
                    const specBadge = schoolTitleEl.querySelector(".da-school-spec-badge");
                    schoolTitleEl.textContent = updatedNode.name + " ";
                    if (specBadge) schoolTitleEl.appendChild(specBadge);
                }
            }
            rebuildSchoolEdges(cardEl);
        }

        openAbilityInspector(updatedNode);
        balanceResultBox.innerHTML = `<span class="da-tree-info-text">${tTree("tree_ed_saved_db")}</span>`;
    });
}
