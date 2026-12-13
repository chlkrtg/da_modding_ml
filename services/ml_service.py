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
        self._lore_vec: Any = None
        self._lore_num_weight: float = 0.05
        self._lore_matrix: Any = None
        self._balance_clf: Any = None
        self._wiki_index: dict[str, Any] | None = None
        self._lore_corpus: list[str] | None = None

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
            raw_lore = joblib.load(self._models_dir / "lore_detector.joblib")
            if isinstance(raw_lore, dict) and "detector" in raw_lore:
                self._lore_detector = raw_lore["detector"]
                self._lore_vec = raw_lore.get("vectorizer")
                self._lore_num_weight = float(raw_lore.get("num_weight", 0.05))
            else:
                self._lore_detector = raw_lore
                self._lore_vec = None
                self._lore_num_weight = 1.0
            self._balance_clf = joblib.load(self._models_dir / "balance_evaluator.joblib")
            wiki_idx_path = self._models_dir / "wiki_lore_index.joblib"
            if wiki_idx_path.exists():
                self._wiki_index = joblib.load(wiki_idx_path)
                if self._wiki_index is not None:
                    logger.info(
                        "RAG-индекс Dragon Age Wiki загружен (%d фрагментов)",
                        len(self._wiki_index.get("chunks") or []),
                    )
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
        llm_label = str(llm_fields.get("label") or "").strip().upper()
        if llm_label.startswith(("MAGE_", "WARRIOR_", "ROGUE_")):
            suggested_label = re.sub(r"[^A-Z0-9_]", "_", llm_label).strip("_")
        else:
            clean_suffix = re.sub(r"[^A-Z0-9_]", "_", eff_label.upper()).strip("_")
            if not clean_suffix or clean_suffix == "CUSTOM_ABILITY":
                clean_suffix = "NEW_ABILITY"
            suggested_label = (
                clean_suffix
                if clean_suffix.startswith(predicted_prefix)
                else f"{predicted_prefix}{clean_suffix}"
            )

        x_num = self._build_feature_vector(effective_payload)
        if self._lore_vec is not None:
            from scipy.sparse import csr_matrix, hstack

            x_lore_txt = self._lore_vec.transform([eff_query])
            x_lore_in = hstack([x_lore_txt, csr_matrix(x_num * self._lore_num_weight)]).toarray()
        else:
            x_lore_in = x_num

        raw_anomaly = float(np.asarray(self._lore_detector.decision_function(x_lore_in)).item(0))
        lore_score = float(np.clip(0.5 + raw_anomaly * 2.5, 0.05, 0.99))
        is_lore_friendly = bool(np.asarray(self._lore_detector.predict(x_lore_in)).item(0) == 1)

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
        """Определяет, описывает ли пользователь конкретную способность или её концепт."""
        cleaned = text.strip()
        if len(cleaned) < 6:
            return False
        lowered = cleaned.lower()

        if mode == "refactor":
            return True

        if mode == "lore":
            return False

        # Если пользователь просто просит помочь без описания идеи/класса/эффекта — ведём диалог
        if mode == "balance" and len(cleaned.split()) <= 6:
            concrete_hints = (
                "воин",
                "маг",
                "разбойник",
                "огонь",
                "огн",
                "лед",
                "лёд",
                "холод",
                "молн",
                "кров",
                "тень",
                "щит",
                "удар",
                "стрел",
                "бомб",
                "аур",
                "стойк",
                "леч",
                "исцел",
                "яд",
                "оглуш",
                "урон",
                "контрол",
            )
            if not any(h in lowered for h in concrete_hints):
                return False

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
        max_tokens: int = 512,
    ) -> str:
        """Выполняет запрос к Chat Completions API Ollama для 7B-модели."""
        body = json.dumps(
            {
                "model": model_name,
                "messages": messages,
                "temperature": temperature,
                "repeat_penalty": 1.12,
                "max_tokens": max_tokens,
                "options": {"num_ctx": 4096},
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            f"{llm_url}/v1/chat/completions",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=35.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            first_choice = choices.pop(0) if isinstance(choices, list) and choices else {}
            if isinstance(first_choice, dict):
                msg = first_choice.get("message") or {}
                raw_text = str(msg.get("content", "")).strip()
                raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL)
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

    @staticmethod
    def _sanitize_llm_ability_fields(
        fields: dict[str, Any],
        user_text: str,
    ) -> dict[str, Any]:
        """Очищает художественную часть tlk_template от чисел и нормализует слоты float."""
        cleaned = dict(fields)
        if len(user_text.strip()) > 140:
            cleaned.pop("tlk_template", None)

        # 1. Чистим верхний художественный абзац tlk_template от голых цифр времени/процентов
        raw_tpl = str(cleaned.get("tlk_template") or "").strip()
        # Убираем голые отрицательные числа из художественного текста
        if raw_tpl:
            parts = raw_tpl.split("\n\n", 1)
            prose = parts[0]
            prose = re.sub(
                r"\s*(?:в\s+течение|на)\s+\d+(?:[.,]\d+)?\s*(?:сек\.?|секунд[ыуа]?|sec\.?)",
                "",
                prose,
                flags=re.IGNORECASE,
            )
            prose = re.sub(
                r"\b(?:не\s+более|до)\s+\d+(?:[.,]\d+)?\s*%",
                "не более определённой доли",
                prose,
                flags=re.IGNORECASE,
            )
            prose = re.sub(r"\b\d+(?:[.,]\d+)?\s*%", "<float5x100/>%", prose, count=1)
            prose = re.sub(r"-\d+(?:[.,]\d+)?\b", "штраф", prose)
            prose = re.sub(r"\s{2,}", " ", prose).strip()
            cleaned["tlk_template"] = f"{prose}\n\n{parts[1]}" if len(parts) > 1 else prose

        # Оставляем в блоке параметров только реально ненулевые поля
        if "\n\n" in cleaned.get("tlk_template", ""):
            prose_part, tags_part = cleaned["tlk_template"].split("\n\n", 1)
            valid_lines: list[str] = []
            for ln in tags_part.splitlines():
                low = ln.lower()
                if "урон:" in low and not float(cleaned.get("damage_mult") or 0):
                    continue
                if "сила:" in low and not float(cleaned.get("hit_count") or 0):
                    continue
                if "длительность:" in low and not float(cleaned.get("duration") or 0):
                    continue
                if "интервал:" in low and not float(cleaned.get("float_4") or 0):
                    continue
                if "модификатор" in low and not float(
                    cleaned.get("modifier_pct") or cleaned.get("float_5") or 0
                ):
                    continue
                valid_lines.append(ln)
            cleaned["tlk_template"] = (
                f"{prose_part}\n\n" + "\n".join(valid_lines) if valid_lines else prose_part
            )

        # Не принимаем заглушки вроде MAGE_047 или CLASS_ABILITY_NAME
        lbl = str(cleaned.get("label") or "").strip().upper()
        if (
            re.fullmatch(r"(?:MAGE|WARRIOR|ROGUE)_[0-9_]+", lbl)
            or "CLASS_ABILITY_NAME" in lbl
            or "ПЕРЕВОД" in lbl
        ):
            cleaned.pop("label", None)

        # Если пользователь явно указал название на кириллице,
        # не даём LLM заменить его на английское
        if ":" in user_text and re.search(r"[а-яА-ЯёЁ]", user_text.split(":", 1)[0]):
            cleaned.pop("ability_name", None)

        # 3. Процентные модификаторы в DA2 хранятся в долях (20 -> 0.2, 100 -> 1.0)
        for key in ("modifier_pct", "float_5"):
            raw_v = cleaned.get(key)
            try:
                num_v = float(raw_v) if raw_v is not None and str(raw_v).strip() != "" else 0.0
                if abs(num_v) > 2.0:
                    cleaned[key] = round(num_v / 100.0, 4)
            except (TypeError, ValueError):
                pass

        return cleaned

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
            if is_ability and prototypes:
                return self._build_local_ml_ability_response(
                    description=description,
                    mode=mode,
                    prototypes=prototypes,
                    fallback_features=fallback_features,
                )
            return "", {}

        try:
            with urllib.request.urlopen(f"{llm_url}/api/tags", timeout=0.4) as ping_resp:
                if ping_resp.status != 200:
                    raise ConnectionError("LLM offline")
        except Exception:
            if is_ability and prototypes:
                return self._build_local_ml_ability_response(
                    description=description,
                    mode=mode,
                    prototypes=prototypes,
                    fallback_features=fallback_features,
                )
            return "", {}

        model_name = os.getenv("LLM_MODEL_NAME", "qwen2.5:7b").strip()
        persona_prompt = (
            "Ты — Архивариус Круга магов Киркволла, мудрый и эрудированный учёный "
            "из вселенной Dragon Age II. Отвечай строго на грамотном русском языке, "
            "без латинских вставок и опечаток вроде «ВольнаяMarca».\n"
            "Каноничная расстановка сил в Киркволле (строго соблюдай!):\n"
            "- Рыцарь-командор Мередит Станнард возглавляет Орден храмовников, "
            "она ярая противница свободы магов, выступает за жёсткий контроль над Казематами, "
            "усмирение и ужесточение запретов.\n"
            "- Первый чародей Орсино возглавляет Круг магов в Казематах и выступает в защиту "
            "магов от произвола храмовников Мередит.\n"
            "- География Тедаса: Киркволл — вольный город-государство "
            "в Вольной Марке (НЕ в Ферелдене!). "
            "Столица Ферелдена — Денерим; Орлей — империя со столицей "
            "Вал Руайо; Тевинтер — магиократия со столицей Минратоус. "
            "Драконы Тедаса (высшие драконы и Древние боги) не "
            "делятся ни на каких «драконов Тараниса» — не выдумывай несуществующих существ.\n"
            "- В Верхнем городе правит знать (наместник Думар), в Нижнем городе и Клоаке "
            "живут бедняки и беженцы, а в портовых доках "
            "лагерем стоят кунари во главе с Аришоком.\n"
            "Другие каноничные названия Тедаса: Вольная Марка, Серые Стражи, Хартия, "
            "Ферелден, Орлей, Тевинтер. Не выдумывай несуществующие фракции."
            "Киркволл — древний город-порт в Вольной Марке, "
            "основанный как крепость Тевинтера, а не ради мира магов и людей; "
            "Круг магов находится в Казематах в порту (не в Верхнем городе)"
        )

        try:
            if not is_ability:
                if mode == "lore":
                    lowered_desc = description.lower()
                    looks_like_skill_request = (
                        ":" in description
                        and any(
                            w in lowered_desc
                            for w in (
                                "урон",
                                "ман",
                                "вынослив",
                                "откат",
                                "перезаряд",
                                "сек",
                                "способност",
                                "умени",
                                "заклинан",
                                "баланс",
                                "конус",
                                "атакует",
                                "враг",
                                "damage",
                                "mana",
                                "stamina",
                                "cooldown",
                                "ability",
                                "spell",
                            )
                        )
                    ) or bool(
                        re.search(
                            r"(?:оцени\w*|разбер\w*|как\s+тебе|сдела\w*|созда\w*|придума\w*|провер\w*)\s+[\w\s,«»\"'-]{0,25}(?:способност|умени|заклинан|талант|абилк|скилл|ability|skill|spell)",
                            lowered_desc,
                        )
                    )
                    if looks_like_skill_request:
                        from domain.i18n import get_translator

                        tr = get_translator(str(fallback_features.get("lang") or "ru"))
                        return tr["chat_lore_redirect"], {}

                intent_type, extracted_entity = self._analyze_user_intent(
                    llm_url,
                    model_name,
                    description,
                    history if isinstance(history, list) else [],
                )
                search_query = extracted_entity or description
                candidates = (
                    self._search_tlk_lore(search_query, top_k=3) if intent_type == "ЛОР" else []
                )
                lore_context = ""
                if candidates:
                    joined_snippets = "\n\n".join(
                        f"Фрагмент {idx}: {snip[:750]}"
                        for idx, snip in enumerate(candidates, start=1)
                    )
                    lore_context = (
                        "\n\n[АРХИВНЫЕ ЗАПИСИ КРУГА И КОДЕКСА ТЕДАСА]\n"
                        f"{joined_snippets}\n"
                        "[КОНЕЦ АРХИВНЫХ ЗАПИСЕЙ]"
                    )

                chat_messages = [
                    {
                        "role": "system",
                        "content": (
                            f"{persona_prompt}\n"
                            "Правила ответа:\n"
                            "- Говори строго изнутри вселенной Тедаса от лица "
                            "Архивариуса Круга Киркволла "
                            "(2–3 содержательных абзаца на грамотном русском языке).\n"
                            "- Никогда не используй мета-слова вроде «игра», «игроки», «пасхалка», "
                            "«Dragon Age II», «Инквизиция» — описывай всё "
                            "как живую историю Тедаса.\n"
                            "Даже если пользователь написал «Dragon Age», "
                            "отвечай только как о мире Тедаса, никогда не произнося название игры"
                            "- Опирайся строго на факты из приведённых ниже архивных записей и не "
                            "выдумывай детали, которых там нет (например, внешность или имена).\n"
                            "- Строго ЗАПРЕЩЕНО писать реплики от второго лица собеседника "
                            "(никаких «Вы сообщаете...», «Вы спрашиваете...»).\n"
                            "- Обязательно логически завершай ответ целым предложением с точкой."
                            f"{lore_context}"
                        ),
                    },
                ]
                for turn in history[-4:]:
                    if turn.get("role") in ("user", "assistant") and turn.get("content"):
                        chat_messages.append(
                            {"role": turn["role"], "content": str(turn["content"])[:500]}
                        )
                chat_messages.append({"role": "user", "content": description})

                return (
                    self._call_ollama_chat(
                        llm_url, model_name, chat_messages, temperature=0.25, max_tokens=600
                    ),
                    {},
                )

            analog_summary = "; ".join(
                f"{p.get('name') or p.get('label')} (cost={p.get('cost')}, cd={p.get('cooldown')}с)"
                for p in prototypes[:2]
            )

            tlk_examples: list[str] = []
            for p in prototypes[:2]:
                ex_name = str(p.get("name_ru") or p.get("name") or p.get("label") or "")
                ex_tlk = str(p.get("raw_tlk_ru") or "").strip()
                if ex_tlk:
                    tlk_examples.append(f"Пример «{ex_name}»:\n{ex_tlk}")
            examples_block = (
                "\n\nЭталонные примеры строк .tlk из игры Dragon Age II:\n"
                + "\n---\n".join(tlk_examples)
                if tlk_examples
                else ""
            )

            if mode == "refactor":
                refactor_messages = [
                    {
                        "role": "system",
                        "content": (
                            f"{persona_prompt}\n"
                            "Ты — старший чародей-конструктор и редактор "
                            "локализации Dragon Age II.\n"
                            "1) Напиши 2 связных предложения одним абзацем (БЕЗ нумерации 1), 2) "
                            "и БЕЗ слова «пользователь» — говори о маге/воине и противниках) "
                            "о тактической роли и синергии способности в бою.\n"
                            "2) В самом конце ответа добавь блок ```json ... ``` с полями DA2:\n"
                            '{"ability_name": "<название на языке пользователя>", '
                            '"label": "<MAGE|WARRIOR|ROGUE>_<ПЕРЕВОД_НАЗВАНИЯ_НА_ENGLISH_CAPS>", '
                            '"cost": 0, "cooldown": 0, '
                            '"damage_mult": 0.0, "hit_count": 0.0, '
                            '"duration": 0.0, "float_4": 0.0, '
                            '"modifier_pct": 0.5, "tlk_template": "..."}\n'
                            "Правило для label: переведи название способности на английский язык "
                            "в стиле DA2 (UPPER_SNAKE_CASE, например «Основы мироздания» -> "
                            "MAGE_FOUNDATIONS_OF_CREATION). Запрещено писать CLASS_ABILITY_NAME.\n"
                            "Строгий формат поля tlk_template "
                            "(как в официальных файлах .tlk игры):\n"
                            "- Сверху: 1–2 предложения литературного описания в стиле "
                            "DA2 БЕЗ единой цифры и без тегов.\n"
                            "- Затем пустая строка (\\n\\n) и построчный список "
                            "параметров с официальными тегами движка "
                            "(только для тех полей, которые есть у способности):\n"
                            "  Урон: <damage/>\n"
                            "  Физическая сила: <force/>x\n"
                            "  Длительность: <duration/> сек.\n"
                            "  Интервал: <interval/> сек.\n"
                            "  Модификатор / доп. эффект: <float5x100/>%\n"
                            "- Заполняй числовые поля только теми значениями, "
                            "которые следуют из описания пользователя "
                            "(проценты переводи в доли, например 50% -> 0.5)."
                            "Придумывай уникальный label на английском языке строго "
                            "по названию способности пользователя, никогда не копируй примеры"
                            f"{examples_block}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Способность пользователя: {description}\n"
                            f"Похожие механики в DA2: {analog_summary or 'нет'}.\n"
                            f"Предварительно распознанные поля: "
                            f"cost={fallback_features.get('cost')}, "
                            f"cooldown={fallback_features.get('cooldown')}, "
                            f"damage_mult={fallback_features.get('damage_mult')}, "
                            f"duration={fallback_features.get('duration')}, "
                            f"float_4={fallback_features.get('float_4')}, "
                            f"modifier_pct={fallback_features.get('modifier_pct')}."
                        ),
                    },
                ]

                raw_text = self._call_ollama_chat(
                    llm_url, model_name, refactor_messages, temperature=0.25, max_tokens=600
                )
                extracted_fields: dict[str, Any] = {}
                json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
                if json_match:
                    try:
                        parsed_json = json.loads(json_match.group(1))
                        if isinstance(parsed_json, dict):
                            extracted_fields = self._sanitize_llm_ability_fields(
                                parsed_json, description
                            )
                    except json.JSONDecodeError:
                        extracted_fields = {}
                    clean_reply = re.sub(
                        r"^\s*\d+\)\s*",
                        "",
                        raw_text[: json_match.start()].strip(),
                        flags=re.MULTILINE,
                    )
                    clean_reply = re.sub(r"\n{2,}", " ", clean_reply).strip()
                    return (
                        clean_reply or "Способность разобрана и переведена в поля .gda и .xml:",
                        extracted_fields,
                    )
                return raw_text, {}

            elif mode == "balance":
                balance_messages = [
                    {
                        "role": "system",
                        "content": (
                            f"{persona_prompt}\n"
                            "Dragon Age II — это тактическая партийная фэнтези-RPG "
                            "(отряд из 4 героев "
                            "с тактической паузой и межклассовыми комбо ХРУПКОСТЬ"
                            " / ДЕЗОРИЕНТАЦИЯ / "
                            "ОШЕЛОМЛЕНИЕ). Никогда не пиши мета-слова «игра», "
                            "«механика игры», «онлайн» "
                            "или «игроки» — говори о герое, отряде и противниках.\n"
                            "Выбор префикса Label: для храмовников, воинов, мечей,"
                            " щитов, ударов и "
                            "аур подавления магии ставь WARRIOR_; для клинков, ядов"
                            " и скрытности — "
                            "ROGUE_; только для заклинаний магов — MAGE_.\n"
                            "Если пользователь просит несколько способностей"
                            " (например, 2 или 3) — "
                            "кратко опиши каждую из них в основном тексте, "
                            "а в блок ```json ... ``` "
                            "помести параметры первой (главной) способности.\n"
                            "В поле tlk_template описывай только реальное "
                            "боевое действие в бою "
                            "(удар клинком, волна красного лириума, "
                            "выжигание маны, оглушение), "
                            "1–2 сухих ёмких предложения в стиле игровых "
                            "тултипов DA2 без воды."
                            "СТРОГО ЗАПРЕЩЕНО писать в основном тексте "
                            "служебные слова «tlk_template», «Cost:», «CD:», "
                            "«float_» или «JSON» — весь технический блок "
                            "оформляй ТОЛЬКО в самом конце внутри ```json ... ```.\n"
                            "Никогда не копируй названия из списка похожих"
                            " механик (никакого «Вредительства» и "
                            "«контроля над Казематами») — придумывай "
                            "оригинальные храмовнические названия "
                            "(например, «Кара красного лириума», "
                            "«Клинок Правосудия», «Печать усмирения»).\n"
                            "Пиши от третьего лица: рамовник наносит... "
                            "Воин высвобождает волну..."
                            f"{examples_block}"
                        ),
                    },
                    *[
                        {"role": turn["role"], "content": str(turn["content"])[:500]}
                        for turn in history[-4:]
                        if turn.get("role") in ("user", "assistant") and turn.get("content")
                    ],
                    {
                        "role": "user",
                        "content": (
                            f"Концепт пользователя: {description}\n"
                            f"Близкие механики в DA2 для ориентира "
                            f"баланса: {analog_summary or 'нет'}.\n\n"
                            "Обязательно заверши ответ блоком ```json ... ``` с параметрами "
                            "(ability_name, label, cost, cooldown, damage_mult,"
                            " duration, modifier_pct, tlk_template)."
                        ),
                    },
                ]
                raw_text = self._call_ollama_chat(
                    llm_url, model_name, balance_messages, temperature=0.35, max_tokens=950
                )
                extracted_fields = {}
                json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
                if json_match:
                    try:
                        parsed_json = json.loads(json_match.group(1))
                        if isinstance(parsed_json, dict):
                            extracted_fields = self._sanitize_llm_ability_fields(
                                parsed_json, description
                            )
                    except json.JSONDecodeError:
                        extracted_fields = {}
                    clean_reply = re.sub(
                        r"^#{1,6}\s*",
                        "",
                        raw_text[: json_match.start()].strip(),
                        flags=re.MULTILINE,
                    )
                    clean_reply = re.sub(
                        r"^\s*(?:tlk_template|Cost|CD|Label|float_\d+|int_\d+)\s*:.*$",
                        "",
                        clean_reply,
                        flags=re.IGNORECASE | re.MULTILINE,
                    )
                    clean_reply = re.sub(r"\n{2,}", " ", clean_reply).strip()
                    clean_reply = clean_reply.replace("**", "").strip()
                    return (
                        clean_reply or "Концепт способности сформирован и проверен на баланс:",
                        extracted_fields,
                    )
                return raw_text, {}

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
            json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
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

        if is_ability and prototypes:
            return self._build_local_ml_ability_response(
                description=description,
                mode=mode,
                prototypes=prototypes,
                fallback_features=fallback_features,
            )

        return "", {}

    def _build_local_ml_ability_response(
        self,
        description: str,
        mode: str,
        prototypes: list[dict[str, Any]],
        fallback_features: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """Локальный ML-рефакторинг и синтез концепта на базе прототипов DA2 без LLM."""
        target_cat = int(fallback_features.get("type_category") or 0)
        same_class = [p for p in prototypes if int(p.get("type_category") or 0) == target_cat]
        top = same_class[0] if same_class else prototypes[0]

        proto_name = str(top.get("name_ru") or top.get("name") or top.get("label") or "")
        sim_pct = round(float(top.get("similarity") or 0.0) * 100.0, 1)

        raw_cost = fallback_features.get("cost")
        cost = float(raw_cost if raw_cost is not None else (top.get("cost") or 20.0))

        raw_cd = fallback_features.get("cooldown")
        cooldown = float(raw_cd if raw_cd is not None else (top.get("cooldown") or 15.0))

        dmg_mult = float(fallback_features.get("damage_mult") or 0.0)
        duration = float(fallback_features.get("duration") or 0.0)
        interval = float(fallback_features.get("float_4") or 0.0)
        mod_pct = float(fallback_features.get("modifier_pct") or 0.0)

        raw_text = description.strip()
        user_title = ""
        if ":" in raw_text:
            head, tail = raw_text.split(":", 1)
            if 2 <= len(head.strip()) <= 45:
                user_title = head.strip()
                raw_text = tail.strip()

        clean_body = (
            re.split(
                r"(?:\.\s*(?:Мана|Выносливость|Откат|Перезарядка)\b)",
                raw_text,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            .strip()
            .rstrip(".")
        )
        if dmg_mult > 0:
            clean_body = re.sub(
                r"\b\d+(?:[.,]\d+)?\s*x\b",
                "<damage/>",
                clean_body,
                count=1,
                flags=re.IGNORECASE,
            )
        if duration > 0:
            clean_body = re.sub(
                r"\b(?:на|в течение)\s+\d+(?:[.,]\d+)?\s*(?:сек\.?|секунд[ыу]?|sec\.?)\b",
                "на <duration/> сек.",
                clean_body,
                count=1,
                flags=re.IGNORECASE,
            )
        if interval > 0:
            clean_body = re.sub(
                r"\b(?:кажды[йех]|раз в)\s+\d+(?:[.,]\d+)?\s*(?:сек\.?|секунд[ыуа]?|sec\.?)\b",
                "каждые <interval/> сек.",
                clean_body,
                count=1,
                flags=re.IGNORECASE,
            )
        if mod_pct != 0:
            clean_body = re.sub(
                r"\b\d+(?:[.,]\d+)?\s*%",
                "<float5x100/>%",
                clean_body,
                count=1,
            )
        if clean_body:
            clean_body = clean_body[0].upper() + clean_body[1:]
        raw_tpl = str(fallback_features.get("tlk_template") or "").strip() or (clean_body + ".")

        fields: dict[str, Any] = {
            "ability_name": str(fallback_features.get("ability_name") or user_title),
            "cost": round(cost, 1),
            "cooldown": round(cooldown, 1),
            "damage_mult": round(dmg_mult, 2),
            "duration": round(duration, 1),
            "float_4": round(interval, 1),
            "modifier_pct": round(mod_pct, 2),
            "tlk_template": raw_tpl,
        }

        if mode == "balance":
            reply = (
                f"Локальный ML-модуль синтезировал концепт "
                f"способности на основе игрового прототипа "
                f"«{proto_name}» (сходство {sim_pct}%). Подобраны сбалансированные параметры "
                f"стоимости ({round(cost, 1)}) и перезарядки ({round(cooldown, 1)} сек.), "
                f"а также канонический шаблон описания с тегами движка DA2."
            )
        else:
            reply = (
                f"Локальный ML-анализатор сопоставил описание с механикой «{proto_name}» "
                f"(совпадение с базой DA2: {sim_pct}%), перевёл параметры в поля таблицы .gda "
                f"и подготовил шаблон строки локализации .xml."
            )
        return reply, fields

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
        """Ищет наиболее релевантные статьи в очищенном индексе Dragon Age Wiki."""
        if self._wiki_index is None:
            wiki_idx_path = self._models_dir / "wiki_lore_index.joblib"
            if wiki_idx_path.exists():
                self._wiki_index = joblib.load(wiki_idx_path)

        if not self._wiki_index:
            return []

        vectorizer = self._wiki_index.get("vectorizer")
        matrix = self._wiki_index.get("matrix")
        chunks: list[dict[str, str]] = self._wiki_index.get("chunks") or []
        if vectorizer is None or matrix is None or not chunks:
            return []

        q_clean = query.strip().lower()
        keywords = [w[: max(4, len(w) - 2)] for w in re.findall(r"[а-яА-ЯёЁa-zA-Z]{4,}", q_clean)]

        q_vec = vectorizer.transform([q_clean])
        base_scores = np.asarray((matrix @ q_vec.T).toarray()).ravel().astype(np.float64)

        # Усиливаем статьи, в заголовке которых точно встречается имя/термин из запроса
        for idx, ch in enumerate(chunks):
            if ch.get("lang", "ru") != "ru":
                base_scores[idx] *= 0.45
            title_low = str(ch.get("title") or "").lower()
            if title_low == q_clean:
                base_scores[idx] += 1.5
            elif keywords and all(kw in title_low for kw in keywords):
                base_scores[idx] += 0.85
            elif keywords and any(title_low.startswith(kw) for kw in keywords):
                base_scores[idx] += 0.55

        best_indices = np.argsort(base_scores)[::-1][: top_k * 2]
        results: list[str] = []
        for idx in best_indices:
            if base_scores[int(idx)] < 0.05:
                continue
            ch = chunks[int(idx)]
            snippet = f"[{ch['title']}] {ch['text']}"
            if snippet not in results:
                results.append(snippet)
            if len(results) >= top_k:
                break
        return results
