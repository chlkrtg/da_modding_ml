/* Логика страницы Снаряжения и Калькулятора характеристик (/gear) */
document.addEventListener("DOMContentLoaded", () => {
    const stageEl = document.getElementById("gearStage");
    if (!stageEl) return;

    const CSRF_TOKEN = stageEl.dataset.csrf || "";
    let characters = JSON.parse(stageEl.dataset.characters || "[]");
    let items = JSON.parse(stageEl.dataset.items || "[]");
    let activeSlotFilter = null;
    const PASSIVE_BONUSES = JSON.parse(stageEl.dataset.passives || "{}");
    const STAT_FIELDS = JSON.parse(stageEl.dataset.statFields || "[]");
    const preselectedChar = Number(stageEl.dataset.selectedChar || 0);

    let activeCharId = (preselectedChar && characters.some((c) => c.id === preselectedChar))
        ? preselectedChar
        : (characters.length ? characters[0].id : null);
    let activeCategory = "all";

    const SLOT_LABELS = {
        main_hand: "Правая рука",
        off_hand: "Левая рука",
        helm: "Шлем",
        armor: "Доспех",
        gloves: "Перчатки",
        boots: "Сапоги",
        belt: "Пояс",
        amulet: "Амулет",
        ring_1: "Кольцо 1",
        ring_2: "Кольцо 2"
    };

    const SLOT_FALLBACK_ICONS = {
        main_hand: "ico_1h_sword_2",
        off_hand: "ico_shield_2",
        armor: "ico_armor_medium_2",
        helm: "ico_helm_medium_2",
        gloves: "ico_gloves_medium_2",
        boots: "ico_boots_med_2",
        belt: "ico_belt_2",
        amulet: "ico_amulet_2",
        ring_1: "ico_ring_2",
        ring_2: "ico_ring_2"
    };

    function iconUrl(rawIcon, slot = "main_hand") {
        let clean = String(rawIcon || "").replace(/\.(dds|png)$/i, "").trim();
        if (!clean || clean.toLowerCase().startsWith("prty_seb")) {
            clean = SLOT_FALLBACK_ICONS[slot] || "ico_1h_sword_2";
        } else {
            clean = clean
                .replace("ico_chest_", "ico_armor_")
                .replace("ico_armor_heavy_", "ico_armor_Heavy_");
        }
        return `/static/img/${clean}.png`;
    }

    function getSlotCategory(slot) {
        if (slot === "main_hand" || slot === "off_hand") return "weapon";
        if (slot === "helm" || slot === "armor" || slot === "gloves" || slot === "boots") return "armor";
        return "accessory";
    }

    function getActiveChar() {
        return characters.find((c) => c.id === activeCharId) || null;
    }

    function renderHeroSelector() {
        const sel = document.getElementById("gearHeroSelect");
        if (!characters.length) {
            sel.innerHTML = '<option value="">Нет героев (создайте в Профиле)</option>';
            return;
        }
        sel.innerHTML = characters.map((ch) =>
            `<option value="${ch.id}" ${ch.id === activeCharId ? "selected" : ""}>${ch.name} (Ур. ${ch.level})</option>`
        ).join("");
    }

    function showItemTooltip(item, evt) {
        const tt = document.getElementById("gearTooltip");
        if (!item) {
            tt.style.display = "none";
            return;
        }
        const raw = item.raw_fields || {};
        const typeLabel = raw.base_type_name || item.item_type || SLOT_LABELS[item.slot] || item.slot;
        const matLabel = raw.material_name || "";
        const matColor = raw.material_color || "#c94a38";
        const lvl = raw.level ?? item.level_req ?? 1;
        const lines = Array.isArray(raw.display_lines) ? raw.display_lines : [];

        let propsHtml = "";
        if (lines.length) {
            propsHtml = lines.map((line) => `<div>${line}</div>`).join("");
        } else if (item.stats && Object.keys(item.stats).length) {
            propsHtml = Object.entries(item.stats).map(([k, v]) => `<div>+${v} ${k}</div>`).join("");
        } else {
            propsHtml = '<div class="text-da-muted">Свойства не заданы</div>';
        }

        tt.innerHTML = `
            <div class="da-gear-tooltip-title">${item.name}</div>
            <div class="da-gear-tooltip-sub">${typeLabel} · Уровень ${lvl}</div>
            ${matLabel ? `<div class="da-gear-tooltip-mat" style="color:${matColor};">${matLabel}</div>` : ""}
            <div class="da-gear-tooltip-stats">
                ${propsHtml}
                ${item.description ? `<div class="mt-2 small text-da-muted">${item.description}</div>` : ""}
            </div>
        `;
        tt.style.display = "block";
        moveItemTooltip(evt);
    }

    function moveItemTooltip(evt) {
        const tt = document.getElementById("gearTooltip");
        if (tt.style.display === "none") return;
        const x = Math.min(window.innerWidth - 310, evt.clientX + 16);
        const y = Math.min(window.innerHeight - 220, evt.clientY + 14);
        tt.style.left = Math.max(8, x) + "px";
        tt.style.top = Math.max(8, y) + "px";
    }

    function hideItemTooltip() {
        document.getElementById("gearTooltip").style.display = "none";
    }

    function renderDollAndStats() {
        const ch = getActiveChar();
        document.getElementById("dollHeroTitle").textContent = ch ? ch.name : "Персонаж не выбран";
        document.getElementById("dollHeroSub").textContent = ch ? ("Уровень " + ch.level) : "";
        document.getElementById("dollCenterName").textContent = ch ? ch.name : "Нет героя";

        const eq = (ch && ch.equipped_items) ? ch.equipped_items : {};
        document.querySelectorAll(".da-equip-slot").forEach((slotEl) => {
            const sKey = slotEl.dataset.slot;
            const itemId = Number(eq[sKey] || 0);
            const item = itemId ? items.find((it) => it.id === itemId) : null;
            if (item) {
                slotEl.classList.add("equipped");
                slotEl.innerHTML = `<img src="${iconUrl(item.icon, item.slot)}" onerror="this.src='/static/img/ico_1h_sword_1.png'" alt="">`;
                slotEl.onmouseenter = (e) => showItemTooltip(item, e);
                slotEl.onmousemove = moveItemTooltip;
                slotEl.onmouseleave = hideItemTooltip;
                slotEl.onclick = () => {
                    if (!ch) return;
                    delete ch.equipped_items[sKey];
                    hideItemTooltip();
                    renderDollAndStats();
                    renderInventoryList();
                };
            } else {
                slotEl.classList.remove("equipped");
                slotEl.innerHTML = `<span class="da-slot-placeholder">${SLOT_LABELS[sKey]}</span>`;
                slotEl.onmouseenter = null;
                slotEl.onmousemove = null;
                slotEl.onmouseleave = null;
                slotEl.onclick = () => {
                    activeSlotFilter = (activeSlotFilter === sKey) ? null : sKey;
                    document.querySelectorAll(".da-equip-slot").forEach((el) => el.classList.remove("selected-slot"));
                    if (activeSlotFilter) {
                        slotEl.classList.add("selected-slot");
                        document.getElementById("invCategoryTitle").textContent = "Слот: " + SLOT_LABELS[sKey];
                    } else {
                        document.getElementById("invCategoryTitle").textContent = "Все предметы";
                    }
                    renderInventoryList();
                };
            }
        });

        const totals = {};
        const baseAttrs = (ch && ch.attributes) ? ch.attributes : {};
        STAT_FIELDS.forEach(([k]) => {
            const entry = baseAttrs[k];
            totals[k] = (entry && typeof entry === "object") ? Number(entry.base ?? 0) : Number(entry ?? 0);
        });

        if (ch && Array.isArray(ch.learned_abilities)) {
            ch.learned_abilities.forEach((abId) => {
                const pBonus = PASSIVE_BONUSES[String(abId)];
                if (pBonus) {
                    Object.entries(pBonus).forEach(([sk, val]) => {
                        totals[sk] = (totals[sk] || 0) + Number(val || 0);
                    });
                }
            });
        }

        Object.values(eq).forEach((itemId) => {
            const it = items.find((x) => x.id === Number(itemId));
            if (it && it.stats) {
                Object.entries(it.stats).forEach(([sk, val]) => {
                    totals[sk] = (totals[sk] || 0) + Number(val || 0);
                });
            }
        });

        const grid = document.getElementById("calcStatsGrid");
        grid.innerHTML = STAT_FIELDS.map(([k, label]) => {
            const v = Math.round((totals[k] || 0) * 100) / 100;
            return `<div class="col-6 d-flex justify-content-between px-2 py-1" style="border-bottom:1px solid rgba(58,41,29,0.5);">
                <span class="text-da-muted">${label}</span>
                <strong class="text-gold">${v}</strong>
            </div>`;
        }).join("");
    }
        function renderInventoryList() {
        const listEl = document.getElementById("invItemsList");
        const ch = getActiveChar();
        const equippedIds = new Set(Object.values((ch && ch.equipped_items) || {}).map(Number));

        const query = (document.getElementById("invSearchInput")?.value || "").trim().toLowerCase();
        const filtered = items.filter((it) => {
            if (activeSlotFilter) {
                const normSlot = (activeSlotFilter === "ring_2") ? "ring_1" : activeSlotFilter;
                if (it.slot !== normSlot) return false;
            } else if (activeCategory !== "all" && getSlotCategory(it.slot) !== activeCategory) {
                return false;
            }
            if (query && !(it.name || "").toLowerCase().includes(query) && !(it.item_tag || "").toLowerCase().includes(query)) {
                return false;
            }
            return true;
        });
        document.getElementById("invCountLabel").textContent = String(filtered.length);

        const visibleItems = filtered.slice(0, 200);
        listEl.innerHTML = visibleItems.map((it) => {
            const isEq = equippedIds.has(it.id);
            const stars = Math.min(5, Math.max(1, Math.ceil(((it.raw_fields && it.raw_fields.level) || it.level_req || 1) / 4)));
            return `<div class="da-inv-row ${isEq ? "is-equipped" : ""}" data-item-id="${it.id}">
                <div class="da-inv-icon"><img src="${iconUrl(it.icon, it.slot)}" onerror="this.src='/static/img/ico_1h_sword_1.png'" alt=""></div>
                <div>
                    <div class="${isEq ? "text-gold" : "text-light"}" style="font-weight:600;">${it.name}</div>
                    <div class="small text-da-muted">${SLOT_LABELS[it.slot] || it.slot} · ${it.item_tag || ""}</div>
                </div>
                <div class="da-stars">${"★".repeat(stars)}${"☆".repeat(5 - stars)}</div>
                <button type="button" class="da-nav-btn da-btn-danger da-inv-del-btn" data-del-id="${it.id}" title="Удалить">×</button>
            </div>`;
        }).join("");

        listEl.querySelectorAll(".da-inv-row").forEach((row) => {
            const id = Number(row.dataset.itemId);
            const item = items.find((x) => x.id === id);
            if (!item) return;

            row.addEventListener("mouseenter", (e) => showItemTooltip(item, e));
            row.addEventListener("mousemove", moveItemTooltip);
            row.addEventListener("mouseleave", hideItemTooltip);
            row.addEventListener("click", (e) => {
                if (e.target.closest("[data-del-id]")) return;
                const hero = getActiveChar();
                if (!hero) return;
                hero.equipped_items = hero.equipped_items || {};
                let targetSlot = item.slot;
                if (item.slot === "ring_1") {
                    if (Number(hero.equipped_items.ring_1) === item.id) {
                        delete hero.equipped_items.ring_1;
                        renderDollAndStats();
                        renderInventoryList();
                        return;
                    }
                    if (Number(hero.equipped_items.ring_2) === item.id) {
                        delete hero.equipped_items.ring_2;
                        renderDollAndStats();
                        renderInventoryList();
                        return;
                    }
                    if (hero.equipped_items.ring_1 && !hero.equipped_items.ring_2) {
                        targetSlot = "ring_2";
                    }
                }
                if (Number(hero.equipped_items[targetSlot]) === item.id) {
                    delete hero.equipped_items[targetSlot];
                } else {
                    hero.equipped_items[targetSlot] = item.id;
                }
                renderDollAndStats();
                renderInventoryList();
            });
        });

        listEl.querySelectorAll("[data-del-id]").forEach((btn) => {
            btn.addEventListener("click", async (e) => {
                e.stopPropagation();
                const delId = Number(btn.dataset.delId);
                const resp = await fetch("/api/gear/items/" + delId, {
                    method: "DELETE",
                    headers: { "X-CSRFToken": CSRF_TOKEN }
                });
                if (resp.ok) {
                    items = items.filter((x) => x.id !== delId);
                    hideItemTooltip();
                    renderDollAndStats();
                    renderInventoryList();
                }
            });
        });
    }

    document.getElementById("gearCategoryTabs").addEventListener("click", (e) => {
        const tab = e.target.closest("[data-cat]");
        if (!tab) return;
        document.querySelectorAll("#gearCategoryTabs .da-cat-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        activeSlotFilter = null;
        document.querySelectorAll(".da-equip-slot").forEach((el) => el.classList.remove("selected-slot"));
        activeCategory = tab.dataset.cat;
        document.getElementById("invCategoryTitle").textContent = tab.textContent;
        renderInventoryList();
    });

    document.getElementById("gearHeroSelect").addEventListener("change", (e) => {
        activeCharId = Number(e.target.value) || null;
        renderDollAndStats();
        renderInventoryList();
    });

    document.getElementById("invSearchInput").addEventListener("input", renderInventoryList);

    document.getElementById("saveEquipBtn").addEventListener("click", async () => {
        const hero = getActiveChar();
        if (!hero) return;
        const resp = await fetch("/api/profile/characters/" + hero.id, {
            method: "PUT",
            headers: { "Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN },
            body: JSON.stringify({ equipped_items: hero.equipped_items || {} })
        });
        if (resp.ok) {
            const btn = document.getElementById("saveEquipBtn");
            btn.textContent = "Экипировка сохранена ✓";
            setTimeout(() => { btn.textContent = "Сохранить экипировку героя"; }, 1400);
        }
    });

    renderHeroSelector();
    renderDollAndStats();
    renderInventoryList();
});
