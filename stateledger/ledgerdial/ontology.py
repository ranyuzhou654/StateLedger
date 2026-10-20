"""Slots, value pools and question templates for LedgerDial.

Each value has a short keyword (see keyword()) that every rendered mention must contain,
which keeps verification and answer matching programmatic.
"""

SLOTS = {
    "residence.city": {
        "fact": "lives in {v}",
        "values": ["Seattle", "Austin", "Denver", "Boston", "Chicago", "Portland", "Atlanta", "San Diego"],
        "current_q": "Which city does the user currently live in?",
        "past_q": "Which city did the user live in before their most recent move?",
        "as_of_q": "Which city did the user live in on {date}?",
        "premise_q": "Since the user lives in {stale}, can you suggest a weekend activity for them nearby?",
    },
    "commute.mode": {
        "fact": "commutes to work by {v}",
        "values": ["bike", "bus", "car", "subway", "walking"],
        "current_q": "How does the user get to work these days?",
        "past_q": "How did the user get to work before they changed it?",
    },
    "diet": {
        "fact": "follows a {v} diet",
        "values": ["vegetarian", "vegan", "pescatarian", "keto", "gluten-free"],
        "current_q": "What diet does the user currently follow?",
        "past_q": "What diet did the user follow before they changed it?",
        "premise_q": "Since the user is {stale}, can you suggest a dinner recipe for them?",
    },
    "job.employer": {
        "fact": "works at {v}",
        "values": ["Northwind Labs", "Bluepeak Health", "Orbital Freight", "Lumen Analytics", "Cedar & Pine Studio"],
        "current_q": "Which company does the user currently work for?",
        "past_q": "Which company did the user work for before their current job?",
        "as_of_q": "Which company was the user working for on {date}?",
    },
    "hobby": {
        "fact": "is really into {v}",
        "values": ["rock climbing", "pottery", "trail running", "chess", "salsa dancing"],
        "current_q": "What hobby is the user currently into?",
        "past_q": "What hobby was the user into before switching?",
    },
    "meeting.weekly_sync": {
        "fact": "has their weekly team sync on {v}",
        "values": ["Monday at 10am", "Tuesday at 2pm", "Wednesday at 9am", "Thursday at 3pm", "Friday at 11am"],
        "current_q": "When is the user's weekly team sync now scheduled?",
        "past_q": "When was the user's weekly team sync scheduled before the latest change?",
        "as_of_q": "When was the user's weekly team sync scheduled as of {date}?",
        "premise_q": "Since the user's weekly sync is on {stale}, can you help them plan the rest of that day?",
    },
    "pet": {
        "fact": "has {v}",
        "values": ["a cat named Miso", "a dog named Pepper", "a rabbit named Clover", "two goldfish"],
        "exists_q": "Does the user have a pet? If so, which one?",
        "ever_q": "Has the user ever had a pet at any point? If so, which one?",
    },
    "allergy": {
        "fact": "has {v}",
        "values": ["a peanut allergy", "a shellfish allergy", "a penicillin allergy"],
        "exists_q": "Does the user have any allergy? If so, which one?",
        "ever_q": "Has the user ever had an allergy at any point? If so, which one?",
    },
}

THIRD_PARTIES = ["their roommate Sam", "their sister Lena", "their coworker Raj"]

FILLER_TOPICS = [
    "how to write a polite follow-up email", "tips for a long flight", "how compound interest works",
    "ideas for a board game night", "how to keep houseplants alive", "a good structure for a short talk",
    "how to fix a squeaky door", "the difference between baking soda and baking powder",
    "how to organize a small closet", "what to pack for a rainy hike",
]

USER_NAMES = ["Alex Rivera", "Jordan Kim", "Taylor Brooks", "Morgan Patel", "Casey Nguyen", "Riley Chen",
              "Jamie Ortiz", "Avery Walsh", "Quinn Foster", "Drew Okafor"]


def fact(slot: str, value: str) -> str:
    """Third-person fact used in renderer instructions, e.g. 'lives in Austin'."""
    return SLOTS[slot]["fact"].format(v=value)


def keyword(slot: str, value: str) -> str:
    """Short string that any faithful mention of the value must contain (case-insensitive)."""
    if slot == "pet":
        return value.split()[-1]  # the pet's name, or "goldfish"
    if slot == "allergy":
        return value.split()[1]  # "peanut", "shellfish", ...
    if slot == "meeting.weekly_sync":
        return value.split()[0]  # the weekday
    if slot == "commute.mode":
        return {"walking": "walk"}.get(value, value)
    return value
