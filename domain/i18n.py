"""Словарь локализации интерфейса (RU / EN) для шаблонов Jinja и JS."""

from __future__ import annotations

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "site_title": "Dragon Age Modding ML Suite",
        "curtain_opening": "Открытие хроник...",
        "curtain_gear": "Оружейная Киркволла...",
        "curtain_profile": "Хроники героев...",
        "curtain_gear_s1": "Индексация каталога предметов .uti...",
        "curtain_gear_s2": "Загрузка формул скейлинга от уровня героя...",
        "curtain_gear_s3": "Расчёт пассивных бонусов и рун...",
        "curtain_prof_s1": "Чтение профилей героев и 59 характеристик...",
        "curtain_prof_s2": "Проверка изученных умений и снаряжения...",
        "curtain_prof_s3": "Сборка хроник Киркволла...",
        "menu_chat": "Чат с моделью",
        "menu_tree": "Дерево способностей",
        "menu_profile": "Профиль и Герои",
        "menu_gear": "Снаряжение и Калькулятор",
        "menu_history": "История создания",
        "menu_logout": "Выйти",
        "menu_login": "Войти в профиль",
        "menu_register": "Создать профиль",
        "footer_about": "О приложении",
        "footer_privacy": "Политика конфиденциальности и ПД",
        "splash_press_start": "Нажмите любую клавишу или кликните, чтобы продолжить",
        # Auth
        "auth_reg_title": "Регистрация профиля",
        "auth_login_title": "Вход в профиль",
        "auth_reg_sub": "Новая летопись",
        "auth_login_sub": "Авторизация героя",
        "auth_user_label": "Имя профиля",
        "auth_pass_label": "Пароль",
        "auth_user_ph": "Введите имя профиля (например, Hawke)...",
        "auth_pass_ph": "Введите пароль...",
        "auth_consent_pre": "Я принимаю",
        "auth_consent_link": "Политику конфиденциальности",
        "auth_consent_post": "и даю согласие на обработку персональных данных.",
        "auth_err_user": "Укажите имя героя (от 3 до 64 символов)",
        "auth_err_pass": "Укажите пароль (не менее 4 символов)",
        "auth_err_consent": "Необходимо согласиться с Политикой конфиденциальности и обработкой ПД",
        "auth_btn_create": "Создать",
        "auth_btn_have_acc": "Уже есть профиль",
        "auth_btn_login": "Войти",
        "auth_btn_new_acc": "Создать героя",
        "back_to_menu": "Вернуться в главное меню →",
        "to_main_menu": "В главное меню →",
        "back_to_reg": "← К регистрации профиля",
        # About page
        "about_page_title": "О приложении — Dragon Age Modding ML Suite",
        "about_heading": "О приложении",
        "about_subtitle": "Хроники Киркволла",
        "about_intro": (
            "<strong>Dragon Age Modding ML Suite</strong> — это специализированная рабочая среда для анализа игровых "
            "механик, расчёта характеристик персонажей и создания модификаций для <strong>Dragon Age II</strong>, "
            "объединяющая нативные парсеры форматов движка Eclipse / Lycium с моделями машинного обучения."
        ),
        "about_h_features": "Что здесь есть и как этим пользоваться",
        "about_t1_title": "1. Чат с Архивариусом (ML + LLM)",
        "about_t1_text": (
            "Три режима работы: <strong>Рефакторинг</strong> (перевод идеи способности в параметры <code>.gda</code> "
            "и описание <code>.xml</code>), <strong>Кодекс и Лор</strong> (RAG-поиск по 5 200+ архивным статьям Тедаса "
            "или просто общение) и <strong>Синтез и баланс</strong> (генерация улучшений <code>UPGRADE</code>)."
        ),
        "about_t2_title": "2. Древо способностей",
        "about_t2_text": (
            "Визуальный редактор веток Воина, Мага и Разбойника, включая создание собственных специализаций, "
            "настройка связей, пассивок, областей действия и экспорт готового пакета мода в "
            "<code>.gda</code> / <code>.xml</code> / <code>.zip</code> / <code>.tlk</code>."
        ),
        "about_t3_title": "3. Снаряжение и калькулятор",
        "about_t3_text": (
            "Каталог предметов из <code>.uti</code> с реальными формулами скейлинга DA2 от уровня героя, "
            "поддержкой рун и импортом снаряжения, не представленного в оригинальной кампании."
        ),
        "about_t4_title": "4. Профиль и сохранения .das",
        "about_t4_text": (
            "Прямой разбор файлов сохранений <code>.das</code>: импорт Хоука и спутников со всеми 59 характеристиками, "
            "изученными способностями и надетой экипировкой с рунами."
        ),
        "about_h_arch": "Почему и как это устроено",
        "about_arch_text": (
            "Процесс создания модификаций для игры Dragon Age II требует ручной правки десятков таблиц GDA, "
            "строковых ресурсов TLK и GFF-структур. Этот проект автоматизирует рутину: работают быстрые ML-модели "
            "(поиск прототипов способностей, оценка баланса и лорности), а за глубокий текстовый разбор отвечает "
            "7B-модель <strong>Qwen 2.5</strong> с базой знаний по вселенной."
        ),
        "about_quote": "Сделано с душой в этом безумном мире!",
        # Privacy page
        "priv_page_title": "Политика конфиденциальности и Cookies — Dragon Age Modding ML",
        "priv_heading": "Политика конфиденциальности и Cookies",
        "priv_updated": "Обновлено: 7 декабря 2026 г.",
        "priv_body_html": """
        <p class="da-info-p">
            Настоящая Политика конфиденциальности описывает, какие данные мы собираем, когда вы пользуетесь
            веб-сервисом <strong>Dragon Age Modding ML Suite</strong> (далее — «Сервис»), зачем мы их собираем,
            как используем, храним и какие права есть у пользователя в соответствии с Федеральным законом № 152-ФЗ «О персональных данных».
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">1. Какие данные мы собираем</h5>
        <ul class="da-info-list">
            <li><strong>Данные учётной записи:</strong> выбранное вами имя профиля (логин) и пароль (хранится исключительно в виде солёного криптографического хэша PBKDF2-SHA256, никогда в открытом виде).</li>
            <li><strong>Игровые и пользовательские данные:</strong> созданные вами персонажи, модификации, ветки способностей, загружаемые файлы сохранений (<code>.das</code>) и предметов (<code>.uti</code>), а также история запросов и диалогов с ML/LLM-ассистентом.</li>
            <li><strong>Технические данные:</strong> временные метки запросов в оперативном журнале работы сервера и подписанный идентификатор сессии авторизации; IP-адреса и сведения о браузере в базе данных Сервиса не сохраняются.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">2. Цели и правовые основания обработки</h5>
        <ul class="da-info-list">
            <li><strong>Согласие пользователя и предоставление функциональности Сервиса:</strong> регистрация и поддержание учётной записи, сохранение модов, героев и истории запросов, расчёт игровых характеристик и генерация ответов ML/LLM-моделями.</li>
            <li><strong>Законные интересы и безопасность:</strong> защита Сервиса и учётных записей от несанкционированного доступа, CSRF-атак, злоупотреблений и диагностика технических сбоев.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">3. У кого есть доступ к вашим данным</h5>
        <p class="da-info-p">
            Доступ к данным учётной записи ограничен администратором Сервиса в объёме, необходимом для технического
            обслуживания. Мы не продаём ваши данные и не передаём их рекламным сетям, брокерам данных или сторонним
            аналитическим платформам.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">4. Обработка запросов ML и языковой моделью</h5>
        <p class="da-info-p">
            Текстовые описания способностей и вопросы, отправляемые вами в чат или конструктор, передаются внутреннему
            микросервису машинного обучения (FastAPI) и локально развёрнутой языковой модели (Ollama) исключительно
            для формирования ответа и расчёта параметров модификации. В указанные запросы не передаются ваш пароль
            или служебные токены сессии.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">5. Cookies и аналогичные технологии</h5>
        <p class="da-info-p-tight">
            Мы используем только <strong>строго необходимые</strong> технические cookies и локальное хранилище вкладки браузера:
        </p>
        <ul class="da-info-list">
            <li><strong>Сессионная cookie (<code>session</code>, <code>HttpOnly</code>, <code>SameSite=Lax</code>):</strong> необходима для поддержания авторизации и проверки антифорджери-токена CSRF при отправке форм.</li>
            <li><strong>Хранилище вкладки (<code>sessionStorage</code>):</strong> запоминает состояние анимации вступительного меню в рамках текущей вкладки и очищается автоматически при её закрытии.</li>
            <li><strong>Аналитические и рекламные cookies:</strong> не используются. Отключить технические cookies можно в настройках браузера (Chrome, Firefox, Edge, Safari), однако без них вход в учётную запись будет недоступен.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">6. Сроки хранения данных</h5>
        <ul class="da-info-list">
            <li>Данные учётной записи, персонажи, моды и история запросов хранятся в течение всего времени использования аккаунта до момента их удаления пользователем или закрытия учётной записи.</li>
            <li>Технические журналы запросов и ошибок хранятся не более 30 дней в целях диагностики и безопасности.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">7. Безопасность</h5>
        <p class="da-info-p">
            Для защиты данных применяются солёное хэширование паролей (PBKDF2-SHA256), защита всех форм и API-запросов
            CSRF-токенами, изоляция пользовательских данных по идентификатору профиля и флаги безопасности сессионных cookies.
            Используйте уникальный надёжный пароль и не передавайте данные входа третьим лицам.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">8. Возрастные ограничения</h5>
        <p class="da-info-p">
            Сервис предназначен для совершеннолетних пользователей (18+) в соответствии с возрастной классификацией
            вселенной Dragon Age в Российской Федерации. Мы сознательно не осуществляем сбор и обработку данных несовершеннолетних лиц.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">9. Ваши права</h5>
        <ul class="da-info-list">
            <li><strong>Право на доступ и выгрузку:</strong> просматривать все сохранённые профили, героев, предметы, историю запросов и экспортировать созданные моды.</li>
            <li><strong>Право на исправление:</strong> изменять пароль, параметры персонажей, предметов и способностей в личном кабинете и редакторах.</li>
            <li><strong>Право на удаление и отзыв согласия:</strong> в любой момент удалить созданных персонажей, предметы, пользовательские модули или очистить ветки истории диалога средствами интерфейса.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">10. Правовой статус проекта</h5>
        <p class="da-info-p-tight">
            Сервис является некоммерческим образовательным и исследовательским проектом для анализа игровых механик и
            моддинга. Проект не аффилирован с компаниями BioWare и Electronic Arts; все упоминаемые названия, форматы файлов
            и элементы вселенной Dragon Age принадлежат их законным правообладателям.
        </p>
    """,
        # History
        "hist_title": "Хроники создания",
        "hist_btn_chat": "Чат с моделью",
        "hist_btn_tree": "Дерево умений",
        "hist_btn_menu": "В меню",
        "hist_sub": "Архив сгенерированных талантов и заклинаний",
        "hist_count": "Записей:",
        "hist_col_date": "Дата",
        "hist_col_label": "Системный Label",
        "hist_col_stats": "Cost / CD / Dmg",
        "hist_col_lore": "Лорность",
        "hist_col_balance": "Баланс",
        "hist_col_proto": "Топ прототип",
        "hist_empty": "История пуста. Создайте первую способность в чате.",
        "hist_empty_btn": "Открыть чат с моделью",
        # Chat (полный набор)
        "chat_title": "Архивариус Киркволла",
        "chat_ml_checking": "Локальный ML: проверка...",
        "chat_llm_checking": "LLM Архивариус: проверка...",
        "chat_ml_online": "Локальный ML: в сети",
        "chat_ml_offline": "Локальный ML: недоступен",
        "chat_llm_online_tpl": "LLM ({model}): в сети",
        "chat_llm_offline": "LLM Архивариус: оффлайн (резервный режим)",
        "chat_btn_history": "История",
        "chat_btn_menu": "В меню",
        "chat_dialog_title": "Диалог с моделью",
        "chat_mode_refactor_short": "Рефакторинг",
        "chat_mode_lore_short": "Кодекс и Лор",
        "chat_mode_balance_short": "Синтез и баланс",
        "chat_input_ph": "Опишите способность...",
        "chat_btn_send": "Отправить",
        "chat_right_title": "Кодекс и параметры",
        "chat_mode_refactor_btn": "◆ Рефакторинг в поля (float_1 / float_2 / ...)",
        "chat_mode_lore_btn": "◆ Кодекс и Лор Dragon Age II",
        "chat_mode_balance_btn": "◆ Синтез концепта и баланс",
        "chat_tags_title": "Справочник тегов DA2 (.gda / .xml)",
        "chat_tag_1": "— модификатор урона и сила",
        "chat_tag_2": "— длительность и интервал",
        "chat_tag_3": "— радиус (м) и шанс (%)",
        "chat_tag_4": "— 5-й слот (процент / число)",
        "chat_tag_5": "— слоты 6–8",
        "chat_tag_6": "— бонусы пассивок и апгрейдов",
        "chat_tag_7": "— статусы комбо",
        "chat_branch_msgs": "Сообщений в ветке:",
        "chat_btn_clear": "Очистить ветку",
        "chat_bot_name": "Архивариус Круга",
        "chat_user_name": "Хоук (Вы)",
        "chat_insp_title": "Последний разбор",
        "chat_insp_empty": "Отправьте описание способности в левом окне — здесь появятся сгенерированный <code>Label</code>, игровые поля, ближайший прототип и оценка баланса.",
        "chat_hint_refactor": "Опишите заклинание или боевой приём (например: Огненный суд: персонаж на 5 секунд призывает сферу, 35 маны, откат 18 сек)...",
        "chat_welcome_refactor": "Опишите заклинание или боевой приём свободным текстом. Я переведу его в строгие поля игры (<code>float_1</code>, <code>float_2</code>, <code>cost</code>, <code>cooldown</code> и т.п.), подберу прототипы из базы DA2 и сформирую каноническое описание для <code>.xml</code>.",
        "chat_hint_lore": "Задайте вопрос о мире Тедаса...",
        "chat_welcome_lore": "Добро пожаловать в архивы Круга Киркволла. Спрашивайте о лоре Тедаса, героях Dragon Age II или обсудите соответствие вашей идеи канону.",
        "chat_hint_balance": "Опишите параметры умения...",
        "chat_welcome_balance": "Ветка синтеза и аудита баланса. Опишите механику способности — я помогу сбалансировать стоимость, перезарядку и придумаю тематическое улучшение (<code>UPGRADE</code>).",
        "chat_proto_none": "не найден",
        "chat_lbl_name": "Название",
        "chat_unit_sec": "с",
        "chat_tlk_header": "Каноническое описание для .xml (TLK):",
        "chat_audit_analog": "Аудит ML — Аналог:",
        "chat_audit_lore": "Лорность:",
        "chat_audit_balance": "Баланс:",
        "chat_insp_analog": "Аналог:",
        "chat_insp_fields": "Поля:",
        "chat_insp_verdict": "Вердикт:",
        "chat_insp_lore_word": "лорность",
        "chat_err_ml": "Ошибка при обращении к ML-сервису.",
        "chat_err_net": "Сетевая ошибка соединения с сервером.",
    },
    "en": {
        "site_title": "Dragon Age Modding ML Suite",
        "curtain_opening": "Opening Chronicles...",
        "curtain_gear": "Kirkwall Armory...",
        "curtain_profile": "Hero Chronicles...",
        "curtain_gear_s1": "Indexing .uti item catalog...",
        "curtain_gear_s2": "Loading hero-level scaling formulas...",
        "curtain_gear_s3": "Calculating passive bonuses and runes...",
        "curtain_prof_s1": "Reading hero profiles and 59 attributes...",
        "curtain_prof_s2": "Checking learned abilities and equipment...",
        "curtain_prof_s3": "Assembling Kirkwall chronicles...",
        "menu_chat": "Model Chat",
        "menu_tree": "Ability Tree",
        "menu_profile": "Profile & Heroes",
        "menu_gear": "Equipment & Calculator",
        "menu_history": "Creation History",
        "menu_logout": "Log Out",
        "menu_login": "Sign In",
        "menu_register": "Create Profile",
        "footer_about": "About",
        "footer_privacy": "Privacy Policy & Data",
        "splash_press_start": "Press any key or click to continue",
        # Auth
        "auth_reg_title": "Create Profile",
        "auth_login_title": "Sign In",
        "auth_reg_sub": "New Chronicle",
        "auth_login_sub": "Hero Authorization",
        "auth_user_label": "Profile Name",
        "auth_pass_label": "Password",
        "auth_user_ph": "Enter profile name (e.g. Hawke)...",
        "auth_pass_ph": "Enter password...",
        "auth_consent_pre": "I accept the",
        "auth_consent_link": "Privacy Policy",
        "auth_consent_post": "and consent to personal data processing.",
        "auth_err_user": "Enter a hero name (3 to 64 characters)",
        "auth_err_pass": "Enter a password (at least 4 characters)",
        "auth_err_consent": "You must accept the Privacy Policy and data processing terms",
        "auth_btn_create": "Create",
        "auth_btn_have_acc": "Already have a profile",
        "auth_btn_login": "Sign In",
        "auth_btn_new_acc": "Create Hero",
        "back_to_menu": "Back to Main Menu →",
        "to_main_menu": "Main Menu →",
        "back_to_reg": "← Back to Registration",
        # About page
        "about_page_title": "About — Dragon Age Modding ML Suite",
        "about_heading": "About the Application",
        "about_subtitle": "Kirkwall Chronicles",
        "about_intro": (
            "<strong>Dragon Age Modding ML Suite</strong> is a specialized workspace for analyzing game mechanics, "
            "calculating character stats, and building mods for <strong>Dragon Age II</strong>, combining native "
            "Eclipse / Lycium engine binary parsers with machine learning models."
        ),
        "about_h_features": "Features & Modules",
        "about_t1_title": "1. Archivist Chat (ML + LLM)",
        "about_t1_text": (
            "Three specialized modes: <strong>Refactoring</strong> (translating ability concepts into <code>.gda</code> "
            "parameters and <code>.xml</code> descriptions), <strong>Codex & Lore</strong> (RAG search across 5,200+ "
            "Thedas lore entries), and <strong>Synthesis & Balance</strong> (generating <code>UPGRADE</code> nodes)."
        ),
        "about_t2_title": "2. Ability Tree Editor",
        "about_t2_text": (
            "Visual talent tree constructor for Warrior, Rogue, and Mage, including custom specializations, "
            "prerequisites, passives, persistent AoE zones, and export to "
            "<code>.gda</code> / <code>.xml</code> / <code>.zip</code> / <code>.tlk</code>."
        ),
        "about_t3_title": "3. Equipment & Stat Calculator",
        "about_t3_text": (
            "Item catalog parsed from <code>.uti</code> files with authentic DA2 hero-level scaling formulas, "
            "rune sockets, and custom item import."
        ),
        "about_t4_title": "4. Profile & .das Save Parser",
        "about_t4_text": (
            "Direct binary parsing of <code>.das</code> save files: importing Hawke and companions with all 59 stats, "
            "learned abilities, and equipped gear with runes."
        ),
        "about_h_arch": "Architecture & Purpose",
        "about_arch_text": (
            "Modding Dragon Age II usually requires manual editing of dozens of GDA tables, TLK string tables, "
            "and GFF structures. This suite automates the workflow using fast local ML models (prototype search, "
            "balance & lore classifiers) paired with the 7B <strong>Qwen 2.5</strong> language model grounded in a "
            "Thedas knowledge base."
        ),
        "about_quote": "Crafted with soul in this mad world!",
        # Privacy page
        "priv_page_title": "Privacy Policy & Cookies — Dragon Age Modding ML",
        "priv_heading": "Privacy Policy & Cookies",
        "priv_updated": "Updated: December 7, 2026",
        "priv_body_html": """
        <p class="da-info-p">
            This Privacy Policy describes what data we collect when you use the <strong>Dragon Age Modding ML Suite</strong>
            web service (hereinafter the “Service”), why we collect it, how we use and store it, and what rights you have.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">1. Data We Collect</h5>
        <ul class="da-info-list">
            <li><strong>Account data:</strong> your chosen profile name (login) and password (stored strictly as a salted PBKDF2-SHA256 cryptographic hash, never in plain text).</li>
            <li><strong>Gameplay & user content:</strong> created characters, mods, ability trees, uploaded save files (<code>.das</code>) and items (<code>.uti</code>), as well as ML/LLM assistant prompt history.</li>
            <li><strong>Technical data:</strong> request timestamps in server operational logs and a signed session identifier; IP addresses and browser fingerprints are not stored in the Service database.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">2. Purposes & Legal Basis</h5>
        <ul class="da-info-list">
            <li><strong>User consent & Service functionality:</strong> account registration and maintenance, saving mods, heroes and history, computing game stats, and generating ML/LLM responses.</li>
            <li><strong>Legitimate interests & security:</strong> protecting accounts and the Service against unauthorized access, CSRF attacks, abuse, and diagnosing technical issues.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">3. Data Access</h5>
        <p class="da-info-p">
            Access to account data is restricted to the Service administrator strictly for technical maintenance.
            We do not sell your data or share it with ad networks, data brokers, or third-party analytics platforms.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">4. ML & Language Model Processing</h5>
        <p class="da-info-p">
            Ability descriptions and questions sent in the chat or constructor are forwarded to the internal ML microservice
            (FastAPI) and the locally hosted language model (Ollama) solely to generate responses and compute mod parameters.
            Your password and session tokens are never included in these requests.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">5. Cookies & Local Storage</h5>
        <p class="da-info-p-tight">
            We use only <strong>strictly necessary</strong> technical cookies and browser tab storage:
        </p>
        <ul class="da-info-list">
            <li><strong>Session & language cookies (<code>session</code>, <code>da2_lang</code>):</strong> required to maintain authentication, CSRF token verification, and selected UI language (RU/EN).</li>
            <li><strong>Tab storage (<code>sessionStorage</code>):</strong> remembers intro menu animation state within the current tab and clears automatically when closed.</li>
            <li><strong>Analytics & advertising cookies:</strong> none are used.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">6. Data Retention</h5>
        <ul class="da-info-list">
            <li>Account data, characters, mods, and history are retained while the account remains active until deleted by the user.</li>
            <li>Operational error logs are kept for up to 30 days for security and diagnostics.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">7. Security</h5>
        <p class="da-info-p">
            Data protection includes salted PBKDF2-SHA256 password hashing, CSRF protection on all forms and API routes,
            per-user data isolation, and secure session cookie flags.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">8. Age Restriction</h5>
        <p class="da-info-p">
            The Service is intended for adult users (18+) in accordance with the age rating of the Dragon Age franchise.
        </p>
        <h5 class="text-gold text-uppercase da-info-h5">9. Your Rights</h5>
        <ul class="da-info-list">
            <li><strong>Access & export:</strong> view all saved profiles, heroes, items, history, and export created mods.</li>
            <li><strong>Rectification:</strong> update password, character attributes, items, and abilities in your profile and editors.</li>
            <li><strong>Deletion & withdrawal:</strong> delete characters, items, custom modules, or clear chat branches at any time via the UI.</li>
        </ul>
        <h5 class="text-gold text-uppercase da-info-h5">10. Legal Disclaimer</h5>
        <p class="da-info-p-tight">
            This Service is a non-commercial educational and research project for game mechanics analysis and modding.
            It is not affiliated with BioWare or Electronic Arts; all trademarks and game file formats belong to their respective owners.
        </p>
    """,
        # History
        "hist_title": "Creation Chronicles",
        "hist_btn_chat": "Model Chat",
        "hist_btn_tree": "Ability Tree",
        "hist_btn_menu": "Main Menu",
        "hist_sub": "Archive of Generated Talents & Spells",
        "hist_count": "Records:",
        "hist_col_date": "Date",
        "hist_col_label": "System Label",
        "hist_col_stats": "Cost / CD / Dmg",
        "hist_col_lore": "Lore Score",
        "hist_col_balance": "Balance",
        "hist_col_proto": "Top Prototype",
        "hist_empty": "History is empty. Create your first ability in the chat.",
        "hist_empty_btn": "Open Model Chat",
        # Chat (full set)
        "chat_title": "Archivist of Kirkwall",
        "chat_ml_checking": "Local ML: checking...",
        "chat_llm_checking": "Archivist LLM: checking...",
        "chat_ml_online": "Local ML: online",
        "chat_ml_offline": "Local ML: offline",
        "chat_llm_online_tpl": "LLM ({model}): online",
        "chat_llm_offline": "Archivist LLM: offline (fallback mode)",
        "chat_btn_history": "History",
        "chat_btn_menu": "Main Menu",
        "chat_dialog_title": "Model Dialogue",
        "chat_mode_refactor_short": "Refactoring",
        "chat_mode_lore_short": "Codex & Lore",
        "chat_mode_balance_short": "Synthesis & Balance",
        "chat_input_ph": "Describe an ability...",
        "chat_btn_send": "Send",
        "chat_right_title": "Codex & Parameters",
        "chat_mode_refactor_btn": "◆ Refactor to Fields (float_1 / float_2 / ...)",
        "chat_mode_lore_btn": "◆ Dragon Age II Codex & Lore",
        "chat_mode_balance_btn": "◆ Concept Synthesis & Balance",
        "chat_tags_title": "DA2 Tag Reference (.gda / .xml)",
        "chat_tag_1": "— damage & force multipliers",
        "chat_tag_2": "— duration & tick interval",
        "chat_tag_3": "— radius (m) & proc chance (%)",
        "chat_tag_4": "— 5th slot (percent / flat)",
        "chat_tag_5": "— slots 6–8",
        "chat_tag_6": "— passive & upgrade bonuses",
        "chat_tag_7": "— cross-class combos",
        "chat_branch_msgs": "Messages in branch:",
        "chat_btn_clear": "Clear Branch",
        "chat_bot_name": "Circle Archivist",
        "chat_user_name": "Hawke (You)",
        "chat_insp_title": "Last Analysis",
        "chat_insp_empty": "Send an ability description on the left — generated <code>Label</code>, game fields, closest prototype, and balance verdict will appear here.",
        "chat_hint_refactor": "Describe a spell or combat talent (e.g. Fire Judgment: summons a sphere for 5s, 35 mana, 18s cooldown)...",
        "chat_welcome_refactor": "Describe a spell or combat talent in free text. I will translate it into strict game fields (<code>float_1</code>, <code>float_2</code>, <code>cost</code>, <code>cooldown</code>, etc.), find DA2 prototypes, and draft a canonical description for <code>.xml</code>.",
        "chat_hint_lore": "Ask a question about the world of Thedas...",
        "chat_welcome_lore": "Welcome to the archives of the Kirkwall Circle. Ask about Thedas lore, Dragon Age II characters, or discuss how your mod concept fits the canon.",
        "chat_hint_balance": "Describe ability parameters...",
        "chat_welcome_balance": "Synthesis and balance audit branch. Describe your ability mechanics — I will help tune cost, cooldown, and design a thematic <code>UPGRADE</code> node.",
        "chat_proto_none": "none",
        "chat_lbl_name": "Name",
        "chat_unit_sec": "s",
        "chat_tlk_header": "Canonical Description for .xml (TLK):",
        "chat_audit_analog": "ML Audit — Analog:",
        "chat_audit_lore": "Lore:",
        "chat_audit_balance": "Balance:",
        "chat_insp_analog": "Analog:",
        "chat_insp_fields": "Fields:",
        "chat_insp_verdict": "Verdict:",
        "chat_insp_lore_word": "lore",
        "chat_err_ml": "Error contacting ML service.",
        "chat_err_net": "Network connection error.",
    },
}


def get_translator(lang: str) -> dict[str, str]:
    """Возвращает словарь переводов для выбранного языка ('ru' или 'en')."""
    return TRANSLATIONS.get(lang, TRANSLATIONS["ru"])
