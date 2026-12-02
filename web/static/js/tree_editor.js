/** Инспектор и редактор способностей (abi_base, пассивки, улучшения upgrade_1..4, оценка ML) */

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
STAT_LABELS["aoe_primary"] = "Основная область (aoe_primary)";
STAT_LABELS["aoe_secondary"] = "Доп. область (aoe_secondary)";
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

function formatStatValue(key, val) {
    if (key === "cooldown") return val + " с";
    if (key === "float_1" || key === "float_2") return val + "x";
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
    ["aoe_primary", "aoe_secondary"].forEach((aoeKey) => {
        const val = Number(raw[aoeKey] || d[aoeKey] || 0);
        if (val > 0) res[aoeKey] = val;
    });
    return res;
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

    // Вспомогательная функция подстановки тегов параметров и иконок в блок текста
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
                const mInt = line.match(/<int([1-3])\s*\/?>/i);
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
            .replace(/&lt;damage\s*\/&gt;/gi, () => String(getNum("float_1")))
            .replace(/&lt;force\s*\/&gt;/gi, () => String(getNum("float_2")))
            .replace(/&lt;duration\s*\/&gt;/gi, () => String(getNum("float_3")))
            .replace(/&lt;interval\s*\/&gt;/gi, () => String(getNum("float_4")))
            .replace(/&lt;float([1-9]|1[0-2])x100\s*\/&gt;/gi, (_m, n) => String(Math.round(getNum("float_" + n) * 100)))
            .replace(/&lt;float([1-9]|1[0-2])\s*\/&gt;/gi, (_m, n) => String(getNum("float_" + n)))
            .replace(/&lt;int([1-3])\s*\/&gt;/gi, (_m, n) => String(Math.round(getNum("int_" + n))))
            .replace(/&lt;passive([1-9]|1[0-2])(?:x100)?\s*\/&gt;/gi, (_m, n) => {
                const pid = getNum("passive_" + n);
                return (pid > 0 && PASSIVES_MAP[String(pid)]) ? escAttr(PASSIVES_MAP[String(pid)].summary) : "";
            })

            .replace(/&lt;brittleicon\s*\/&gt;/gi, '<img src="/static/img/ico_brittle.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">')
            .replace(/&lt;staggericon\s*\/&gt;/gi, '<img src="/static/img/ico_stagger.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">')
            .replace(/&lt;disorienticon\s*\/&gt;/gi, '<img src="/static/img/ico_disorient.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">')
            .replace(
                /\[\[ICON:(ico_[a-z0-9_]+)\]\]/gi,
                '<img src="/static/img/$1.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt="">'
            );

        return res;
    };

    // Разворачиваем <upgrade1/>..<upgrade4/> до подстановки тегов
    let expanded = String(rawDesc).replace(/<upgrade([1-4])\s*\/?>/gi, (_match, idxStr) => {
        const idx = Number(idxStr);
        const upId = Number(rawF["upgrade_" + idx] || 0);
        if (upId > 0) {
            if (!isUpgradedView) return "";
            const upNode = NODES_BY_ID[String(upId)];
            if (!upNode || !upNode.description) return "";
            // Отбрасываем абзацы/строки улучшений, помеченные <nocopy/>
            // Отбрасываем только строки улучшений, начинающиеся с <nocopy/>
            const copyableLines = String(upNode.description)
                .split(/\r?\n/)
                .filter((ln) => !/^\s*<nocopy\s*\/?>/i.test(ln))
                .map((ln) => ln.trim())
                .filter(Boolean);
            return copyableLines.join("\n");
        }
        if (idx === 1) {
            const passiveLines = [];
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
        {re: /(^|[\s(>])(ОШЕЛОМЛ[ЕЁ]Н+[А-ЯЁ]*)/g, icon: "ico_stagger"},
        {re: /(^|[\s(>])(ХРУПК[А-ЯЁ]*)/g, icon: "ico_brittle"},
        {re: /(^|[\s(>])(ДЕЗОРИЕНТИРОВАН+[А-ЯЁ]*)/g, icon: "ico_disorient"}
    ];
    wordIcons.forEach(({re, icon}) => {
        html = html.replace(
            re,
            '$1<img src="/static/img/' + icon + '.png" class="da-status-inline-icon" onerror="this.style.display=\'none\'" alt=""><strong>$2</strong>'
        );
    });

    const dedupedLines = [];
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

    const rawF = data.raw_fields || {};
    const calcEffectiveAoe = (withUpgrades) => {
        let totalAoe = Number(rawF.aoe_primary || 0);
        if (withUpgrades) {
            for (let u = 1; u <= 4; u++) {
                const uid = Number(rawF["upgrade_" + u] || 0);
                if (uid > 0 && NODES_BY_ID[String(uid)]) {
                    const uRaw = NODES_BY_ID[String(uid)].raw_fields || {};
                    totalAoe += Number(uRaw.aoe_primary || 0);
                }
            }
        }
        return totalAoe;
    };

    const descHtml = data.description
        ? '<div id="abilityDescBox" class="da-insp-desc">' + renderDescriptionHtml(data.description, data) + '</div>'
        : "";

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
        upgradesBlockHtml;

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
                ["aoe_primary", "aoe_secondary"].forEach((aoeKey) => {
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
        '<div class="da-editor-section-title">Основные сведения</div>',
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
            isEditorDirty = true;
            updateCreateUpgradeState();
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
            if (uSel) extraRaw["upgrade_" + uIdx] = parseInt(uSel.value, 10) || 0;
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


