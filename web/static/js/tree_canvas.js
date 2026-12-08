/** Камера (зум, панорамирование, фокус на школе, диалог выхода) и перетаскивание узлов */

const treeStage = document.querySelector(".da-tree-stage");
const schoolsGrid = document.getElementById("schoolsGrid");
const resetZoomBtn = document.getElementById("resetZoomBtn");

let scale = 0.68;
let panX = 20;
let panY = 10;
let isDragging = false;
let hasDragged = false;
let isLocked = false;
let startX = 0;
let startY = 0;
let dragNodeMoved = false;

function applyTransform(animated) {
    schoolsGrid.style.transition = animated
        ? "transform 0.42s cubic-bezier(0.22, 1, 0.36, 1)"
        : "";
    schoolsGrid.style.transform = "translate3d(" + panX + "px, " + panY + "px, 0) scale(" + scale + ")";
    if (treeStage) {
        const bgX = 50 - panX * 0.015;
        const bgY = 50 - panY * 0.015;
        treeStage.style.backgroundPosition = bgX + "% bottom, " + bgX + "% " + bgY + "%";
    }
}

function resetCamera(animated) {
    isLocked = false;
    isDragging = false;
    viewport.classList.remove("locked", "dragging");
    schoolsGrid.classList.remove("locked-mode");
    document.querySelectorAll(".da-school-card").forEach((c) => c.classList.remove("focused"));
    resetZoomBtn.textContent = "Сбросить вид";

    const rightWrap = document.getElementById("rightModuleWrapper");
    if (rightWrap) rightWrap.style.display = "flex";
    const modBar = document.getElementById("moduleToolbarPanel");
    if (modBar) modBar.style.display = "flex";

    const inspCol = document.getElementById("inspectorColumn");
    if (inspCol) inspCol.style.display = "none";
    if (treeInspector) treeInspector.classList.add("is-hidden");
    if (inspectorToolbar) inspectorToolbar.style.display = "none";
    if (inspDragToggle) inspDragToggle.checked = false;

    const vpW = viewport.clientWidth;
    const gridW = schoolsGrid.offsetWidth || 1520;
    scale = Math.min(0.85, Math.max(0.52, (vpW - 40) / gridW));
    panX = Math.max(10, (vpW - gridW * scale) / 2);
    panY = 10;
    applyTransform(Boolean(animated));
}

function focusOnSchool(card) {
    closeManifestDrawer();
    isLocked = true;
    isDragging = false;
    viewport.classList.add("locked");
    viewport.classList.remove("dragging");
    schoolsGrid.classList.add("locked-mode");
    document.querySelectorAll(".da-school-card").forEach((c) => c.classList.remove("focused"));
    card.classList.add("focused");
    resetZoomBtn.textContent = "← Назад";

    const inspCol = document.getElementById("inspectorColumn");
    if (inspCol) inspCol.style.display = "flex";
    if (treeInspector) treeInspector.classList.remove("is-hidden");
    if (inspectorHeaderTitle) inspectorHeaderTitle.textContent = "Инспектор умения";
    if (inspectorToolbar) inspectorToolbar.style.display = "none";

    balanceResultBox.innerHTML = "";
    inspectorContent.innerHTML =
        '<div class="text-da-muted small">' +
        'Нажмите на любой узел способности в выбранной ветке, чтобы изучить его характеристики или открыть редактор.' +
        '</div>';

    const rightWrap = document.getElementById("rightModuleWrapper");
    if (rightWrap) rightWrap.style.display = "none";

    const vpW = viewport.clientWidth;
    const vpH = viewport.clientHeight;
    const cardW = card.offsetWidth || 460;
    const cardH = card.offsetHeight || 450;

    const isCompactScreen = window.matchMedia("(max-width: 1280px)").matches;
    const targetScale = isCompactScreen
        ? Math.min(1.15, Math.max(0.68, Math.min((vpW * 0.92) / cardW, (vpH * 0.88) / cardH)))
        : Math.min(1.45, Math.max(1.05, (vpH * 0.82) / cardH));
    scale = targetScale;
    panX = (isCompactScreen ? vpW * 0.50 : vpW * 0.30) - (card.offsetLeft + cardW / 2) * targetScale;
    panY = vpH / 2 - (card.offsetTop + cardH / 2) * targetScale;
    applyTransform(true);
}

