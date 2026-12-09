/* Логика страницы Профиля и Героев (/profile) */
document.addEventListener("DOMContentLoaded", () => {
    const stage = document.getElementById("profileStage");
    if (!stage) return;

    const STAT_MIN = -9999;
    const STAT_MAX = 9999;

    function clampStat(val) {
        if (!Number.isFinite(val)) return 0;
        return Math.max(STAT_MIN, Math.min(STAT_MAX, Math.round(val * 100) / 100));
    }

    const CSRF_TOKEN = stage.dataset.csrf || "";
    const tr = JSON.parse(stage.dataset.i18n || "{}");
    let characters = JSON.parse(stage.dataset.characters || "[]");
    const CLASS_LABELS = {
        warrior: tr.prof_class_warrior || "Воин",
        mage: tr.prof_class_mage || "Маг",
        rogue: tr.prof_class_rogue || "Разбойник",
    };
    let activeCharId = characters.length ? characters[0].id : null;

    const pwdForm = document.getElementById("changePasswordForm");
    const pwdStatus = document.getElementById("passwordChangeStatus");
    if (pwdForm && pwdStatus) {
        pwdForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            pwdStatus.innerHTML = `<span class="text-da-muted">${tr.prof_pwd_updating || ""}</span>`;
            const fd = new FormData(pwdForm);
            const payload = {
                old_password: fd.get("old_password") || "",
                new_password: fd.get("new_password") || "",
                confirm_password: fd.get("confirm_password") || "",
            };
            try {
                const resp = await fetch("/profile/password", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-CSRFToken": CSRF_TOKEN,
                    },
                    body: JSON.stringify(payload),
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) {
                    pwdStatus.innerHTML = `<span class="text-danger">✕ ${data.message || tr.prof_pwd_err || ""}</span>`;
                    return;
                }
                pwdStatus.innerHTML = `<span class="text-gold">◆ ${data.message}</span>`;
                pwdForm.reset();
            } catch (_) {
                pwdStatus.innerHTML = `<span class="text-danger">✕ ${tr.prof_pwd_net_err || ""}</span>`;
            }
        });
    }

    const statTooltip = document.getElementById("profileStatTooltip");
    if (statTooltip) {
        document.querySelectorAll("#accountSummaryGrid .da-stat-pill").forEach((pill) => {
            pill.addEventListener("mouseenter", (e) => {
                const title = pill.dataset.ttTitle || "";
                let lines = [];
                try {
                    lines = JSON.parse(pill.dataset.ttLines || "[]");
                } catch (_) {
                }
                statTooltip.innerHTML =
                    `<div class="da-profile-tooltip-title">◆ ${title}</div>` +
                    lines.map((l) => `<div class="da-profile-tooltip-line">• ${l}</div>`).join("");
                statTooltip.hidden = false;
                statTooltip.style.left = Math.min(window.innerWidth - 335, e.clientX + 14) + "px";
                statTooltip.style.top = Math.min(window.innerHeight - 180, e.clientY + 12) + "px";
            });
            pill.addEventListener("mousemove", (e) => {
                statTooltip.style.left = Math.min(window.innerWidth - 335, e.clientX + 14) + "px";
                statTooltip.style.top = Math.min(window.innerHeight - 180, e.clientY + 12) + "px";
            });
            pill.addEventListener("mouseleave", () => {
                statTooltip.hidden = true;
            });
        });
    }

    document.querySelectorAll("#profileStatTabs .da-stat-tab").forEach((tabBtn) => {
        tabBtn.addEventListener("click", () => {
            const idx = tabBtn.dataset.tabIdx;
            document.querySelectorAll("#profileStatTabs .da-stat-tab").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".da-stat-tab-pane").forEach((p) => p.classList.remove("active"));
            tabBtn.classList.add("active");
            const pane = document.querySelector(`.da-stat-tab-pane[data-pane-idx="${idx}"]`);
            if (pane) pane.classList.add("active");
        });
    });

    const dasInput = document.getElementById("dasFileInput");
    const dasLabel = document.getElementById("dasFileNameLabel");
    if (dasInput && dasLabel) {
        dasInput.addEventListener("change", () => {
            dasLabel.textContent = dasInput.files.length ? dasInput.files[0].name : (tr.prof_das_no_file || "");
        });
    }

    const bgSelect = document.getElementById("bgSceneSelect");
    const bgVideo = document.getElementById("profileBgVideo");
    const videoBase = stage.dataset.videoBase || "/static/video/";
    let bgSwitchTimer = null;

    function applyBgScene(sceneVal, isInitial = false) {
        if (!bgVideo) return;
        if (bgSwitchTimer) {
            clearTimeout(bgSwitchTimer);
            bgSwitchTimer = null;
        }
        if (!sceneVal || sceneVal === "none") {
            bgVideo.style.opacity = "0";
            bgSwitchTimer = setTimeout(() => {
                bgVideo.pause();
            }, isInitial ? 0 : 460);
            return;
        }
        const targetSrc = videoBase + sceneVal;
        if (bgVideo.currentSrc && bgVideo.currentSrc.endsWith(sceneVal)) {
            bgVideo.style.opacity = "0.62";
            bgVideo.play().catch(() => {
            });
            return;
        }
        const startLoad = () => {
            bgVideo.onloadeddata = () => {
                bgVideo.play().catch(() => {
                });
                bgVideo.style.opacity = "0.62";
            };
            bgVideo.src = targetSrc;
            bgVideo.load();
        };
        bgVideo.style.opacity = "0";
        if (isInitial) {
            startLoad();
        } else {
            bgSwitchTimer = setTimeout(startLoad, 420);
        }
    }

    if (bgSelect && bgVideo) {
        const savedScene = localStorage.getItem("da2_profile_bg_scene") || "ls_cave.mp4";
        bgSelect.value = savedScene;
        applyBgScene(savedScene, true);
        bgSelect.addEventListener("change", () => {
            localStorage.setItem("da2_profile_bg_scene", bgSelect.value);
            applyBgScene(bgSelect.value, false);
        });
    }

    function renderHeroList() {
        const box = document.getElementById("heroListContainer");
        if (!characters.length) {
            box.innerHTML = `<div class="text-da-muted small">${tr.prof_list_empty || ""}</div>`;
            document.getElementById("heroEditorEmpty").hidden = false;
            document.getElementById("heroEditorCard").hidden = true;
            return;
        }
        box.innerHTML = characters.map((ch) => {
            const clsName = CLASS_LABELS[ch.class_key] || ch.class_key;
            const isAct = ch.id === activeCharId ? " active" : "";
            return `<div class="da-char-item${isAct}" data-char-id="${ch.id}">
                <div>
                    <strong class="text-gold">${ch.name}</strong>
                    <div class="small text-da-muted">${clsName} · ${tr.prof_lvl_short || "Ур."} ${ch.level}</div>
                </div>
                <span class="small text-da-muted">${(ch.learned_abilities || []).length} ${tr.prof_ab_short || "ум."}</span>
            </div>`;
        }).join("");

        box.querySelectorAll("[data-char-id]").forEach((el) => {
            el.addEventListener("click", () => {
                activeCharId = Number(el.dataset.charId);
                renderHeroList();
                loadHeroIntoEditor();
            });
        });
    }

    function loadHeroIntoEditor() {
        const ch = characters.find((c) => c.id === activeCharId);
        if (!ch) return;
        const emblemEl = document.getElementById("heroClassEmblem");
        const classImg = document.getElementById("heroClassImg");
        if (emblemEl && classImg) {
            const imgBase = emblemEl.dataset.imgBase || "/static/img/";
            const classIcons = {
                warrior: "ico_warrior_class.png",
                mage: "ico_mage_class.png",
                rogue: "ico_rogue_class.png",
            };
            classImg.src = imgBase + (classIcons[ch.class_key] || "ico_mage_class.png");
        }
        document.getElementById("heroEditorEmpty").hidden = true;
        document.getElementById("heroEditorCard").hidden = false;

        document.getElementById("heroNameInput").value = ch.name || "";
        document.getElementById("heroClassSelect").value = ch.class_key || "mage";
        document.getElementById("heroLevelInput").value = ch.level || 1;
        document.getElementById("openInGearBtn").href = "/gear?char=" + ch.id;

        const metaTpl = tr.prof_meta_tpl || "{src} · {count}";
        document.getElementById("heroMetaInfo").textContent = metaTpl
            .replace("{src}", ch.source_save || tr.prof_meta_manual || "")
            .replace("{count}", String((ch.learned_abilities || []).length));

        const withEffectsToggle = document.getElementById("includeEffectsToggle");
        const withEffects = withEffectsToggle ? withEffectsToggle.checked : true;
        const attrs = ch.attributes || {};

        document.querySelectorAll("[data-stat-key]").forEach((inp) => {
            const k = inp.dataset.statKey;
            const entry = attrs[k];
            let val = 0;
            if (entry && typeof entry === "object") {
                const baseV = Number(entry.base ?? 0);
                const modV = Number(entry.modifier ?? 0);
                val = withEffects ? (baseV + modV) : baseV;
            } else {
                val = Number(entry ?? 0);
            }
            inp.value = clampStat(val);
        });
    }

    document.querySelectorAll("[data-stat-key]").forEach((inp) => {
        inp.addEventListener("change", () => {
            inp.value = clampStat(parseFloat(inp.value) || 0);
        });
    });

    async function createHero() {
        const resp = await fetch("/api/profile/characters", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN},
            body: JSON.stringify({name: tr.prof_new_hero_name || "Новый Хоук", class_key: "mage", level: 1})
        });
        const data = await resp.json();
        if (resp.ok && data.character) {
            characters.unshift(data.character);
            activeCharId = data.character.id;
            renderHeroList();
            loadHeroIntoEditor();
        }
    }

    const classSelect = document.getElementById("heroClassSelect");
    if (classSelect) {
        classSelect.addEventListener("change", () => {
            const emblemEl = document.getElementById("heroClassEmblem");
            const classImg = document.getElementById("heroClassImg");
            if (emblemEl && classImg) {
                const imgBase = emblemEl.dataset.imgBase || "/static/img/";
                const classIcons = {
                    warrior: "ico_warrior_class.png",
                    mage: "ico_mage_class.png",
                    rogue: "ico_rogue_class.png",
                };
                classImg.src = imgBase + (classIcons[classSelect.value] || "ico_mage_class.png");
            }
        });
    }

    document.getElementById("newHeroBtn").addEventListener("click", createHero);
    document.getElementById("emptyCreateHeroBtn").addEventListener("click", createHero);

    const effectsToggle = document.getElementById("includeEffectsToggle");
    if (effectsToggle) {
        effectsToggle.addEventListener("change", loadHeroIntoEditor);
    }

    document.getElementById("saveHeroBtn").addEventListener("click", async () => {
        if (!activeCharId) return;
        const ch = characters.find((c) => c.id === activeCharId);
        const attrs = (ch && ch.attributes) || {};
        const withEffectsToggle = document.getElementById("includeEffectsToggle");
        const withEffects = withEffectsToggle ? withEffectsToggle.checked : true;

        const statsPayload = {};
        document.querySelectorAll("[data-stat-key]").forEach((inp) => {
            const k = inp.dataset.statKey;
            let num = parseFloat(inp.value) || 0;
            const entry = attrs[k];
            if (withEffects && entry && typeof entry === "object") {
                num -= Number(entry.modifier ?? 0);
            }
            statsPayload[k] = clampStat(num);
        });

        const resp = await fetch("/api/profile/characters/" + activeCharId, {
            method: "PUT",
            headers: {"Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN},
            body: JSON.stringify({
                name: document.getElementById("heroNameInput").value,
                class_key: document.getElementById("heroClassSelect").value,
                level: parseInt(document.getElementById("heroLevelInput").value, 10) || 1,
                stats: statsPayload
            })
        });
        const data = await resp.json();
        if (resp.ok && data.character) {
            const idx = characters.findIndex((c) => c.id === activeCharId);
            if (idx >= 0) characters[idx] = data.character;
            renderHeroList();
            const btn = document.getElementById("saveHeroBtn");
            btn.textContent = tr.prof_btn_saved || "";
            setTimeout(() => {
                btn.textContent = tr.prof_btn_save || "";
            }, 1400);
        }
    });

    let deleteConfirmTimer = null;
    const deleteHeroBtn = document.getElementById("deleteHeroBtn");
    deleteHeroBtn.addEventListener("click", async () => {
        if (!activeCharId) return;
        if (!deleteHeroBtn.classList.contains("is-confirming")) {
            deleteHeroBtn.classList.add("is-confirming");
            deleteHeroBtn.textContent = tr.prof_btn_confirm || "";
            deleteConfirmTimer = setTimeout(() => {
                deleteHeroBtn.classList.remove("is-confirming");
                deleteHeroBtn.textContent = tr.prof_btn_delete || "";
            }, 3000);
            return;
        }
        clearTimeout(deleteConfirmTimer);
        deleteHeroBtn.classList.remove("is-confirming");
        deleteHeroBtn.textContent = tr.prof_btn_delete || "";

        const resp = await fetch("/api/profile/characters/" + activeCharId, {
            method: "DELETE",
            headers: {"X-CSRFToken": CSRF_TOKEN}
        });
        if (resp.ok) {
            characters = characters.filter((c) => c.id !== activeCharId);
            activeCharId = characters.length ? characters.at(0).id : null;
            renderHeroList();
            if (activeCharId) loadHeroIntoEditor();
        }
    });

    document.getElementById("dasImportForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fileInp = document.getElementById("dasFileInput");
        const statusEl = document.getElementById("dasImportStatus");
        if (!fileInp.files.length) return;
        statusEl.textContent = tr.prof_das_reading || "";
        const fd = new FormData();
        const selectedFile = fileInp.files.item(0);
        if (!selectedFile) return;
        fd.append("save_file", selectedFile);
        fd.append("include_companions", document.getElementById("dasIncludeCompanions").checked ? "1" : "0");

        const resp = await fetch("/api/profile/characters/import-das", {
            method: "POST",
            headers: {"X-CSRFToken": CSRF_TOKEN},
            body: fd
        });
        const data = await resp.json();
        if (!resp.ok) {
            statusEl.innerHTML = `<span class="text-danger">${data.error || tr.prof_das_err || ""}</span>`;
            return;
        }
        const importedChars = Array.isArray(data.characters) ? data.characters : new Array();
        characters = [...importedChars, ...characters];
        if (characters.length) activeCharId = characters.at(0).id;
        renderHeroList();
        loadHeroIntoEditor();
        statusEl.innerHTML = `<span class="text-gold">${tr.prof_das_ok || ""} ${importedChars.length}</span>`;
        fileInp.value = "";
    });

    renderHeroList();
    if (activeCharId) loadHeroIntoEditor();
});
