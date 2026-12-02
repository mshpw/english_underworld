from .content import Exercise, Module, Rule

MODULE = Module(
    "present_simple", "Present Simple: Establish the Facts",
    "Факты, привычки и распорядок дня.",
    "Перед опросом отделите то, что свидетель делает обычно, от событий одной ночи.",
    (
        Rule("Кто что делает", "Сначала назовите человека, затем действие. I — я, you — ты или вы, we — мы, they — они, he — он, she — она. The guard — конкретный охранник, a key — один ключ. Для I, you, we, they берите глагол в начальной форме. Для he, she, it или одного названного человека добавьте -s. После -ch, -sh, -ss, -x и -o обычно нужно -es. После согласной + y замените y на -ies. The witnesses означает «свидетели»: их несколько, поэтому глагол берёт форму для they.",
             "I / they + work · she + works", "The witness lives near the station.", "Свидетель живёт рядом со станцией.",
             "The guard watch the door.", "The guard watches the door. Один охранник — he, а watch заканчивается на -ch."),
        Rule("Отрицание", "Поставьте do not или does not перед действием. В разговоре их сокращают до don't и doesn't. После них глагол всегда стоит в начальной форме.",
             "I / they + don't + work · he + doesn't + work", "She doesn't work at night.", "Она не работает ночью.",
             "He doesn't lives here.", "He doesn't live here. О лице уже сообщает does."),
        Rule("Проверка факта", "Для вопроса с ответом «да» или «нет» вынесите do или does в начало. Верните основной глагол в начальную форму. Эти схемы относятся к глаголам действия.",
             "Do / Does + кто + действие?", "Does the guard work here?", "Охранник работает здесь?",
             "Does she works here?", "Does she work here? После does нужно work."),
    ),
    (("witness", "свидетель"), ("guard", "охранник"), ("station", "станция"), ("door", "дверь"),
     ("live", "жить"), ("work", "работать"), ("watch", "наблюдать за"), ("carry", "носить"),
     ("key", "ключ"), ("near", "рядом с"), ("at night", "ночью"), ("here", "здесь")),
    (
        Exercise("habit", "choice", "The witness ___ here.", ("lives",), "Одного свидетеля можно заменить на he или she.", 1, ("live", "lives", "living")),
        Exercise("watch", "blank", "The guard ___ the door. Вставьте форму watch.", ("watches",), "После -ch в этой форме добавляется -es.", 1),
        Exercise("keys", "blank", "She ___ a key. Используйте carry.", ("carries",), "Согласная перед y даёт carries.", 1),
        Exercise("plural", "builder", "Соберите утверждение о свидетелях.", ("The witnesses work here.",), "При подлежащем во множественном числе нужен work.", 1, ("here", "work", "The", "witnesses")),
        Exercise("negative", "correction", "Исправьте только глагол: He doesn't works here.", ("He doesn't work here.", "He does not work here."), "Окончание -s после doesn't лишнее.", 2),
        Exercise("check", "choice", "___ they live near the station?", ("Do",), "С they вопрос начинается с do.", 3, ("Does", "Do", "Is")),
        Exercise("shift", "translation", "«Я не работаю ночью». Используйте work и at night.", ("I don't work at night.", "I do not work at night.", "At night I do not work.", "At night I don't work."), "С I отрицание строится через do not.", 2),
        Exercise("guard", "builder", "Уточните место работы охранника.", ("Does the guard work here?",), "В начале вопроса стоит does, перед work — подлежащее.", 3, ("guard", "work", "Does", "here", "the")),
    ),
    (
        Exercise("location", "choice", "The guards ___ near the station.", ("live",), "Guards — несколько человек.", 1, ("lives", "live", "living")),
        Exercise("job", "blank", "He ___ at night. Поставьте work в нужную форму.", ("works",), "С he добавьте -s.", 1),
        Exercise("patrol", "builder", "Спросите, наблюдают ли они за дверью.", ("Do they watch the door?",), "Для they вспомогательный глагол — do.", 3, ("door", "they", "the", "watch", "Do")),
        Exercise("local", "correction", "Исправьте отрицание: She don't live here.", ("She doesn't live here.", "She does not live here."), "С she отрицание образует does not.", 2),
        Exercise("statement", "translation", "«Они не работают здесь». Используйте they, work и here.", ("They do not work here.", "They don't work here."), "С they используйте do not и начальную форму.", 2),
    ),
)

