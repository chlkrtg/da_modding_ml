/* Логика страницы Снаряжения и Калькулятора характеристик (/gear) */
document.addEventListener("DOMContentLoaded", () => {
    const stageEl = document.getElementById("gearStage");
    if (!stageEl) return;

    const CSRF_TOKEN = stageEl.dataset.csrf || "";
    const tr = JSON.parse(stageEl.dataset.i18n || "{}");
    let characters = JSON.parse(stageEl.dataset.characters || "[]");
    const items = JSON.parse(stageEl.dataset.items || "[]");

    let activeSlotFilter = null;
    const PASSIVE_BONUSES = JSON.parse(stageEl.dataset.passives || "{}");
    const STAT_FIELDS = JSON.parse(stageEl.dataset.statFields || "[]");
    const STAT_LABELS = JSON.parse(stageEl.dataset.statLabels || "{}");
    const preselectedChar = Number(stageEl.dataset.selectedChar || 0);

    let activeCharId = (preselectedChar && characters.some((c) => c.id === preselectedChar))
        ? preselectedChar
        : (characters.length ? characters.at(0).id : null);
    let activeCategory = "all";

    const SLOT_LABELS = {
        main_hand: tr.gear_slot_main_hand || "Правая рука",
        off_hand: tr.gear_slot_off_hand || "Левая рука",
        helm: tr.gear_slot_helm || "Шлем",
        armor: tr.gear_slot_armor || "Доспех",
        gloves: tr.gear_slot_gloves || "Перчатки",
        boots: tr.gear_slot_boots || "Сапоги",
        belt: tr.gear_slot_belt || "Пояс",
        amulet: tr.gear_slot_amulet || "Амулет",
        ring_1: tr.gear_slot_ring_1 || "Кольцо 1",
        ring_2: tr.gear_slot_ring_2 || "Кольцо 2"
    };

    const SLOT_EMPTY_TEXTURES = {
        main_hand: "dxt1_Slot_Weapon.png.png",
        off_hand: "dxt1_Slot_Weapon.png.png",
        helm: "dxt1_Slot_Helm.png.png",
        armor: "dxt1_Slot_Armor.png.png",
        gloves: "dxt1_Slot_Glove.png.png",
        boots: "dxt1_Slot_Boot.png.png",
        belt: "dxt1_Slot_Belt.png.png",
        amulet: "dxt1_Slot_Amulett.png.png",
        ring_1: "dxt1_Slot_Ring.png.png",
        ring_2: "dxt1_Slot_Ring.png.png"
    };

    const SLOT_FALLBACK_ICONS = {
        main_hand: "ico_1h_sword_5",
        off_hand: "ico_shield_5",
        armor: "ico_armor_medium_5",
        helm: "ico_helm_medium_5",
        gloves: "ico_gloves_medium_5",
        boots: "ico_boots_med_5",
        belt: "ico_belt_5",
        amulet: "ico_amulet_5",
        ring_1: "ico_ring_5",
        ring_2: "ico_ring_5"
    };

    const CLASS_CRESTS = {
        warrior: "ico_warrior_class.png",
        mage: "ico_mage_class.png",
        rogue: "ico_rogue_class.png"
    };

    const CLASS_LABELS = {
        warrior: tr.prof_class_warrior || "Воин",
        mage: tr.prof_class_mage || "Маг",
        rogue: tr.prof_class_rogue || "Разбойник"
    };

    const CALC_STAT_GROUPS = {
        primary: new Set([
            "Strength", "Dexterity", "Magic", "Cunning", "Willpower", "Constitution"
        ]),
        combat: new Set([
            "Health", "Mana", "Attack_Absolute", "Defense_Absolute", "Armor_Scaled",
            "Critical_Hit_Chance_Bonus", "Damage_Critical_Bonus_Factor",
            "Animation_Speed_Modifier", "Damage_Physical_Bonus_Factor", "Damage_Ability_Bonus_Factor"
        ]),
        resist: new Set([
            "Damage_Resistance", "Magic_Resistance", "Fire_Resistance_Scaled",
            "Cold_Resistance_Scaled", "Electricity_Resistance_Scaled",
            "Nature_Resistance_Scaled", "Spirit_Resistance_Scaled"
        ]),
        elemental: new Set([
            "Damage_Fire_Bonus_Factor", "Damage_Cold_Bonus_Factor",
            "Damage_Electricity_Bonus_Factor", "Damage_Nature_Bonus_Factor",
            "Damage_Spirit_Bonus_Factor"
        ])
    };
    let activeCalcTab = "primary";

    const bgSelect = document.getElementById("gearBgSceneSelect");
    const bgVideo = document.getElementById("gearBgVideo");
    const videoBase = stageEl.dataset.videoBase || "/static/video/";
    let bgTimer = null;

    function applyBgScene(sceneVal, isInitial = false) {
        if (!bgVideo) return;
        if (bgTimer) {
            clearTimeout(bgTimer);
            bgTimer = null;
        }
        if (!sceneVal || sceneVal === "none") {
            bgVideo.style.opacity = "0";
            bgTimer = setTimeout(() => bgVideo.pause(), isInitial ? 0 : 460);
            return;
        }
        const targetSrc = videoBase + sceneVal;
        if (bgVideo.currentSrc && bgVideo.currentSrc.endsWith(sceneVal)) {
            bgVideo.style.opacity = "0.62";
            bgVideo.play().catch(() => {});
            return;
        }
        const startLoad = () => {
            bgVideo.onloadeddata = () => {
                bgVideo.play().catch(() => {});
                bgVideo.style.opacity = "0.62";
            };
            bgVideo.src = targetSrc;
            bgVideo.load();
        };
        bgVideo.style.opacity = "0";
        if (isInitial) {
            startLoad();
        } else {
            bgTimer = setTimeout(startLoad, 420);
        }
    }

    if (bgSelect && bgVideo && !window.matchMedia("(max-width: 768px)").matches) {
        const savedScene = localStorage.getItem("da2_profile_bg_scene") || "ls_cave.mp4";
        bgSelect.value = savedScene;
        applyBgScene(savedScene, true);
        bgSelect.addEventListener("change", () => {
            localStorage.setItem("da2_profile_bg_scene", bgSelect.value);
            applyBgScene(bgSelect.value, false);
        });
    }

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

    function isTwoHandedItem(item) {
        if (!item || item.slot !== "main_hand") return false;
        const icon = String(item.icon || "").toLowerCase();
        if (
            icon.startsWith("ico_2h_") ||
            icon.startsWith("ico_staff") ||
            icon.startsWith("ico_bow") ||
            icon.startsWith("ico_crossbow")
        ) {
            return true;
        }
        const raw = item.raw_fields || {};
        const haystack = [
            item.item_type,
            raw.base_type_name,
            item.name,
            item.item_tag
        ].join(" ").toLowerCase();
        return /посох|двуруч|молот|лук|арбалет|staff|two-hand|2h|greatsword|great_sword|maul|greataxe|bow|crossbow/.test(haystack);
    }

    function getActiveChar() {
        return characters.find((c) => c.id === activeCharId) || null;
    }

    const SCALING_TABLES = JSON.parse(stageEl.dataset.scalingTables || "{}");
    const PROP_DATA_BY_LEVEL = SCALING_TABLES.property_data || {};
    const WEAPON_CURVES = SCALING_TABLES.weapon_curves || {};
    const OTHER_CURVES = SCALING_TABLES.stat_curves || {};

    function applySocketedRunes(raw, stats, displayLines) {
        if (!Array.isArray(raw.socketed_runes) || !raw.socketed_runes.length) return;
        raw.socketed_runes.forEach((rune) => {
            const runeLines = Array.isArray(rune.lines) ? rune.lines : new Array();
            const runeLabel = runeLines.length ? runeLines.join(", ") : (rune.name || tr.gear_tt_rune_default || "Руна");
            const emptyIdx = displayLines.findIndex((l) => /пустая ячейка для рун|empty rune slot/i.test(l));
            if (emptyIdx !== -1) {
                displayLines.splice(emptyIdx, 1, `◈ ${runeLabel}`);
            } else {
                displayLines.unshift(`◈ ${runeLabel}`);
            }
            if (rune.stats && typeof rune.stats === "object") {
                Object.entries(rune.stats).forEach(([sk, sv]) => {
                    stats[sk] = Math.round(((stats[sk] || 0) + Number(sv || 0)) * 100) / 100;
                });
            }
        });
    }
    function evaluateItemForHero(item, heroLevel) {
        const raw = item.raw_fields || {};
        const baseItemLevel = Math.max(1, Number(raw.item_level || 1));
        const isScalable = Boolean(raw.is_scalable);
        const effLevel = isScalable ? Math.max(1, Math.min(30, Number(heroLevel || 1))) : baseItemLevel;

        if (!isScalable || effLevel === baseItemLevel) {
            const baseStats = Object.assign({}, item.stats || {});
            const baseLines = Array.isArray(raw.display_lines) ? raw.display_lines.slice() : new Array();
            const dummyStats = {};
            applySocketedRunes(raw, dummyStats, baseLines);
            return {
                effectiveLevel: baseItemLevel,
                isScalable,
                stats: baseStats,
                displayLines: baseLines
            };
        }

        const powerscale = Number(raw.powerscale || 1.0);
        const baseItemId = Number(raw.base_item_id || 0);
        const propRow = PROP_DATA_BY_LEVEL[String(effLevel)] || PROP_DATA_BY_LEVEL["1"] || new Array(90, 90, 60, 60);
        const [pArm, pRes, pAtk, pDef] = propRow;

        const stats = {};
        const displayLines = new Array();

        const wCurve = WEAPON_CURVES[String(baseItemId)];
        if (item.slot === "main_hand" && wCurve) {
            const [bDmg, lDmg, bDps, lDps] = wCurve;
            const dmgVal = Math.max(1, Math.round(bDmg + lDmg * effLevel));
            const dpsVal = Math.max(1, Math.round(bDps + lDps * effLevel));
            const elemLabel = baseItemId === 1200 ? (tr.gear_elem_spirit || "дух") : (tr.gear_elem_phys || "физический");
            const dmgFmt = tr.gear_tt_dmg_fmt || "{dmg} урона ({elem}) ({dps} в сек.)";
            displayLines.push(
                dmgFmt
                    .replace("{dmg}", String(dmgVal))
                    .replace("{elem}", elemLabel)
                    .replace("{dps}", String(dpsVal))
            );
        }

        const armorSlots = new Set(["armor", "helm", "gloves", "boots", "off_hand"]);
        const armorBaseIds = new Set([2000, 2100, 2200, 2300, 2400]);
        if (armorSlots.has(item.slot) && armorBaseIds.has(baseItemId)) {
            const iconLow = String(item.icon || "").toLowerCase();
            let propScale = 0.425;
            if (item.slot === "off_hand" || baseItemId === 2400 || iconLow.includes("heavy")) propScale = 0.5;
            else if (iconLow.includes("medium")) propScale = 0.4625;
            const armorVal = Math.max(1, Math.round(pArm * propScale * powerscale));
            stats.Armor_Scaled = armorVal;
            const armFmt = tr.gear_tt_armor_fmt || "{arm} ед. брони";
            displayLines.push(armFmt.replace("{arm}", String(armorVal)));
        }

        const reqScale = raw.is_unique ? 1.1 : 1.05;
        const isWeaponSlot = item.slot === "main_hand";
        const props = Array.isArray(raw.scalable_props) ? raw.scalable_props : new Array();
        props.forEach((p) => {
            const tpl = String(p.tlk_template || "");
            if (p.is_req) {
                const lowTpl = tpl.toLowerCase();
                let reqVal = 10;
                if (/уровен|level/.test(lowTpl)) {
                    reqVal = effLevel;
                } else if (isWeaponSlot) {
                    reqVal = Math.round((10 + effLevel) * reqScale * 1.1);
                } else if (/телослож|хитрост|сил[аы] воли|constitution|cunning|willpower/.test(lowTpl)) {
                    reqVal = Math.round((10 + 0.25 * effLevel) * reqScale);
                } else {
                    reqVal = Math.round((10 + 0.75 * effLevel) * reqScale);
                }
                const formattedReq = tpl
                    .replace(/<powervalue\/>/gi, String(reqVal))
                    .replace(/<value>|#value#|%d|%s/gi, String(reqVal));
                displayLines.push(formattedReq);
                return;
            }

            const sk = String(p.stat_key || "");
            const pwr = Number(p.power || 1.0);
            const f0 = Number(p.float0 || 0.0);
            const f1 = Number(p.float1 || 0.0);
            const sc = Number(p.scaling || 0);
            let rawVal = sc ? (f1 + effLevel * f0 * powerscale * pwr) : f1;

            if (Number(p.int0) === -1000) {
                rawVal = Math.round((1.0 + 0.025 * effLevel) * powerscale * pwr);
            } else if (sc && (sk === "Defense_Absolute" || sk === "Defense_Scaled")) {
                rawVal = Math.round(pDef * 0.25 * powerscale * pwr);
            } else if (sc && (sk === "Attack_Absolute" || sk === "Attack_Scaled")) {
                rawVal = Math.round(pAtk * 0.5 * powerscale * pwr);
            } else if (sc && sk.endsWith("_Resistance_Scaled")) {
                rawVal = Math.round(pRes * powerscale * pwr);
            } else if (sc && (sk === "Health" || sk === "Mana")) {
                rawVal = Math.round((2.0 + 2.0 * effLevel) * powerscale * pwr);
            } else if (sk.startsWith("Health_Regeneration") || sk.startsWith("Mana_Regeneration")) {
                rawVal = Math.round((f1 > 0 ? f1 : 5.0) * powerscale * pwr);
            } else if (sc && OTHER_CURVES[sk]) {
                const [bv, lv] = OTHER_CURVES[sk];
                rawVal = Math.round((bv + lv * effLevel) * powerscale * pwr);
            }

            const val = Math.round(rawVal * 100) / 100;
            if (sk === "ALL_ATTRIBUTES") {
                new Array("Strength", "Dexterity", "Magic", "Cunning", "Willpower", "Constitution").forEach((attr) => {
                    stats[attr] = Math.round(((stats[attr] || 0) + val) * 100) / 100;
                });
                displayLines.push(`${val >= 0 ? "+" : ""}${val} ${tr.gear_tt_all_attrs || "ко всем характеристикам"}`);
            } else if (sk) {
                stats[sk] = Math.round(((stats[sk] || 0) + val) * 100) / 100;
                displayLines.push(formatStatBonusLine(sk, val));
            }
        });

        applySocketedRunes(raw, stats, displayLines);
        return {effectiveLevel: effLevel, isScalable, stats, displayLines};
    }
    function renderHeroSelector() {
        const sel = document.getElementById("gearHeroSelect");
        if (!characters.length) {
            sel.innerHTML = `<option value="">${tr.gear_no_heroes_opt || ""}</option>`;
            return;
        }
        const lvlWord = tr.prof_lvl_short || "Ур.";
        sel.innerHTML = characters.map((ch) =>
            `<option value="${ch.id}" ${ch.id === activeCharId ? "selected" : ""}>${ch.name} (${lvlWord} ${ch.level})</option>`
        ).join("");
    }

    function formatStatBonusLine(statKey, val) {
        const label = STAT_LABELS[statKey] || statKey;
        const num = Math.round(Number(val || 0) * 100) / 100;
        const sign = num > 0 ? "+" : "";
        if (label.includes("(%)")) {
            const cleanLabel = label.replace(" (%)", "");
            return `${sign}${num}% ${cleanLabel}`;
        }
        return `${sign}${num} ${label}`;
    }

    function showItemTooltip(item, evt) {
        const tt = document.getElementById("gearTooltip");
        if (!item) {
            tt.style.display = "none";
            return;
        }
        const ch = getActiveChar();
        const evalItem = evaluateItemForHero(item, ch ? ch.level : 1);
        const raw = item.raw_fields || {};
        const typeLabel = raw.base_type_name || item.item_type || SLOT_LABELS[item.slot] || item.slot;
        const matLabel = raw.material_name || "";
        const matColor = raw.material_color || "#c94a38";
        const reqLvl = Number(item.level_req ?? raw.level_req ?? 1);
        const lines = evalItem.displayLines;

        const topNoteLines = new Array();
        const baseLines = new Array();
        const runeLines = new Array();
        const bonusLines = new Array();
        const reqHtml = new Array();

        if (item.class_restriction && item.class_restriction !== "all") {
            reqHtml.push(`${tr.gear_tt_req || "Требование:"} ${CLASS_LABELS[item.class_restriction] || item.class_restriction}`);
        }

        if (lines.length) {
            lines.forEach((line) => {
                let str = String(line || "").trim();
                if (!str || str.includes("(Base Item)") || str.includes("(Treasure)")) return;
                if (str.startsWith("%")) str = `5${str}`;

                if (str.startsWith("◈")) {
                    runeLines.push(str);
                } else if (/улучшается с повышением уровня|improves with level|scales with level/i.test(str)) {
                    if (!topNoteLines.includes(str)) topNoteLines.push(str);
                } else if (/^(?:требование:\s*уровень|requires:\s*level)\s+\d+/i.test(str)) {
                    reqHtml.push(`${tr.gear_tt_req_lvl_line || "Требование: уровень"} ${evalItem.effectiveLevel}`);
                } else if (/ограничение:|требование:|requires|restriction/i.test(str)) {
                    reqHtml.push(str);
                } else if (
                    /^\d+\s+(?:ед\.\s+брони|armor)/i.test(str) ||
                    /^\d+\s+(?:урона|.*\s+damage)\s*\(/i.test(str) ||
                    /пустая ячейка для рун|empty rune slot/i.test(str)
                ) {
                    baseLines.push(str);
                } else {
                    bonusLines.push(str);
                }
            });
        }

        if (!bonusLines.length && evalItem.stats && Object.keys(evalItem.stats).length) {
            Object.entries(evalItem.stats).forEach(([k, v]) => {
                if (Math.abs(Number(v || 0)) > 1e-9) {
                    bonusLines.push(formatStatBonusLine(k, v));
                }
            });
        }

        const itemLevelText = evalItem.isScalable
            ? `${tr.gear_tt_item_lvl || "Уровень предмета:"} ${evalItem.effectiveLevel} ${tr.gear_tt_scaled || "(масштабируется)"}`
            : `${tr.gear_tt_item_lvl || "Уровень предмета:"} ${evalItem.effectiveLevel}`;

        const effectiveReqLvl = evalItem.isScalable && reqLvl > 1
            ? evalItem.effectiveLevel
            : reqLvl;

        if (effectiveReqLvl > 1) {
            reqHtml.push(`${tr.gear_tt_req_lvl || "Требуемый уровень:"} ${effectiveReqLvl}`);
        }

        const htmlParts = new Array();
        htmlParts.push(`<div class="da-gear-tooltip-title">${item.name}</div>`);
        htmlParts.push(`<div class="da-gear-tooltip-sub">${typeLabel}</div>`);
        htmlParts.push(`<div class="da-gear-tooltip-sub">${itemLevelText}</div>`);
        if (matLabel) {
            htmlParts.push(`<div class="da-gear-tooltip-mat" id="ttMatLabel">${matLabel}</div>`);
        }
        htmlParts.push('<div class="da-gear-tooltip-stats">');
        topNoteLines.forEach((l) => htmlParts.push(`<div class="da-tt-bonus mb-1">${l}</div>`));
        baseLines.forEach((l) => htmlParts.push(`<div class="text-light fw-semibold mb-1">${l}</div>`));
        runeLines.forEach((l) => htmlParts.push(`<div class="text-gold fw-semibold mb-1">${l}</div>`));
        bonusLines.forEach((l) => htmlParts.push(`<div class="da-tt-bonus">${l}</div>`));
        if (!topNoteLines.length && !baseLines.length && !runeLines.length && !bonusLines.length) {
            htmlParts.push(`<div class="text-da-muted">${tr.gear_tt_no_props || ""}</div>`);
        }
        if (reqHtml.length) {
            htmlParts.push(`<div class="da-tt-req">${reqHtml.join("<br>")}</div>`);
        }
        if (item.description) {
            htmlParts.push(`<div class="mt-2 small text-da-muted fst-italic">${item.description}</div>`);
        }
        htmlParts.push("</div>");

        tt.innerHTML = htmlParts.join("");
        const matEl = document.getElementById("ttMatLabel");
        if (matEl) matEl.style.color = matColor;
        tt.style.display = "block";
        moveItemTooltip(evt);
    }

    function moveItemTooltip(evt) {
        const tt = document.getElementById("gearTooltip");
        if (tt.style.display === "none") return;
        const x = Math.min(window.innerWidth - 335, evt.clientX + 16);
        const y = Math.min(window.innerHeight - 260, evt.clientY + 14);
        tt.style.left = Math.max(8, x) + "px";
        tt.style.top = Math.max(8, y) + "px";
    }

    function hideItemTooltip() {
        document.getElementById("gearTooltip").style.display = "none";
    }

    function renderDollAndStats() {
        const ch = getActiveChar();
        const titleEl = document.getElementById("dollHeroTitle");
        if (titleEl) titleEl.textContent = ch ? ch.name : (tr.gear_doll_unselected || "");
        const subEl = document.getElementById("dollHeroSub");
        if (subEl) subEl.textContent = ch ? (`${tr.prof_lbl_level || "Уровень"} ${ch.level}`) : "";
        document.getElementById("dollCenterName").textContent = ch ? ch.name : (tr.gear_doll_no_hero || "");

        const crestEl = document.getElementById("dollClassCrest");
        if (crestEl) {
            const crestFile = (ch && CLASS_CRESTS[ch.class_key]) || "ico_mage_class.png";
            crestEl.src = "/static/img/" + crestFile;
        }

        const eq = (ch && ch.equipped_items) ? ch.equipped_items : {};
        const mainItem = Number(eq.main_hand || 0)
            ? items.find((it) => it.id === Number(eq.main_hand))
            : null;
        const mainIsTwoHanded = isTwoHandedItem(mainItem);

        document.querySelectorAll(".da-equip-slot").forEach((slotEl) => {
            const sKey = slotEl.dataset.slot;
            const itemId = Number(eq[sKey] || 0);
            const item = itemId ? items.find((it) => it.id === itemId) : null;
            slotEl.innerHTML = "";
            slotEl.classList.remove("two-hand-ghost");
            const img = document.createElement("img");

            if (sKey === "off_hand" && !item && mainIsTwoHanded && mainItem) {
                slotEl.classList.add("equipped", "two-hand-ghost");
                img.className = "da-item-icon";
                img.src = iconUrl(mainItem.icon, mainItem.slot);
                img.onerror = () => {
                    img.onerror = null;
                    img.src = "/static/img/" + (SLOT_FALLBACK_ICONS[mainItem.slot] || "ico_1h_sword_2") + ".png";
                };
                slotEl.appendChild(img);
                slotEl.onmouseenter = (e) => showItemTooltip(mainItem, e);
                slotEl.onmousemove = moveItemTooltip;
                slotEl.onmouseleave = hideItemTooltip;
                slotEl.onclick = () => {
                    if (!ch) return;
                    delete ch.equipped_items.main_hand;
                    hideItemTooltip();
                    renderDollAndStats();
                    renderInventoryList();
                };
                return;
            }

            if (item) {
                slotEl.classList.add("equipped");
                img.className = "da-item-icon";
                img.src = iconUrl(item.icon, item.slot);
                img.onerror = () => {
                    img.onerror = null;
                    img.src = "/static/img/" + (SLOT_FALLBACK_ICONS[item.slot] || "ico_1h_sword_2") + ".png";
                };
                slotEl.appendChild(img);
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
                img.className = "da-slot-empty-bg";
                img.src = "/static/img/" + (SLOT_EMPTY_TEXTURES[sKey] || "_Slot_Weapon.png.png");
                img.alt = SLOT_LABELS[sKey] || "";
                slotEl.appendChild(img);
                slotEl.onmouseenter = null;
                slotEl.onmousemove = null;
                slotEl.onmouseleave = null;
                slotEl.onclick = () => {
                    activeSlotFilter = (activeSlotFilter === sKey) ? null : sKey;
                    document.querySelectorAll(".da-equip-slot").forEach((el) => el.classList.remove("selected-slot"));
                    if (activeSlotFilter) {
                        slotEl.classList.add("selected-slot");
                        document.getElementById("invCategoryTitle").textContent = `${tr.gear_inv_slot_prefix || "Слот:"} ${SLOT_LABELS[sKey]}`;
                    } else {
                        document.getElementById("invCategoryTitle").textContent = tr.gear_inv_all_title || "Все предметы";
                    }
                    renderInventoryList();
                };
            }
        });

        const totals = {};
        const baseAttrs = (ch && ch.attributes) ? ch.attributes : {};
        const GEAR_ONLY_STATS = new Set([
            "Armor_Scaled",
            "Fire_Resistance_Scaled",
            "Cold_Resistance_Scaled",
            "Electricity_Resistance_Scaled",
            "Nature_Resistance_Scaled",
            "Spirit_Resistance_Scaled"
        ]);
        STAT_FIELDS.forEach(([k]) => {
            if (GEAR_ONLY_STATS.has(k)) {
                totals[k] = 0;
                return;
            }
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
            if (it) {
                const evalStats = evaluateItemForHero(it, ch ? ch.level : 1).stats;
                Object.entries(evalStats).forEach(([sk, val]) => {
                    totals[sk] = (totals[sk] || 0) + Number(val || 0);
                });
            }
        });

        const grid = document.getElementById("calcStatsGrid");
        grid.innerHTML = "";
        const allowedKeys = CALC_STAT_GROUPS[activeCalcTab] || CALC_STAT_GROUPS.primary;
        STAT_FIELDS.filter(([k]) => allowedKeys.has(k)).forEach(([k, label]) => {
            const v = Math.round((totals[k] || 0) * 100) / 100;
            const cell = document.createElement("div");
            cell.className = "da-calc-stat-card";

            const sp = document.createElement("span");
            sp.textContent = label;

            const st = document.createElement("strong");
            st.textContent = String(v);

            cell.appendChild(sp);
            cell.appendChild(st);
            grid.appendChild(cell);
        });
    }

    function renderInventoryList() {
        const listEl = document.getElementById("invItemsList");
        const ch = getActiveChar();
        const equippedIds = new Set(Object.values((ch && ch.equipped_items) || {}).map(Number));

        const query = (document.getElementById("invSearchInput")?.value || "").trim().toLowerCase();
        const statFilter = (document.getElementById("invStatFilterSelect")?.value || "").trim();

        const filtered = items.filter((it) => {
            if (activeSlotFilter) {
                const normSlot = (activeSlotFilter === "ring_2") ? "ring_1" : activeSlotFilter;
                if (it.slot !== normSlot) return false;
            } else if (activeCategory !== "all" && getSlotCategory(it.slot) !== activeCategory) {
                return false;
            }
            if (statFilter) {
                const st = it.stats || {};
                if (!st[statFilter] || Math.abs(Number(st[statFilter])) <= 1e-9) {
                    return false;
                }
            }
            if (query && !(it.name || "").toLowerCase().includes(query) && !(it.item_tag || "").toLowerCase().includes(query)) {
                return false;
            }
            return true;
        });
        const seenKeys = new Set();
        const uniqueFiltered = filtered.filter((it) => {
            const evalIt = evaluateItemForHero(it, ch ? ch.level : 1);
            const sortedStats = Object.keys(evalIt.stats || {})
                .sort()
                .map((k) => `${k}:${evalIt.stats[k]}`)
                .join(";");
            const sig = `${it.name}|${it.slot}|${evalIt.effectiveLevel}|${sortedStats}`;
            if (seenKeys.has(sig)) return false;
            seenKeys.add(sig);
            return true;
        });
        document.getElementById("invCountLabel").textContent = String(uniqueFiltered.length);

        listEl.innerHTML = "";
        const visibleItems = uniqueFiltered.slice(0, 200);
        visibleItems.forEach((it) => {
            const isEq = equippedIds.has(it.id);
            const evalIt = evaluateItemForHero(it, ch ? ch.level : 1);
            const stars = Math.min(5, Math.max(1, Math.ceil(evalIt.effectiveLevel / 5)));
            const statKeys = Object.keys(evalIt.stats || {}).filter((k) => Math.abs(Number(evalIt.stats[k] || 0)) > 1e-9);
            const statPreview = statKeys.slice(0, 2).map((k) => formatStatBonusLine(k, evalIt.stats[k])).join(" · ");
            const row = document.createElement("div");
            row.className = "da-inv-row" + (isEq ? " is-equipped" : "");

            const iconBox = document.createElement("div");
            iconBox.className = "da-inv-icon";
            const img = document.createElement("img");
            img.src = iconUrl(it.icon, it.slot);
            img.onerror = () => {
                img.onerror = null;
                img.src = "/static/img/" + (SLOT_FALLBACK_ICONS[it.slot] || "ico_1h_sword_2") + ".png";
            };
            iconBox.appendChild(img);

            const infoBox = document.createElement("div");
            const titleEl = document.createElement("div");
            titleEl.className = (isEq ? "text-gold" : "text-light") + " da-inv-item-title";
            titleEl.textContent = it.name;

            const subEl = document.createElement("div");
            subEl.className = "small text-da-muted";
            subEl.textContent = (SLOT_LABELS[it.slot] || it.slot) + (statPreview ? " · " + statPreview : "");

            infoBox.appendChild(titleEl);
            infoBox.appendChild(subEl);

            const starsEl = document.createElement("div");
            starsEl.className = "da-stars";
            starsEl.textContent = "★".repeat(stars) + "☆".repeat(5 - stars);

            row.appendChild(iconBox);
            row.appendChild(infoBox);
            row.appendChild(starsEl);

            row.addEventListener("mouseenter", (e) => showItemTooltip(it, e));
            row.addEventListener("mousemove", moveItemTooltip);
            row.addEventListener("mouseleave", hideItemTooltip);
            row.addEventListener("click", () => {
                const hero = getActiveChar();
                if (!hero) return;
                hero.equipped_items = hero.equipped_items || {};
                let targetSlot = it.slot;

                const curMainId = Number(hero.equipped_items.main_hand || 0);
                const curMainItem = curMainId ? items.find((x) => x.id === curMainId) : null;
                const curOffId = Number(hero.equipped_items.off_hand || 0);

                if (targetSlot === "main_hand" && isTwoHandedItem(it) && curOffId) {
                    row.classList.add("is-conflict");
                    setTimeout(() => {
                        row.classList.remove("is-conflict");
                    }, 550);
                    return;
                }

                if (targetSlot === "off_hand" && isTwoHandedItem(curMainItem)) {
                    row.classList.add("is-conflict");
                    setTimeout(() => {
                        row.classList.remove("is-conflict");
                    }, 550);
                    return;
                }

                if (it.slot === "ring_1") {
                    if (Number(hero.equipped_items.ring_1) === it.id) {
                        delete hero.equipped_items.ring_1;
                        renderDollAndStats();
                        renderInventoryList();
                        return;
                    }
                    if (Number(hero.equipped_items.ring_2) === it.id) {
                        delete hero.equipped_items.ring_2;
                        renderDollAndStats();
                        renderInventoryList();
                        return;
                    }
                    if (hero.equipped_items.ring_1 && !hero.equipped_items.ring_2) {
                        targetSlot = "ring_2";
                    }
                }
                if (Number(hero.equipped_items[targetSlot]) === it.id) {
                    delete hero.equipped_items[targetSlot];
                } else {
                    hero.equipped_items[targetSlot] = it.id;
                }
                renderDollAndStats();
                renderInventoryList();
            });

            listEl.appendChild(row);
        });
    }

    document.getElementById("gearCategoryTabs").addEventListener("click", (e) => {
        const tab = e.target.closest("[data-cat]");
        if (!tab) return;
        document.querySelectorAll("#gearCategoryTabs .da-cat-tab").forEach((t) => {
            t.classList.remove("active");
        });
        tab.classList.add("active");
        activeSlotFilter = null;
        document.querySelectorAll(".da-equip-slot").forEach((el) => {
            el.classList.remove("selected-slot");
        });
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
    document.getElementById("invStatFilterSelect").addEventListener("change", renderInventoryList);
    document.getElementById("invResetFiltersBtn").addEventListener("click", () => {
        document.getElementById("invSearchInput").value = "";
        document.getElementById("invStatFilterSelect").value = "";
        activeSlotFilter = null;
        activeCategory = "all";
        document.querySelectorAll(".da-equip-slot").forEach((el) => {
            el.classList.remove("selected-slot");
        });
        document.querySelectorAll("#gearCategoryTabs .da-cat-tab").forEach((t) => {
            t.classList.toggle("active", t.dataset.cat === "all");
        });
        document.getElementById("invCategoryTitle").textContent = tr.gear_inv_all_title || "Все предметы";
        renderInventoryList();
    });

    document.getElementById("saveEquipBtn").addEventListener("click", async () => {
        const hero = getActiveChar();
        if (!hero) return;
        const resp = await fetch("/api/profile/characters/" + hero.id, {
            method: "PUT",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": CSRF_TOKEN
            },
            body: JSON.stringify({
                equipped_items: hero.equipped_items || {}
            })
        });
        if (resp.ok) {
            const btn = document.getElementById("saveEquipBtn");
            btn.textContent = tr.gear_btn_saved || "";
            setTimeout(() => {
                btn.textContent = tr.gear_btn_save || "";
            }, 1400);
        }
    });

    const calcTabsEl = document.getElementById("gearCalcTabs");
    if (calcTabsEl) {
        calcTabsEl.addEventListener("click", (e) => {
            const btn = e.target.closest("[data-calc-cat]");
            if (!btn) return;
            calcTabsEl.querySelectorAll(".da-gear-stat-tab").forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            activeCalcTab = btn.dataset.calcCat || "primary";
            renderDollAndStats();
        });
    }

    function forceHideGearTooltip() {
        const tt = document.getElementById("gearTooltip");
        if (tt) tt.style.display = "none";
    }

    document.addEventListener("pointerdown", (e) => {
        if (!e.target.closest(".da-equip-slot, .da-inv-row, #gearTooltip")) {
            forceHideGearTooltip();
        }
    });
    window.addEventListener("scroll", forceHideGearTooltip, {passive: true});
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") forceHideGearTooltip();
    });

    renderHeroSelector();
    renderDollAndStats();
    renderInventoryList();
});