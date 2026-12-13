/** Инспектор способностей: рендер тултипов BioWare, характеристики и сравнение с улучшениями */

const inspectorContent = document.getElementById("nodeInspectorContent");
const balanceResultBox = document.getElementById("balanceResultBox");
const treeInspector = document.getElementById("treeInspector");
const inspectorHeaderTitle = document.getElementById("inspectorHeaderTitle");
const inspectorToolbar = document.getElementById("inspectorToolbar");
const topEditBtn = document.getElementById("topEditBtn");
const topDeleteBtn = document.getElementById("topDeleteBtn");
const topBalanceBtn = document.getElementById("topBalanceBtn");
const inspDragToggle = document.getElementById("inspDragToggle");

const STAT_LABELS = {
    cost: TREE_I18N.tree_stat_cost || "Стоимость",
    cooldown: TREE_I18N.tree_stat_cd || "Перезарядка",
    float_1: TREE_I18N.tree_stat_f1 || "Урон (float_1)",
    float_2: TREE_I18N.tree_stat_f2 || "Сила (float_2)",
    float_3: TREE_I18N.tree_stat_f3 || "Длительность (float_3)",
    float_4: TREE_I18N.tree_stat_f4 || "Интервал (float_4)",
    float_5: TREE_I18N.tree_stat_f5 || "Модификатор (float_5)",
};
const paramTpl = TREE_I18N.tree_stat_param_tpl || "Параметр {key}";
for (let fi = 6; fi <= 12; fi++) {
    STAT_LABELS["float_" + fi] = paramTpl.replace("{key}", "float_" + fi);
}
for (let ii = 1; ii <= 3; ii++) {
    STAT_LABELS["int_" + ii] = paramTpl.replace("{key}", "int_" + ii);
}
const passiveTpl = TREE_I18N.tree_stat_passive_tpl || "Пассивный эффект passive_{idx}";
for (let idx = 1; idx <= 12; idx++) {
    STAT_LABELS["passive_" + idx] = passiveTpl.replace("{idx}", String(idx));
}
STAT_LABELS["aoe_primary"] = TREE_I18N.tree_stat_aoe1 || "Основная область (aoe_primary)";
STAT_LABELS["aoe_secondary"] = TREE_I18N.tree_stat_aoe2 || "Доп. область (aoe_secondary)";
const STAT_ORDER = Object.keys(STAT_LABELS);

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
            if (nd.raw_fields) {
                let clearedParent = false;
                for (let u = 1; u <= 4; u++) {
                    if (Number(nd.raw_fields["upgrade_" + u]) === delId) {
                        nd.raw_fields["upgrade_" + u] = 0;
                        clearedParent = true;
                    }
                }
                if (clearedParent) {
                    nd.has_upgrades = new Array(1, 2, 3, 4).some((u) => Number(nd.raw_fields["upgrade_" + u]) > 0);
                    if (!nd.has_upgrades) nd.upgraded_stats = {};
                }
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
            `<div class="text-da-muted small">${TREE_I18N.tree_insp_marked_del || ""}</div>`;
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

        balanceResultBox.innerHTML = `<span class="text-da-muted">${TREE_I18N.tree_insp_bal_query || ""}</span>`;
        const resp = await fetch(CHAT_URL, {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({message: selectedAbilityData.label + ": " + statsSummary})
        });
        const res = await resp.json();
        if (!resp.ok) {
            balanceResultBox.innerHTML = `<span class="text-danger">${res.error || TREE_I18N.tree_insp_bal_err || ""}</span>`;
            return;
        }
        const p = res.prediction;
        balanceResultBox.innerHTML =
            `<div class="text-gold text-uppercase fw-bold mb-1">${TREE_I18N.tree_insp_bal_verdict || ""}</div>` +
            `<div>${TREE_I18N.tree_insp_bal_label || ""} <span class="text-gold text-uppercase fw-bold">${p.balance_verdict}</span></div>` +
            `<div>${TREE_I18N.tree_insp_lore_label || ""} <strong>${(p.lore_score * 100).toFixed(1)}%</strong></div>`;
    });
}

