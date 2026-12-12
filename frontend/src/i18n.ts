export type Language = 'be' | 'ru' | 'en'

type UiText = {
  settings: string; mode: string; system: string; light: string; dark: string
  language: string; languageDescription: string; accent: string; accentDescription: string
  blue: string; green: string; yellow: string; pink: string; orange: string; purple: string; red: string; black: string; graphite: string; standard: string
  customColor: string; textSize: string; textSizeDescription: string; small: string; medium: string; large: string
  animations: string; animationsDescription: string; local: string; chats: string; newChat: string
  appearanceSection: string; accentSection: string; chatSection: string; dataSection: string
  preview: string; previewUser: string; previewAssistant: string
  resetSettings: string; resetDescription: string; resetConfirmTitle: string; resetConfirmText: string; resetConfirm: string; cancel: string
  placeholder: string; disclaimer: string; user: string; assistant: string; assistantSymbol: string; brand: string
  themeDescription: string; closeMenu: string; openMenu: string; collapseSidebar: string; expandSidebar: string; deleteChat: string; closeError: string
  shiftEnter: string; send: string; chatLoading: string; copyCode: string; copied: string
  welcomeEyebrow: string; welcomeTitle: string; welcomeDescription: string
  suggestLearn: string; suggestLearnDescription: string; suggestLearnPrompt: string
  suggestCode: string; suggestCodeDescription: string; suggestCodePrompt: string
  suggestIdea: string; suggestIdeaDescription: string; suggestIdeaPrompt: string
  apiError: string; apiErrorBadRequest: string; apiErrorUnauthorized: string
  apiErrorRateLimit: string; apiErrorServer: string; apiErrorOther: string
  noStream: string; badFormat: string; streamEnded: string; emptyAnswer: string
  serverFallback: string; network: string; unknown: string
  timeoutFirstEvent: string; timeoutOverall: string; retry: string; answerReady: string; scrollToBottom: string
  stop: string; answerStopped: string; thinking: string
  errorModelUnavailable: string; errorQuotaExceeded: string; errorLlmUnavailable: string
  errorProviderAuthError: string; errorLlmTimeout: string
  errorRateLimited: string; errorDailyLimitReached: string; errorGuestIpLimit: string
  errorDailyCapacity: string; errorServicePaused: string; errorConcurrentRequest: string
  errorServiceUnavailable: string
  guestRemaining: string; guestLimitTitle: string; guestLimitText: string
  guestCreateAccount: string; guestSignIn: string
  authNetwork: string; authRateLimit: string; authFailed: string
}

