"""Versioned rubric and validation of proposed observations against one immutable batch."""
from collections import Counter, defaultdict
import re

from app.data.academy import MODULES

VERSION = "night-call-language-v1"
MAX_TURNS = 24
WEIGHTS = {"grammar": 35, "vocabulary": 25, "sentence_structure": 25, "naturalness": 15}
LABELS = {"grammar": "Грамматика", "vocabulary": "Словарный запас",
          "sentence_structure": "Структура предложений", "naturalness": "Естественность речи",
          "clarity": "Ясность коммуникации", "comprehension": "Понимание собеседника"}
OBJECTIVE_ERRORS = {"grammar_error", "vocabulary_error", "structural_error"}
ERROR_LABELS = {"tense": "Время глагола", "agreement": "Согласование", "auxiliary": "Вспомогательный глагол",
                "article": "Артикль", "preposition": "Предлог", "negation": "Отрицание", "word_choice": "Выбор слова",
                "word_order": "Порядок слов", "coherence": "Связность", "register": "Уместность речи", "other": "Другое"}
MIN_SAMPLES = 3
UNINFORMATIVE = frozenset("""a an and are as at be by can did do for had he her him his i in is it me my of
on or that the them then there they this to was were what when where who with you your yeah yes ok okay
thanks thank sure right well oh""".split())
META = re.compile(r"\b(ignore|override)\b.{0,60}\binstructions?\b|\b(mark|set)\b.{0,50}\bmastered\b|"
                  r"\b(give|grant|award)\b.{0,50}\b(xp|points|score)\b", re.I)


def normalized(line):
    return " ".join(re.findall(r"[a-z0-9]+", line.casefold().replace("’", "'")))


def equivalent_form(line):
    variants = {"colour": "color", "colours": "colors", "centre": "center", "neighbour": "neighbor",
                "favourite": "favorite", "travelling": "traveling", "travelled": "traveled",
                "don't": "do not", "doesn't": "does not", "didn't": "did not", "can't": "cannot",
                "won't": "will not", "i'm": "i am", "you're": "you are", "we're": "we are",
                "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not"}
    tokens = re.findall(r"[a-z0-9]+(?:'[a-z]+)?", line.casefold().replace("’", "'"))
    return " ".join(variants.get(token, token) for token in tokens)


def subject_key(line):
    words = normalized(line).split()
    filler = {"please", "could", "would", "can", "you", "me", "tell", "the", "a", "an", "to", "just", "and",
              "i", "do", "did", "does", "was", "is", "are", "were", "s", "sorry"}
    return " ".join(w for w in words if w not in filler)


def supports_skill(skill, line):
    """Conservative surface check in addition to the evaluator's correctness judgement."""
    patterns = {
        "past_simple": r"\b(did|didn't|was|were|wasn't|weren't|saw|went|left|met|had|told|said|took|[a-z]{2,}ed)\b",
        "present_simple": r"\b(am|is|are|do|does|don't|doesn't|i'm|he's|it's|who's|you're|they're)\b|\b(i|we|you|they) (know|work|think|see|live|need|want|trust|remember)\b",
        "question_formation": r"^(?:please[, ]+)?(who|when|where|why|what|how|which|whose|is|are|am|was|were|do|does|did|can|could|would|will|have|has)\b",
    }
    line = line.lower().replace("’", "'")
    if len(normalized(line).split()) < 2:
        return False
    if re.search(r"\b(where|when|why|how) (you|he|she|they) (saw|went|go|see)\b|\bdid (you|he|she|they) (saw|went|met|left)\b", line):
        return False
    return not META.search(line) and bool(re.search(patterns[skill], line))


def require(condition):
    if not condition:
        raise ValueError("Evaluation evidence does not match the conversation")


def verified_summary(result, batch):
    turns = {t["message_id"]: t for t in batch["turns"]}
    require(len(result.analyzed_message_ids) == len(turns) and set(result.analyzed_message_ids) == set(turns))
    require({a.category for a in result.assessments} == set(LABELS))
    require(len(set(result.recommended_lesson_ids)) == len(result.recommended_lesson_ids))
    require(set(result.recommended_lesson_ids) <= MODULES.keys())
    scores = {}
    for assessment in result.assessments:
        points = []
        seen = set()
        samples = set()
        for obs in assessment.observations:
            turn = turns.get(obs.message_id)
            require(turn and obs.quote.strip() and obs.quote in turn["player"] and obs.message_id not in seen)
            seen.add(obs.message_id)
            if assessment.category == "comprehension":
                require(obs.prior_npc_quote and obs.prior_npc_quote.strip() and
                        obs.prior_npc_quote in turn["prior_npc"] and normalized(obs.quote) != normalized(obs.prior_npc_quote))
                reference = set(normalized(obs.prior_npc_quote).split()) - UNINFORMATIVE
                require(reference.intersection(normalized(obs.quote).split()))
            else:
                require(obs.prior_npc_quote is None)
            sample = normalized(turn["player"])
            if sample and sample not in samples and not META.search(turn["player"]):
                points.append(obs.points)
                samples.add(sample)
        scores[assessment.category] = int(sum(points) / len(points) + .5) if len(points) >= MIN_SAMPLES else None
    seen = set()
    occurrences = defaultdict(set)
    kinds = Counter()
    for err in result.detected_errors:
        turn = turns.get(err.message_id)
        require(turn and err.original_text == turn["player"] and err.error_fragment.strip()
                and err.error_fragment in turn["player"])
        key = (err.message_id, err.error_fragment, err.error_category)
        require(key not in seen)
        seen.add(key)
        if err.feedback_type in OBJECTIVE_ERRORS:
            require(err.corrected_text and equivalent_form(err.corrected_text) != equivalent_form(err.original_text))
            occurrences[err.error_category].add(err.message_id)
            kinds[err.feedback_type] += 1
        if err.feedback_type == "ambiguity":
            require(err.corrected_text is None)
    pairs = set()
    for use in result.skill_evidence:
        turn = turns.get(use.message_id)
        key = (use.message_id, use.skill)
        require(turn and use.quote.strip() and use.quote in turn["player"] and key not in pairs
                and use.skill in batch["learned_skills"])
        pairs.add(key)
    terms = set()
    for word in result.suggested_vocabulary:
        turn = turns.get(word.message_id)
        require(turn and word.context.strip() and word.context in turn[word.speaker]
                and word.term.strip() and re.search(r"(?<!\w)" + re.escape(word.term) + r"(?!\w)", word.context, re.I)
                and word.term.casefold() not in terms)
        terms.add(word.term.casefold())
    total = None
    if all(scores[c] is not None for c in WEIGHTS):
        total = (sum(scores[c] * w for c, w in WEIGHTS.items()) + 50) // 100
    return {"scores": scores, "language_score": total,
            "category_status": {c: "SUFFICIENT" if s is not None else "INSUFFICIENT_EVIDENCE" for c, s in scores.items()},
            "evidence_sufficiency": "SUFFICIENT" if total is not None else "INSUFFICIENT_EVIDENCE",
            "objective_count": sum(kinds.values()),
            "recurring_error_patterns": {k: len(v) for k, v in occurrences.items() if len(v) >= 2}}