async function requestExitTree() {
    if (!isLocked || !hasUnsavedChanges()) {
        resetCamera(true);
        return;
    }

    const choice = await new Promise((resolve) => {
        const modal = document.getElementById("daGothicModal");
        const titleEl = document.getElementById("daModalTitle");
        const msgEl = document.getElementById("daModalMessage");
        const inputsEl = document.getElementById("daModalInputs");
        const okBtn = document.getElementById("daModalOkBtn");
        const cancelBtn = document.getElementById("daModalCancelBtn");
        const closeBtn = document.getElementById("daModalCloseBtn");

        titleEl.textContent = "Несохранённые изменения";
        msgEl.textContent = "В дереве остались несохранённые правки параметров, удалений или координат (X/Y).";
        inputsEl.style.display = "flex";
        inputsEl.innerHTML =
            '<button type="button" id="daDiscardExitBtn" class="da-nav-btn" style="width:100%;color:#e07a5f;">Выйти без сохранения</button>';

        okBtn.textContent = "Сохранить и выйти";
        okBtn.style.color = "";
        cancelBtn.textContent = "Отмена (остаться)";

        modal.style.zIndex = "20000";
        modal.style.display = "flex";

        const cleanup = (res) => {
            modal.style.display = "none";
            cancelBtn.textContent = "Отмена";
            inputsEl.innerHTML = "";
            inputsEl.style.display = "none";
            okBtn.onclick = null;
            cancelBtn.onclick = null;
            closeBtn.onclick = null;
            resolve(res);
        };

        okBtn.onclick = () => cleanup("save");
        document.getElementById("daDiscardExitBtn").onclick = () => cleanup("discard");
        cancelBtn.onclick = () => cleanup("stay");
        closeBtn.onclick = () => cleanup("stay");
    });

    if (choice === "stay") return;

    if (choice === "save") {
        const activeSaveBtn = document.getElementById("saveAbilityBtn");
        if (activeSaveBtn && isEditorDirty) {
            await new Promise((resolve) => {
                const origDone = balanceResultBox.innerHTML;
                activeSaveBtn.click();
                const timer = setInterval(() => {
                    if (!isEditorDirty || balanceResultBox.innerHTML !== origDone) {
                        clearInterval(timer);
                        setTimeout(resolve, 250);
                    }
                }, 80);
            });
        } else {
            await saveAllPendingChanges();
        }
        isEditorDirty = false;
        resetCamera(true);
        return;
    }

    revertAllUnsavedChanges();
    resetCamera(true);
}

function bindNodeInteractions(nodeEl) {
    nodeEl.style.touchAction = "none";
    nodeEl.style.userSelect = "none";
    nodeEl.style.webkitUserDrag = "none";
    nodeEl.draggable = false;

    const innerImg = nodeEl.querySelector("img");
    if (innerImg) innerImg.style.pointerEvents = "none";

    const finishNodeDrag = (e, cancelled) => {
        if (nodeEl.dataset.isPointerDragging !== "1") return;
        delete nodeEl.dataset.isPointerDragging;
        nodeEl.style.zIndex = "";
        if (e && e.pointerId !== undefined && nodeEl.hasPointerCapture(e.pointerId)) {
            nodeEl.releasePointerCapture(e.pointerId);
        }

        const wasMoved = dragNodeMoved;
        setTimeout(() => {
            dragNodeMoved = false;
        }, 0);

        if (cancelled || !wasMoved) return;
        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (!data) return;

        const newX = Number(nodeEl.dataset.dragX ?? data.x);
        const newY = Number(nodeEl.dataset.dragY ?? data.y);
        data.x = newX;
        data.y = newY;
        dirtyCoords[data.id] = {x: newX, y: newY};

        rebuildSchoolEdges(nodeEl.closest(".da-school-card"));

        document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
        nodeEl.classList.add("selected");
        openAbilityEditor(data, newX, newY);
    };

    nodeEl.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 || !inspDragToggle || !inspDragToggle.checked) return;
        e.preventDefault();
        e.stopPropagation();
        dragNodeMoved = false;
        nodeEl.dataset.isPointerDragging = "1";
        nodeEl.style.zIndex = "50";
        nodeEl.setPointerCapture(e.pointerId);

        const d0 = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (d0 && !origCoordsSnapshot[d0.id]) {
            origCoordsSnapshot[d0.id] = {x: Number(d0.x), y: Number(d0.y)};
        }
    });

    nodeEl.addEventListener("pointermove", (e) => {
        if (nodeEl.dataset.isPointerDragging !== "1") return;
        dragNodeMoved = true;
        const canvas = nodeEl.closest(".da-branch-canvas");
        if (!canvas) return;
        const rect = canvas.getBoundingClientRect();
        const gameX = Math.round(((e.clientX - rect.left) / rect.width) * 520 - 60);
        const gameY = Math.round(((e.clientY - rect.top) / rect.height) * 600);
        setNodePosition(nodeEl, gameX, gameY);
        nodeEl.dataset.dragX = String(gameX);
        nodeEl.dataset.dragY = String(gameY);

        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (data) {
            data.x = gameX;
            data.y = gameY;
            rebuildSchoolEdges(nodeEl.closest(".da-school-card"));
        }
    });

    nodeEl.addEventListener("pointerup", (e) => finishNodeDrag(e, false));
    nodeEl.addEventListener("pointercancel", (e) => finishNodeDrag(e, true));

    nodeEl.addEventListener("click", async (e) => {
        if (hasDragged || dragNodeMoved) {
            dragNodeMoved = false;
            return;
        }
        e.stopPropagation();
        const data = NODES_BY_ID[nodeEl.dataset.nodeId];
        if (!data) return;

        if (isEditorDirty && selectedAbilityData && String(selectedAbilityData.id) !== String(data.id)) {
            const okSwitch = await openGothicDialog({
                title: "Несохранённые изменения",
                message: "В редакторе способности «" + selectedAbilityData.name + "» есть несохранённые правки. Переключиться без сохранения?",
                okText: "Переключить без сохранения",
                danger: true
            });
            if (!okSwitch) return;
            isEditorDirty = false;
        }

        const parentCard = nodeEl.closest(".da-school-card");
        if (!isLocked && parentCard) focusOnSchool(parentCard);
        document.querySelectorAll(".da-node").forEach((n) => n.classList.remove("selected"));
        nodeEl.classList.add("selected");
        if (inspDragToggle && inspDragToggle.checked) {
            openAbilityEditor(data);
        } else {
            openAbilityInspector(data);
        }
    });
}

