/** Состояние полотна дерева, отложенные изменения, сохранение и перерисовка линий */

const viewport = document.getElementById("schoolsViewport");
const csrfToken = (viewport && viewport.dataset.csrf) || "";
const CHAT_URL = (viewport && viewport.dataset.chatUrl) || "/chat";
const ACTIVE_CLASS_KEY = viewport.dataset.classKey || "mage";
const ACTIVE_MODULE_UID = viewport.dataset.moduleUid || "campaign";
const NODES_BY_ID = JSON.parse(viewport.dataset.nodes || "{}");
const PROPERTIES_CATALOG = JSON.parse(viewport.dataset.properties || "[]");
const PASSIVES_MAP = JSON.parse(viewport.dataset.passives || "{}");
const PERSISTENT_MAP = JSON.parse(viewport.dataset.persistent || "{}");
const TREE_I18N = JSON.parse(viewport.dataset.i18n || "{}");

function tTree(key, vars = {}) {
    let str = TREE_I18N[key] || key;
    Object.entries(vars).forEach(([k, v]) => {
        str = str.replace("{" + k + "}", String(v));
    });
    return str;
}

const HEROES_LIST = JSON.parse(viewport.dataset.characters || "[]");
let selectedHeroId = null;

function getSelectedHero() {
    const sel = document.getElementById("treeHeroSelect");
    const rawVal = sel ? sel.value : (selectedHeroId ? String(selectedHeroId) : "");
    if (!rawVal) return null;
    const numId = Number(rawVal);
    if (!numId || Number.isNaN(numId)) return null;
    return HEROES_LIST.find((h) => Number(h.id) === numId) || null;
}

const treeHeroSelect = document.getElementById("treeHeroSelect");
if (treeHeroSelect) {
    const urlHero = new URLSearchParams(window.location.search).get("hero");
    const savedHero = urlHero !== null ? urlHero : (sessionStorage.getItem("da2_tree_hero_id") || "");
    if (savedHero && HEROES_LIST.some((h) => String(h.id) === String(savedHero))) {
        treeHeroSelect.value = String(savedHero);
        selectedHeroId = Number(savedHero);
    } else {
        treeHeroSelect.value = "";
        selectedHeroId = null;
    }

    treeHeroSelect.addEventListener("change", () => {
        const val = treeHeroSelect.value;
        selectedHeroId = val ? Number(val) : null;

        const curUrl = new URL(window.location.href);
        if (val) {
            curUrl.searchParams.set("hero", val);
            sessionStorage.setItem("da2_tree_hero_id", val);
            const hero = getSelectedHero();
            if (hero && hero.class_key && hero.class_key !== ACTIVE_CLASS_KEY) {
                curUrl.pathname = "/tree/" + encodeURIComponent(hero.class_key);
                window.location.href = curUrl.toString();
                return;
            }
        } else {
            curUrl.searchParams.delete("hero");
            sessionStorage.removeItem("da2_tree_hero_id");
        }
        window.history.replaceState({}, "", curUrl.toString());

        if (selectedAbilityData && typeof openAbilityInspector === "function") {
            openAbilityInspector(selectedAbilityData);
        }
    });
}

const dirtyCoords = {};
const pendingDeletes = new Set();
const deletedSnapshots = {};
const createdInSession = new Set();
const origCoordsSnapshot = {};
let isEditorDirty = false;
let selectedAbilityData = null;

function setNodePosition(nodeEl, x, y) {
    if (!nodeEl) return;
    nodeEl.style.left = ((x + 60) / 520 * 100).toFixed(2) + "%";
    nodeEl.style.top = (y / 600 * 100).toFixed(2) + "%";
}

function hasUnsavedChanges() {
    return (
        isEditorDirty ||
        Object.keys(dirtyCoords).length > 0 ||
        pendingDeletes.size > 0 ||
        createdInSession.size > 0
    );
}

