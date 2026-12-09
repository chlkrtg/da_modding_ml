/** Общие утилиты и готическое модальное окно подтверждения/ввода */

function escAttr(val) {
    return String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/"/g, "&quot;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

function openGothicDialog({title, message, fields = [], okText = "", danger = false}) {
    return new Promise((resolve) => {
        const modal = document.getElementById("daGothicModal");
        const titleEl = document.getElementById("daModalTitle");
        const msgEl = document.getElementById("daModalMessage");
        const inputsEl = document.getElementById("daModalInputs");
        const okBtn = document.getElementById("daModalOkBtn");
        const cancelBtn = document.getElementById("daModalCancelBtn");
        const closeBtn = document.getElementById("daModalCloseBtn");

        const dict = (typeof TREE_I18N !== "undefined" && TREE_I18N) ? TREE_I18N : {};
        titleEl.textContent = title || dict.chat_title || "";
        msgEl.textContent = message || "";
        okBtn.textContent = okText || dict.tree_modal_ok || "";
        okBtn.classList.toggle("text-danger", Boolean(danger));

        inputsEl.innerHTML = "";
        const inputRefs = {};
        if (fields.length > 0) {
            inputsEl.style.display = "flex";
            fields.forEach((f) => {
                const wrap = document.createElement("div");
                const lbl = document.createElement("label");
                lbl.className = "da-gothic-label";
                lbl.textContent = f.label;
                const inp = document.createElement("input");
                inp.type = "text";
                inp.className = "da-gothic-input";
                inp.value = f.defaultValue || "";
                inp.placeholder = f.placeholder || "";
                wrap.appendChild(lbl);
                wrap.appendChild(inp);
                inputsEl.appendChild(wrap);
                inputRefs[f.name] = inp;
            });
        } else {
            inputsEl.style.display = "none";
        }

        modal.style.display = "flex";
        const firstInput = Object.values(inputRefs)[0];
        if (firstInput) setTimeout(() => firstInput.focus(), 20);

        const cleanup = (result) => {
            modal.style.display = "none";
            okBtn.classList.remove("text-danger");
            okBtn.onclick = null;
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
            resolve(result);
        };

        okBtn.onclick = () => {
            if (fields.length === 0) {
                cleanup(true);
            } else {
                const values = {};
                Object.entries(inputRefs).forEach(([k, inp]) => {
                    values[k] = inp.value.trim();
                });
                cleanup(values);
            }
        };
        cancelBtn.onclick = () => cleanup(null);
        closeBtn.onclick = () => cleanup(null);
    });
}
