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

            titleEl.textContent = tTree("tree_cat_pas_new_title");
            msgEl.textContent = tTree("tree_cat_pas_new_msg");
            okBtn.textContent = tTree("tree_cat_create_assign");
            okBtn.style.color = "";

            const optionsHtml = PROPERTIES_CATALOG.map(
                (p) => '<option value="' + p.id + '">' + escAttr(p.label) + '</option>'
            ).join("");

            const slotOpts = new Array();
            for (let i = 1; i <= 10; i++) {
                slotOpts.push('<option value="' + i + '">passive_' + i + '</option>');
            }

            const formParts = new Array();
            formParts.push(`<div><label class="da-gothic-label">${tTree("tree_cat_prop_lbl")}</label>`);
            formParts.push('<select id="newPassivePropSelect" class="da-gothic-select">' + optionsHtml + '</select></div>');
            formParts.push(`<div><label class="da-gothic-label">${tTree("tree_cat_mod_lbl")}</label>`);
            formParts.push('<input type="number" step="0.05" id="newPassiveModInput" class="da-gothic-input" value="5"></div>');
            formParts.push(`<div><label class="da-gothic-label">${tTree("tree_cat_slot_lbl")}</label>`);
            formParts.push('<select id="newPassiveSlotSelect" class="da-gothic-select">' + slotOpts.join("") + '</select></div>');

            inputsEl.style.display = "flex";
            inputsEl.innerHTML = formParts.join("");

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
            titleEl.textContent = tTree("tree_cat_pas_br_title");
            msgEl.textContent = tTree("tree_cat_pas_br_msg");
            okBtn.style.display = "none";
            cancelBtn.textContent = tTree("tree_cat_close");

            const slotOpts = new Array();
            for (let i = 1; i <= 10; i++) {
                slotOpts.push('<option value="' + i + '">' + tTree("tree_cat_slot_opt", {idx: i}) + '</option>');
            }

            const brParts = new Array();
            brParts.push('<div class="da-passive-toolbar">');
            brParts.push(`<input type="text" id="passiveSearchInput" class="da-gothic-input" placeholder="${tTree("tree_cat_pas_search_ph")}">`);
            brParts.push('<select id="passiveTargetSlotSelect" class="da-gothic-select">' + slotOpts.join("") + '</select>');
            brParts.push('</div>');
            brParts.push('<label class="da-export-check-row da-passive-filter-row">');
            brParts.push(`<input type="checkbox" id="passiveOnlyCustomCheck"><span>${tTree("tree_cat_pas_only_mine")}</span>`);
            brParts.push('</label>');
            brParts.push('<div id="passiveCatalogList" class="da-passive-catalog-list"></div>');

            inputsEl.style.display = "flex";
            inputsEl.innerHTML = brParts.join("");

            const closeCatalog = () => {
                modal.style.display = "none";
                if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
                okBtn.style.display = "";
                cancelBtn.textContent = tTree("tree_modal_cancel");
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
                    listEl.innerHTML = `<div class="text-da-muted small">${tTree("tree_cat_nothing")}</div>`;
                    return;
                }

                listEl.innerHTML = items.map((p) => {
                    const badgeHtml = p.is_custom ? ` <span class="da-passive-custom-badge">${tTree("tree_cat_mine_badge")}</span>` : "";
                    const delHtml = p.is_custom
                        ? '<button type="button" class="da-nav-btn py-0 px-2 text-danger" data-del-passive="' + p.id + '">✕</button>'
                        : "";
                    return '<div class="da-export-card da-passive-item">' +
                        '<div class="da-passive-item-body" data-pick-passive="' + p.id + '">' +
                        '<strong class="text-gold">ID ' + p.id + '</strong> — ' + escAttr(p.summary) + badgeHtml +
                        '</div>' + delHtml + '</div>';
                }).join("");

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

            titleEl.textContent = tTree("tree_cat_per_new_title");
            msgEl.textContent = tTree("tree_cat_per_new_msg");
            okBtn.textContent = tTree("tree_cat_create_assign");

            inputsEl.innerHTML = "";
            inputsEl.style.display = "flex";

            const makeField = (labelText, controlEl) => {
                const wrap = document.createElement("div");
                const lbl = document.createElement("label");
                lbl.className = "da-gothic-label";
                lbl.textContent = labelText;
                wrap.appendChild(lbl);
                wrap.appendChild(controlEl);
                return wrap;
            };

            const shapeSel = document.createElement("select");
            shapeSel.id = "newPersShapeSelect";
            shapeSel.className = "da-gothic-select";
            new Array(
                new Array("1", tTree("tree_cat_per_s1")),
                new Array("2", tTree("tree_cat_per_s2")),
                new Array("3", tTree("tree_cat_per_s3"))
            ).forEach(([val, txt]) => {
                const opt = document.createElement("option");
                opt.value = val;
                opt.textContent = txt;
                shapeSel.appendChild(opt);
            });

            const radInp = document.createElement("input");
            radInp.type = "number";
            radInp.step = "0.5";
            radInp.id = "newPersRadiusInput";
            radInp.className = "da-gothic-input";
            radInp.value = "5";

            const idInp = document.createElement("input");
            idInp.type = "number";
            idInp.step = "1";
            idInp.id = "newPersIdInput";
            idInp.className = "da-gothic-input";
            idInp.value = "0";

            const targetSel = document.createElement("select");
            targetSel.id = "newPersTargetSelect";
            targetSel.className = "da-gothic-select";
            new Array("edAoePrimary", "edAoeSecondary").forEach((fid) => {
                const opt = document.createElement("option");
                opt.value = fid;
                opt.textContent = fid === "edAoePrimary" ? "aoe_primary" : "aoe_secondary";
                targetSel.appendChild(opt);
            });

            inputsEl.appendChild(makeField(tTree("tree_cat_per_shape_lbl"), shapeSel));
            inputsEl.appendChild(makeField(tTree("tree_cat_per_rad_lbl"), radInp));
            inputsEl.appendChild(makeField(tTree("tree_cat_per_id_lbl"), idInp));
            inputsEl.appendChild(makeField(tTree("tree_cat_per_field_lbl"), targetSel));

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
                const shapeType = parseInt(shapeSel.value, 10) || 1;
                const radius = parseFloat(radInp.value) || 0;
                const persistentId = parseInt(idInp.value, 10) || 0;
                const targetId = targetSel.value;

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
            titleEl.textContent = tTree("tree_cat_per_br_title");
            msgEl.textContent = tTree("tree_cat_per_br_msg");
            okBtn.style.display = "none";
            cancelBtn.textContent = tTree("tree_cat_close");

            inputsEl.innerHTML = "";
            inputsEl.style.display = "flex";

            const toolbar = document.createElement("div");
            toolbar.className = "da-passive-toolbar";

            const searchInp = document.createElement("input");
            searchInp.type = "text";
            searchInp.id = "persSearchInput";
            searchInp.className = "da-gothic-input";
            searchInp.placeholder = tTree("tree_cat_per_search_ph");

            const fieldSel = document.createElement("select");
            fieldSel.id = "persTargetFieldSelect";
            fieldSel.className = "da-gothic-select";
            new Array(
                new Array("edAoePrimary", tTree("tree_cat_per_to_pri")),
                new Array("edAoeSecondary", tTree("tree_cat_per_to_sec"))
            ).forEach(([val, txt]) => {
                const opt = document.createElement("option");
                opt.value = val;
                opt.textContent = txt;
                fieldSel.appendChild(opt);
            });

            toolbar.appendChild(searchInp);
            toolbar.appendChild(fieldSel);

            const filterLbl = document.createElement("label");
            filterLbl.className = "da-export-check-row da-passive-filter-row";
            const onlyChk = document.createElement("input");
            onlyChk.type = "checkbox";
            onlyChk.id = "persOnlyCustomCheck";
            const filterTxt = document.createElement("span");
            filterTxt.textContent = tTree("tree_cat_per_only_mine");
            filterLbl.appendChild(onlyChk);
            filterLbl.appendChild(filterTxt);

            const listEl = document.createElement("div");
            listEl.id = "persCatalogList";
            listEl.className = "da-passive-catalog-list";

            inputsEl.appendChild(toolbar);
            inputsEl.appendChild(filterLbl);
            inputsEl.appendChild(listEl);

            const closeCatalog = () => {
                modal.style.display = "none";
                if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
                okBtn.style.display = "";
                cancelBtn.textContent = tTree("tree_modal_cancel");
                cancelBtn.onclick = null;
                closeBtn.onclick = null;
            };
            cancelBtn.onclick = closeCatalog;
            closeBtn.onclick = closeCatalog;

            const renderCatalog = () => {
                const q = searchInp.value.trim().toLowerCase();
                const onlyCustom = onlyChk.checked;
                const items = Object.values(PERSISTENT_MAP)
                    .filter((p) => {
                        if (onlyCustom && !p.is_custom) return false;
                        if (!q) return true;
                        return String(p.id).includes(q) || String(p.summary || "").toLowerCase().includes(q);
                    })
                    .sort((a, b) => Number(b.is_custom) - Number(a.is_custom) || Number(a.id) - Number(b.id))
                    .slice(0, 150);

                listEl.innerHTML = "";
                if (!items.length) {
                    const emptyDiv = document.createElement("div");
                    emptyDiv.className = "text-da-muted small";
                    emptyDiv.textContent = tTree("tree_cat_nothing");
                    listEl.appendChild(emptyDiv);
                    return;
                }

                items.forEach((p) => {
                    const card = document.createElement("div");
                    card.className = "da-export-card da-passive-item";

                    const body = document.createElement("div");
                    body.className = "da-passive-item-body";
                    const idStrong = document.createElement("strong");
                    idStrong.className = "text-gold";
                    idStrong.textContent = "ID " + p.id;
                    body.appendChild(idStrong);
                    body.appendChild(document.createTextNode(" — " + (p.summary || "")));

                    if (p.is_custom) {
                        const badge = document.createElement("span");
                        badge.className = "da-passive-custom-badge";
                        badge.textContent = " " + tTree("tree_cat_mine_badge");
                        body.appendChild(badge);
                    }

                    body.addEventListener("click", () => {
                        const inpEl = document.getElementById(fieldSel.value);
                        if (inpEl) {
                            inpEl.value = String(p.id);
                            inpEl.dispatchEvent(new Event("input", {bubbles: true}));
                            isEditorDirty = true;
                        }
                        closeCatalog();
                    });

                    card.appendChild(body);

                    if (p.is_custom) {
                        const delBtn = document.createElement("button");
                        delBtn.type = "button";
                        delBtn.className = "da-nav-btn py-0 px-2 text-danger";
                        delBtn.textContent = "✕";
                        delBtn.addEventListener("click", async (ev) => {
                            ev.stopPropagation();
                            const resp = await fetch(
                                "/api/modules/" + encodeURIComponent(ACTIVE_MODULE_UID) + "/persistent/" + p.id,
                                {method: "DELETE", headers: {"X-CSRFToken": csrfToken}}
                            );
                            if (resp.ok) {
                                delete PERSISTENT_MAP[String(p.id)];
                                renderCatalog();
                            }
                        });
                        card.appendChild(delBtn);
                    }

                    listEl.appendChild(card);
                });
            };

            searchInp.addEventListener("input", renderCatalog);
            onlyChk.addEventListener("change", renderCatalog);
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

        if (modalBox) modalBox.classList.add("da-gothic-modal-box--wide");
        titleEl.textContent = tTree("tree_cat_ana_title");
        msgEl.textContent = tTree("tree_cat_ana_msg");
        okBtn.style.display = "none";
        cancelBtn.textContent = tTree("tree_cat_close");

        inputsEl.innerHTML = "";
        inputsEl.style.display = "flex";

        const toolbar = document.createElement("div");
        toolbar.className = "da-passive-toolbar";
        const searchInp = document.createElement("input");
        searchInp.type = "text";
        searchInp.id = "analogySearchInput";
        searchInp.className = "da-gothic-input";
        searchInp.placeholder = tTree("tree_cat_ana_search_ph");
        toolbar.appendChild(searchInp);

        const optsRow = document.createElement("div");
        optsRow.className = "da-analogy-opts-row";

        const makeCheck = (id, labelKey, checked) => {
            const lbl = document.createElement("label");
            lbl.className = "da-export-check-row da-passive-filter-row";
            const chk = document.createElement("input");
            chk.type = "checkbox";
            chk.id = id;
            chk.checked = checked;
            const sp = document.createElement("span");
            sp.textContent = tTree(labelKey);
            lbl.appendChild(chk);
            lbl.appendChild(sp);
            return new Array(lbl, chk);
        };

        const [descLbl, copyDescChk] = makeCheck("analogyCopyDescCheck", "tree_cat_ana_copy_desc", true);
        const [pasLbl, copyPasChk] = makeCheck("analogyCopyPassivesCheck", "tree_cat_ana_copy_pas", true);
        const [icoLbl, copyIcoChk] = makeCheck("analogyCopyIconCheck", "tree_cat_ana_copy_icon", false);

        optsRow.appendChild(descLbl);
        optsRow.appendChild(pasLbl);
        optsRow.appendChild(icoLbl);

        const listEl = document.createElement("div");
        listEl.id = "analogyCatalogList";
        listEl.className = "da-passive-catalog-list";

        inputsEl.appendChild(toolbar);
        inputsEl.appendChild(optsRow);
        inputsEl.appendChild(listEl);

        const closeModal = () => {
            modal.style.display = "none";
            if (modalBox) modalBox.classList.remove("da-gothic-modal-box--wide");
            okBtn.style.display = "";
            cancelBtn.textContent = tTree("tree_modal_cancel");
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
        };
        cancelBtn.onclick = closeModal;
        closeBtn.onclick = closeModal;

        const shapeSel = document.getElementById("edShape");
        const targetShape = shapeSel ? shapeSel.value : currentData.shape;

        const isSameCategory = (nd) => {
            if (String(nd.id) === String(currentData.id)) return false;
            const ndIsUp = Boolean(nd.is_upgrade || nd.shape === "upgrade" || Number(nd.type_use) === 4);
            if (targetShape === "upgrade") return ndIsUp;
            if (ndIsUp) return false;
            return String(nd.shape) === String(targetShape);
        };

        const renderList = () => {
            const q = searchInp.value.trim().toLowerCase();
            const items = Object.values(NODES_BY_ID)
                .filter((nd) => {
                    if (!isSameCategory(nd)) return false;
                    if (!q) return true;
                    return String(nd.id).includes(q) ||
                        String(nd.name || "").toLowerCase().includes(q) ||
                        String(nd.label || "").toLowerCase().includes(q);
                })
                .sort((a, b) => Number(a.id) - Number(b.id));

            listEl.innerHTML = "";
            if (!items.length) {
                const emptyDiv = document.createElement("div");
                emptyDiv.className = "text-da-muted small";
                emptyDiv.textContent = tTree("tree_cat_ana_empty");
                listEl.appendChild(emptyDiv);
                return;
            }

            const secUnit = TREE_I18N.chat_unit_sec || "с";
            items.forEach((nd) => {
                const subParts = [];
                if (nd.cost) subParts.push("Cost: " + nd.cost);
                if (nd.cooldown) subParts.push("CD: " + nd.cooldown + secUnit);
                if (nd.float_1) subParts.push("float_1: " + nd.float_1);
                const subInfo = subParts.join(" · ");

                const card = document.createElement("div");
                card.className = "da-export-card da-passive-item";

                const body = document.createElement("div");
                body.className = "da-passive-item-body";

                const nameStrong = document.createElement("strong");
                nameStrong.className = "text-gold";
                nameStrong.textContent = nd.name || "";

                const metaSpan = document.createElement("span");
                metaSpan.className = "text-da-muted small";
                metaSpan.textContent = " (" + (nd.label || "") + " · ID " + nd.id + ")";

                body.appendChild(nameStrong);
                body.appendChild(metaSpan);

                if (subInfo) {
                    const subDiv = document.createElement("div");
                    subDiv.className = "small da-tree-info-text";
                    subDiv.textContent = subInfo;
                    body.appendChild(subDiv);
                }

                body.addEventListener("click", () => {
                    const tplRaw = nd.raw_fields || {};
                    const tplBase = nd.base_stats || {};
                    const pick = (k) => (tplBase[k] !== undefined ? tplBase[k] : (tplRaw[k] !== undefined ? tplRaw[k] : (nd[k] ?? 0)));

                    const setVal = (elId, v) => {
                        const el = document.getElementById(elId);
                        if (el) {
                            el.value = String(v);
                            el.dispatchEvent(new Event("input", {bubbles: true}));
                        }
                    };

                    setVal("edCost", pick("cost"));
                    setVal("edCd", pick("cooldown"));
                    setVal("edLvl", nd.prereq_level || 0);
                    setVal("edInv", nd.prereq_investment || 0);

                    for (let i = 1; i <= 12; i++) setVal("edFloat" + i, pick("float_" + i));
                    for (let i = 1; i <= 3; i++) setVal("edInt" + i, pick("int_" + i));

                    if (copyPasChk.checked) {
                        for (let i = 1; i <= 10; i++) setVal("edPassive" + i, pick("passive_" + i));
                        setVal("edAoePrimary", Number(tplRaw.aoe_primary || 0));
                        setVal("edAoeSecondary", Number(tplRaw.aoe_secondary || 0));
                    }
                    if (copyDescChk.checked && nd.description) {
                        setVal("edDesc", nd.description);
                    }
                    if (copyIcoChk.checked && nd.icon) {
                        setVal("edIcon", nd.icon);
                    }

                    isEditorDirty = true;
                    if (typeof onAfterApply === "function") onAfterApply(nd);
                    closeModal();
                });

                card.appendChild(body);
                listEl.appendChild(card);
            });
        };

        searchInp.addEventListener("input", renderList);
        renderList();

        modal.style.zIndex = "20000";
        modal.style.display = "flex";
    });
}
