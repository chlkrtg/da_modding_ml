/** Модальные окна создания и справочники пассивок (passive_abilities) и областей (persistent) */

function bindPassivesEditorTools() {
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
        createPassiveBtn.addEventListener("click", () => {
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
                if (targetHint) targetHint.textContent = "(" + res.passive.summary + ")";
            };
        });
    }

    const browsePassivesBtn = document.getElementById("browsePassivesBtn");
    if (browsePassivesBtn) {
        browsePassivesBtn.addEventListener("click", () => {
            const modal = document.getElementById("daGothicModal");
            const modalBox = modal.querySelector(".da-gothic-modal-box");
            const titleEl = document.getElementById("daModalTitle");
            const msgEl = document.getElementById("daModalMessage");
            const inputsEl = document.getElementById("daModalInputs");
            const okBtn = document.getElementById("daModalOkBtn");
            const cancelBtn = document.getElementById("daModalCancelBtn");
            const closeBtn = document.getElementById("daModalCloseBtn");

            if (modalBox) modalBox.classList.add("da-gothic-modal-box--wide");
            titleEl.textContent = "Справочник пассивных эффектов (passive_abilities)";
            msgEl.textContent = "Нажмите на пассивку, чтобы подставить её ID в выбранный слот способности:";
            okBtn.style.display = "none";
            cancelBtn.textContent = "Закрыть";

            inputsEl.style.display = "flex";
            inputsEl.innerHTML =
                '<div class="da-passive-toolbar">' +
                '<input type="text" id="passiveSearchInput" class="da-gothic-input" placeholder="Поиск по ID или характеристике...">' +
                '<select id="passiveTargetSlotSelect" class="da-gothic-select">' +
                Array.from({length: 10}, (_, i) => '<option value="' + (i + 1) + '">Слот passive_' + (i + 1) + '</option>').join("") +
                '</select>' +
                '</div>' +
                '<label class="da-export-check-row da-passive-filter-row">' +
                '<input type="checkbox" id="passiveOnlyCustomCheck">' +
                '<span>Показать только мои пассивки (модуля)</span>' +
                '</label>' +
                '<div id="passiveCatalogList" class="da-passive-catalog-list"></div>';

            const closeCatalog = () => {
                modal.style.display = "none";
                if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
                okBtn.style.display = "";
                cancelBtn.textContent = "Отмена";
                cancelBtn.onclick = null;
                closeBtn.onclick = null;
            };
            cancelBtn.onclick = closeCatalog;
            closeBtn.onclick = closeCatalog;

            const renderCatalog = () => {
                const q = (document.getElementById("passiveSearchInput").value || "").trim().toLowerCase();
                const onlyCustom = document.getElementById("passiveOnlyCustomCheck").checked;
                const listEl = document.getElementById("passiveCatalogList");
                const items = Object.values(PASSIVES_MAP)
                    .filter((p) => {
                        if (onlyCustom && !p.is_custom) return false;
                        if (!q) return true;
                        return String(p.id).includes(q) || String(p.summary || "").toLowerCase().includes(q);
                    })
                    .sort((a, b) => Number(b.is_custom) - Number(a.is_custom) || Number(a.id) - Number(b.id))
                    .slice(0, 120);

                if (!items.length) {
                    listEl.innerHTML = '<div class="text-da-muted small">Ничего не найдено.</div>';
                    return;
                }

                listEl.innerHTML = items.map((p) =>
                    '<div class="da-export-card da-passive-item">' +
                    '<div class="da-passive-item-body" data-pick-passive="' + p.id + '">' +
                    '<strong class="text-gold">ID ' + p.id + '</strong> — ' + escAttr(p.summary) +
                    (p.is_custom ? ' <span class="da-passive-custom-badge">[МОЯ]</span>' : '') +
                    '</div>' +
                    (p.is_custom
                        ? '<button type="button" class="da-nav-btn py-0 px-2 text-danger" data-del-passive="' + p.id + '">✕</button>'
                        : '') +
                    '</div>'
                ).join("");

                listEl.querySelectorAll("[data-pick-passive]").forEach((row) => {
                    row.addEventListener("click", () => {
                        const pid = row.dataset.pickPassive;
                        const slotIdx = parseInt(document.getElementById("passiveTargetSlotSelect").value, 10) || 1;
                        const targetInp = document.getElementById("edPassive" + slotIdx);
                        const targetHint = document.getElementById("edPassiveHint" + slotIdx);
                        if (targetInp) {
                            targetInp.value = pid;
                            isEditorDirty = true;
                        }
                        if (targetHint && PASSIVES_MAP[pid]) {
                            targetHint.textContent = "(" + PASSIVES_MAP[pid].summary + ")";
                        }
                        closeCatalog();
                    });
                });

                listEl.querySelectorAll("[data-del-passive]").forEach((delBtn) => {
                    delBtn.addEventListener("click", async (ev) => {
                        ev.stopPropagation();
                        const pid = delBtn.dataset.delPassive;
                        const resp = await fetch(
                            "/api/modules/" + encodeURIComponent(ACTIVE_MODULE_UID) + "/passives/" + pid,
                            {method: "DELETE", headers: {"X-CSRFToken": csrfToken}}
                        );
                        if (resp.ok) {
                            delete PASSIVES_MAP[pid];
                            renderCatalog();
                        }
                    });
                });
            };

            document.getElementById("passiveSearchInput").addEventListener("input", renderCatalog);
            document.getElementById("passiveOnlyCustomCheck").addEventListener("change", renderCatalog);
            renderCatalog();

            modal.style.zIndex = "20000";
            modal.style.display = "flex";
        });
    }
}

