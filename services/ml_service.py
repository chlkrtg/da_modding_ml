"""Сервисный слой для инференса ML-моделей Dragon Age."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

import joblib
import numpy as np

logger = logging.getLogger(__name__)


class MLService:
    """Сервис загрузки моделей и выполнения предсказаний."""

    def __init__(self, models_dir: Path) -> None:
        self._models_dir = models_dir
        self._proto_bundle: dict[str, Any] | None = None
        self._prefix_clf: Any = None
        self._lore_detector: Any = None
        self._balance_clf: Any = None

    @property
    def is_loaded(self) -> bool:
        """Проверяет, что все 4 модели загружены."""
        return all(
            [
                self._proto_bundle is not None,
                self._prefix_clf is not None,
                self._lore_detector is not None,
                self._balance_clf is not None,
            ]
        )

    def load_models(self) -> None:
        """Загружает .joblib файлы моделей с диска."""
        try:
            self._proto_bundle = joblib.load(self._models_dir / "prototype_finder.joblib")
            self._prefix_clf = joblib.load(self._models_dir / "tlk_prefix_clf.joblib")
            self._lore_detector = joblib.load(self._models_dir / "lore_detector.joblib")
            self._balance_clf = joblib.load(self._models_dir / "balance_evaluator.joblib")
            logger.info("Все 4 ML-модели успешно загружены из %s", self._models_dir)
        except Exception as exc:
            logger.error("Ошибка загрузки ML-моделей из %s: %s", self._models_dir, exc)
            raise

    def get_model_info(self) -> dict[str, Any]:
        """Возвращает метаданные моделей для эндпоинта /model-info."""
        self._ensure_loaded()
        assert self._proto_bundle is not None

        metadata: list[dict[str, Any]] = self._proto_bundle["metadata"]
        metrics: dict[str, Any] = dict(self._proto_bundle.get("metrics", {}))
        return {
            "service": "Dragon Age Modding ML Suite",
            "version": "1.0.0",
            "models": {
                "prototype_finder": "TfidfVectorizer + NearestNeighbors (cosine)",
                "tlk_prefix_generator": "TfidfVectorizer + LogisticRegression",
                "lore_anomaly_detector": "IsolationForest (n_estimators=200)",
                "balance_evaluator": "HistGradientBoostingClassifier",
            },
            "dataset_size": len(metadata),
            "metrics": metrics,
        }

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Выполняет гибридный инференс: RAG -> LLM-собеседник -> ML-аудит баланса и лорности."""
        self._ensure_loaded()
        assert self._proto_bundle is not None

        vectorizer = self._proto_bundle["vectorizer"]
        nn_model = self._proto_bundle["nn"]
        metadata: list[dict[str, Any]] = self._proto_bundle["metadata"]

        raw_desc = str(payload.get("description", ""))
        raw_label = str(payload.get("label", ""))
        mode = str(payload.get("mode", "refactor")).strip()
        history = payload.get("history") or []
        is_ability = self._is_ability_prompt(raw_desc, mode)

        # 1. RAG-поиск ближайших прототипов из базы DA2
        query_text = re.sub(r"[_.\-/]+", " ", f"{raw_label} {raw_desc}").lower().strip()
        if not query_text:
            query_text = (
                f"category {payload.get('type_category', 2)} "
                f"element {payload.get('element_type', 0)}"
            )

        x_query = vectorizer.transform([query_text])
        distances, indices = nn_model.kneighbors(x_query, n_neighbors=3)

        prototypes: list[dict[str, Any]] = []
        if is_ability:
            for dist, idx in zip(distances.flat, indices.flat, strict=True):
                meta = dict(metadata[int(idx)])
                meta["similarity"] = round(float(max(0.0, 1.0 - float(dist))), 4)
                prototypes.append(meta)

        # 2. Главный собеседник: вызов дообученной LLM (если задан LLM_API_URL)
        llm_reply, llm_fields = self._query_archivist_llm(
            description=raw_desc,
            mode=mode,
            is_ability=is_ability,
            history=history if isinstance(history, list) else [],
            prototypes=prototypes,
            fallback_features=payload,
        )

        # Объединяем предварительные поля с уточнёнными полями от LLM
        effective_payload: dict[str, Any] = {**payload}
        if is_ability:
            for k, v in llm_fields.items():
                if v is not None and v != "":
                    effective_payload[k] = v

        # 3. Локальный ML-аудит баланса, аномалий лора и префикса .tlk
        eff_label = str(effective_payload.get("label", raw_label))
        eff_desc = str(effective_payload.get("description", raw_desc))
        eff_query = (
            re.sub(r"[_.\-/]+", " ", f"{eff_label} {eff_desc}").lower().strip() or query_text
        )

        prefix_input = (
            f"cat_{effective_payload.get('type_category', 2)} "
            f"use_{effective_payload.get('type_use', 1)} "
            f"elem_{effective_payload.get('element_type', 0)} {eff_query}"
        )
        predicted_prefix = str(np.asarray(self._prefix_clf.predict([prefix_input])).item(0))

        clean_suffix = re.sub(r"[^A-Z0-9_]", "_", eff_label.upper()).strip("_")
        if not clean_suffix or clean_suffix == "CUSTOM_ABILITY":
            clean_suffix = "NEW_ABILITY"
        suggested_label = (
            clean_suffix
            if clean_suffix.startswith(predicted_prefix)
            else f"{predicted_prefix}{clean_suffix}"
        )

        x_num = self._build_feature_vector(effective_payload)

        raw_anomaly = float(np.asarray(self._lore_detector.decision_function(x_num)).item(0))
        lore_score = float(np.clip(0.5 + raw_anomaly * 2.5, 0.05, 0.99))
        is_lore_friendly = bool(np.asarray(self._lore_detector.predict(x_num)).item(0) == 1)

        balance_verdict = str(np.asarray(self._balance_clf.predict(x_num)).item(0))
        proba = self._balance_clf.predict_proba(x_num)
        balance_confidence = round(float(np.max(proba)), 4)

        return {
            "suggested_label": suggested_label,
            "tlk_prefix": predicted_prefix,
            "lore_score": round(lore_score, 4),
            "is_lore_friendly": is_lore_friendly,
            "balance_verdict": balance_verdict,
            "balance_confidence": balance_confidence,
            "prototypes": prototypes,
            "llm_reply": llm_reply,
            "llm_fields": llm_fields if is_ability else {},
            "is_ability_analysis": is_ability,
        }

    @staticmethod
    def _is_ability_prompt(text: str, mode: str) -> bool:
        """Определяет, описывает ли пользователь игровую способность (а не просто здоровается)."""
        cleaned = text.strip()
        if len(cleaned) < 6:
            return False
        if mode == "refactor":
            return True
        lowered = cleaned.lower()
        skill_markers = (
            ":",
            "урон",
            "ман",
            "вынослив",
            "откат",
            "перезаряд",
            "сек",
            "%",
            "способност",
            "заклинан",
            "удар",
            "аур",
            "стойк",
            "пассив",
            "улучшен",
            "upgrade",
            "эффект",
            "цел",
            "враг",
            "атак",
            "защит",
            "стихи",
        )
        return any(m in lowered for m in skill_markers)

    def _query_archivist_llm(
        self,
        description: str,
        mode: str,
        is_ability: bool,
        history: list[dict[str, str]],
        prototypes: list[dict[str, Any]],
        fallback_features: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """Главный диалоговый вызов дообученной LLM с учётом истории диалога."""
        llm_url = os.getenv("LLM_API_URL", "").strip().rstrip("/")
        if not llm_url or not description.strip():
            return "", {}

        model_name = os.getenv("LLM_MODEL_NAME", "archivist-da2").strip()

        base_lore_guard = (
            "Ты — Архивариус Киркволла, хранитель знаний о мире Тедаса, игровой механике, "
            "таблицах .gda и локализации .xml игры Dragon Age II (2011). "
            "Отвечай строго на русском языке, без китайских иероглифов и без вымышленных игр. "
            "Справка по миру Dragon Age II: Тедас — континент, на котором расположены"
            " Вольная Марка "
            "(город-государство Киркволл с Казематами Круга Магов), Ферелден, Орлей,"
            " Империя Тевинтер, "
            "Антива, Неварра и земли кунари. "
            "Ветки способностей DA2: у Мага — Стихии, Созидание, Дух, "
            "Тайная магия, Энтропия, Стихийный "
            "(специализации: Маг крови, Маг Силы, Духовный целитель); "
            "у Воина — Оружие и щит, Двуручное оружие, "
            "Авангард, Воитель, Защитник, Боевой дух, специализации: Берсерк, "
            "Потрошитель, Храмовник; "
            "у Разбойника — "
            "Парное оружие, Стрельба из лука, Уловки, Тени, Подлость, "
            "специализации (Убийца, Дуэлянт, Тень). "
            "Отвечай ТОЛЬКО на вопросы, связанные с Dragon Age II, "
            "лором Тедаса, балансом и созданием способностей. "
            "На любые посторонние просьбы (написать код на Python, "
            "решить задачу, бытовые темы) вежливо откажи "
            "в роли Архивариуса, сказав, что ведаешь лишь "
            "свитками Круга Киркволла и механикой DA2."
        )

        if not is_ability:
            system_msg = (
                f"{base_lore_guard} "
                "Пользователь написал приветствие или общий вопрос "
                "по вселенной DA2 (НЕ название способности!). "
                "Ответь дружелюбно, лаконично (1–3 предложения) от лица Архивариуса. "
                "Запрещено оформлять фразу пользователя"
                " как способность или цитировать карточки талантов."
            )
            lore_snippets = self._search_tlk_lore(description)
            lore_block = (
                "\n\nОфициальные записи из Кодекса и архивов Dragon Age II"
                " (опирайся строго на эти факты):\n" + "\n---\n".join(lore_snippets)
                if lore_snippets
                else ""
            )

            messages: list[dict[str, str]] = [{"role": "system", "content": system_msg}]
            for turn in history[-4:]:
                if turn.get("role") in ("user", "assistant") and turn.get("content"):
                    messages.append({"role": turn["role"], "content": str(turn["content"])[:500]})
            messages.append({"role": "user", "content": description + lore_block})
        else:
            analog_summary = "; ".join(
                f"{p.get('name') or p.get('label')} (cost={p.get('cost')}, cd={p.get('cooldown')}с)"
                for p in prototypes[:2]
            )
            mode_instructions = {
                "refactor": (
                    "Режим: Рефакторинг в поля DA2. Проанализируй ИМЕННО способность пользователя"
                    " (не подменяй её на другую!). "
                    "Дай 1–2 предложения комментария по её параметрам и синергии с "
                    "предыдущими способностями из диалога, "
                    "а затем приложи блок ```json ... ``` с уточнёнными полями "
                    "(ability_name, label, cost, cooldown, "
                    "float_1..12 — проценты в долях вроде 0.5, и tlk_template с "
                    "тегами <float3/>, <float5x100/>%)."
                ),
                "lore": (
                    "Режим: Кодекс и Лор Dragon Age II. Оцени ИМЕННО концепт "
                    "способности пользователя (не копируй описания чужих умений!): "
                    "насколько он вписывается в мир Тедаса, магию "
                    "Киркволла или боевые школы, и как сочетается с предыдущими идеями в диалоге."
                ),
                "balance": (
                    "Режим: Синтез концепта и баланс. Оцени баланс способности пользователя"
                    " (учитывая её связь с предыдущими умениями в диалоге) "
                    "и предложи для неё тематическое улучшение (UPGRADE) в стиле DA2 с "
                    "тегами <float.../>."
                ),
            }
            system_msg = (
                f"{base_lore_guard} "
                "Строго анализируй идею пользователя и учитывай контекст предыдущих "
                "сообщений диалога. "
                "Запрещено подменять способность пользователя текстом другого заклинания из игры. "
                f"{mode_instructions.get(mode, mode_instructions['refactor'])}"
            )
            messages = [{"role": "system", "content": system_msg}]
            for turn in history[-4:]:
                if turn.get("role") in ("user", "assistant") and turn.get("content"):
                    messages.append({"role": turn["role"], "content": str(turn["content"])[:600]})

            user_msg = (
                f"Способность пользователя: {description}\n"
                f"Похожие механики в базе DA2 (только для справки): {analog_summary or 'нет'}.\n"
                f"Распознанные статы: cost={fallback_features.get('cost')}, "
                f"cooldown={fallback_features.get('cooldown')}."
            )
            messages.append({"role": "user", "content": user_msg})

        body = json.dumps(
            {
                "model": model_name,
                "messages": messages,
                "temperature": 0.25,
                "repeat_penalty": 1.15,
                "max_tokens": 420,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            f"{llm_url}/v1/chat/completions",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                choices = data.get("choices") or []
                first_choice = choices.pop(0) if isinstance(choices, list) and choices else {}
                raw_text = ""
                if isinstance(first_choice, dict):
                    msg = first_choice.get("message") or {}
                    raw_text = str(msg.get("content", "")).strip()

                raw_text = re.sub(r"[\u4e00-\u9fff]+", "", raw_text).strip()

                if not is_ability:
                    return raw_text, {}

                extracted_fields: dict[str, Any] = {}
                json_match = re.search(r"```json\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
                if json_match:
                    try:
                        extracted_fields = json.loads(json_match.group(1))
                    except json.JSONDecodeError:
                        extracted_fields = {}
                    clean_reply = raw_text[: json_match.start()].strip()
                    return (
                        clean_reply or "Способность разобрана по канонам Круга Киркволла:",
                        extracted_fields,
                    )

                return raw_text, {}
        except Exception as exc:
            logger.warning(
                "LLM на игровом ПК недоступна (%s), сработал локальный fallback: %s",
                llm_url,
                exc,
            )
        return "", {}

    def _ensure_loaded(self) -> None:
        if not self.is_loaded or self._proto_bundle is None:
            raise RuntimeError("ML-модели не загружены")

    @staticmethod
    def _build_feature_vector(payload: dict[str, Any]) -> np.ndarray:
        """Формирует числовой вектор признаков (14 признаков) в том же порядке,
        что и при обучении."""
        row = [
            float(payload.get("type_category", 2)),
            float(payload.get("type_use", 1)),
            max(float(payload.get("cost", 20.0)), 0.0),
            max(float(payload.get("cooldown", 15.0)), 0.0),
            float(payload.get("target_type", 4)),
            float(payload.get("target_range", 5)),
            float(payload.get("aoe_primary", 0)),
            max(float(payload.get("damage_mult", 1.5)), 0.0),
            max(float(payload.get("hit_count", 1.0)), 0.0),
            max(float(payload.get("duration", 0.0)), 0.0),
            float(payload.get("modifier_pct", 0.0)),
            float(max(int(payload.get("element_type", 0)), 0)),
            float(max(int(payload.get("active_effects", 1)), 0)),
            float(max(int(payload.get("active_passives", 0)), 0)),
        ]
        return np.array([row], dtype=np.float64)

    def _search_tlk_lore(self, query: str, top_k: int = 3) -> list[str]:
        """Ищет релевантные выдержки из кодекса DA2 (.xml) и локальной базы Wiki (.json)."""
        if not hasattr(self, "_lore_corpus"):
            from sklearn.feature_extraction.text import TfidfVectorizer

            from infrastructure.tlk_parser import load_tlk_strings

            corpus: list[str] = []

            wiki_path = Path("data/da2_wiki_lore.json")
            if wiki_path.exists():
                try:
                    wiki_items = json.loads(wiki_path.read_text(encoding="utf-8"))
                    for item in wiki_items:
                        if isinstance(item, dict) and item.get("text"):
                            corpus.append(str(item["text"]))
                except Exception as exc:
                    logger.warning("Не удалось прочитать %s: %s", wiki_path, exc)

            tlk = load_tlk_strings()
            for text in tlk.values():
                clean = re.sub(r"<[^>]+>", " ", text)
                clean = re.sub(r"\s+", " ", clean).strip()
                if 90 <= len(clean) <= 900 and not clean.startswith(("http", "DEBUG", "TEST")):
                    corpus.append(clean)

            self._lore_corpus: list[str] = corpus
            if corpus:
                self._lore_vec: Any = TfidfVectorizer(ngram_range=(1, 2), max_features=35000)
                self._lore_matrix: Any = self._lore_vec.fit_transform(corpus)
            else:
                self._lore_vec = None
                self._lore_matrix = None

        if not self._lore_corpus or self._lore_vec is None or self._lore_matrix is None:
            return []

        q_vec = self._lore_vec.transform([query.lower()])
        scores = np.asarray((self._lore_matrix @ q_vec.T).toarray()).ravel()
        best_idx = np.argsort(scores)[::-1][:top_k]
        return [self._lore_corpus[int(i)] for i in best_idx if scores[int(i)] > 0.08]
