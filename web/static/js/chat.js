const stageEl = document.querySelector(".da-chat-stage");
const csrfToken = (stageEl && stageEl.dataset.csrf) || "";
const statusUrl = (stageEl && stageEl.dataset.statusUrl) || "/chat/status";
const chatUrl = (stageEl && stageEl.dataset.chatUrl) || "/chat";
const clearUrl = (stageEl && stageEl.dataset.clearUrl) || "/chat/clear";
const tr = JSON.parse((stageEl && stageEl.dataset.i18n) || "{}");
const currentUsername = (stageEl && stageEl.dataset.username) || tr.chat_user_name || "User";

const chatBox = document.getElementById("chatBox");
const initialSessionsData = JSON.parse(chatBox.dataset.sessions || "{}");

const chatInput = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const activeModeBadge = document.getElementById("activeModeBadge");
const mlStatusPill = document.getElementById("mlStatusPill");
const mlStatusText = document.getElementById("mlStatusText");
const llmStatusPill = document.getElementById("llmStatusPill");
const llmStatusText = document.getElementById("llmStatusText");
const branchMsgCountEl = document.getElementById("branchMsgCount");
const clearBranchBtn = document.getElementById("clearBranchBtn");
const lastAnalysisCard = document.getElementById("lastAnalysisCard");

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
                sessions[targetMode].history = new Array();
                sessions[targetMode].domHtml = createWelcomeHtml(targetMode);
                sessions[targetMode].inspectorHtml = defaultInspectorHtml;
                if (currentMode === targetMode) {
                    chatBox.innerHTML = sessions[targetMode].domHtml;
                    if (lastAnalysisCard) {
                        lastAnalysisCard.innerHTML = sessions[targetMode].inspectorHtml;
                    }
                    updateBranchCounter();
                }
            }
        } finally {
            clearBranchBtn.disabled = false;
        }
    });
}

const defaultInspectorHtml =
    `<div class="text-gold text-uppercase small fw-bold da-tags-ref-title">${tr.chat_insp_title || ""}</div>` +
    `<div class="text-da-muted small">${tr.chat_insp_empty || ""}</div>`;

