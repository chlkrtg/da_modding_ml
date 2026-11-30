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
        self._lore_corpus: list[str] | None = None
        self._lore_vec: Any = None
        self._lore_matrix: Any = None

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

        raw_desc = str(payload.get("raw_message") or payload.get("description") or "")
        raw_label = str(payload.get("label", ""))
        mode = str(payload.get("mode", "refactor")).strip()
        history = payload.get("history") or []
        is_ability = self._is_ability_prompt(raw_desc, mode)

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

        llm_reply, llm_fields = self._query_archivist_llm(
            description=raw_desc,
            mode=mode,
            is_ability=is_ability,
            history=history if isinstance(history, list) else [],
            prototypes=prototypes,
            fallback_features=payload,
        )

        effective_payload: dict[str, Any] = {**payload}
        if is_ability:
            for k, v in llm_fields.items():
                if v is not None and v != "":
                    effective_payload[k] = v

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
        """Определяет, описывает ли пользователь игровую способность (а не лор/диалог)."""
        cleaned = text.strip()
        if len(cleaned) < 6:
            return False
        lowered = cleaned.lower()

        if mode == "refactor":
            return True

        if re.search(r"\bман[аыу]\b", lowered):
            return True

        skill_markers = (
            ":",
            "урон",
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

    def _call_ollama_chat(
        self,
        llm_url: str,
        model_name: str,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 420,
    ) -> str:
        """Выполняет один запрос к Chat Completions API Ollama и очищает ответ от CJK-символов."""
        body = json.dumps(
            {
                "model": model_name,
                "messages": messages,
                "temperature": temperature,
                "repeat_penalty": 1.15,
                "max_tokens": max_tokens,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            f"{llm_url}/v1/chat/completions",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            first_choice = choices.pop(0) if isinstance(choices, list) and choices else {}
            if isinstance(first_choice, dict):
                msg = first_choice.get("message") or {}
                raw_text = str(msg.get("content", "")).strip()
                return re.sub(r"[\u4e00-\u9fff]+", "", raw_text).strip()
        return ""

    def _analyze_user_intent(
        self,
        llm_url: str,
        model_name: str,
        user_text: str,
        history: list[dict[str, str]],
    ) -> tuple[str, str]:
        """LLM анализирует запрос пользователя: определяет тип (ЛОР/ЧАТ) и ключевую сущность."""
        context_hint = ""
        if history:
            prev_users = [
                str(t.get("content", "")) for t in history[-2:] if t.get("role") == "user"
            ]
            if prev_users:
                context_hint = f"\nПредыдущая реплика пользователя: {prev_users.pop()[:200]}"

        prompt_messages = [
            {
                "role": "system",
                "content": (
                    "Ты — модуль понимания запросов (NLU). Проанализируй, что хочет пользователь.\n"
                    "Верни СТРОГО 2 строки:\n"
                    "ТИП: ЛОР (если вопрос о персонаже, существе, квесте,"
                    " локации, событии или лоре Dragon Age) "
                    "или ЧАТ (если приветствие, реакция или общий вопрос не по игре)\n"
                    "СУЩНОСТЬ: <1-2 главных слова на русском языке"
                    " для поиска в энциклопедии, например: "
                    "Корифей, Мередит, Магия крови, Орсино> (или НЕТ, если ТИП: ЧАТ)."
                ),
            },
            {
                "role": "user",
                "content": f"Запрос: {user_text}{context_hint}",
            },
        ]

        raw = self._call_ollama_chat(
            llm_url, model_name, prompt_messages, temperature=0.1, max_tokens=50
        )
        intent_type = "ЧАТ"
        entity = ""
        for line in raw.splitlines():
            clean_line = line.strip()
            if clean_line.upper().startswith("ТИП:"):
                val = clean_line.split(":", 1).pop().strip().upper()
                intent_type = "ЛОР" if "ЛОР" in val else "ЧАТ"
            elif clean_line.upper().startswith("СУЩНОСТЬ:"):
                val = clean_line.split(":", 1).pop().strip().strip("«»\"'.")
                if val.upper() not in ("НЕТ", "NONE", "-", ""):
                    entity = val

        logger.info("NLU-анализ LLM: тип=%s, сущность=%r", intent_type, entity)
        return intent_type, entity

    def _rerank_lore_with_llm(
        self,
        llm_url: str,
        model_name: str,
        user_question: str,
        candidates: list[str],
    ) -> str | None:
        """LLM-судья оценивает кандидатов из БД и выбирает наиболее точный ответ на вопрос."""
        if not candidates:
            return None

        cleaned_candidates = [
            re.sub(r"\{\{[^}]*", "", re.sub(r"^\[[^\]]+\]\s*", "", c)).strip()
            for c in candidates[:4]
        ]
        options_text = "\n".join(
            f"{idx}. {text[:450]}" for idx, text in enumerate(cleaned_candidates, start=1)
        )

        judge_messages = [
            {
                "role": "system",
                "content": (
                    "Ты — строгий эксперт-архивариус Dragon Age II. "
                    "Выбери из предложенных вариантов из базы знаний тот, "
                    "который ТОЧНЕЕ ВСЕГО отвечает на вопрос пользователя.\n"
                    "Правила:\n"
                    "- Если один из вариантов (1..4) прямо отвечает на вопрос, "
                    "напиши ТОЛЬКО: ВЫБОР: <номер> (например: ВЫБОР: 1).\n"
                    "- Если вопрос общий, не по игре или ни один вариант не подходит,"
                    " напиши: ВЫБОР: 0."
                ),
            },
            {
                "role": "user",
                "content": f"Вопрос пользователя: {user_question}\n\n"
                f"Варианты из базы:\n{options_text}",
            },
        ]

        verdict = self._call_ollama_chat(
            llm_url, model_name, judge_messages, temperature=0.1, max_tokens=40
        )
        match = re.search(r"ВЫБОР:\s*([0-4])", verdict, flags=re.IGNORECASE)
        if match:
            choice_num = int(match.group(1))
            if 1 <= choice_num <= len(cleaned_candidates):
                logger.info("LLM-судья выбрала вариант #%d из БД", choice_num)
                return cleaned_candidates[choice_num - 1]
        return None

    def _polish_ability_description(
        self,
        llm_url: str,
        model_name: str,
        raw_description: str,
    ) -> str:
        """LLM литературно переписывает описание способности
        без числовых статов и без 'дыр' в тексте."""
        messages = [
            {
                "role": "system",
                "content": (
                    "Ты — редактор локализации игры Dragon Age II. "
                    "Перепиши описание способности в каноническом литературном стиле DA2"
                    " (2–3 связных предложения).\n"
                    "Строгие правила:\n"
                    "- Полностью убери из текста все числа (секунды, проценты, уроны,"
                    " затраты маны, время перезарядки), "
                    "но перестрой фразы так, чтобы текст звучал гладко и художественно,"
                    " без пустых мест и обрывков.\n"
                    "- Не добавляй списки характеристик, теги, оценки баланса"
                    " или фразу «Синтез качества».\n"
                    "- Верни ТОЛЬКО готовый художественный абзац."
                ),
            },
            {
                "role": "user",
                "content": f"Исходное описание: {raw_description}",
            },
        ]
        polished = self._call_ollama_chat(
            llm_url, model_name, messages, temperature=0.35, max_tokens=220
        )
        # Отсекаем любые случайные хвосты со статами, если модель их добавит
        polished = re.split(
            r"(?:Синтез качества|Параметры полностью|Длительность:|Урон:)", polished
        )[0].strip()
        return polished

    def _query_archivist_llm(
        self,
        description: str,
        mode: str,
        is_ability: bool,
        history: list[dict[str, str]],
        prototypes: list[dict[str, Any]],
        fallback_features: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """Агентский вызов LLM: NLU-анализ -> поиск в
        БД -> оценка LLM-судьёй / разбор способности."""
        llm_url = os.getenv("LLM_API_URL", "").strip().rstrip("/")
        if not llm_url or not description.strip():
            return "", {}

        model_name = os.getenv("LLM_MODEL_NAME", "archivist-da2").strip()
        persona_prompt = (
            "Ты — Архивариус Киркволла, умный, живой и эрудированный собеседник"
            " из вселенной Dragon Age II. "
            "Отвечай строго на русском языке, без китайских иероглифов. "
            "Тедас — это континент (Вольная Марка и город Киркволл,"
            " Ферелден, Орлей, Тевинтер, Антива, Неварра)."
        )

        try:
            if not is_ability:
                intent_type, extracted_entity = self._analyze_user_intent(
                    llm_url,
                    model_name,
                    description,
                    history if isinstance(history, list) else [],
                )
                if intent_type == "ЛОР" and extracted_entity:
                    candidates = self._search_tlk_lore(extracted_entity, top_k=4)
                    chosen_fact = self._rerank_lore_with_llm(
                        llm_url, model_name, description, candidates
                    )
                    if chosen_fact:
                        return chosen_fact, {}

                chat_messages = [
                    {
                        "role": "system",
                        "content": (
                            f"{persona_prompt}\n"
                            "Отвечай живо, дружелюбно и естественно "
                            "на русском языке (2–3 предложения). "
                            "Не придумывай карточки способностей, таблицы .gda или статы урона."
                        ),
                    },
                    {"role": "user", "content": description},
                ]
                return (
                    self._call_ollama_chat(
                        llm_url, model_name, chat_messages, temperature=0.45, max_tokens=260
                    ),
                    {},
                )

            analog_summary = "; ".join(
                f"{p.get('name') or p.get('label')} (cost={p.get('cost')}, cd={p.get('cooldown')}с)"
                for p in prototypes[:2]
            )

            if mode == "refactor":
                polished_lore = self._polish_ability_description(llm_url, model_name, description)
                comment_messages = [
                    {
                        "role": "system",
                        "content": (
                            f"{persona_prompt}\n"
                            "Дай краткий (2 предложения) живой "
                            "комментарий моддеру о механике и синергии"
                            "этой способности в Dragon Age II. "
                            "Строго запрещено писать «Синтез качества», «Скорость атаки врага» "
                            "и повторять описание заклинания."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Способность: {description}\n"
                            f"Похожие механики в DA2: {analog_summary or 'нет'}."
                        ),
                    },
                ]
                comment_text = self._call_ollama_chat(
                    llm_url, model_name, comment_messages, temperature=0.35, max_tokens=180
                )
                comment_text = (
                    re.split(r"(?:Синтез качества|Параметры полностью)", comment_text)
                    .pop(0)
                    .strip()
                )
                fields: dict[str, Any] = {}
                if polished_lore:
                    fields["tlk_lore_body"] = polished_lore
                return (
                    comment_text
                    or "Способность разобрана и переведена в поля .gda и шаблон локализации .xml:",
                    fields,
                )

            mode_instructions = {
                "refactor": (
                    "Режим: Рефакторинг в поля DA2. Проанализируй ИМЕННО способность пользователя"
                    " (не подменяй её на другую!). "
                    "Дай 1–2 предложения живого комментария по её параметрам и синергии "
                    "с предыдущими способностями из диалога, "
                    "а затем приложи блок ```json ... ``` с уточнёнными полями"
                    " (ability_name, label, cost, cooldown, "
                    "float_1..12 — проценты в долях вроде 0.5, и tlk_template:"
                    " чистый художественный текст без цифр, "
                    "а ниже строки параметров с тегами <damage/>, <force/>x,"
                    " <duration/> сек., <interval/> сек., <float5x100/>%)."
                ),
                "lore": (
                    "Режим: Кодекс и Лор Dragon Age II. Оцени ИМЕННО концепт "
                    "способности пользователя"
                    " (не копируй описания чужих умений!): "
                    "насколько он вписывается в мир Тедаса, магию Киркволла или боевые школы,"
                    " и как сочетается с предыдущими идеями в диалоге."
                ),
                "balance": (
                    "Режим: Синтез концепта и баланс. Оцени баланс способности пользователя по "
                    "стоимости, откату и множителям "
                    "(учитывая её связь с предыдущими умениями в диалоге) "
                    "и предложи для неё тематическое улучшение (UPGRADE) "
                    "в стиле DA2 с тегами <damage/>, <duration/>, <float5x100/>%."
                ),
            }
            system_msg = (
                f"{persona_prompt}\n"
                "Строго анализируй идею пользователя "
                "и учитывай контекст предыдущих сообщений диалога. "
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

            raw_text = self._call_ollama_chat(
                llm_url, model_name, messages, temperature=0.22, max_tokens=420
            )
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

    def _search_tlk_lore(self, query: str, top_k: int = 4) -> list[str]:
        """Собирает до top_k кандидатов из Wiki (.json)
        и кодекса DA2 (.xml) для оценки LLM-судьёй."""
        if self._lore_corpus is None:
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

            try:
                tlk = load_tlk_strings()
                for text in tlk.values():
                    clean = re.sub(r"<[^>]+>", " ", text)
                    clean = re.sub(r"\s+", " ", clean).strip()
                    if 90 <= len(clean) <= 900 and not clean.startswith(("http", "DEBUG", "TEST")):
                        corpus.append(clean)
            except Exception as exc:
                logger.warning("Не удалось загрузить TLK-строки для RAG: %s", exc)

            if corpus:
                vec = TfidfVectorizer(ngram_range=(1, 2), max_features=35000)
                self._lore_matrix = vec.fit_transform(corpus)
                self._lore_vec = vec
            self._lore_corpus = corpus

        if not self._lore_corpus or self._lore_vec is None or self._lore_matrix is None:
            return []

        keywords = [
            w[: max(4, len(w) - 2)] for w in re.findall(r"[а-яА-ЯёЁa-zA-Z]{4,}", query.lower())
        ]

        full_phrase_hits: list[str] = []
        any_title_hits: list[str] = []

        if keywords:
            for doc in self._lore_corpus:
                title_match = re.match(r"^\[([^\]]+)\]\s*(.*)$", doc)
                if not title_match:
                    continue
                title_part = title_match.group(1).lower()
                body_part = title_match.group(2).lstrip()

                if (
                    "пасхальн" in title_part
                    or "easter egg" in title_part
                    or body_part.startswith("*")
                    or "продаётся в лавке" in body_part.lower()
                ):
                    continue

                clean_title = re.sub(r"^кодекс:\s*", "", title_part).strip()
                if len(keywords) >= 2 and all(
                    re.search(rf"\b{re.escape(kw)}", clean_title) for kw in keywords
                ):
                    full_phrase_hits.append(doc)
                elif len(keywords) == 1 and re.match(
                    rf"^{re.escape(next(iter(keywords)))}", clean_title
                ):
                    any_title_hits.append(doc)

        def _bio_rank(doc: str) -> tuple[int, int, int]:
            is_ru = 0 if re.search(r"[а-яА-ЯёЁ]", doc[:80]) else 1
            body = re.sub(r"^\[[^\]]+\]\s*", "", doc)
            has_def = (
                0 if re.search(r"\(англ\.|—\s*[а-яА-Яa-zA-Z]|–\s*[а-яА-Яa-zA-Z]", body[:260]) else 1
            )
            return (is_ru, has_def, len(doc.split("]", 1)))

        full_phrase_hits.sort(key=_bio_rank)
        any_title_hits.sort(key=_bio_rank)

        q_vec = self._lore_vec.transform([query.lower()])
        scores = np.asarray((self._lore_matrix @ q_vec.T).toarray()).ravel()
        best_idx = np.argsort(scores)[::-1][: top_k * 3]
        tfidf_hits = [
            self._lore_corpus[int(i)]
            for i in best_idx
            if scores[int(i)] > 0.03
            and not re.sub(r"^\[[^\]]+\]\s*", "", self._lore_corpus[int(i)])
            .lstrip()
            .startswith("*")
            and re.search(r"[а-яА-ЯёЁ]", self._lore_corpus[int(i)])
        ]

        merged: list[str] = []
        for snippet in [*full_phrase_hits[:2], *any_title_hits[:2], *tfidf_hits]:
            if snippet not in merged:
                merged.append(snippet)
            if len(merged) >= top_k:
                break
        return merged
