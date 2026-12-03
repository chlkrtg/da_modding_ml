/** Редактор способностей (abi_base, связи, улучшения upgrade_1..4, сброс и сохранение) */

/* global bindPassivesEditorTools, bindPersistentEditorTools, bindFillByAnalogyTool */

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

    const nameStrref = Number(raw.string_name || data.name_strref || 0);
    const descStrref = Number(raw.string_description || data.desc_strref || 0);
    const nameStrrefHint = nameStrref > 0 ? ("string_name = " + nameStrref) : "string_name = авто";
    const descStrrefHint = descStrref > 0 ? ("string_description = " + descStrref) : "string_description = авто";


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
        '<div class="da-editor-section-title" style="display:flex;justify-content:space-between;align-items:center;gap:6px;">' +
        '<span>Пассивные эффекты (passive_1..10)</span>' +
        '<div style="display:flex;gap:6px;">' +
        '<button type="button" id="browsePassivesBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">Справочник</button>' +
        '<button type="button" id="createCustomPassiveBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">+ Своя пассивка</button>' +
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
            '<div><label class="da-gothic-label">' + key + ' <span id="edPassiveHint' + idx + '" style="color:#8ecae6;">(' + hint + ')</span></label>' +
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
        '<div class="da-editor-section-title" style="display:flex;justify-content:space-between;align-items:center;gap:6px;">' +
        '<span>Область действия (persistent.gda)</span>' +
        '<div style="display:flex;gap:6px;">' +
        '<button type="button" id="browsePersistentBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">Справочник</button>' +
        '<button type="button" id="createCustomPersistentBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">+ Своя область</button>' +
        '</div>' +
        '</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">aoe_primary <span id="edAoePriHint" style="color:#8ecae6;">(' + escAttr(describeAoe(aoePriVal)) + ')</span></label>' +
        '<input type="number" step="1" id="edAoePrimary" class="da-gothic-input" value="' + aoePriVal + '"></div>',
        '<div><label class="da-gothic-label">aoe_secondary <span id="edAoeSecHint" style="color:#8ecae6;">(' + escAttr(describeAoe(aoeSecVal)) + ')</span></label>' +
        '<input type="number" step="1" id="edAoeSecondary" class="da-gothic-input" value="' + aoeSecVal + '"></div>',
        '</div>'
    ];

    inspectorContent.innerHTML = [
        '<div class="da-editor-form">',
        '<div class="da-editor-section-title" style="display:flex;justify-content:space-between;align-items:center;gap:6px;">' +
        '<span>Основные сведения</span>' +
        '<button type="button" id="fillByAnalogyBtn" class="da-nav-btn py-0 px-2" style="font-size:0.75rem;">Заполнить по аналогии</button>' +
        '</div>',
        '<div class="da-editor-grid-2">',
        '<div><label class="da-gothic-label">Название (' + nameStrrefHint + ')</label>',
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
        '<option value="root" disabled' + ((!data.is_upgrade && Number(data.type_use) !== 4 && data.shape === "root") ? " selected" : "") + '>Корень школы</option>',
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
        passiveGridHtml.join(""),
        aoeGridHtml.join(""),

        '<div><label class="da-gothic-label">Описание (' + descStrrefHint + ')</label>',
        '<textarea id="edDesc" rows="3" class="da-gothic-textarea" style="resize: vertical; min-height: 250px;">' + escAttr(data.description) + '</textarea></div>',

        '<div style="display: flex; gap: 10px; margin-top: 6px;">',
        '<button type="button" id="saveAbilityBtn" class="da-nav-btn" style="flex: 1;">Сохранить в БД</button>',
        (!data.is_custom && data.in_module_db)
            ? '<button type="button" id="resetBaseAbilityBtn" class="da-nav-btn text-danger" style="flex: 1;">Сбросить к базовой</button>'
            : '',
        '<button type="button" id="cancelEditBtn" class="da-nav-btn" style="flex: 1;">Отмена</button>',
        '</div>',
        '</div>'
    ].join("");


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
                ? "Форму существующего улучшения изменить нельзя"
                : "Форму корневого узла ветки изменить нельзя";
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
            edShapeSelect.title = hasAnyUpgrade
                ? "Нельзя перевести в пассивную: сначала отвяжите или удалите улучшения (upgrade_1..4)"
                : "";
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
                ? "Пассивная способность не может иметь улучшений"
                : (hasFreeSlot ? "" : "Заняты все 4 слота улучшений (upgrade_1..4)");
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
                title: "Новое улучшение способности (" + targetSlot + "/4)",
                message: "Улучшение будет привязано к «" + data.name + "» и размещено вдоль её грани:",
                fields: [{
                    name: "name",
                    label: "Название улучшения",
                    defaultValue: data.name + " II",
                    placeholder: "Усиленный удар"
                }],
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
                title: "Сброс к базовой кампании",
                message: "Удалить изменения «" + data.name + "» из этого модуля? Способность вернётся к оригиналу и больше не попадёт в экспорт.",
                okText: "Сбросить",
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
            balanceResultBox.innerHTML = '<span style="color:#8ecae6;">Способность сброшена к базовой кампании</span>';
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
        balanceResultBox.innerHTML = '<span style="color:#8ecae6;">Изменения сохранены в БД</span>';
    });
}