const modeMeta = {
    refactor: {
        badge: tr.chat_mode_refactor_short || "",
        hint: tr.chat_hint_refactor || "",
        welcome: tr.chat_welcome_refactor || ""
    },
    lore: {
        badge: tr.chat_mode_lore_short || "",
        hint: tr.chat_hint_lore || "",
        welcome: tr.chat_welcome_lore || ""
    },
    balance: {
        badge: tr.chat_mode_balance_short || "",
        hint: tr.chat_hint_balance || "",
        welcome: tr.chat_welcome_balance || ""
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
    const botName = escapeHtml(tr.chat_bot_name || "");
    return (
        '<div class="da-gothic-msg bot">' +
        `<div class="small text-gold fw-bold mb-1">${botName}</div>` +
        '<div>' + meta.welcome + '</div>' +
        '</div>'
    );
}

function buildUserMsgHtml(text) {
    const userName = escapeHtml(currentUsername);
    return (
        '<div class="da-gothic-msg user">' +
        `<div class="small text-gold fw-bold mb-1">${userName}</div>` +
        '<div class="da-msg-pre">' + escapeHtml(text) + '</div>' +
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
        : (tr.chat_proto_none || "");

    const llmMainHtml = mainReplyText
        ? '<div class="mb-2 da-llm-reply-body">' + escapeHtml(mainReplyText) + '</div>'
        : "";

    let techDetailsHtml = "";
    let inspectorHtml = "";

    if (isAbility) {
        const chips = new Array();
        const secUnit = tr.chat_unit_sec || "";
        if (f.ability_name) chips.push(`${tr.chat_lbl_name || ""}: <strong>${escapeHtml(f.ability_name)}</strong>`);
        chips.push(`Label: <strong>${escapeHtml(p.suggested_label || "—")}</strong>`);
        chips.push(`Cost: <strong>${f.cost ?? 0}</strong>`);
        chips.push(`CD: <strong>${f.cooldown ?? 0}${secUnit}</strong>`);
        if (f.damage_mult) chips.push(`float_1: <strong>${f.damage_mult}x</strong>`);
        if (f.hit_count) chips.push(`float_2: <strong>${f.hit_count}x</strong>`);
        if (f.duration) chips.push(`float_3: <strong>${f.duration}${secUnit}</strong>`);
        if (f.float_4) chips.push(`float_4: <strong>${f.float_4}${secUnit}</strong>`);
        if (f.modifier_pct) chips.push(`float_5: <strong>${f.modifier_pct}</strong>`);
        for (let fi = 6; fi <= 12; fi++) {
            if (f["float_" + fi]) chips.push(`float_${fi}: <strong>${f["float_" + fi]}</strong>`);
        }
        for (let ii = 2; ii <= 3; ii++) {
            if (f["int_" + ii]) chips.push(`int_${ii}: <strong>${f["int_" + ii]}</strong>`);
        }

        const hasLlmTlk = Boolean(p.llm_fields && p.llm_fields.tlk_template);
        const showTlkBlock = modeKey === "refactor" ? Boolean(f.tlk_template) : hasLlmTlk;

        const tlkHtml = showTlkBlock
            ? '<div class="da-tlk-template-box mb-2">' +
            `<div class="small text-gold text-uppercase fw-bold mb-1">${tr.chat_tlk_header || ""}</div>` +
            '<div class="da-msg-pre">' + formatTlkWithTags(f.tlk_template) + '</div>' +
            '</div>'
            : "";


        techDetailsHtml =
            tlkHtml +
            '<div class="da-reply-chips">' +
            chips.map((c) => '<span class="da-reply-chip">' + c + '</span>').join("") +
            '</div>' +
            '<div class="small">' +
            `<span class="text-da-muted">${tr.chat_audit_analog || ""}</span> <strong>` + escapeHtml(protoTitle) + '</strong> · ' +
            `<span class="text-da-muted">${tr.chat_audit_lore || ""}</span> <strong class="text-gold">` + (Number(p.lore_score || 0) * 100).toFixed(1) + '%</strong> · ' +
            `<span class="text-da-muted">${tr.chat_audit_balance || ""}</span> <strong class="text-gold text-uppercase">` + escapeHtml(p.balance_verdict || "—") + '</strong>' +
            '</div>';

        inspectorHtml =
            `<div class="text-gold text-uppercase small fw-bold da-tags-ref-title">${tr.chat_insp_title || ""}</div>` +
            '<div class="small mb-1"><span class="text-da-muted">Label:</span> <strong class="text-gold">' + escapeHtml(p.suggested_label || "—") + '</strong></div>' +
            `<div class="small mb-1"><span class="text-da-muted">${tr.chat_insp_analog || ""}</span> <strong>` + escapeHtml(protoTitle) + '</strong></div>' +
            `<div class="small mb-1"><span class="text-da-muted">${tr.chat_insp_fields || ""}</span> ` + chips.slice(1).join(", ") + '</div>' +
            `<div class="small"><span class="text-da-muted">${tr.chat_insp_verdict || ""}</span> <strong class="text-gold text-uppercase">` + escapeHtml(p.balance_verdict || "—") + `</strong> (${tr.chat_insp_lore_word || ""} ` + (Number(p.lore_score || 0) * 100).toFixed(1) + '%)</div>';
    }

    const badgeTitle = (modeMeta[modeKey] && modeMeta[modeKey].badge) || "";
    const botName = escapeHtml(tr.chat_bot_name || "");
    const msgHtml =
        '<div class="da-gothic-msg bot">' +
        '<div class="da-reply-header">' +
        `<span class="small text-gold fw-bold">${botName}</span>` +
        '<span class="da-reply-badge">' + escapeHtml(badgeTitle) + '</span>' +
        '</div>' +
        llmMainHtml +
        techDetailsHtml +
        '</div>';

    return {msgHtml, inspectorHtml, mainReplyText};
}

const sessions = {
    refactor: {history: new Array(), domHtml: createWelcomeHtml("refactor"), inspectorHtml: defaultInspectorHtml},
    lore: {history: new Array(), domHtml: createWelcomeHtml("lore"), inspectorHtml: defaultInspectorHtml},
    balance: {history: new Array(), domHtml: createWelcomeHtml("balance"), inspectorHtml: defaultInspectorHtml}
};

new Array("refactor", "lore", "balance").forEach((mKey) => {
    const savedList = Array.isArray(initialSessionsData[mKey]) ? initialSessionsData[mKey] : new Array();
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
if (lastAnalysisCard) {
    lastAnalysisCard.innerHTML = sessions[currentMode].inspectorHtml;
}
chatBox.scrollTop = chatBox.scrollHeight;

function switchMode(newMode) {
    const targetBtn = document.querySelector(`.da-mode-btn[data-mode="${newMode}"]`);
    if (!sessions[newMode] || newMode === currentMode || (targetBtn && targetBtn.disabled)) return;
    currentMode = newMode;

    const meta = modeMeta[currentMode];
    if (activeModeBadge) activeModeBadge.textContent = meta.badge;
    if (chatInput) chatInput.placeholder = meta.hint;

    chatBox.innerHTML = sessions[currentMode].domHtml;
    if (lastAnalysisCard) {
        lastAnalysisCard.innerHTML = sessions[currentMode].inspectorHtml;
    }
    chatBox.scrollTop = chatBox.scrollHeight;
    updateBranchCounter();
}

const modeButtons = document.querySelectorAll(".da-mode-btn");
modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
        if (btn.disabled) return;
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
                ? (tr.chat_ml_online || "")
                : (tr.chat_ml_offline || "");
        }

        if (llmStatusPill && llmStatusText) {
            llmStatusPill.classList.toggle("online", Boolean(st.llm_online));
            llmStatusPill.classList.toggle("offline", !st.llm_online);
            const tpl = tr.chat_llm_online_tpl || "LLM ({model})";
            llmStatusText.textContent = st.llm_online
                ? tpl.replace("{model}", st.llm_model || "Ollama")
                : (tr.chat_llm_offline || "");
        }

        const loreBtn = document.querySelector('.da-mode-btn[data-mode="lore"]');
        if (loreBtn) {
            const isLlmOn = Boolean(st.llm_online);
            loreBtn.disabled = !isLlmOn;
            loreBtn.classList.toggle("is-disabled", !isLlmOn);
            loreBtn.title = isLlmOn ? "" : (tr.chat_lore_offline_hint || "");
            if (!isLlmOn && currentMode === "lore") {
                const refBtn = document.querySelector('.da-mode-btn[data-mode="refactor"]');
                modeButtons.forEach((b) => b.classList.remove("active"));
                if (refBtn) refBtn.classList.add("active");
                switchMode("refactor");
            }
        }
    } catch (e) {
        // Игнорируем временную сетевую задержку опроса
    }
}

refreshMachineStatuses();
setInterval(refreshMachineStatuses, 15000);

let isSending = false;
let lastSentAt = 0;

function buildTypingHtml() {
    const botName = escapeHtml(tr.chat_bot_name || "");
    const typingText = escapeHtml(tr.chat_typing || "...");
    return (
        '<div class="da-gothic-msg bot" id="daTypingBubble">' +
        `<div class="small text-gold fw-bold mb-1">${botName}</div>` +
        '<div class="da-typing-indicator">' +
        `<span>${typingText}</span>` +
        '<span class="da-typing-dots"><span></span><span></span><span></span></span>' +
        '</div>' +
        '</div>'
    );
}

function animateBotReply(finalSessionHtml, fullText, targetMode) {
    return new Promise((resolve) => {
        const botName = escapeHtml(tr.chat_bot_name || "");
        const badgeTitle = escapeHtml((modeMeta[targetMode] && modeMeta[targetMode].badge) || "");
        const tempWrapper = document.createElement("div");
        tempWrapper.innerHTML = finalSessionHtml;
        const lastBotBubble = tempWrapper.querySelector(".da-gothic-msg.bot:last-of-type");
        if (!lastBotBubble) {
            chatBox.innerHTML = finalSessionHtml;
            chatBox.scrollTop = chatBox.scrollHeight;
            resolve();
            return;
        }

        const typingBubble = document.getElementById("daTypingBubble");
        const streamHtml =
            '<div class="da-gothic-msg bot" id="daStreamingBubble">' +
            '<div class="da-reply-header">' +
            `<span class="small text-gold fw-bold">${botName}</span>` +
            '<span class="da-reply-badge">' + badgeTitle + '</span>' +
            '</div>' +
            '<div class="mb-2 da-llm-reply-body" id="daStreamingText"></div>' +
            '</div>';

        if (typingBubble) {
            typingBubble.outerHTML = streamHtml;
        } else {
            chatBox.insertAdjacentHTML("beforeend", streamHtml);
        }

        const streamTextEl = document.getElementById("daStreamingText");
        const tokens = fullText.match(/\S+\s*/g) || [fullText];
        let idx = 0;

        const timer = setInterval(() => {
            if (currentMode !== targetMode || !streamTextEl) {
                clearInterval(timer);
                resolve();
                return;
            }
            const chunk = tokens.slice(idx, idx + 2).join("");
            streamTextEl.textContent += chunk;
            idx += 2;
            chatBox.scrollTop = chatBox.scrollHeight;

            if (idx >= tokens.length) {
                clearInterval(timer);
                const streamBubble = document.getElementById("daStreamingBubble");
                lastBotBubble.style.animation = "none";
                if (streamBubble) {
                    streamBubble.replaceWith(lastBotBubble);
                }
                chatBox.scrollTop = chatBox.scrollHeight;
                resolve();
            }
        }, 28);
    });
}

async function sendPrompt() {
    if (isSending) return;
    const now = Date.now();
    if (now - lastSentAt < 1800) return;

    const text = chatInput.value.trim();
    if (!text) return;

    isSending = true;
    lastSentAt = now;
    const targetMode = currentMode;
    const activeSession = sessions[targetMode];

    activeSession.domHtml += buildUserMsgHtml(text);
    if (currentMode === targetMode) {
        chatBox.innerHTML = activeSession.domHtml + buildTypingHtml();
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    chatInput.value = "";
    autoResizeChatInput();
    chatInput.disabled = true;
    sendBtn.disabled = true;
    const botName = escapeHtml(tr.chat_bot_name || "");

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
                `<div class="small text-gold fw-bold mb-1">${botName}</div>` +
                '<div>' + escapeHtml(res.error || tr.chat_err_ml || "") + '</div>' +
                '</div>';
            activeSession.domHtml += errHtml;
            if (currentMode === targetMode) {
                chatBox.innerHTML = activeSession.domHtml;
                chatBox.scrollTop = chatBox.scrollHeight;
            }
            return;
        }

        const rendered = buildBotResponseHtml(targetMode, res.reply, res.features, res.prediction);
        activeSession.domHtml += rendered.msgHtml;
        if (rendered.inspectorHtml) {
            activeSession.inspectorHtml = rendered.inspectorHtml;
        }

        activeSession.history.push({role: "user", content: text});
        if (rendered.mainReplyText) {
            activeSession.history.push({role: "assistant", content: rendered.mainReplyText});
        }

        if (currentMode === targetMode) {
            if (lastAnalysisCard) {
                lastAnalysisCard.innerHTML = activeSession.inspectorHtml;
            }
            if (rendered.mainReplyText) {
                await animateBotReply(activeSession.domHtml, rendered.mainReplyText, targetMode);
            } else {
                chatBox.innerHTML = activeSession.domHtml;
                chatBox.scrollTop = chatBox.scrollHeight;
            }
        }
    } catch (err) {
        const netErrHtml =
            '<div class="da-gothic-msg bot">' +
            `<div class="small text-gold fw-bold mb-1">${botName}</div>` +
            `<div>${escapeHtml(tr.chat_err_net || "")}</div>` +
            '</div>';
        activeSession.domHtml += netErrHtml;
        if (currentMode === targetMode) {
            chatBox.innerHTML = activeSession.domHtml;
            chatBox.scrollTop = chatBox.scrollHeight;
        }
    } finally {
        isSending = false;
        chatInput.disabled = false;
        sendBtn.disabled = false;
        chatInput.focus();
        updateBranchCounter();
    }
}

function autoResizeChatInput() {
    if (!chatInput) return;
    chatInput.style.height = "auto";
    const maxH = window.innerWidth <= 640 ? 132 : 148;
    const minH = window.innerWidth <= 640 ? 46 : 52;
    const nextH = Math.min(Math.max(chatInput.scrollHeight, minH), maxH);
    chatInput.style.height = `${nextH}px`;
}

if (chatInput) {
    chatInput.addEventListener("input", autoResizeChatInput);
}

sendBtn.addEventListener("click", sendPrompt);
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        if (!isSending) sendPrompt();
    }
});
