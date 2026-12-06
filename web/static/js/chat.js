const stageEl = document.querySelector(".da-chat-stage");
const csrfToken = (stageEl && stageEl.dataset.csrf) || "";
const statusUrl = (stageEl && stageEl.dataset.statusUrl) || "/chat/status";
const chatUrl = (stageEl && stageEl.dataset.chatUrl) || "/chat";
const clearUrl = (stageEl && stageEl.dataset.clearUrl) || "/chat/clear";

const chatBox = document.getElementById("chatBox");
const initialSessionsData = JSON.parse(chatBox.dataset.sessions || "{}");

const chatInput = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const inspectorBox = document.getElementById("inspectorBox");
const activeModeBadge = document.getElementById("activeModeBadge");
const mlStatusPill = document.getElementById("mlStatusPill");
const mlStatusText = document.getElementById("mlStatusText");
const llmStatusPill = document.getElementById("llmStatusPill");
const llmStatusText = document.getElementById("llmStatusText");
const branchMsgCountEl = document.getElementById("branchMsgCount");
const clearBranchBtn = document.getElementById("clearBranchBtn");

function updateBranchCounter() {
    if (!branchMsgCountEl) return;
    const count = Array.isArray(sessions[currentMode].history)
        ? sessions[currentMode].history.length
        : 0;
    branchMsgCountEl.textContent = String(count);
}

if (clearBranchBtn) {
    clearBranchBtn.addEventListener("click", async () => {
        const targetMode = currentMode;
        clearBranchBtn.disabled = true;
        try {
            const resp = await fetch(clearUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken
                },
                body: JSON.stringify({mode: targetMode})
            });
            if (resp.ok) {
                sessions[targetMode].history = [];
                sessions[targetMode].domHtml = createWelcomeHtml(targetMode);
                if (currentMode === targetMode) {
                    chatBox.innerHTML = sessions[targetMode].domHtml;
                    updateBranchCounter();
                }
            }
        } finally {
            clearBranchBtn.disabled = false;
        }
    });
}


const defaultInspectorHtml =
    '<div class="text-gold text-uppercase small fw-bold mb-2">Последний разбор</div>' +
    '<div class="text-da-muted small">' +
    'Отправьте описание способности в левом окне — здесь появятся сгенерированный <code>Label</code>, ' +
    'игровые поля, ближайший прототип и оценка баланса.' +
    '</div>';

const modeMeta = {
    refactor: {
        badge: "Рефакторинг",
        hint: "Опишите заклинание или боевой приём (например: Огненный суд: персонаж на 5 секунд призывает сферу, 35 маны, откат 18 сек)...",
        welcome:
            "Опишите заклинание или боевой приём свободным текстом. Я переведу его в строгие поля игры " +
            "(<code>float_1</code>, <code>float_2</code>, <code>cost</code>, <code>cooldown</code> и т.п.), " +
            "подберу прототипы из базы DA2 и сформирую каноническое описание для <code>.xml</code>."
    },
    lore: {
        badge: "Кодекс и Лор",
        hint: "Задайте вопрос о мире Тедаса...",
        welcome:
            "Добро пожаловать в архивы Круга Киркволла. Спрашивайте о лоре Тедаса, героях Dragon Age II " +
            "или обсудите соответствие вашей идеи канону."
    },
    balance: {
        badge: "Синтез и баланс",
        hint: "Опишите параметры умения...",
        welcome:
            "Ветка синтеза и аудита баланса. Опишите механику способности — я помогу сбалансировать стоимость, " +
            "перезарядку и придумаю тематическое улучшение (<code>UPGRADE</code>)."
    }
};