function formatStatValue(key, val) {
    if (key === "cooldown") return val + " " + (TREE_I18N.chat_unit_sec || "с");
    if (key === "float_1") {
        const hero = typeof getSelectedHero === "function" ? getSelectedHero() : null;
        if (hero && Number(hero.ability_base_damage) > 0) {
            const calcDmg = Math.round(Number(hero.ability_base_damage) * Number(val));
            return val + "x (" + calcDmg + " " + (TREE_I18N.tree_insp_dmg_unit || "ед. урона") + ")";
        }
        return val + "x";
    }
    if (key === "float_2") return val + "x";
    if (key.startsWith("passive_") && Number(val) > 0) {
        const pInfo = PASSIVES_MAP[String(val)];
        return pInfo ? (val + " (" + pInfo.summary + ")") : String(val);
    }
    if ((key === "aoe_primary" || key === "aoe_secondary") && Number(val) > 0) {
        const aInfo = PERSISTENT_MAP[String(val)];
        return aInfo ? (val + " (" + aInfo.summary + ")") : String(val);
    }
    return String(val);
}

function buildBaseStats(d) {
    const res = (d.base_stats && Object.keys(d.base_stats).length > 0) ? {...d.base_stats} : {};
    if (Object.keys(res).length === 0) {
        STAT_ORDER.forEach((k) => {
            if (d[k] !== undefined && Number(d[k]) !== 0) res[k] = d[k];
        });
    }
    const raw = d.raw_fields || {};
    new Array("aoe_primary", "aoe_secondary").forEach((aoeKey) => {
        const val = Number(raw[aoeKey] || d[aoeKey] || 0);
        if (val > 0) res[aoeKey] = val;
    });
    return res;
}

function renderStatsHtml(currentStats, baseStats, isUpgradedMode) {
    const entries = STAT_ORDER
        .filter((k) => currentStats[k] !== undefined && Number(currentStats[k]) !== 0)
        .map((k) => new Array(k, currentStats[k]));

    if (!entries.length) return "";
    return '<div class="da-insp-stats-grid">' +
        entries.map(([k, v]) => {
            const changed = isUpgradedMode && (baseStats[k] === undefined || Number(baseStats[k]) !== Number(v));
            const label = STAT_LABELS[k] || k;
            return '<div class="da-stat-cell">' +
                '<span class="da-stat-label da-stat-label--lg">' + label + '</span>' +
                '<span class="da-stat-val' + (changed ? ' upgraded-highlight' : '') + '">' + formatStatValue(k, v) + '</span>' +
                '</div>';
        }).join("") +
        '</div>';
}