function bindPersistentEditorTools(data) {
    const syncAoeHint = (inpId, hintId, isPri) => {
        const inp = document.getElementById(inpId);
        const hint = document.getElementById(hintId);
        if (!inp || !hint) return;
        inp.addEventListener("input", () => {
            const v = parseInt(inp.value, 10) || 0;
            if ((data.is_upgrade || Number(data.type_use) === 4) && Number(data.req_1) > 0) {
                const pNode = NODES_BY_ID[String(data.req_1)];
                const pBase = Number((pNode && pNode.raw_fields && pNode.raw_fields[isPri ? "aoe_primary" : "aoe_secondary"]) || 0);
                const sumId = pBase + v;
                const sumInfo = PERSISTENT_MAP[String(sumId)];
                hint.textContent = v === 0
                    ? "(—)"
                    : ("(" + pBase + "+" + v + "=" + sumId + (sumInfo ? (" · " + sumInfo.summary) : "") + ")");
                return;
            }
            const info = PERSISTENT_MAP[String(v)];
            hint.textContent = info ? ("(" + info.summary + ")") : (v > 0 ? ("(ID " + v + ")") : "(—)");
        });
    };
    syncAoeHint("edAoePrimary", "edAoePriHint", true);
    syncAoeHint("edAoeSecondary", "edAoeSecHint", false);

    const createPersistentBtn = document.getElementById("createCustomPersistentBtn");
    if (createPersistentBtn) {
        createPersistentBtn.addEventListener("click", () => {
            const modal = document.getElementById("daGothicModal");
            const titleEl = document.getElementById("daModalTitle");
            const msgEl = document.getElementById("daModalMessage");
            const inputsEl = document.getElementById("daModalInputs");
            const okBtn = document.getElementById("daModalOkBtn");
            const cancelBtn = document.getElementById("daModalCancelBtn");
            const closeBtn = document.getElementById("daModalCloseBtn");

            titleEl.textContent = "Новая область действия (persistent.gda)";
            msgEl.textContent = "Укажите форму, радиус (в метрах) и при необходимости точный ID (для сложения с улучшением):";
            okBtn.textContent = "Создать и назначить";

            inputsEl.style.display = "flex";
            inputsEl.innerHTML =
                '<div><label class="da-gothic-label">Форма области (shape_type)</label>' +
                '<select id="newPersShapeSelect" class="da-gothic-select">' +
                '<option value="1">1 — Круг / Сфера</option>' +
                '<option value="2">2 — Сектор / Конус</option>' +
                '<option value="3">3 — Луч / Линия</option>' +
                '</select></div>' +
                '<div><label class="da-gothic-label">Радиус (в метрах, напр. 5.0)</label>' +
                '<input type="number" step="0.5" id="newPersRadiusInput" class="da-gothic-input" value="5"></div>' +
                '<div><label class="da-gothic-label">Точный ID (0 = авто 900001+)</label>' +
                '<input type="number" step="1" id="newPersIdInput" class="da-gothic-input" value="0"></div>' +
                '<div><label class="da-gothic-label">Назначить в поле</label>' +
                '<select id="newPersTargetSelect" class="da-gothic-select">' +
                '<option value="edAoePrimary">aoe_primary</option>' +
                '<option value="edAoeSecondary">aoe_secondary</option>' +
                '</select></div>';

            modal.style.zIndex = "20000";
            modal.style.display = "flex";

            const closeModal = () => {
                modal.style.display = "none";
                okBtn.onclick = null;
                cancelBtn.onclick = null;
                closeBtn.onclick = null;
            };
            cancelBtn.onclick = closeModal;
            closeBtn.onclick = closeModal;

            okBtn.onclick = async () => {
                const shapeType = parseInt(document.getElementById("newPersShapeSelect").value, 10) || 1;
                const radius = parseFloat(document.getElementById("newPersRadiusInput").value) || 0;
                const persistentId = parseInt(document.getElementById("newPersIdInput").value, 10) || 0;
                const targetId = document.getElementById("newPersTargetSelect").value;

                const resp = await fetch("/api/modules/" + encodeURIComponent(ACTIVE_MODULE_UID) + "/persistent", {
                    method: "POST",
                    headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
                    body: JSON.stringify({shape_type: shapeType, radius, persistent_id: persistentId})
                });
                const res = await resp.json();
                closeModal();
                if (!resp.ok || !res.persistent) return;

                PERSISTENT_MAP[String(res.persistent.id)] = res.persistent;
                const inpEl = document.getElementById(targetId);
                if (inpEl) {
                    inpEl.value = String(res.persistent.id);
                    inpEl.dispatchEvent(new Event("input", {bubbles: true}));
                    isEditorDirty = true;
                }
            };
        });
    }
    const browsePersistentBtn = document.getElementById("browsePersistentBtn");
    if (browsePersistentBtn) {
        browsePersistentBtn.addEventListener("click", () => {
            const modal = document.getElementById("daGothicModal");
            const modalBox = modal.querySelector(".da-gothic-modal-box");
            const titleEl = document.getElementById("daModalTitle");
            const msgEl = document.getElementById("daModalMessage");
            const inputsEl = document.getElementById("daModalInputs");
            const okBtn = document.getElementById("daModalOkBtn");
            const cancelBtn = document.getElementById("daModalCancelBtn");
            const closeBtn = document.getElementById("daModalCloseBtn");

            if (modalBox) modalBox.classList.add("da-gothic-modal-box--wide");
            titleEl.textContent = "Справочник областей действия (persistent.gda)";
            msgEl.textContent = "Нажмите на область, чтобы подставить её ID в выбранное поле:";
            okBtn.style.display = "none";
            cancelBtn.textContent = "Закрыть";

            inputsEl.style.display = "flex";
            inputsEl.innerHTML =
                '<div class="da-passive-toolbar">' +
                '<input type="text" id="persSearchInput" class="da-gothic-input" placeholder="Поиск по ID, форме или радиусу...">' +
                '<select id="persTargetFieldSelect" class="da-gothic-select">' +
                '<option value="edAoePrimary">В aoe_primary</option>' +
                '<option value="edAoeSecondary">В aoe_secondary</option>' +
                '</select>' +
                '</div>' +
                '<label class="da-export-check-row da-passive-filter-row">' +
                '<input type="checkbox" id="persOnlyCustomCheck">' +
                '<span>Показать только мои области (модуля)</span>' +
                '</label>' +
                '<div id="persCatalogList" class="da-passive-catalog-list"></div>';

            const closeCatalog = () => {
                modal.style.display = "none";
                if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
                okBtn.style.display = "";
                cancelBtn.textContent = "Отмена";
                cancelBtn.onclick = null;
                closeBtn.onclick = null;
            };
            cancelBtn.onclick = closeCatalog;
            closeBtn.onclick = closeCatalog;

            const renderCatalog = () => {
                const q = (document.getElementById("persSearchInput").value || "").trim().toLowerCase();
                const onlyCustom = document.getElementById("persOnlyCustomCheck").checked;
                const listEl = document.getElementById("persCatalogList");
                const items = Object.values(PERSISTENT_MAP)
                    .filter((p) => {
                        if (onlyCustom && !p.is_custom) return false;
                        if (!q) return true;
                        return String(p.id).includes(q) || String(p.summary || "").toLowerCase().includes(q);
                    })
                    .sort((a, b) => Number(b.is_custom) - Number(a.is_custom) || Number(a.id) - Number(b.id))
                    .slice(0, 150);

                if (!items.length) {
                    listEl.innerHTML = '<div class="text-da-muted small">Ничего не найдено.</div>';
                    return;
                }

                listEl.innerHTML = items.map((p) =>
                    '<div class="da-export-card da-passive-item">' +
                    '<div class="da-passive-item-body" data-pick-pers="' + p.id + '">' +
                    '<strong class="text-gold">ID ' + p.id + '</strong> — ' + escAttr(p.summary) +
                    (p.is_custom ? ' <span class="da-passive-custom-badge">[МОЯ]</span>' : '') +
                    '</div>' +
                    (p.is_custom
                        ? '<button type="button" class="da-nav-btn py-0 px-2 text-danger" data-del-pers="' + p.id + '">✕</button>'
                        : '') +
                    '</div>'
                ).join("");

                listEl.querySelectorAll("[data-pick-pers]").forEach((row) => {
                    row.addEventListener("click", () => {
                        const aid = row.dataset.pickPers;
                        const targetField = document.getElementById("persTargetFieldSelect").value;
                        const inpEl = document.getElementById(targetField);
                        if (inpEl) {
                            inpEl.value = aid;
                            inpEl.dispatchEvent(new Event("input", {bubbles: true}));
                            isEditorDirty = true;
                        }
                        closeCatalog();
                    });
                });

                listEl.querySelectorAll("[data-del-pers]").forEach((delBtn) => {
                    delBtn.addEventListener("click", async (ev) => {
                        ev.stopPropagation();
                        const aid = delBtn.dataset.delPers;
                        const resp = await fetch(
                            "/api/modules/" + encodeURIComponent(ACTIVE_MODULE_UID) + "/persistent/" + aid,
                            {method: "DELETE", headers: {"X-CSRFToken": csrfToken}}
                        );
                        if (resp.ok) {
                            delete PERSISTENT_MAP[aid];
                            renderCatalog();
                        }
                    });
                });
            };

            document.getElementById("persSearchInput").addEventListener("input", renderCatalog);
            document.getElementById("persOnlyCustomCheck").addEventListener("change", renderCatalog);
            renderCatalog();

            modal.style.zIndex = "20000";
            modal.style.display = "flex";
        });
    }
}
function bindFillByAnalogyTool(currentData, onAfterApply) {
    const btn = document.getElementById("fillByAnalogyBtn");
    if (!btn) return;

    btn.addEventListener("click", () => {
        const modal = document.getElementById("daGothicModal");
        const modalBox = modal.querySelector(".da-gothic-modal-box");
        const titleEl = document.getElementById("daModalTitle");
        const msgEl = document.getElementById("daModalMessage");
        const inputsEl = document.getElementById("daModalInputs");
        const okBtn = document.getElementById("daModalOkBtn");
        const cancelBtn = document.getElementById("daModalCancelBtn");
        const closeBtn = document.getElementById("daModalCloseBtn");

        const shapeSel = document.getElementById("edShape");
        const targetShape = shapeSel ? shapeSel.value : currentData.shape;
        const shapeNames = {
            active: "активных",
            passive: "пассивных",
            modal: "модальных",
            upgrade: "улучшений",
            root: "корневых"
        };

        if (modalBox) modalBox.classList.add("da-gothic-modal-box--wide");
        titleEl.textContent = "Заполнить по аналогии (" + (shapeNames[targetShape] || targetShape) + ")";
        msgEl.textContent = "Выберите способность того же типа из кампании или модуля, чтобы скопировать её механику и шаблон описания:";
        okBtn.style.display = "none";
        cancelBtn.textContent = "Закрыть";

        inputsEl.style.display = "flex";
        inputsEl.innerHTML =
            '<div class="da-passive-toolbar">' +
            '<input type="text" id="analogySearchInput" class="da-gothic-input" placeholder="Поиск по названию, Label или ID...">' +
            '</div>' +
            '<div style="display:flex;gap:14px;flex-wrap:wrap;">' +
            '<label class="da-export-check-row da-passive-filter-row"><input type="checkbox" id="analogyCopyDescCheck" checked><span>Копировать шаблон описания</span></label>' +
            '<label class="da-export-check-row da-passive-filter-row"><input type="checkbox" id="analogyCopyPassivesCheck" checked><span>Копировать пассивки и области</span></label>' +
            '<label class="da-export-check-row da-passive-filter-row"><input type="checkbox" id="analogyCopyIconCheck"><span>Копировать иконку</span></label>' +
            '</div>' +
            '<div id="analogyCatalogList" class="da-passive-catalog-list"></div>';

        const closeModal = () => {
            modal.style.display = "none";
            if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
            okBtn.style.display = "";
            cancelBtn.textContent = "Отмена";
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
        };
        cancelBtn.onclick = closeModal;
        closeBtn.onclick = closeModal;

        const isSameCategory = (nd) => {
            if (String(nd.id) === String(currentData.id)) return false;
            const ndIsUp = Boolean(nd.is_upgrade || nd.shape === "upgrade" || Number(nd.type_use) === 4);
            if (targetShape === "upgrade") return ndIsUp;
            if (ndIsUp) return false;
            return String(nd.shape) === String(targetShape);
        };

        const renderList = () => {
            const q = (document.getElementById("analogySearchInput").value || "").trim().toLowerCase();
            const listEl = document.getElementById("analogyCatalogList");
            const items = Object.values(NODES_BY_ID)
                .filter((nd) => {
                    if (!isSameCategory(nd)) return false;
                    if (!q) return true;
                    return String(nd.id).includes(q) ||
                        String(nd.name || "").toLowerCase().includes(q) ||
                        String(nd.label || "").toLowerCase().includes(q);
                })
                .sort((a, b) => Number(a.id) - Number(b.id));

            if (!items.length) {
                listEl.innerHTML = '<div class="text-da-muted small">Подходящих способностей не найдено.</div>';
                return;
            }

            listEl.innerHTML = items.map((nd) => {
                const subInfo = [
                    nd.cost ? ("Cost: " + nd.cost) : "",
                    nd.cooldown ? ("CD: " + nd.cooldown + "с") : "",
                    nd.float_1 ? ("float_1: " + nd.float_1) : ""
                ].filter(Boolean).join(" · ");
                return '<div class="da-export-card da-passive-item">' +
                    '<div class="da-passive-item-body" data-pick-analogy="' + nd.id + '">' +
                    '<strong class="text-gold">' + escAttr(nd.name) + '</strong> ' +
                    '<span class="text-da-muted small">(' + escAttr(nd.label) + ' · ID ' + nd.id + ')</span>' +
                    (subInfo ? ('<div class="small" style="color:#8ecae6;">' + escAttr(subInfo) + '</div>') : '') +
                    '</div></div>';
            }).join("");

            listEl.querySelectorAll("[data-pick-analogy]").forEach((row) => {
                row.addEventListener("click", () => {
                    const tpl = NODES_BY_ID[row.dataset.pickAnalogy];
                    if (!tpl) return;
                    const tplRaw = tpl.raw_fields || {};
                    const tplBase = tpl.base_stats || {};
                    const pick = (k) => (tplBase[k] !== undefined ? tplBase[k] : (tplRaw[k] !== undefined ? tplRaw[k] : (tpl[k] ?? 0)));

                    const setVal = (elId, v) => {
                        const el = document.getElementById(elId);
                        if (el) {
                            el.value = String(v);
                            el.dispatchEvent(new Event("input", {bubbles: true}));
                        }
                    };

                    setVal("edCost", pick("cost"));
                    setVal("edCd", pick("cooldown"));
                    setVal("edLvl", tpl.prereq_level || 0);
                    setVal("edInv", tpl.prereq_investment || 0);

                    for (let i = 1; i <= 12; i++) setVal("edFloat" + i, pick("float_" + i));
                    for (let i = 1; i <= 3; i++) setVal("edInt" + i, pick("int_" + i));

                    if (document.getElementById("analogyCopyPassivesCheck").checked) {
                        for (let i = 1; i <= 10; i++) setVal("edPassive" + i, pick("passive_" + i));
                        setVal("edAoePrimary", Number(tplRaw.aoe_primary || 0));
                        setVal("edAoeSecondary", Number(tplRaw.aoe_secondary || 0));
                    }
                    if (document.getElementById("analogyCopyDescCheck").checked && tpl.description) {
                        setVal("edDesc", tpl.description);
                    }
                    if (document.getElementById("analogyCopyIconCheck").checked && tpl.icon) {
                        setVal("edIcon", tpl.icon);
                    }

                    isEditorDirty = true;
                    if (typeof onAfterApply === "function") onAfterApply(tpl);
                    closeModal();
                });
            });
        };

        document.getElementById("analogySearchInput").addEventListener("input", renderList);
        renderList();

        modal.style.zIndex = "20000";
        modal.style.display = "flex";
    });
}