function escapeHtml(raw) {
    return String(raw || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

function formatTlkWithTags(raw) {
    return escapeHtml(raw).replace(
        /&lt;((?:float|int|passive|upgrade)\d+(?:x\d+)?\/|(?:damage|force|duration|interval|radius|procchance|cost|cooldown)\/)&gt;/gi,
        '<span class="da-tlk-tag">&lt;$1&gt;</span>'
    );
}


function createWelcomeHtml(modeKey) {
    const meta = modeMeta[modeKey] || modeMeta.refactor;
    return (
        '<div class="da-gothic-msg bot">' +
        '<div class="small text-gold fw-bold mb-1">Архивариус Круга</div>' +
        '<div>' + meta.welcome + '</div>' +
        '</div>'
    );
}

function buildUserMsgHtml(text) {
    return (
        '<div class="da-gothic-msg user">' +
        '<div class="small text-gold fw-bold mb-1">Хоук (Вы)</div>' +
        '<div style="white-space: pre-line;">' + escapeHtml(text) + '</div>' +
        '</div>'
    );
}

function buildBotResponseHtml(modeKey, replyText, features, prediction) {
    const p = prediction || {};
    const f = features || {};
    const isAbility = p.is_ability_analysis !== false;
    const mainReplyText = p.llm_reply || replyText || "";

    const topProto = Array.isArray(p.prototypes) ? p.prototypes.at(0) : null;
    const protoTitle = topProto
        ? (topProto.name ? `${topProto.name} (${topProto.label})` : topProto.label)
        : "не найден";

    const llmMainHtml = mainReplyText
        ? '<div class="mb-2" style="white-space: pre-line; line-height: 1.55; color: #f3e7d0;">' +
        escapeHtml(mainReplyText) +
        '</div>'
        : "";

    let techDetailsHtml = "";
    let inspectorHtml = "";

    if (isAbility) {
        const chips = [];
        if (f.ability_name) chips.push(`Название: <strong>${escapeHtml(f.ability_name)}</strong>`);
        chips.push(`Label: <strong>${escapeHtml(p.suggested_label || "—")}</strong>`);
        chips.push(`Cost: <strong>${f.cost ?? 0}</strong>`);
        chips.push(`CD: <strong>${f.cooldown ?? 0}с</strong>`);
        if (f.damage_mult) chips.push(`float_1: <strong>${f.damage_mult}x</strong>`);
        if (f.hit_count) chips.push(`float_2: <strong>${f.hit_count}x</strong>`);
        if (f.duration) chips.push(`float_3: <strong>${f.duration}с</strong>`);
        if (f.float_4) chips.push(`float_4: <strong>${f.float_4}с</strong>`);
        if (f.modifier_pct) chips.push(`float_5: <strong>${f.modifier_pct}</strong>`);
        for (let fi = 6; fi <= 12; fi++) {
            if (f["float_" + fi]) chips.push(`float_${fi}: <strong>${f["float_" + fi]}</strong>`);
        }
        for (let ii = 2; ii <= 3; ii++) {
            if (f["int_" + ii]) chips.push(`int_${ii}: <strong>${f["int_" + ii]}</strong>`);
        }

        const tlkHtml = f.tlk_template
            ? '<div class="da-tlk-template-box mb-2">' +
            '<div class="small text-gold text-uppercase fw-bold mb-1">Каноническое описание для .xml (TLK):</div>' +
            '<div style="white-space: pre-line;">' + formatTlkWithTags(f.tlk_template) + '</div>' +
            '</div>'
            : "";

        techDetailsHtml =
            tlkHtml +
            '<div class="da-reply-chips">' +
            chips.map((c) => '<span class="da-reply-chip">' + c + '</span>').join("") +
            '</div>' +
            '<div class="small">' +
            '<span class="text-da-muted">Аудит ML — Аналог:</span> <strong>' + escapeHtml(protoTitle) + '</strong> · ' +
            '<span class="text-da-muted">Лорность:</span> <strong class="text-gold">' + (Number(p.lore_score || 0) * 100).toFixed(1) + '%</strong> · ' +
            '<span class="text-da-muted">Баланс:</span> <strong class="text-gold text-uppercase">' + escapeHtml(p.balance_verdict || "—") + '</strong>' +
            '</div>';

        inspectorHtml =
            '<div class="text-gold text-uppercase small fw-bold mb-2">Последний разбор</div>' +
            '<div class="small mb-1"><span class="text-da-muted">Label:</span> <strong class="text-gold">' + escapeHtml(p.suggested_label || "—") + '</strong></div>' +
            '<div class="small mb-1"><span class="text-da-muted">Аналог:</span> <strong>' + escapeHtml(protoTitle) + '</strong></div>' +
            '<div class="small mb-1"><span class="text-da-muted">Поля:</span> ' + chips.slice(1).join(", ") + '</div>' +
            '<div class="small"><span class="text-da-muted">Вердикт:</span> <strong class="text-gold text-uppercase">' + escapeHtml(p.balance_verdict || "—") + '</strong> (лорность ' + (Number(p.lore_score || 0) * 100).toFixed(1) + '%)</div>';
    }

    const badgeTitle = (modeMeta[modeKey] && modeMeta[modeKey].badge) || "Рефакторинг";
    const msgHtml =
        '<div class="da-gothic-msg bot">' +
        '<div class="da-reply-header">' +
        '<span class="small text-gold fw-bold">Архивариус Круга</span>' +
        '<span class="da-reply-badge">' + escapeHtml(badgeTitle) + '</span>' +
        '</div>' +
        llmMainHtml +
        techDetailsHtml +
        '</div>';

    return {msgHtml, inspectorHtml, mainReplyText};
}

const sessions = {
    refactor: {history: [], domHtml: createWelcomeHtml("refactor"), inspectorHtml: defaultInspectorHtml},
    lore: {history: [], domHtml: createWelcomeHtml("lore"), inspectorHtml: defaultInspectorHtml},
    balance: {history: [], domHtml: createWelcomeHtml("balance"), inspectorHtml: defaultInspectorHtml}
};

["refactor", "lore", "balance"].forEach((mKey) => {
    const savedList = Array.isArray(initialSessionsData[mKey]) ? initialSessionsData[mKey] : [];
    savedList.forEach((entry) => {
        sessions[mKey].domHtml += buildUserMsgHtml(entry.user_text);
        const rendered = buildBotResponseHtml(mKey, entry.reply, entry.features, entry.prediction);
        sessions[mKey].domHtml += rendered.msgHtml;
        if (rendered.inspectorHtml) {
            sessions[mKey].inspectorHtml = rendered.inspectorHtml;
        }
        sessions[mKey].history.push({role: "user", content: entry.user_text});
        if (rendered.mainReplyText) {
            sessions[mKey].history.push({role: "assistant", content: rendered.mainReplyText});
        }
    });
});

let currentMode = "refactor";

updateBranchCounter();

chatBox.innerHTML = sessions[currentMode].domHtml;
chatBox.scrollTop = chatBox.scrollHeight;

function switchMode(newMode) {
    if (!sessions[newMode] || newMode === currentMode) return;
    currentMode = newMode;

    const meta = modeMeta[currentMode];
    if (activeModeBadge) activeModeBadge.textContent = meta.badge;
    if (chatInput) chatInput.placeholder = meta.hint;

    chatBox.innerHTML = sessions[currentMode].domHtml;
    chatBox.scrollTop = chatBox.scrollHeight;

    updateBranchCounter();
}

const modeButtons = document.querySelectorAll(".da-mode-btn");
modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
        modeButtons.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        switchMode(btn.dataset.mode || "refactor");
    });
});