function renderDescriptionHtml(rawDesc, abilityData = selectedAbilityData, isUpgradedView = false) {
    if (!rawDesc) return "";
    const rawF = (abilityData && abilityData.raw_fields) || {};
    const baseF = (abilityData && abilityData.base_stats) || {};
    const getNum = (k) => {
        if (baseF[k] !== undefined && baseF[k] !== null) return Number(baseF[k]);
        if (rawF[k] !== undefined && rawF[k] !== null) return Number(rawF[k]);
        if (abilityData && abilityData[k] !== undefined) return Number(abilityData[k]);
        return 0;
    };

    const substituteTags = (txt, hideZeroLines = true) => {
        let lines = String(txt).split(/\r?\n/);
        if (hideZeroLines) {
            lines = lines.filter((line) => {
                const mFloat = line.match(/<float([1-9]|1[0-2])(?:x100)?\s*\/?>/i);
                if (mFloat && Math.abs(getNum("float_" + mFloat[1])) < 1e-9) return false;
                if (/<damage\s*\/?>/i.test(line) && Math.abs(getNum("float_1")) < 1e-9) return false;
                if (/<force\s*\/?>/i.test(line) && Math.abs(getNum("float_2")) < 1e-9) return false;
                if (/<duration\s*\/?>/i.test(line) && Math.abs(getNum("float_3")) < 1e-9) return false;
                if (/<interval\s*\/?>/i.test(line) && Math.abs(getNum("float_4")) < 1e-9) return false;
                const mInt = line.match(/<int([1-3])(?:div1000)?\s*\/?>/i);
                if (mInt && Math.round(getNum("int_" + mInt[1])) === 0) return false;
                return true;
            });
        }

        let res = lines.join("\n")
            .replace(/<nocopy\s*\/?>/gi, "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;");

        res = res
            .replace(/&lt;damage\s*\/&gt;/gi, () => {
                const mult = getNum("float_1");
                const hero = typeof getSelectedHero === "function" ? getSelectedHero() : null;
                if (hero && Number(hero.ability_base_damage) > 0) {
                    return String(Math.round(Number(hero.ability_base_damage) * mult));
                }
                return String(mult);
            })
            .replace(/&lt;force\s*\/&gt;/gi, () => String(getNum("float_2")))
            .replace(/&lt;duration\s*\/&gt;/gi, () => String(getNum("float_3")))
            .replace(/&lt;interval\s*\/&gt;/gi, () => String(getNum("float_4")))
            .replace(/&lt;float([1-9]|1[0-2])x100\s*\/&gt;/gi, (_m, n) => String(Math.round(getNum("float_" + n) * 100)))
            .replace(/&lt;float([1-9]|1[0-2])\s*\/&gt;/gi, (_m, n) => String(getNum("float_" + n)))
            .replace(/&lt;int([1-3])div1000\s*\/&gt;/gi, (_m, n) => {
                const sec = getNum("int_" + n) / 1000;
                return Number.isInteger(sec) ? String(sec) : String(Number(sec.toFixed(2)));
            })
            .replace(/&lt;int([1-3])\s*\/&gt;/gi, (_m, n) => String(Math.round(getNum("int_" + n))))
            .replace(/&lt;passive([1-9]|1[0-2])(?:x100)?\s*\/&gt;/gi, (_m, n) => {
                const pid = getNum("passive_" + n);
                return (pid > 0 && PASSIVES_MAP[String(pid)]) ? escAttr(PASSIVES_MAP[String(pid)].summary) : "";
            })
            .replace(/&lt;brittleicon\s*\/&gt;/gi, '<img src="/static/img/ico_brittle.png" class="da-status-inline-icon" alt="">')
            .replace(/&lt;staggericon\s*\/&gt;/gi, '<img src="/static/img/ico_stagger.png" class="da-status-inline-icon" alt="">')
            .replace(/&lt;disorienticon\s*\/&gt;/gi, '<img src="/static/img/ico_disorient.png" class="da-status-inline-icon" alt="">')
            .replace(
                /\[\[ICON:(ico_[a-z0-9_]+)\]\]/gi,
                '<img src="/static/img/$1.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">'
            );

        return res;
    };

    let expanded = String(rawDesc).replace(/<upgrade([1-4])\s*\/?>/gi, (_match, idxStr) => {
        const idx = Number(idxStr);
        const upId = Number(rawF["upgrade_" + idx] || 0);
        if (upId > 0) {
            if (!isUpgradedView) return "";
            const explicitId = Number(rawF["upgrade_" + idx] || 0);
            const upNode = explicitId > 0 ? NODES_BY_ID[String(explicitId)] : null;
            if (!upNode || !upNode.description) return "";
            const copyableLines = String(upNode.description)
                .split(/\r?\n/)
                .filter((ln) => !/^\s*<nocopy\s*\/?>/i.test(ln))
                .map((ln) => ln.trim())
                .filter(Boolean);
            return copyableLines.join("\n");
        }
        if (idx === 1) {
            const passiveLines = new Array();
            for (let pIdx = 1; pIdx <= 12; pIdx++) {
                const pid = getNum("passive_" + pIdx);
                if (pid > 0 && PASSIVES_MAP[String(pid)]) {
                    passiveLines.push(PASSIVES_MAP[String(pid)].summary);
                }
            }
            return passiveLines.length ? ("\n" + passiveLines.join("\n")) : "";
        }
        return "";
    });

    let html = substituteTags(expanded, true);

    const wordIcons = [
        {re: /(^|[\s(>])(ОШЕЛОМЛ[ЕЁ]Н+[А-ЯЁ]*|STAGGER[A-Z]*)/g, icon: "ico_stagger"},
        {re: /(^|[\s(>])(ХРУПК[А-ЯЁ]*|BRITTLE)/g, icon: "ico_brittle"},
        {re: /(^|[\s(>])(ДЕЗОРИЕНТИРОВАН+[А-ЯЁ]*|DISORIENT[A-Z]*)/g, icon: "ico_disorient"}
    ];
    wordIcons.forEach(({re, icon}) => {
        html = html.replace(re, (full, prefix, word, offset, str) => {
            const before = str.slice(Math.max(0, offset - 180), offset);
            if (before.includes(icon + ".png")) {
                return prefix + "<strong>" + word + "</strong>";
            }
            return prefix + '<img src="/static/img/' + icon + '.png" class="da-status-inline-icon" alt=""><strong>' + word + '</strong>';
        });
    });

    const dedupedLines = new Array();
    const seenNonEmpty = new Set();
    for (const ln of html.replace(/\n{3,}/g, "\n\n").trim().split("\n")) {
        const key = ln.trim();
        if (!key) {
            dedupedLines.push("");
        } else if (!seenNonEmpty.has(key)) {
            seenNonEmpty.add(key);
            dedupedLines.push(ln);
        }
    }
    return dedupedLines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

function findLinkedUpgradeNodes(data) {
    const rawF = data.raw_fields || {};
    const ids = new Set();
    for (let u = 1; u <= 4; u++) {
        const uid = Number(rawF["upgrade_" + u] || 0);
        if (uid > 0 && NODES_BY_ID[String(uid)]) ids.add(String(uid));
    }
    Object.values(NODES_BY_ID).forEach((nd) => {
        if ((nd.is_upgrade || Number(nd.type_use) === 4) && Number(nd.req_1) === Number(data.id)) {
            ids.add(String(nd.id));
        }
    });
    return Array.from(ids).map((id) => NODES_BY_ID[id]).filter(Boolean);
}

function computeLiveUpgradedStats(data, baseStats) {
    const linkedUps = findLinkedUpgradeNodes(data);
    if (!linkedUps.length) {
        return (data.upgraded_stats && Object.keys(data.upgraded_stats).length > 0)
            ? {...data.upgraded_stats}
            : {};
    }
    const merged = {...baseStats};
    linkedUps.forEach((up) => {
        const uBase = buildBaseStats(up);
        const uRaw = up.raw_fields || {};
        if (uBase.cost !== undefined || uRaw.cost !== undefined) {
            merged.cost = Math.max(0, Number(merged.cost || 0) + Number(uBase.cost ?? uRaw.cost ?? 0));
        }
        if (uBase.cooldown !== undefined || uRaw.cooldown !== undefined) {
            merged.cooldown = Math.max(0, Number(merged.cooldown || 0) + Number(uBase.cooldown ?? uRaw.cooldown ?? 0));
        }
        for (let fi = 1; fi <= 12; fi++) {
            const fk = "float_" + fi;
            const addV = Number(uBase[fk] ?? uRaw[fk] ?? 0);
            if (Math.abs(addV) > 1e-9) {
                merged[fk] = Math.round((Number(merged[fk] || 0) + addV) * 100) / 100;
            }
        }
        for (let ii = 1; ii <= 3; ii++) {
            const ik = "int_" + ii;
            const addI = Number(uBase[ik] ?? uRaw[ik] ?? 0);
            if (addI !== 0) merged[ik] = Number(merged[ik] || 0) + addI;
        }
        new Array("aoe_primary", "aoe_secondary").forEach((aoeKey) => {
            const addAoe = Number(uRaw[aoeKey] || uBase[aoeKey] || 0);
            if (addAoe > 0) merged[aoeKey] = Number(merged[aoeKey] || 0) + addAoe;
        });
    });
    return merged;
}

function openAbilityInspector(data) {
    selectedAbilityData = data;
    if (inspectorToolbar) inspectorToolbar.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");
    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = TREE_I18N.tree_insp_title || "Инспектор умения";
    balanceResultBox.innerHTML = "";

    const baseStats = buildBaseStats(data);
    const linkedUpgradeNodes = findLinkedUpgradeNodes(data);
    const upStats = computeLiveUpgradedStats(data, baseStats);
    const hasUpgrades = linkedUpgradeNodes.length > 0 || Boolean(data.has_upgrades || Object.keys(upStats).length > 0);

    const reqItems = new Array();
    if (data.prereq_level > 0) {
        reqItems.push(`<span class="da-req-pill">${TREE_I18N.tree_insp_lvl || ""} <strong>${data.prereq_level}</strong></span>`);
    }
    if (data.prereq_investment > 0) {
        reqItems.push(`<span class="da-req-pill">${TREE_I18N.tree_insp_pts || ""} <strong>${data.prereq_investment}</strong></span>`);
    }

    const upgradeToggleHtml = hasUpgrades
        ? '<label class="da-upgrade-toggle">' +
        '<input type="checkbox" id="withUpgradesCheck">' +
        `<span>${TREE_I18N.tree_insp_with_up || ""}</span>` +
        '</label>'
        : "";

    const metaRowHtml = (reqItems.length || upgradeToggleHtml)
        ? '<div class="da-insp-reqs">' +
        (reqItems.length ? '<div class="da-insp-req-pills">' + reqItems.join("") + '</div>' : '<div></div>') +
        upgradeToggleHtml +
        '</div>'
        : "";

    const rawF = data.raw_fields || {};
    const descHtml = data.description
        ? '<div id="abilityDescBox" class="da-insp-desc">' + renderDescriptionHtml(data.description, data) + '</div>'
        : "";

    const linkedUpgrades = new Array();
    for (let uIdx = 1; uIdx <= 4; uIdx++) {
        const upId = Number(rawF["upgrade_" + uIdx] || 0);
        if (upId > 0) {
            const upNode = NODES_BY_ID[String(upId)];
            const clickCls = upNode ? " da-stat-cell--clickable" : "";
            const jumpAttr = upNode ? (' data-jump-node="' + upId + '"') : "";
            linkedUpgrades.push(
                `<div class="da-stat-cell${clickCls}"${jumpAttr}>` +
                `<span class="da-stat-label da-stat-label--md">${TREE_I18N.tree_insp_up_slot || "Улучшение"} ${uIdx}</span>` +
                `<span class="da-stat-val">${escAttr(upNode ? upNode.name : ("ID " + upId))}</span>` +
                '</div>'
            );
        }
    }
    const upgradesBlockHtml = linkedUpgrades.length
        ? '<div class="da-insp-stats-grid mt-2">' + linkedUpgrades.join("") + '</div>'
        : "";

    const headerParts = new Array();
    headerParts.push('<div class="da-insp-header">');
    headerParts.push('<div class="da-insp-icon-wrap shape-' + data.shape + '">');
    headerParts.push('<img src="/static/img/' + data.icon + '.png" onerror="this.src=\'/static/img/ico_attack.png\'" alt="">');
    headerParts.push('</div>');
    headerParts.push('<div>');
    headerParts.push('<div class="da-insp-title">' + escAttr(data.name) + '</div>');
    headerParts.push('<div class="da-insp-code">' + escAttr(data.label) + ' · ID ' + data.id + '</div>');
    headerParts.push('</div>');
    headerParts.push('</div>');
    headerParts.push(metaRowHtml);
    headerParts.push(descHtml);
    headerParts.push('<div id="inspStatsContainer">' + renderStatsHtml(baseStats, baseStats, false) + '</div>');
    headerParts.push(upgradesBlockHtml);

    inspectorContent.innerHTML = headerParts.join("");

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
                const effectiveUpStats = {...upStats};
                new Array("aoe_primary", "aoe_secondary").forEach((aoeKey) => {
                    let sumAoe = Number(baseStats[aoeKey] || 0);
                    for (let u = 1; u <= 4; u++) {
                        const uid = Number(rawF["upgrade_" + u] || 0);
                        if (uid > 0 && NODES_BY_ID[String(uid)]) {
                            const uRaw = NODES_BY_ID[String(uid)].raw_fields || {};
                            sumAoe += Number(uRaw[aoeKey] || 0);
                        }
                    }
                    if (sumAoe > 0) effectiveUpStats[aoeKey] = sumAoe;
                });
                const upgradedDataView = {...data, base_stats: effectiveUpStats};
                if (descBox) descBox.innerHTML = renderDescriptionHtml(data.description, upgradedDataView, true);
                if (statsBox) statsBox.innerHTML = renderStatsHtml(effectiveUpStats, baseStats, true);
            } else {
                if (descBox) descBox.innerHTML = renderDescriptionHtml(data.description, data, false);
                if (statsBox) statsBox.innerHTML = renderStatsHtml(baseStats, baseStats, false);
            }
        });
    }
}
