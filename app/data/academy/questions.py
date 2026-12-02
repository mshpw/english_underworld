from .content import Exercise, Module, Rule

MODULE = Module(
    "question_formation", "Question Formation: Ask the Right Questions",
    "Общие и специальные вопросы в настоящем и прошедшем времени.",
    "Выберите вопрос под пробел в показаниях — место встречи, время звонка, личность или мотив.",
    (
        Rule("Проверить версию", "Если достаточно «да» или «нет», начните с do или does для привычки и с did для прошлого события. После подлежащего используйте начальную форму действия.",
             "Do / Does / Did + кто + действие?", "Did the witness call?", "Свидетель звонил?",
             "Does he lives here?", "Does he live here? После does окончание -s исчезает."),
        Rule("Уточнить деталь", "Поставьте вопросительное слово перед общим вопросом. What спрашивает о предмете, Where — о месте, When — о времени, Why — о причине, How — о способе. Если who означает «кого» или «кому», в вопросе остаётся другой участник действия. Вместо who в этом случае возможна более формальная форма whom.",
             "Вопросительное слово + do / does / did + кто + действие?", "Where did you see him?", "Где вы его видели?",
             "When you did call?", "When did you call? Между when и подлежащим ставится did."),
        Rule("Узнать, кто действовал", "Если неизвестен сам участник действия, Who занимает место подлежащего. Оставьте глагол в нужном времени: works для обычного действия, called для прошедшего. Сравните Who did you call? («Кому вы позвонили?»).",
             "Who + глагол в нужном времени?", "Who saw the suspect?", "Кто видел подозреваемого?",
             "Who did saw the guard?", "Who saw the guard? В нейтральном вопросе к подлежащему достаточно saw."),
    ),
    (("what", "что"), ("where", "где / куда"), ("when", "когда"), ("who", "кто / кого"),
     ("why", "почему"), ("how", "как"), ("meet", "встречать"), ("him", "его"),
     ("get here", "добираться сюда"), ("open", "открывать"), ("safe", "сейф"), ("leave", "уходить")),
    (
        Exercise("place", "choice", "___ does the suspect live? Ответ: Near the station.", ("Where",), "Ответ называет место.", 2, ("How", "Where", "When")),
        Exercise("time", "blank", "___ did he call? Ответ: At midnight.", ("When",), "Вопрос о времени начинается с when.", 2),
        Exercise("object", "builder", "Спросите, что она нашла.", ("What did she find?",), "What заменяет предмет после find.", 2, ("she", "find", "What", "did")),
        Exercise("reason", "blank", "___ did they leave? Ответ начинается с Because («потому что»).", ("Why",), "Причину выясняют с помощью why.", 2),
        Exercise("method", "choice", "___ did you get here? Ответ: By bus («на автобусе»).", ("How",), "How позволяет уточнить способ.", 2, ("What", "Who", "How")),
        Exercise("order", "correction", "Исправьте порядок слов: Where he does work?", ("Where does he work?",), "Does ставится между where и подлежащим.", 2),
        Exercise("subject", "builder", "Спросите, кто открыл сейф.", ("Who opened the safe?",), "Who обозначает неизвестного участника, opened сохраняет прошедшую форму.", 3, ("safe", "opened", "Who", "the")),
        Exercise("person", "translation", "«Кого вы встретили?» Используйте who или whom, you и meet.", ("Who did you meet?", "Whom did you meet?"), "Вы выполняли действие, поэтому после who нужно did you meet.", 2),
    ),
    (
        Exercise("verify", "choice", "___ the guard work here every day?", ("Does",), "Повторяющееся действие одного охранника проверяют с does.", 1, ("Do", "Does", "Did he")),
        Exercise("alibi", "blank", "___ did you meet him? Ответ: At the station.", ("Where",), "At the station обозначает место встречи.", 2),
        Exercise("moment", "builder", "Узнайте время ухода подозреваемого.", ("When did the suspect leave?",), "Вопрос о времени прошлого события начинается с when did.", 2, ("suspect", "leave", "When", "the", "did")),
        Exercise("caller", "correction", "Исправьте нейтральный вопрос «Кто позвонил вчера?»: Who did called yesterday?", ("Who called yesterday?",), "Who занимает место подлежащего, прошедшее время выражает called.", 3),
        Exercise("recipient", "translation", "«Кому она позвонила?» Используйте who или whom, she и call.", ("Who did she call?", "Whom did she call?"), "Здесь who обозначает адресата, подлежащее — she.", 2),
    ),
)

