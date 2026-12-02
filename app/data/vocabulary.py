import unicodedata


def normalize_term(value):
    value = unicodedata.normalize("NFKC", value).casefold().replace("’", "'").replace("‘", "'")
    return " ".join(value.split())


# Examples are keyed by lesson as well as term to preserve different senses.
EXAMPLES = {
    "present_simple": {
        "witness": "The witness knows my name.", "guard": "The guard works at night.",
        "station": "I live near the station.", "door": "The door opens at six.",
        "live": "I live on this street.", "work": "I work at the station.",
        "watch": "We watch the door.", "carry": "I carry a spare key.",
        "key": "This key opens the garage.", "near": "She lives near the shop.",
        "at night": "He works at night.", "here": "The guard works here."},
    "past_simple": {
        "call": "Did you call the office?", "arrive": "When did they arrive?",
        "leave": "Did you leave the building?", "see": "Did you see the car?",
        "find": "Where did you find the key?", "go home": "Did you go home after work?",
        "suspect": "The suspect left at midnight.", "building": "She entered the building.",
        "at midnight": "The phone rang at midnight.", "yesterday": "I saw him yesterday.",
        "first": "First I called the guard.", "then": "Then I went home."},
    "question_formation": {
        "what": "What did you hear?", "where": "Where was the witness?", "when": "When did he call?",
        "who": "Who opened the door?", "why": "Why were you there?", "how": "How did you get here?",
        "meet": "Who did you meet outside?", "him": "When did you see him?",
        "get here": "How did she get here?", "open": "Did you open the window?",
        "safe": "Where is the safe?", "leave": "When did she leave?"}
}