export const translations: Record<Language, UiText> = {
  be: {
    settings:'Налады',mode:'Рэжым',system:'Сістэмная',light:'Светлая',dark:'Цёмная',language:'Мова',languageDescription:'Мова інтэрфейсу',accent:'Акцэнтны колер',blue:'Сіні',green:'Зялёны',yellow:'Жоўты',pink:'Ружовы',orange:'Аранжавы',purple:'Фіялетавы',black:'Чорны',customColor:'Свой колер',textSize:'Памер тэксту',small:'Малы',medium:'Сярэдні',large:'Вялікі',animations:'Анімацыя',animationsDescription:'Плыўныя пераходы і індыкатары загрузкі',local:'Налады захоўваюцца ў гэтым браўзеры.',chats:'Вашыя дыялогі',newChat:'Новы чат',placeholder:'Напішыце паведамленне Янку…',disclaimer:'Янка можа памыляцца. Правярай важную інфармацыю.',user:'Ты',assistant:'Янка',assistantSymbol:'Зорка',themeDescription:'Выберы светлы, цёмны або сістэмны рэжым',closeMenu:'Закрыць меню',openMenu:'Адкрыць меню',collapseSidebar:'Згарнуць панэль чатаў',expandSidebar:'Разгарнуць панэль чатаў',deleteChat:'Выдаліць чат',accentDescription:'Колер кнопак і акцэнтаў',textSizeDescription:'Зручны памер паведамленняў',welcomeEyebrow:'ТВОЙ AI-\u2060АСІСТЭНТ',welcomeTitle:'Чым магу дапамагчы?',welcomeDescription:'Задай пытанне, падзяліся ідэяй або пачні нешта новае.',suggestLearn:'Даведайся новае',suggestLearnDescription:'Растлумач складаную тэму',suggestLearnPrompt:'Растлумач штучны інтэлект простымі словамі.',suggestCode:'Напішы код',suggestCodeDescription:'Разбяром задачу разам',suggestCodePrompt:'Дапамажы напісаць Python-праграму.',suggestIdea:'Ствары ідэю',suggestIdeaDescription:'Знайдзі новы кірунак',suggestIdeaPrompt:'Прыдумай некалькі ідэй для новага праекта.',closeError:'Закрыць памылку',shiftEnter:'Shift + Enter — новы радок',send:'Адправіць паведамленне',stop:'Спыніць адказ',answerStopped:'Адказ спынены',chatLoading:'Загружаем чат…',copyCode:'Капіяваць код',copied:'Скапіявана',apiError:'Памылка API ({status}): {detail}',apiErrorBadRequest:'Некарэктны запыт. Правер тэкст і паспрабуй яшчэ раз.',apiErrorUnauthorized:'Патрабуецца ўваход у сістэму. Увайдзі і паспрабуй яшчэ раз.',apiErrorRateLimit:'Занадта шмат запытаў. Пачакай трохі і паспрабуй яшчэ раз.',apiErrorServer:'Сервер не змог апрацаваць запыт. Паспрабуй пазней.',apiErrorOther:'Не ўдалося атрымаць адказ. Паспрабуй яшчэ раз.',noStream:'Не ўдалося атрымаць адказ. Паспрабуй яшчэ раз.',badFormat:'Не ўдалося прачытаць адказ. Паспрабуй яшчэ раз.',streamEnded:'Сувязь перарвалася. Адказ можа быць няпоўным. Паспрабуй яшчэ раз.',emptyAnswer:'Мадэль вярнула пусты адказ.',serverFallback:'Сервер не змог завяршыць адказ.',network:'Не ўдалося злучыцца з серверам.',unknown:'Невядомая памылка',timeoutFirstEvent:'Сервер доўга не пачынаў адказ. Паспрабуй яшчэ раз.',timeoutOverall:'Адказ ідзе занадта доўга. Паспрабуй яшчэ раз.',retry:'Паспрабаваць яшчэ раз',answerReady:'Адказ гатовы',scrollToBottom:'Уніз',
    brand: 'Янка',
    thinking: 'Янка думае',
    errorModelUnavailable: 'Мадэль недаступная. Паспрабуй яшчэ раз.',
    errorQuotaExceeded: 'Ліміт запытаў часова вычарпаны. Паспрабуй праз хвіліну.',
    errorLlmUnavailable: 'Не ўдалося атрымаць адказ. Паспрабуй яшчэ раз.',
    errorProviderAuthError: 'Сэрвіс часова недаступны. Паспрабуй пазней.',
    errorLlmTimeout: 'Адказ фармуецца даўжэй звычайнага. Паспрабуй яшчэ раз.',
    errorRateLimited: 'Занадта шмат запытаў. Паспрабуй праз хвіліну.',
    errorDailyLimitReached: 'Дзённы ліміт паведамленняў вычарпаны. Вяртайся заўтра.',
    errorGuestIpLimit: 'Ліміт для гасцей з гэтай сеткі на сёння вычарпаны. Увайдзі ў акаўнт або паспрабуй заўтра.',
    errorDailyCapacity: 'Сёння Янка ўжо адказала на шмат запытаў. Паспрабуй пазней.',
    errorServicePaused: 'Янка часова на паўзе. Паспрабуй пазней.',
    errorConcurrentRequest: 'Дачакайся адказу на папярэдняе паведамленне.',
    errorServiceUnavailable: 'Сэрвіс часова недаступны. Паспрабуй пазней.',
    guestRemaining: 'Засталося паведамленняў: {count}',
    guestLimitTitle: 'Зарэгіструйся, каб працягнуць',
    guestLimitText: 'Ты выкарыстаў {limit} гасцявых паведамленняў.',
    guestCreateAccount: 'Стварыць акаўнт',
    guestSignIn: 'Увайсці',
    authNetwork: 'Няма злучэння з сеткай',
    authRateLimit: 'Занадта шмат спробаў, паспрабуй пазней',
    authFailed: 'Не ўдалося ўвайсці. Увайдзі ў акаўнт або паспрабуй пазней.',
    red: 'Чырвоны', graphite: 'Графіт', standard: 'стандартны',
    appearanceSection: 'Аформленне', accentSection: 'Акцэнт', chatSection: 'Чат', dataSection: 'Дадзеныя',
    preview: 'Прадпрагляд', previewUser: 'Прывітанне! Як справы?', previewAssistant: 'Добры дзень! Чым магу дапамагчы?',
    resetSettings: 'Скінуць налады', resetDescription: 'Вярнуць стандартныя тэму, акцэнт, мову, памер тэксту і анімацыі.',
    resetConfirmTitle: 'Скінуць усе налады?', resetConfirmText: 'Тэма, акцэнт, мова, памер тэксту і анімацыі вернуцца да стандартных значэнняў.',
    resetConfirm: 'Скінуць', cancel: 'Адмяніць',
  },
  ru: {
    settings:'Настройки',mode:'Режим',system:'Системная',light:'Светлая',dark:'Тёмная',language:'Язык',languageDescription:'Язык интерфейса',accent:'Акцентный цвет',blue:'Синий',green:'Зелёный',yellow:'Жёлтый',pink:'Розовый',orange:'Оранжевый',purple:'Фиолетовый',black:'Чёрный',customColor:'Свой цвет',textSize:'Размер текста',small:'Маленький',medium:'Средний',large:'Большой',animations:'Анимация',animationsDescription:'Плавные переходы и индикаторы загрузки',local:'Настройки сохраняются в этом браузере.',chats:'Ваши диалоги',newChat:'Новый чат',placeholder:'Напиши сообщение Янке…',disclaimer:'Янка может ошибаться. Проверяй важную информацию.',user:'Ты',assistant:'Янка',assistantSymbol:'Зорка',themeDescription:'Выбери светлый, тёмный или системный режим',closeMenu:'Закрыть меню',accentDescription:'Цвет кнопок и акцентов',textSizeDescription:'Удобный размер сообщений',welcomeEyebrow:'ТВОЙ AI-\u2060АССИСТЕНТ',welcomeTitle:'Чем могу помочь?',welcomeDescription:'Задай вопрос, поделись идеей или начни что-то новое.',suggestLearn:'Узнай новое',suggestLearnDescription:'Объясню сложную тему',suggestLearnPrompt:'Объясни искусственный интеллект простыми словами.',suggestCode:'Напиши код',suggestCodeDescription:'Разберём задачу вместе',suggestCodePrompt:'Помоги написать программу на Python.',suggestIdea:'Создай идею',suggestIdeaDescription:'Найди новое направление',suggestIdeaPrompt:'Придумай несколько идей для нового проекта.',closeError:'Закрыть ошибку',shiftEnter:'Shift + Enter — новая строка',send:'Отправить сообщение',stop:'Остановить ответ',answerStopped:'Ответ остановлен',chatLoading:'Загружаем чат…',copyCode:'Копировать код',copied:'Скопировано',apiError:'Ошибка API ({status}): {detail}',apiErrorBadRequest:'Некорректный запрос. Проверь текст и попробуй ещё раз.',apiErrorUnauthorized:'Требуется вход в систему. Войди и попробуй ещё раз.',apiErrorRateLimit:'Слишком много запросов. Подожди немного и попробуй ещё раз.',apiErrorServer:'Сервер не смог обработать запрос. Попробуй позже.',apiErrorOther:'Не удалось получить ответ. Попробуй ещё раз.',noStream:'Не удалось получить ответ. Попробуй ещё раз.',badFormat:'Не удалось прочитать ответ. Попробуй ещё раз.',streamEnded:'Связь прервалась. Ответ может быть неполным. Попробуй ещё раз.',emptyAnswer:'Модель вернула пустой ответ.',serverFallback:'Сервер не смог завершить ответ.',network:'Не удалось подключиться к серверу.',unknown:'Неизвестная ошибка',timeoutFirstEvent:'Сервер долго не начинал ответ. Попробуй ещё раз.',timeoutOverall:'Ответ идёт слишком долго. Попробуй ещё раз.',retry:'Повторить',answerReady:'Ответ готов',scrollToBottom:'Вниз',
    openMenu: 'Открыть меню', collapseSidebar: 'Свернуть панель чатов', expandSidebar: 'Развернуть панель чатов', deleteChat: 'Удалить чат',     brand: 'Янка',
    thinking: 'Янка думает',
    errorModelUnavailable: 'Модель недоступна. Попробуй ещё раз.',
    errorQuotaExceeded: 'Лимит запросов временно исчерпан. Попробуй через минуту.',
    errorLlmUnavailable: 'Не удалось получить ответ. Попробуй ещё раз.',
    errorProviderAuthError: 'Сервис временно недоступен. Попробуй позже.',
    errorLlmTimeout: 'Ответ формируется дольше обычного. Попробуй ещё раз.',
    errorRateLimited: 'Слишком много запросов. Попробуй через минуту.',
    errorDailyLimitReached: 'Дневной лимит сообщений исчерпан. Возвращайся завтра.',
    errorGuestIpLimit: 'Лимит для гостей из этой сети на сегодня исчерпан. Войди в аккаунт или попробуй завтра.',
    errorDailyCapacity: 'Сегодня Янка уже ответила на много запросов. Попробуй позже.',
    errorServicePaused: 'Янка временно на паузе. Попробуй позже.',
    errorConcurrentRequest: 'Дождись ответа на предыдущее сообщение.',
    errorServiceUnavailable: 'Сервис временно недоступен. Попробуй позже.',
    guestRemaining: 'Осталось сообщений: {count}',
    guestLimitTitle: 'Зарегистрируйся, чтобы продолжить',
    guestLimitText: 'Ты использовал {limit} гостевых сообщений.',
    guestCreateAccount: 'Создать аккаунт',
    guestSignIn: 'Войти',
    authNetwork: 'Нет соединения с сетью',
    authRateLimit: 'Слишком много попыток, попробуй позже',
    authFailed: 'Не удалось войти. Войди в аккаунт или попробуй позже.',
    red: 'Красный', graphite: 'Графит', standard: 'стандартный',
    appearanceSection: 'Оформление', accentSection: 'Акцент', chatSection: 'Чат', dataSection: 'Данные',
    preview: 'Предпросмотр', previewUser: 'Привет! Как дела?', previewAssistant: 'Добрый день! Чем могу помочь?',
    resetSettings: 'Сбросить настройки', resetDescription: 'Вернуть стандартные тему, акцент, язык, размер текста и анимации.',
    resetConfirmTitle: 'Сбросить все настройки?', resetConfirmText: 'Тема, акцент, язык, размер текста и анимации вернутся к стандартным значениям.',
    resetConfirm: 'Сбросить', cancel: 'Отмена',
  },
  en: {
    settings:'Settings',mode:'Mode',system:'System',light:'Light',dark:'Dark',language:'Language',languageDescription:'Interface language',accent:'Accent color',blue:'Blue',green:'Green',yellow:'Yellow',pink:'Pink',orange:'Orange',purple:'Purple',black:'Black',customColor:'Custom color',textSize:'Text size',small:'Small',medium:'Medium',large:'Large',animations:'Animations',animationsDescription:'Smooth transitions and loading indicators',local:'Settings are saved in this browser.',chats:'Your chats',newChat:'New chat',placeholder:'Message Yanka…',disclaimer:'Yanka can make mistakes. Check important information.',user:'You',assistant:'Yanka',assistantSymbol:'Zorka',themeDescription:'Choose light, dark, or system mode',closeMenu:'Close menu',accentDescription:'Button and accent color',textSizeDescription:'Choose a comfortable message size',welcomeEyebrow:'YOUR AI ASSISTANT',welcomeTitle:'How can I help?',welcomeDescription:'Ask a question, share an idea, or start something new.',suggestLearn:'Learn something',suggestLearnDescription:'Explain a complex topic',suggestLearnPrompt:'Explain artificial intelligence in simple terms.',suggestCode:'Write code',suggestCodeDescription:'Let’s solve it together',suggestCodePrompt:'Help me write a Python program.',suggestIdea:'Create an idea',suggestIdeaDescription:'Find a new direction',suggestIdeaPrompt:'Come up with a few ideas for a new project.',closeError:'Close error',shiftEnter:'Shift + Enter — new line',send:'Send message',stop:'Stop response',answerStopped:'Response stopped',chatLoading:'Loading chat…',copyCode:'Copy code',copied:'Copied',apiError:'API error ({status}): {detail}',apiErrorBadRequest:'Invalid request. Check the message and try again.',apiErrorUnauthorized:'Sign-in is required. Sign in and try again.',apiErrorRateLimit:'Too many requests. Wait a moment and try again.',apiErrorServer:'The server could not process the request. Try again later.',apiErrorOther:'Could not get a response. Try again.',noStream:'Couldn’t load the answer. Try again.',badFormat:'Couldn’t read the answer. Try again.',streamEnded:'Connection lost. The answer may be incomplete. Try again.',emptyAnswer:'The model returned an empty response.',serverFallback:'The server could not complete the response.',network:'Could not connect to the server.',unknown:'Unknown error',timeoutFirstEvent:'The server took too long to start responding. Try again.',timeoutOverall:'The response is taking too long. Try again.',retry:'Try again',answerReady:'Answer ready',scrollToBottom:'Scroll to bottom',
    openMenu: 'Open menu', collapseSidebar: 'Collapse chat panel', expandSidebar: 'Expand chat panel', deleteChat: 'Delete chat',     brand: 'Yanka',
    thinking: 'Yanka is thinking',
    errorModelUnavailable: 'The model is unavailable. Try again.',
    errorQuotaExceeded: 'The request limit is temporarily reached. Try again in a minute.',
    errorLlmUnavailable: 'Could not get a response. Try again.',
    errorProviderAuthError: 'The service is temporarily unavailable. Try again later.',
    errorLlmTimeout: 'The response is taking longer than usual. Try again.',
    errorRateLimited: 'Too many requests. Try again in a minute.',
    errorDailyLimitReached: 'Your daily message limit is reached. Come back tomorrow.',
    errorGuestIpLimit: 'The guest limit for this network is reached for today. Sign in or try again tomorrow.',
    errorDailyCapacity: 'Yanka has reached today’s request capacity. Try again later.',
    errorServicePaused: 'Yanka is temporarily paused. Try again later.',
    errorConcurrentRequest: 'Wait for the previous message to finish.',
    errorServiceUnavailable: 'The service is temporarily unavailable. Try again later.',
    guestRemaining: 'Messages left: {count}',
    guestLimitTitle: 'Sign up to keep chatting',
    guestLimitText: 'You have used all {limit} guest messages.',
    guestCreateAccount: 'Create account',
    guestSignIn: 'Sign in',
    authNetwork: 'No network connection',
    authRateLimit: 'Too many attempts, try again later',
    authFailed: 'Could not sign in. Sign in to your account or try again later.',
    red: 'Red', graphite: 'Graphite', standard: 'standard',
    appearanceSection: 'Appearance', accentSection: 'Accent', chatSection: 'Chat', dataSection: 'Data',
    preview: 'Preview', previewUser: 'Hi! How are you?', previewAssistant: 'Hello! How can I help?',
    resetSettings: 'Reset settings', resetDescription: 'Restore the standard theme, accent, language, text size, and animations.',
    resetConfirmTitle: 'Reset all settings?', resetConfirmText: 'Theme, accent, language, text size, and animations will return to their defaults.',
    resetConfirm: 'Reset', cancel: 'Cancel',
  },
}

