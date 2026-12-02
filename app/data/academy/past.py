from .content import Exercise, Module, Rule

MODULE = Module(
    "past_simple", "Past Simple: Reconstruct the Events",
    "События прошлой ночи и их последовательность.",
    "Составьте хронологию показаний: кто пришёл, что увидел и когда ушёл.",
    (
        Rule("Завершённое событие", "Для завершённого действия в прошлом добавьте к правильному глаголу -ed. Если есть конечная e, достаточно -d. Форма одинакова для всех лиц. Сначала укажите участника, затем действие. First означает «сначала», then — «затем».",
             "Кто + глагол с -ed + детали", "First she called. Then he arrived.", "Сначала она позвонила. Затем он прибыл.",
             "Yesterday he call.", "Yesterday he called. Время события требует прошедшей формы."),
        Rule("Неправильные глаголы", "У некоторых глаголов особая прошедшая форма. Запоминайте парами: leave — left, see — saw, go — went, find — found. Выбирайте эту форму для утверждения.",
             "Кто + left / saw / went / found + детали", "The suspect left the building at midnight.", "Подозреваемый покинул здание в полночь.",
             "She goed home.", "She went home. Прошедшая форма go — went."),
        Rule("Отрицания и вопросы", "В отрицании поставьте did not (didn't) перед начальной формой. Для вопроса переместите did перед подлежащим. Did уже передаёт прошедшее время.",
             "Кто + didn't + leave · Did + кто + leave?", "Did you see the witness?", "Вы видели свидетеля?",
             "Did she left?", "Did she leave? После did нужна начальная форма."),
    ),
    (("call", "звонить"), ("arrive", "прибыть"), ("leave", "покидать"), ("see", "видеть"),
     ("find", "находить"), ("go home", "идти домой"), ("suspect", "подозреваемый"), ("building", "здание"),
     ("at midnight", "в полночь"), ("yesterday", "вчера"), ("first", "сначала"), ("then", "затем")),
    (
        Exercise("phone", "blank", "Yesterday the guard ___ the witness. Используйте call.", ("called",), "Call — правильный глагол, добавьте -ed.", 1),
        Exercise("arrival", "choice", "Then she ___ at the station.", ("arrived",), "К arrive добавляется только -d.", 1, ("arrive", "arrived", "arriven")),
        Exercise("exit", "blank", "The suspect ___ the building yesterday. Используйте leave.", ("left",), "У leave особая прошедшая форма left.", 2),
        Exercise("sequence", "builder", "Соберите второе событие после звонка. Начните с Then.", ("Then the guard went home.",), "Then связывает второе событие с первым, went описывает прошлое.", 2, ("home", "guard", "Then", "went", "the")),
        Exercise("sighting", "correction", "Исправьте форму: I didn't saw the suspect.", ("I didn't see the suspect.", "I did not see the suspect."), "После didn't используйте see.", 3),
        Exercise("interview", "builder", "Проверьте, уходил ли свидетель.", ("Did the witness leave?",), "Did ставится перед подлежащим.", 3, ("leave", "witness", "Did", "the")),
        Exercise("discovery", "choice", "Yesterday I ___ a key.", ("found",), "Прошедшая форма find — found.", 2, ("find", "finded", "found")),
        Exercise("no-call", "translation", "«Она не звонила вчера». Используйте call и yesterday.", ("She didn't call yesterday.", "She did not call yesterday.", "Yesterday she didn't call.", "Yesterday she did not call."), "В отрицании прошедшее время выражено через did.", 3),
    ),
    (
        Exercise("later", "blank", "First he called. Then he ___ home. Используйте go.", ("went",), "Второе событие тоже завершилось в прошлом.", 2),
        Exercise("testimony", "choice", "Yesterday the witness ___ the guard.", ("saw",), "В утвердительной фразе нужна прошедшая форма see.", 2, ("see", "saw", "seen")),
        Exercise("inspect", "builder", "Спросите, нашла ли она ключ.", ("Did she find the key?",), "После did и подлежащего идёт find.", 3, ("key", "find", "Did", "the", "she")),
        Exercise("time", "correction", "Исправьте форму: The guard arrive yesterday.", ("The guard arrived yesterday.",), "Arrive — правильный глагол с конечной e.", 1),
        Exercise("no-exit", "translation", "«Он не ушёл в полночь». Используйте he, leave и at midnight.", ("He didn't leave at midnight.", "He did not leave at midnight.", "At midnight he didn't leave.", "At midnight he did not leave."), "Didn't соединяется с leave.", 3),
    ),
)

