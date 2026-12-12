import type { Language } from './i18n'

export type PageText = {
  navAbout: string
  navChat: string
  navLogin: string
  navRegister: string
  navLogout: string
  navProfile: string
  navHistory: string
  navSettings: string
  navHome: string
  languageLabel: string
  footerRights: string
  footerNote: string

  landingEyebrow: string
  landingTitle: string
  landingSubtitle: string
  landingStart: string
  landingAbout: string
  landingFeaturesTitle: string
  landingFeature1Title: string
  landingFeature1Text: string
  landingFeature2Title: string
  landingFeature2Text: string
  landingFeature3Title: string
  landingFeature3Text: string
  landingPreviewTitle: string
  landingPreviewQuestion: string
  landingPreviewAnswer: string
  landingStatsChats: string
  landingStatsLanguages: string
  landingStatsFree: string
  landingStatsFreeCurrency: string
  landingCtaTitle: string

  aboutEyebrow: string
  aboutTitle: string
  aboutLead: string
  aboutSources: {
    wikiOn: string
    wikiOff: string
    rulesOn: string
    rulesOff: string
    unknown: string
  }
  aboutBlocks: {
    title: string
    text: string
    alt: string
    points: string[]
  }[]
  aboutBack: string

  authLoginTitle: string
  authLoginSubtitle: string
  authRegisterTitle: string
  authRegisterSubtitle: string
  authResetTitle: string
  authResetSubtitle: string
  authEmail: string
  authPassword: string
  authConfirmPassword: string
  authName: string
  authLoginButton: string
  authRegisterButton: string
  authResetButton: string
  authGoogle: string
  authOr: string
  authForgot: string
  authNoAccount: string
  authHaveAccount: string
  authBackToLogin: string
  authPasswordHint: string
  authResetSent: string
  authFirebaseMissing: string
  authShowPassword: string
  authHidePassword: string
  authBrandQuote: string
  authBrandText: string
  authRequired: string
  authPasswordMismatch: string
  authLoading: string

  settingsSectionsLabel: string
  settingsChatTitle: string
  settingsChatSubtitle: string

  profileTitle: string
  profileSubtitle: string
  profileName: string
  profileEmail: string
  profileProvider: string
  profileProviderEmail: string
  profileProviderGoogle: string
  profileSave: string
  profileSaved: string
  profileSaving: string
  profileLogout: string
  profileDeleteAccount: string
  profileDeleteWarning: string
  profileDeleteIncomplete: string
  profileDeletePassword: string
  profileDeleteGoogle: string
  profileDeleteConfirm: string
  profileDeleting: string
  profileCancel: string
  profileAccount: string
  profileAccountDescription: string
  profileAvatarHint: string
  profileEmailVerified: string
  profileEmailNotVerified: string
  profileEmailStatus: string
  profileVerifyEmail: string
  profileSending: string
  profileChecking: string
  profileCheckVerification: string
  profileVerificationSent: string
  profileSecurity: string
  profileSecurityDescription: string
  profileChangePassword: string
  profileChangePasswordDescription: string
  profileCurrentPassword: string
  profileNewPassword: string
  profileChangePasswordButton: string
  profileResetPassword: string
  profilePasswordGoogle: string
  profilePasswordChanged: string
  profileStatsChats: string
  profileStatsMessages: string
  profileMemberSince: string
  profileLastLogin: string
  profileDangerZone: string
  profileDeleteDescription: string

  historyTitle: string
  historyEmpty: string
  historyOpen: string
  historyDelete: string
  historyMessages: Record<'one' | 'few' | 'many' | 'other', string>
  historyLoginCta: string
  historyNewChat: string
  historyConfirmDelete: string
  historyRetry: string

  notFoundTitle: string
  notFoundText: string
  notFoundCta: string

  migrationTitle: string
  migrationText: string
  migrationAccept: string
  migrationDecline: string
  migrationRunning: string

  chatNotFoundTitle: string
  chatNotFoundText: string
  chatNew: string
  chatDeleteConfirm: string

  errors: {
    invalidEmail: string
    userDisabled: string
    userNotFound: string
    wrongPassword: string
    invalidCredential: string
    emailInUse: string
    weakPassword: string
    tooManyRequests: string
    popupClosed: string
    popupBlocked: string
    operationNotAllowed: string
    network: string
    missingPassword: string
    reauthRequired: string
    generic: string
    firebaseMissing: string
  }
}