export function getUiText(language: Language): UiText { return translations[language] }

export const storageText = {
  be: {
    device: 'На гэтай прыладзе', account: 'Чаты ў акаўнце',
    signIn: 'Гісторыя акаўнта · Увайсці', manage: 'Перанос і ачыстка чатаў',
    savingChats: 'Захоўваем чаты…', failedChats: 'Ёсць незахаваныя чаты',
    loadingChats: 'Загружаем чаты…', chatError: 'Не ўдалося загрузіць чаты',
    loading: 'Загружаем налады акаўнта…', saving: 'Захоўваем налады ў акаўнце…',
    saved: 'Налады захаваны ў акаўнце.',
    readError: 'Не ўдалося загрузіць налады акаўнта. Змены яшчэ не адпраўлены.',
    writeError: 'Не ўдалося захаваць налады ў акаўнце.',
    localError: 'Браўзер не захаваў налады. Пасля абнаўлення старонкі змены могуць знікнуць.',
  },
  ru: {
    device: 'На этом устройстве', account: 'Чаты в аккаунте',
    signIn: 'История аккаунта · Войти', manage: 'Перенос и очистка чатов',
    savingChats: 'Сохраняем чаты…', failedChats: 'Есть несохранённые чаты',
    loadingChats: 'Загружаем чаты…', chatError: 'Не удалось загрузить чаты',
    loading: 'Загружаем настройки аккаунта…', saving: 'Сохраняем настройки в аккаунте…',
    saved: 'Настройки сохранены в аккаунте.',
    readError: 'Не удалось загрузить настройки аккаунта. Изменения ещё не отправлены.',
    writeError: 'Не удалось сохранить настройки в аккаунте.',
    localError: 'Браузер не сохранил настройки. При обновлении страницы изменения могут пропасть.',
  },
  en: {
    device: 'On this device', account: 'Account chats',
    signIn: 'Sign in for account history', manage: 'Transfer or clear chats',
    savingChats: 'Saving chats…', failedChats: 'Some chats are unsaved',
    loadingChats: 'Loading chats…', chatError: 'Couldn’t load chats',
    loading: 'Loading account settings…', saving: 'Saving settings to your account…',
    saved: 'Settings saved to your account.',
    readError: 'Couldn’t load account settings. Your changes haven’t been sent yet.',
    writeError: 'Couldn’t save settings to your account.',
    localError: 'Your browser couldn’t save settings. Changes may be lost on reload.',
  },
} as const
