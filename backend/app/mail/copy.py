from typing import Literal, NamedTuple

Locale = Literal["be", "ru", "en"]
MailKind = Literal["verify", "reset", "welcome", "change_email", "security"]


class Copy(NamedTuple):
    title: str
    body: str
    button: str
    note: str = ""


BRAND: dict[Locale, tuple[str, str]] = {
    "be": ("Беларускамоўны AI-памочнік", "Каманда Янкі"),
    "ru": ("Белорусскоязычный ИИ-помощник", "Команда Янки"),
    "en": ("Belarusian-language AI assistant", "The Yanka team"),
}

MESSAGES: dict[Locale, dict[MailKind, Copy]] = {
    "be": {
        "verify": Copy("Пацвердзіце адрас электроннай пошты",
                       "Каб завяршыць рэгістрацыю ў Янцы, пацвердзіце свой адрас.",
                       "Пацвердзіць адрас",
                       "Калі вы не рэгістраваліся ў Янцы, праігнаруйце гэты ліст."),
        "reset": Copy("Скіньце пароль",
                      "Атрымалі запыт на скід пароля. Націсніце кнопку, каб задаць новы пароль.",
                      "Задаць новы пароль",
                      "Калі вы не прасілі скінуць пароль, праігнаруйце гэты ліст."),
        "welcome": Copy("Вітаем у Янцы!",
                        "Радыя, што вы далучыліся. Задайце пытанне па-беларуску або пачніце размову на цікавую вам тэму.",
                        "Адкрыць Янку"),
        "change_email": Copy("Пацвердзіце новы адрас",
                             "Вы запыталі змену адраса электроннай пошты. Пацвердзіце новы адрас, каб завяршыць змену.",
                             "Пацвердзіць новы адрас",
                             "Калі вы не запытвалі змену, не пераходзьце па спасылцы."),
        "security": Copy("Пароль быў зменены",
                         "Пароль вашага акаўнта ў Янцы быў зменены.",
                         "Адкрыць налады бяспекі",
                         "Калі гэта зрабілі не вы, тэрмінова скіньце пароль праз старонку ўваходу."),
    },
    "ru": {
        "verify": Copy("Подтвердите адрес электронной почты",
                       "Чтобы завершить регистрацию в Янке, подтвердите свой адрес.",
                       "Подтвердить адрес",
                       "Если вы не регистрировались в Янке, проигнорируйте это письмо."),
        "reset": Copy("Сбросьте пароль", "Поступил запрос на сброс пароля. Нажмите кнопку, чтобы задать новый.",
                      "Задать новый пароль", "Если вы не запрашивали сброс пароля, проигнорируйте это письмо."),
        "welcome": Copy("Добро пожаловать в Янку!",
                        "Рады, что вы присоединились. Задайте вопрос на белорусском или начните разговор на интересную вам тему.",
                        "Открыть Янку"),
        "change_email": Copy("Подтвердите новый адрес",
                             "Вы запросили смену электронной почты. Подтвердите новый адрес, чтобы завершить изменение.",
                             "Подтвердить новый адрес", "Если вы не запрашивали смену адреса, не переходите по ссылке."),
        "security": Copy("Пароль изменён", "Пароль вашей учётной записи в Янке был изменён.",
                         "Открыть настройки безопасности",
                         "Если это сделали не вы, срочно сбросьте пароль через страницу входа."),
    },
    "en": {
        "verify": Copy("Verify your email address", "Verify your email address to finish setting up your Yanka account.",
                       "Verify email address", "If you didn’t sign up for Yanka, you can ignore this email."),
        "reset": Copy("Reset your password", "We received a request to reset your password. Use the button to set a new one.",
                      "Set a new password", "If you didn’t request a reset, you can ignore this email."),
        "welcome": Copy("Welcome to Yanka!", "Glad you’re here. Ask a question in Belarusian or start a conversation about a topic you enjoy.",
                        "Open Yanka"),
        "change_email": Copy("Verify your new email address",
                             "You requested an email address change. Verify the new address to complete it.",
                             "Verify new email address", "If you didn’t request this change, don’t follow the link."),
        "security": Copy("Your password was changed", "The password for your Yanka account was changed.",
                         "Open security settings", "If this wasn’t you, reset your password through the sign-in page right away."),
    },
}