async function refreshMachineStatuses() {
    try {
        const resp = await fetch(statusUrl);
        if (!resp.ok) return;
        const st = await resp.json();

        if (mlStatusPill && mlStatusText) {
            mlStatusPill.classList.toggle("online", Boolean(st.local_ml_online));
            mlStatusPill.classList.toggle("offline", !st.local_ml_online);
            mlStatusText.textContent = st.local_ml_online
                ? "Локальный ML: в сети"
                : "Локальный ML: недоступен";
        }

        if (llmStatusPill && llmStatusText) {
            llmStatusPill.classList.toggle("online", Boolean(st.llm_online));
            llmStatusPill.classList.toggle("offline", !st.llm_online);
            llmStatusText.textContent = st.llm_online
                ? `LLM (${st.llm_model || "Ollama"}): в сети`
                : "LLM Архивариус: оффлайн (резервный режим)";
        }
    } catch (e) {
        // Игнорируем временную сетевую задержку опроса
    }
}

refreshMachineStatuses();
setInterval(refreshMachineStatuses, 15000);

async function sendPrompt() {
    const text = chatInput.value.trim();
    if (!text) return;

    const targetMode = currentMode;
    const activeSession = sessions[targetMode];

    activeSession.domHtml += buildUserMsgHtml(text);
    if (currentMode === targetMode) {
        chatBox.innerHTML = activeSession.domHtml;
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    chatInput.value = "";
    sendBtn.disabled = true;

    try {
        const resp = await fetch(chatUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": csrfToken
            },
            body: JSON.stringify({
                message: text,
                mode: targetMode,
                history: activeSession.history.slice(-6)
            })
        });

        const res = await resp.json();
        if (!resp.ok) {
            const errHtml =
                '<div class="da-gothic-msg bot">' +
                '<div class="small text-gold fw-bold mb-1">Архивариус Круга</div>' +
                '<div>' + escapeHtml(res.error || "Ошибка при обращении к ML-сервису.") + '</div>' +
                '</div>';
            activeSession.domHtml += errHtml;
            if (currentMode === targetMode) {
                chatBox.innerHTML = activeSession.domHtml;
                chatBox.scrollTop = chatBox.scrollHeight;
            }
            return;
        }

        const rendered = buildBotResponseHtml(
            targetMode,
            res.reply,
            res.features,
            res.prediction
        );
        activeSession.domHtml += rendered.msgHtml;
        if (rendered.inspectorHtml) {
            activeSession.inspectorHtml = rendered.inspectorHtml;
        }

        activeSession.history.push({role: "user", content: text});
        if (rendered.mainReplyText) {
            activeSession.history.push({role: "assistant", content: rendered.mainReplyText});
        }

        if (currentMode === targetMode) {
            chatBox.innerHTML = activeSession.domHtml;
            chatBox.scrollTop = chatBox.scrollHeight;
        }
    } catch (err) {
        const netErrHtml =
            '<div class="da-gothic-msg bot">' +
            '<div class="small text-gold fw-bold mb-1">Архивариус Круга</div>' +
            '<div>Сетевая ошибка соединения с сервером.</div>' +
            '</div>';
        activeSession.domHtml += netErrHtml;
        if (currentMode === targetMode) {
            chatBox.innerHTML = activeSession.domHtml;
            chatBox.scrollTop = chatBox.scrollHeight;
        }
    } finally {
        sendBtn.disabled = false;
        chatInput.focus();

        updateBranchCounter();
    }
}

sendBtn.addEventListener("click", sendPrompt);
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
        e.preventDefault();
        sendPrompt();
    }
});