function revertAllUnsavedChanges() {
    createdInSession.forEach((cid) => {
        delete NODES_BY_ID[cid];
        const el = document.querySelector('.da-node[data-node-id="' + cid + '"]');
        if (el) el.remove();
        fetch("/api/tree/ability/" + cid + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID), {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken}
        });
    });
    createdInSession.clear();

    pendingDeletes.forEach((delId) => {
        const snap = deletedSnapshots[delId];
        if (snap) {
            NODES_BY_ID[delId] = snap.node;
            Object.entries(snap.brokenReqs).forEach(([peerId, reqs]) => {
                if (NODES_BY_ID[peerId]) {
                    NODES_BY_ID[peerId].req_1 = reqs.req_1;
                    NODES_BY_ID[peerId].req_2 = reqs.req_2;
                }
            });
            const el = document.querySelector('.da-node[data-node-id="' + delId + '"]');
            if (el) el.style.display = "";
        }
    });
    pendingDeletes.clear();
    Object.keys(deletedSnapshots).forEach((k) => delete deletedSnapshots[k]);

    Object.entries(origCoordsSnapshot).forEach(([nid, orig]) => {
        const nd = NODES_BY_ID[nid];
        if (nd) {
            nd.x = orig.x;
            nd.y = orig.y;
        }
        const nEl = document.querySelector('.da-node[data-node-id="' + nid + '"]');
        if (nEl) {
            delete nEl.dataset.dragX;
            delete nEl.dataset.dragY;
            setNodePosition(nEl, orig.x, orig.y);
        }
    });
    document.querySelectorAll(".da-school-card").forEach((card) => rebuildSchoolEdges(card));
    Object.keys(dirtyCoords).forEach((k) => delete dirtyCoords[k]);
    Object.keys(origCoordsSnapshot).forEach((k) => delete origCoordsSnapshot[k]);
    isEditorDirty = false;
}

async function saveAllPendingChanges() {
    const coordReqs = Object.entries(dirtyCoords).map(([nid, coords]) =>
        fetch("/api/tree/ability/" + nid, {
            method: "PUT",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrfToken},
            body: JSON.stringify({module_uid: ACTIVE_MODULE_UID, x: coords.x, y: coords.y})
        })
    );
    const deleteReqs = Array.from(pendingDeletes).map((delId) =>
        fetch("/api/tree/ability/" + delId + "?module=" + encodeURIComponent(ACTIVE_MODULE_UID), {
            method: "DELETE",
            headers: {"X-CSRFToken": csrfToken}
        })
    );
    const coordResponses = await Promise.all(coordReqs);
    if (coordResponses.some((r) => !r.ok)) return false;

    const delResponses = await Promise.all(deleteReqs);
    if (delResponses.some((r) => !r.ok && r.status !== 404)) return false;

    pendingDeletes.forEach((delId) => {
        const el = document.querySelector('.da-node[data-node-id="' + delId + '"]');
        if (el) el.remove();
    });
    pendingDeletes.clear();
    Object.keys(deletedSnapshots).forEach((k) => delete deletedSnapshots[k]);
    Object.keys(dirtyCoords).forEach((k) => delete dirtyCoords[k]);
    Object.keys(origCoordsSnapshot).forEach((k) => delete origCoordsSnapshot[k]);
    createdInSession.clear();
    return true;
}


window.addEventListener("beforeunload", (e) => {
    if (hasUnsavedChanges()) {
        e.preventDefault();
        e.returnValue = "";
    }
});

function rebuildSchoolEdges(card) {
    if (!card) return;
    const svg = card.querySelector("svg.da-branch-lines");
    if (!svg) return;

    const schoolNodes = [];
    card.querySelectorAll(".da-node").forEach((nEl) => {
        const nd = NODES_BY_ID[nEl.dataset.nodeId];
        if (nd) schoolNodes.push(nd);
    });
    const byId = Object.fromEntries(schoolNodes.map((n) => [Number(n.id), n]));

    while (svg.firstChild) {
        svg.removeChild(svg.firstChild);
    }

    const svgNs = svg.namespaceURI;
    schoolNodes.forEach((n) => {
        if (n.is_upgrade) return;
        [Number(n.req_1 || 0), Number(n.req_2 || 0)].forEach((reqId) => {
            const parent = byId[reqId];
            if (!parent) return;

            ["edge-outer", "edge-inner"].forEach((cls) => {
                const line = document.createElementNS(svgNs, "line");
                line.setAttribute("class", cls);
                line.setAttribute("x1", String(Number(parent.x)));
                line.setAttribute("y1", String(Number(parent.y)));
                line.setAttribute("x2", String(Number(n.x)));
                line.setAttribute("y2", String(Number(n.y)));
                svg.appendChild(line);
            });
        });
    });
}