document.querySelectorAll(".da-node").forEach((el) => {
    el.style.left = el.dataset.left + "%";
    el.style.top = el.dataset.top + "%";
    const img = el.querySelector("img");
    if (img) {
        img.draggable = false;
        img.addEventListener("dragstart", (ev) => ev.preventDefault());
        img.addEventListener("error", () => {
            if (img.src !== img.dataset.fallback) img.src = img.dataset.fallback;
        });
    }
    bindNodeInteractions(el);
});

resetCamera(false);
window.addEventListener("resize", () => {
    if (!isLocked) resetCamera(false);
});
resetZoomBtn.addEventListener("click", () => requestExitTree());
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
        closeManifestDrawer();
        requestExitTree();
    }
});
viewport.addEventListener("mousedown", (e) => {
    if (isLocked || e.button !== 0) return;
    isDragging = true;
    hasDragged = false;
    startX = e.clientX - panX;
    startY = e.clientY - panY;
    viewport.classList.add("dragging");
});
window.addEventListener("mousemove", (e) => {
    if (isLocked || !isDragging) return;
    const dx = (e.clientX - startX) - panX;
    const dy = (e.clientY - startY) - panY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) hasDragged = true;
    panX = e.clientX - startX;
    panY = e.clientY - startY;
    applyTransform(false);
});
window.addEventListener("mouseup", () => {
    isDragging = false;
    viewport.classList.remove("dragging");
});
viewport.addEventListener("touchstart", (e) => {
    if (isLocked || e.touches.length !== 1) return;
    const touch = e.touches.item(0);
    if (!touch) return;
    isDragging = true;
    hasDragged = false;
    startX = touch.clientX - panX;
    startY = touch.clientY - panY;
}, {passive: true});

viewport.addEventListener("touchmove", (e) => {
    if (isLocked || !isDragging || e.touches.length !== 1) return;
    const touch = e.touches.item(0);
    if (!touch) return;
    const dx = (touch.clientX - startX) - panX;
    const dy = (touch.clientY - startY) - panY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) hasDragged = true;
    panX = touch.clientX - startX;
    panY = touch.clientY - startY;
    applyTransform(false);
}, {passive: true});

viewport.addEventListener("touchend", () => {
    isDragging = false;
});
viewport.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (isLocked) return;
    const rect = viewport.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;
    const zoomFactor = e.deltaY < 0 ? 1.12 : 0.89;
    const nextScale = Math.min(1.6, Math.max(0.45, scale * zoomFactor));
    panX = mouseX - (mouseX - panX) * (nextScale / scale);
    panY = mouseY - (mouseY - panY) * (nextScale / scale);
    scale = nextScale;
    applyTransform(false);
}, {passive: false});
document.querySelectorAll(".da-school-card").forEach((card) => {
    card.addEventListener("click", () => {
        if (hasDragged || isLocked) return;
        focusOnSchool(card);
    });
});