export const pageTranslations: Record<Language, PageText> = {
  be: {
    navAbout: 'Пра праект',
    navChat: 'Чат',
    navLogin: 'Увайсці',
    navRegister: 'Стварыць акаўнт',
    navLogout: 'Выйсці',
    navProfile: 'Профіль',
    navHistory: 'Гісторыя',
    navSettings: 'Налады',
    navHome: 'Галоўная',
    languageLabel: 'Мова',
    footerRights: 'Янка 2.0',
    footerNote: 'Беларускамоўны AI-\u2060памочнік для штодзённых задач.',

    landingEyebrow: 'БЕЛАРУСКАМОЎНЫ AI-\u2060ПАМОЧНІК',
    landingTitle: 'Разумны памочнік, які размаўляе па-\u2060беларуску',
    landingSubtitle: 'Задавай пытанні, вучыся, пішы тэксты і код — Янка адкажа ясна, спакойна і па сутнасці.',
    landingStart: 'Пачаць размову',
    landingAbout: 'Больш пра праект',
    landingFeaturesTitle: 'Што ўмее Янка',
    landingFeature1Title: 'Адказы па-\u2060беларуску',
    landingFeature1Text: 'Па змаўчанні размаўляе на літаратурнай беларускай мове і пераключаецца, калі папросіш.',
    landingFeature2Title: 'Тэксты і код',
    landingFeature2Text: 'Дапамагае з навучаннем, праграмаваннем, рэдагаваннем і новымі ідэямі.',
    landingFeature3Title: 'Гісторыя дыялогаў',
    landingFeature3Text: 'Захоўвай размовы ў асабістым акаўнце і вяртайся да іх у любы момант.',
    landingPreviewTitle: 'Янка AI',
    landingPreviewQuestion: 'Як працуе штучны інтэлект?',
    landingPreviewAnswer: 'Уяві, што камп’ютар вучыцца на прыкладах, як чалавек на вопыце. Ён знаходзіць заканамернасці ў даных і выкарыстоўвае іх, каб адказваць на новыя пытанні.',
    landingStatsChats: 'Тэмы для любых задач',
    landingStatsLanguages: 'Мовы інтэрфейсу',
    landingStatsFree: 'Бясплатны пачатак',
    landingStatsFreeCurrency: 'беларускіх рублёў',
    landingCtaTitle: 'Гатовы пагаварыць з Янкай?',

    aboutEyebrow: 'ПРА ПРАЕКТ',
    aboutTitle: 'Янка — гэта беларускамоўны AI-\u2060памочнік',
    aboutLead: 'Праект ствараецца, каб беларуская мова была зручнай і натуральнай у штодзённай працы з AI.',
    aboutSources: {
      wikiOn: 'Пошук у беларускай Вікіпедыі ўключаны.',
      wikiOff: 'Пошук у беларускай Вікіпедыі выключаны.',
      rulesOn: 'Лакальны даведнік па беларускай мове ўключаны.',
      rulesOff: 'Лакальны даведнік па беларускай мове выключаны.',
      unknown: 'Не ўдалося праверыць, ці ўключаны пошук у беларускай Вікіпедыі і даведнік па мове.',
    },
    aboutBlocks: [
      {
        title: 'Мова, правілы, гісторыя.',
        text: 'Янка па змаўчанні адказвае па-беларуску. Яна можа памыляцца, таму важныя факты лепш правяраць.',
        alt: 'Хлопчык у зялёным світары вітае з сяброўскім жэстам',
        points: [
          'Тлумачыць правапіс і граматыку з прыкладамі.',
          'Расказвае пра гісторыю і культуру Беларусі.',
          'Янка не шукае свежыя навіны. Правер дату і першакрыніцу.',
        ],
      },
      {
        title: 'Гісторыя размоў у акаўнце.',
        text: 'Захаваныя размовы можна адкрыць на іншай прыладзе пасля ўваходу. Гасцявыя чаты застаюцца ў гэтай укладцы. Каб перанесці іх у акаўнт, выберы патрэбныя чаты ў наладах.',
        alt: 'Дзяўчына ў кафэ трымае тэлефон у руцэ',
        points: [
          'Захоўвае гісторыю дыялогаў у акаўнце.',
          'Адкрывае размовы з любой прылады.',
          'Дапамагае знайсці патрэбную размову.',
        ],
      },
      {
        title: 'Дапамога ў вучобе, працы і кодзе.',
        text: 'Тлумачыць складаныя тэмы простымі словамі, дапамагае пісаць і рэдагаваць тэксты, разбіраецца ў кодзе і шукае ідэі.',
        alt: 'Хлопчык працуе за ноўтбукам за сталом',
        points: [
          'Падрыхтуе план вучобы і растлумачыць тэму.',
          'Адшліфуе тэкст, лісты і працоўныя запіскі.',
          'Разбярэ код, знойдзе памылку і прапануе рашэнне.',
        ],
      },
    ],
    aboutBack: 'Вярнуцца на галоўную',

    authLoginTitle: 'З вяртаннем',
    authLoginSubtitle: 'Увайдзі, каб захаваць гісторыю дыялогаў і налады.',
    authRegisterTitle: 'Ствары акаўнт',
    authRegisterSubtitle: 'Гэта бясплатна. Гісторыя і налады будуць даступныя на любой прыладзе.',
    authResetTitle: 'Аднавіць пароль',
    authResetSubtitle: 'Дашлем спасылку для змены пароля на тваю пошту.',
    authEmail: 'Электронная пошта',
    authPassword: 'Пароль',
    authConfirmPassword: 'Пацвердзі пароль',
    authName: 'Імя',
    authLoginButton: 'Увайсці',
    authRegisterButton: 'Стварыць акаўнт',
    authResetButton: 'Адправіць спасылку',
    authGoogle: 'Працягнуць праз Google',
    authOr: 'або',
    authForgot: 'Забыў пароль?',
    authNoAccount: 'Няма акаўнта?',
    authHaveAccount: 'Ужо ёсць акаўнт?',
    authBackToLogin: 'Вярнуцца да ўваходу',
    authPasswordHint: 'Не менш за 6 сімвалаў.',
    authResetSent: 'Калі акаўнт з такой поштай існуе, мы адправілі спасылку для аднаўлення пароля.',
    authFirebaseMissing: 'Firebase не наладжаны. Дадай VITE_FIREBASE_* у frontend/.env.local.',
    authShowPassword: 'Паказаць пароль',
    authHidePassword: 'Схаваць пароль',
    authBrandQuote: 'Размаўляй па-\u2060беларуску. Атрымлівай адказы, якія дапамагаюць.',
    authBrandText: 'Гісторыя дыялогаў, асабістыя налады і спакойны інтэрфейс у адным месцы.',
    authRequired: 'Каб адкрыць гэтую старонку, увайдзі ў акаўнт.',
    authPasswordMismatch: 'Паролі не супадаюць.',
    authLoading: 'Загружаем акаўнт…',

    settingsSectionsLabel: 'Раздзелы налад',
    settingsChatTitle: 'Чат і мова',
    settingsChatSubtitle: 'Мова інтэрфейсу, памер тэксту і анімацыі.',

    profileTitle: 'Профіль',
    profileSubtitle: 'Твае дадзеныя і ўліковы запіс.',
    profileName: 'Імя',
    profileEmail: 'Пошта',
    profileProvider: 'Спосаб уваходу',
    profileProviderEmail: 'Пошта і пароль',
    profileProviderGoogle: 'Google',
    profileSave: 'Захаваць імя',
    profileSaved: 'Захавана',
    profileSaving: 'Захоўваем…',
    profileLogout: 'Выйсці з акаўнта',
    profileDeleteAccount: 'Выдаліць акаўнт',
    profileDeleteWarning: 'Акаўнт і яго чаты будуць выдалены назаўсёды. Застануцца службовая адзнака з UID без перапіскі і часовыя лічыльнікі лімітаў.',
    profileDeleteIncomplete: 'Выдаленне не завершана. Частка даных ужо магла быць выдалена. Паспрабуйце яшчэ раз.',
    profileDeletePassword: 'Пароль для пацверджання',
    profileDeleteGoogle: 'Для выдалення акаўнта трэба пацвердзіць уваход праз Google.',
    profileDeleteConfirm: 'Выдаліць назаўсёды',
    profileDeleting: 'Выдаляем…',
    profileCancel: 'Адамяніць',
    profileAccount: 'Даныя акаўнта',
    profileAccountDescription: 'Імя бачна ў інтэрфейсе, пошта выкарыстоўваецца для ўваходу.',
    profileAvatarHint: 'Фота бярэцца з Google. Калі яго няма, паказваецца першая літара імя.',
    profileEmailVerified: 'Пошта пацверджана',
    profileEmailNotVerified: 'Пошта не пацверджана',
    profileEmailStatus: 'Статус пошты',
    profileVerifyEmail: 'Адправіць ліст',
    profileSending: 'Адпраўляем…',
    profileChecking: 'Правяраем…',
    profileCheckVerification: 'Праверыць',
    profileVerificationSent: 'Ліст з пацверджаннем адпраўлены. Правер пошту.',
    profileSecurity: 'Бяспека',
    profileSecurityDescription: 'Кіруй паролем, поштай і сеансамі ўваходу.',
    profileChangePassword: 'Змена пароля',
    profileChangePasswordDescription: 'Спачатку ўвядзі бягучы пароль, затым новы.',
    profileCurrentPassword: 'Бягучы пароль',
    profileNewPassword: 'Новы пароль',
    profileChangePasswordButton: 'Змяніць пароль',
    profileResetPassword: 'Адправіць спасылку для скіду',
    profilePasswordGoogle: 'Ты ўвайшоў праз Google, таму пароль кіруецца ў акаўнце Google.',
    profilePasswordChanged: 'Пароль зменены.',
    profileStatsChats: 'Дыялогі',
    profileStatsMessages: 'Паведамленні',
    profileMemberSince: 'З намі з',
    profileLastLogin: 'Апошні ўваход',
    profileDangerZone: 'Небяспечная зона',
    profileDeleteDescription: 'Профіль, налады і чаты будуць выдалены назаўсёды. Застанецца службовая адзнака з UID без перапіскі.',

    historyTitle: 'Гісторыя дыялогаў',
    historyEmpty: 'Тут пакуль няма дыялогаў.',
    historyOpen: 'Адкрыць',
    historyDelete: 'Выдаліць',
    historyMessages: { one: 'паведамленне', few: 'паведамленні', many: 'паведамленняў', other: 'паведамлення' },
    historyLoginCta: 'Увайсці',
    historyNewChat: 'Пачаць новы чат',
    historyConfirmDelete: 'Выдаліць гэты дыялог?',
    historyRetry: 'Паспрабаваць яшчэ раз',

    notFoundTitle: 'Старонка не знойдзена',
    notFoundText: 'Магчыма, адрас змяніўся або старонка была выдалена.',
    notFoundCta: 'На галоўную',

    migrationTitle: 'Перанесці лакальныя дыялогі?',
    migrationText: 'Мы знайшлі размовы, створаныя да ўваходу. Захаваць іх у тваім акаўнце?',
    migrationAccept: 'Перанесці',
    migrationDecline: 'Не зараз',
    migrationRunning: 'Пераносім…',

    chatNotFoundTitle: 'Дыялог не знойдзены',
    chatNotFoundText: 'Ён мог быць выдалены або належыць іншаму акаўнту.',
    chatNew: 'Новы чат',
    chatDeleteConfirm: 'Выдаліць гэты чат?',

    errors: {
      invalidEmail: 'Некарэктны адрас пошты.',
      userDisabled: 'Гэты акаўнт адключаны.',
      userNotFound: 'Акаўнт з такой поштай не знойдзены.',
      wrongPassword: 'Няправільны пароль.',
      invalidCredential: 'Няправільныя пошта або пароль.',
      emailInUse: 'Акаўнт з такой поштай ужо існуе.',
      weakPassword: 'Пароль занадта просты. Выкарыстай не менш за 6 сімвалаў.',
      tooManyRequests: 'Занадта шмат спроб. Паспрабуй пазней.',
      popupClosed: 'Акно ўваходу было закрыта.',
      popupBlocked: 'Браўзер заблакаваў акно ўваходу.',
      operationNotAllowed: 'Гэты спосаб уваходу не ўключаны ў Firebase.',
      network: 'Памылка сеткі. Правер злучэнне і паспрабуй зноў.',
      missingPassword: 'Увядзі пароль.',
      reauthRequired: 'Каб працягнуць, пацвердзі ўваход яшчэ раз.',
      generic: 'Не ўдалося выканаць дзеянне. Паспрабуй зноў.',
      firebaseMissing: 'Firebase не наладжаны.',
    },
  },
  ru: {
    navAbout: 'О проекте',
    navChat: 'Чат',
    navLogin: 'Войти',
    navRegister: 'Создать аккаунт',
    navLogout: 'Выйти',
    navProfile: 'Профиль',
    navHistory: 'История',
    navSettings: 'Настройки',
    navHome: 'Главная',
    languageLabel: 'Язык',
    footerRights: 'Янка 2.0',
    footerNote: 'Белорусскоязычный AI-\u2060помощник для повседневных задач.',

    landingEyebrow: 'БЕЛОРУССКОЯЗЫЧНЫЙ AI-\u2060ПОМОЩНИК',
    landingTitle: 'Умный помощник, который говорит по-\u2060белорусски',
    landingSubtitle: 'Задавай вопросы, учись, пиши тексты и код — Янка ответит ясно, спокойно и по делу.',
    landingStart: 'Начать разговор',
    landingAbout: 'Больше о проекте',
    landingFeaturesTitle: 'Что умеет Янка',
    landingFeature1Title: 'Ответы по-\u2060белорусски',
    landingFeature1Text: 'По умолчанию говорит на литературном белорусском и переключается, если попросить.',
    landingFeature2Title: 'Тексты и код',
    landingFeature2Text: 'Помогает с учёбой, программированием, редактированием и новыми идеями.',
    landingFeature3Title: 'История диалогов',
    landingFeature3Text: 'Сохраняй разговоры в личном аккаунте и возвращайся к ним в любой момент.',
    landingPreviewTitle: 'Янка AI',
    landingPreviewQuestion: 'Как работает искусственный интеллект?',
    landingPreviewAnswer: 'Представь, что компьютер учится на примерах, как человек на опыте. Он находит закономерности в данных и использует их, чтобы отвечать на новые вопросы.',
    landingStatsChats: 'Темы для любых задач',
    landingStatsLanguages: 'Языки интерфейса',
    landingStatsFree: 'Бесплатное начало',
    landingStatsFreeCurrency: 'белорусских рублей',
    landingCtaTitle: 'Готов поговорить с Янкой?',

    aboutEyebrow: 'О ПРОЕКТЕ',
    aboutTitle: 'Янка — белорусскоязычный AI-\u2060помощник',
    aboutLead: 'Проект создаётся, чтобы белорусский язык был удобным и естественным в повседневной работе с AI.',
    aboutSources: {
      wikiOn: 'Поиск в белорусской Википедии включён.',
      wikiOff: 'Поиск в белорусской Википедии выключен.',
      rulesOn: 'Локальный справочник по белорусскому языку включён.',
      rulesOff: 'Локальный справочник по белорусскому языку выключен.',
      unknown: 'Не удалось проверить, включены ли поиск в белорусской Википедии и справочник по языку.',
    },
    aboutBlocks: [
      {
        title: 'Язык, правила, история.',
        text: 'По умолчанию Янка отвечает по-белорусски. Она может ошибаться, поэтому важные факты лучше проверять.',
        alt: 'Мальчик в зелёном свитере приветствует дружеским жестом',
        points: [
          'Объясняет орфографию и грамматику с примерами.',
          'Рассказывает об истории и культуре Беларуси.',
          'Янка не ищет свежие новости. Проверь дату и первоисточник.',
        ],
      },
      {
        title: 'История разговоров в аккаунте.',
        text: 'Сохранённые разговоры можно открыть на другом устройстве после входа. Гостевые чаты остаются в этой вкладке. Чтобы перенести их в аккаунт, выбери нужные чаты в настройках.',
        alt: 'Девушка в кафе держит телефон в руке',
        points: [
          'Сохраняет историю диалогов в аккаунте.',
          'Открывает разговоры с любого устройства.',
          'Помогает найти нужный разговор.',
        ],
      },
      {
        title: 'Помощь в учёбе, работе и коде.',
        text: 'Объясняет сложные темы простыми словами, помогает писать и редактировать тексты, разбирается в коде и ищет идеи.',
        alt: 'Мальчик работает за ноутбуком за столом',
        points: [
          'Составит план учёбы и объяснит тему.',
          'Отшлифует текст, письма и рабочие заметки.',
          'Разберёт код, найдёт ошибку и предложит решение.',
        ],
      },
    ],
    aboutBack: 'Вернуться на главную',

    authLoginTitle: 'С возвращением',
    authLoginSubtitle: 'Войди, чтобы сохранить историю диалогов и настройки.',
    authRegisterTitle: 'Создай аккаунт',
    authRegisterSubtitle: 'Это бесплатно. История и настройки будут доступны на любом устройстве.',
    authResetTitle: 'Восстановить пароль',
    authResetSubtitle: 'Отправим ссылку для смены пароля на твою почту.',
    authEmail: 'Электронная почта',
    authPassword: 'Пароль',
    authConfirmPassword: 'Подтверди пароль',
    authName: 'Имя',
    authLoginButton: 'Войти',
    authRegisterButton: 'Создать аккаунт',
    authResetButton: 'Отправить ссылку',
    authGoogle: 'Продолжить через Google',
    authOr: 'или',
    authForgot: 'Забыл пароль?',
    authNoAccount: 'Нет аккаунта?',
    authHaveAccount: 'Уже есть аккаунт?',
    authBackToLogin: 'Вернуться ко входу',
    authPasswordHint: 'Не менее 6 символов.',
    authResetSent: 'Если аккаунт с такой почтой существует, мы отправили ссылку для восстановления пароля.',
    authFirebaseMissing: 'Firebase не настроен. Добавь VITE_FIREBASE_* в frontend/.env.local.',
    authShowPassword: 'Показать пароль',
    authHidePassword: 'Скрыть пароль',
    authBrandQuote: 'Говори по-\u2060белорусски. Получай ответы, которые помогают.',
    authBrandText: 'История диалогов, личные настройки и спокойный интерфейс в одном месте.',
    authRequired: 'Чтобы открыть эту страницу, войди в аккаунт.',
    authPasswordMismatch: 'Пароли не совпадают.',
    authLoading: 'Загружаем аккаунт…',

    settingsSectionsLabel: 'Разделы настроек',
    settingsChatTitle: 'Чат и язык',
    settingsChatSubtitle: 'Язык интерфейса, размер текста и анимации.',

    profileTitle: 'Профиль',
    profileSubtitle: 'Твои данные и учётная запись.',
    profileName: 'Имя',
    profileEmail: 'Почта',
    profileProvider: 'Способ входа',
    profileProviderEmail: 'Почта и пароль',
    profileProviderGoogle: 'Google',
    profileSave: 'Сохранить имя',
    profileSaved: 'Сохранено',
    profileSaving: 'Сохраняем…',
    profileLogout: 'Выйти из аккаунта',
    profileDeleteAccount: 'Удалить аккаунт',
    profileDeleteWarning: 'Аккаунт и его чаты будут удалены навсегда. Останутся служебная отметка с UID без переписки и временные счётчики лимитов.',
    profileDeleteIncomplete: 'Удаление не завершилось. Часть данных уже могла быть удалена. Попробуйте ещё раз.',
    profileDeletePassword: 'Пароль для подтверждения',
    profileDeleteGoogle: 'Для удаления аккаунта нужно подтвердить вход через Google.',
    profileDeleteConfirm: 'Удалить навсегда',
    profileDeleting: 'Удаляем…',
    profileCancel: 'Отмена',
    profileAccount: 'Данные аккаунта',
    profileAccountDescription: 'Имя видно в интерфейсе, почта используется для входа.',
    profileAvatarHint: 'Фото берётся из Google. Если его нет, показывается первая буква имени.',
    profileEmailVerified: 'Почта подтверждена',
    profileEmailNotVerified: 'Почта не подтверждена',
    profileEmailStatus: 'Статус почты',
    profileVerifyEmail: 'Отправить письмо',
    profileSending: 'Отправляем…',
    profileChecking: 'Проверяем…',
    profileCheckVerification: 'Проверить',
    profileVerificationSent: 'Письмо с подтверждением отправлено. Проверь почту.',
    profileSecurity: 'Безопасность',
    profileSecurityDescription: 'Управляй паролем, почтой и сеансами входа.',
    profileChangePassword: 'Смена пароля',
    profileChangePasswordDescription: 'Сначала введи текущий пароль, затем новый.',
    profileCurrentPassword: 'Текущий пароль',
    profileNewPassword: 'Новый пароль',
    profileChangePasswordButton: 'Изменить пароль',
    profileResetPassword: 'Отправить ссылку для сброса',
    profilePasswordGoogle: 'Ты вошёл через Google, поэтому пароль управляется в аккаунте Google.',
    profilePasswordChanged: 'Пароль изменён.',
    profileStatsChats: 'Диалоги',
    profileStatsMessages: 'Сообщения',
    profileMemberSince: 'С нами с',
    profileLastLogin: 'Последний вход',
    profileDangerZone: 'Опасная зона',
    profileDeleteDescription: 'Профиль, настройки и чаты будут удалены навсегда. Останется служебная отметка с UID без переписки.',

    historyTitle: 'История диалогов',
    historyEmpty: 'Здесь пока нет диалогов.',
    historyOpen: 'Открыть',
    historyDelete: 'Удалить',
    historyMessages: { one: 'сообщение', few: 'сообщения', many: 'сообщений', other: 'сообщения' },
    historyLoginCta: 'Войти',
    historyNewChat: 'Начать новый чат',
    historyConfirmDelete: 'Удалить этот диалог?',
    historyRetry: 'Попробовать снова',

    notFoundTitle: 'Страница не найдена',
    notFoundText: 'Возможно, адрес изменился или страница была удалена.',
    notFoundCta: 'На главную',

    migrationTitle: 'Перенести локальные диалоги?',
    migrationText: 'Мы нашли разговоры, созданные до входа. Сохранить их в твоём аккаунте?',
    migrationAccept: 'Перенести',
    migrationDecline: 'Не сейчас',
    migrationRunning: 'Переносим…',

    chatNotFoundTitle: 'Диалог не найден',
    chatNotFoundText: 'Он мог быть удалён или принадлежать другому аккаунту.',
    chatNew: 'Новый чат',
    chatDeleteConfirm: 'Удалить этот чат?',

    errors: {
      invalidEmail: 'Некорректный адрес почты.',
      userDisabled: 'Этот аккаунт отключён.',
      userNotFound: 'Аккаунт с такой почтой не найден.',
      wrongPassword: 'Неверный пароль.',
      invalidCredential: 'Неверная почта или пароль.',
      emailInUse: 'Аккаунт с такой почтой уже существует.',
      weakPassword: 'Пароль слишком простой. Используй не менее 6 символов.',
      tooManyRequests: 'Слишком много попыток. Попробуй позже.',
      popupClosed: 'Окно входа было закрыто.',
      popupBlocked: 'Браузер заблокировал окно входа.',
      operationNotAllowed: 'Этот способ входа не включён в Firebase.',
      network: 'Ошибка сети. Проверь соединение и попробуй снова.',
      missingPassword: 'Введи пароль.',
      reauthRequired: 'Чтобы продолжить, подтверди вход ещё раз.',
      generic: 'Не удалось выполнить действие. Попробуй снова.',
      firebaseMissing: 'Firebase не настроен.',
    },
  },
  en: {
    navAbout: 'About',
    navChat: 'Chat',
    navLogin: 'Sign in',
    navRegister: 'Create account',
    navLogout: 'Sign out',
    navProfile: 'Profile',
    navHistory: 'History',
    navSettings: 'Settings',
    navHome: 'Home',
    languageLabel: 'Language',
    footerRights: 'Yanka 2.0',
    footerNote: 'A Belarusian-speaking AI assistant for everyday tasks.',

    landingEyebrow: 'BELARUSIAN AI ASSISTANT',
    landingTitle: 'A smart assistant that speaks Belarusian',
    landingSubtitle: 'Ask questions, learn, write texts and code — Yanka answers clearly, calmly, and to the point.',
    landingStart: 'Start a conversation',
    landingAbout: 'More about the project',
    landingFeaturesTitle: 'What Yanka can do',
    landingFeature1Title: 'Belarusian answers',
    landingFeature1Text: 'Answers in standard Belarusian by default and switches when you ask.',
    landingFeature2Title: 'Texts and code',
    landingFeature2Text: 'Helps with learning, programming, editing, and new ideas.',
    landingFeature3Title: 'Conversation history',
    landingFeature3Text: 'Save conversations in your personal account and return to them anytime.',
    landingPreviewTitle: 'Yanka AI',
    landingPreviewQuestion: 'How does artificial intelligence work?',
    landingPreviewAnswer: 'Imagine a computer learning from examples, like a person learning from experience. It finds patterns in data and uses them to answer new questions.',
    landingStatsChats: 'Topics for any task',
    landingStatsLanguages: 'Interface languages',
    landingStatsFree: 'Free to start',
    landingStatsFreeCurrency: 'Belarusian rubles',
    landingCtaTitle: 'Ready to talk to Yanka?',

    aboutEyebrow: 'ABOUT THE PROJECT',
    aboutTitle: 'Yanka is a Belarusian-speaking AI assistant',
    aboutLead: 'The project exists to make Belarusian convenient and natural in everyday work with AI.',
    aboutSources: {
      wikiOn: 'Belarusian Wikipedia search is on.',
      wikiOff: 'Belarusian Wikipedia search is off.',
      rulesOn: 'The local Belarusian language guide is on.',
      rulesOff: 'The local Belarusian language guide is off.',
      unknown: 'We couldn’t verify whether Belarusian Wikipedia search and the language guide are enabled.',
    },
    aboutBlocks: [
      {
        title: 'Language, rules, history.',
        text: 'Yanka answers in Belarusian by default. She can make mistakes, so double-check important facts.',
        alt: 'A boy in a green sweater greets with a friendly gesture',
        points: [
          'Explains spelling and grammar with examples.',
          'Talks about the history and culture of Belarus.',
          'Yanka doesn’t search live news. Check the date and original source.',
        ],
      },
      {
        title: 'Conversation history in your account.',
        text: 'Sign in on another device to open saved conversations. Guest chats stay in this tab. Choose which chats to transfer to your account in settings.',
        alt: 'A girl in a café holding a phone',
        points: [
          'Saves conversation history in your account.',
          'Opens conversations from any device.',
          'Helps you find the conversation you need.',
        ],
      },
      {
        title: 'Help with study, work, and code.',
        text: 'Explains complex topics in plain language, helps write and edit texts, works through code, and finds ideas.',
        alt: 'A boy working on a laptop at a table',
        points: [
          'Builds a study plan and explains a topic.',
          'Polishes texts, letters, and work notes.',
          'Debugs code, finds the issue, and suggests a fix.',
        ],
      },
    ],
    aboutBack: 'Back to home',

    authLoginTitle: 'Welcome back',
    authLoginSubtitle: 'Sign in to keep your conversation history and settings.',
    authRegisterTitle: 'Create an account',
    authRegisterSubtitle: 'It is free. Your history and settings will be available on any device.',
    authResetTitle: 'Reset password',
    authResetSubtitle: 'We will send a password reset link to your email.',
    authEmail: 'Email',
    authPassword: 'Password',
    authConfirmPassword: 'Confirm password',
    authName: 'Name',
    authLoginButton: 'Sign in',
    authRegisterButton: 'Create account',
    authResetButton: 'Send link',
    authGoogle: 'Continue with Google',
    authOr: 'or',
    authForgot: 'Forgot password?',
    authNoAccount: 'No account?',
    authHaveAccount: 'Already have an account?',
    authBackToLogin: 'Back to sign in',
    authPasswordHint: 'At least 6 characters.',
    authResetSent: 'If an account with that email exists, we sent a password reset link.',
    authFirebaseMissing: 'Firebase is not configured. Add VITE_FIREBASE_* to frontend/.env.local.',
    authShowPassword: 'Show password',
    authHidePassword: 'Hide password',
    authBrandQuote: 'Speak Belarusian. Get answers that help.',
    authBrandText: 'Conversation history, personal settings, and a calm interface in one place.',
    authRequired: 'Sign in to open this page.',
    authPasswordMismatch: 'Passwords do not match.',
    authLoading: 'Loading account…',

    settingsSectionsLabel: 'Settings sections',
    settingsChatTitle: 'Chat and language',
    settingsChatSubtitle: 'Interface language, text size, and animations.',

    profileTitle: 'Profile',
    profileSubtitle: 'Your data and account.',
    profileName: 'Name',
    profileEmail: 'Email',
    profileProvider: 'Sign-in method',
    profileProviderEmail: 'Email and password',
    profileProviderGoogle: 'Google',
    profileSave: 'Save name',
    profileSaved: 'Saved',
    profileSaving: 'Saving…',
    profileLogout: 'Sign out',
    profileDeleteAccount: 'Delete account',
    profileDeleteWarning: 'Your account and its chats will be permanently deleted. A UID deletion record without chat content and temporary quota counters will remain.',
    profileDeleteIncomplete: 'Deletion did not finish. Some data may already have been deleted. Please try again.',
    profileDeletePassword: 'Password confirmation',
    profileDeleteGoogle: 'Confirm your Google sign-in to delete the account.',
    profileDeleteConfirm: 'Delete permanently',
    profileDeleting: 'Deleting…',
    profileCancel: 'Cancel',
    profileAccount: 'Account details',
    profileAccountDescription: 'Your name is shown in the interface; your email is used to sign in.',
    profileAvatarHint: 'The photo comes from Google. Without one, the first letter of your name is shown.',
    profileEmailVerified: 'Email verified',
    profileEmailNotVerified: 'Email not verified',
    profileEmailStatus: 'Email status',
    profileVerifyEmail: 'Send email',
    profileSending: 'Sending…',
    profileChecking: 'Checking…',
    profileCheckVerification: 'Check',
    profileVerificationSent: 'A verification email was sent. Check your inbox.',
    profileSecurity: 'Security',
    profileSecurityDescription: 'Manage your password, email, and sign-in sessions.',
    profileChangePassword: 'Change password',
    profileChangePasswordDescription: 'Enter your current password first, then the new one.',
    profileCurrentPassword: 'Current password',
    profileNewPassword: 'New password',
    profileChangePasswordButton: 'Change password',
    profileResetPassword: 'Send reset link',
    profilePasswordGoogle: 'You signed in with Google, so your password is managed in your Google account.',
    profilePasswordChanged: 'Password changed.',
    profileStatsChats: 'Conversations',
    profileStatsMessages: 'Messages',
    profileMemberSince: 'Member since',
    profileLastLogin: 'Last sign-in',
    profileDangerZone: 'Danger zone',
    profileDeleteDescription: 'Your profile, settings and chats will be permanently deleted. A UID deletion record without chat content will remain.',

    historyTitle: 'Conversation history',
    historyEmpty: 'No conversations yet.',
    historyOpen: 'Open',
    historyDelete: 'Delete',
    historyMessages: { one: 'message', few: 'messages', many: 'messages', other: 'messages' },
    historyLoginCta: 'Sign in',
    historyNewChat: 'Start a new chat',
    historyConfirmDelete: 'Delete this conversation?',
    historyRetry: 'Try again',

    notFoundTitle: 'Page not found',
    notFoundText: 'The address may have changed or the page was removed.',
    notFoundCta: 'Go home',

    migrationTitle: 'Transfer local conversations?',
    migrationText: 'We found conversations created before you signed in. Save them to your account?',
    migrationAccept: 'Transfer',
    migrationDecline: 'Not now',
    migrationRunning: 'Transferring…',

    chatNotFoundTitle: 'Conversation not found',
    chatNotFoundText: 'It may have been deleted or belong to another account.',
    chatNew: 'New chat',
    chatDeleteConfirm: 'Delete this conversation?',

    errors: {
      invalidEmail: 'Invalid email address.',
      userDisabled: 'This account is disabled.',
      userNotFound: 'No account found with that email.',
      wrongPassword: 'Incorrect password.',
      invalidCredential: 'Incorrect email or password.',
      emailInUse: 'An account with that email already exists.',
      weakPassword: 'The password is too weak. Use at least 6 characters.',
      tooManyRequests: 'Too many attempts. Try again later.',
      popupClosed: 'The sign-in window was closed.',
      popupBlocked: 'The browser blocked the sign-in window.',
      operationNotAllowed: 'This sign-in method is not enabled in Firebase.',
      network: 'Network error. Check your connection and try again.',
      missingPassword: 'Enter your password.',
      reauthRequired: 'Confirm your sign-in again to continue.',
      generic: 'The action could not be completed. Try again.',
      firebaseMissing: 'Firebase is not configured.',
    },
  },
}

export function getPageText(language: Language): PageText {
  return pageTranslations[language]
}
