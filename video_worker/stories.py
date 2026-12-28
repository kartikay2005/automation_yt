"""Original, drawable microstories for the starter topic queue."""

from copy import deepcopy


STORIES = {
    "An office worker hides their phone to focus, then forgets where they hid it": {
        "title": "Bob Interrogates a Plant", "character_name": "Bob", "scenes": [
            {"beat": "hook", "setting": "office", "action": "point", "expression": "worried", "prop": "phone",
             "visual_event": "phone_buzz", "caption": "A phone with no chill",
             "narration": "Bob's phone buzzed every ten seconds. He needed focus, so he gave it a time-out."},
            {"beat": "change", "setting": "office", "action": "plan", "expression": "determined", "prop": "cup",
             "visual_event": "phone_hide", "caption": "Phone jail",
             "narration": "He covered it with a coffee cup and whispered, no distractions. For once, the office was quiet."},
            {"beat": "problem", "setting": "office", "action": "point", "expression": "worried", "prop": "plant",
             "visual_event": "search_plant", "caption": "Suspect number one",
             "narration": "Then he needed his phone. He questioned the plant first. The plant refused to talk."},
            {"beat": "attempt", "setting": "office", "action": "point", "expression": "tired", "prop": "note",
             "visual_event": "drawer_search", "caption": "The cup is moving",
             "narration": "He searched an empty drawer. Meanwhile, the cup shuffled across the desk, buzzing like an angry bee."},
            {"beat": "payoff", "setting": "office", "action": "point", "expression": "surprised", "prop": "cup",
             "visual_event": "cup_reveal", "caption": "Even my coffee has a phone?",
             "narration": "Bob lifted the cup. Even my coffee has a phone? It was his. He put the cup on his head. Finally, a hiding place he couldn't lose."},
        ],
    },
    "A student packs everything for school except the backpack": {
        "title": "Perfect Packing", "character_name": "Lena", "scenes": [
            {"beat": "hook", "setting": "bedroom", "action": "plan", "expression": "determined", "prop": "book",
             "visual_event": "books_ready", "caption": "Everything is ready",
             "narration": "Lena stacked every schoolbook neatly beside her backpack."},
            {"beat": "attempt", "setting": "bedroom", "action": "point", "expression": "happy", "prop": "backpack",
             "visual_event": "bag_packed", "caption": "A flawless plan",
             "narration": "She packed the books, zipped the bag, and admired her perfect preparation."},
            {"beat": "problem", "setting": "street", "action": "rush", "expression": "happy", "prop": "backpack",
             "visual_event": "bag_left", "caption": "One small problem",
             "narration": "Then she rushed out the door, leaving the whole backpack behind."},
            {"beat": "change", "setting": "classroom", "action": "think", "expression": "surprised", "prop": "none",
             "visual_event": "empty_hands", "caption": "Where is the bag?",
             "narration": "At school, Lena reached for her backpack and grabbed nothing but air."},
            {"beat": "payoff", "setting": "bedroom", "action": "sit", "expression": "worried", "prop": "backpack",
             "visual_event": "bag_waiting", "caption": "The bag was ready",
             "narration": "Back home, her backpack sat ready by the door. It had prepared for school better than she had."},
        ],
    },
    "Someone sticks a reminder note on the door, then forgets what the note means": {
        "title": "Don't Forget... What?", "character_name": "Ava", "scenes": [
            {"beat": "hook", "setting": "bedroom", "action": "plan", "expression": "determined", "prop": "note",
             "visual_event": "note_write", "caption": "Don't forget IT",
             "narration": "Ava wrote a giant reminder note: Don't forget it!"},
            {"beat": "attempt", "setting": "bedroom", "action": "point", "expression": "happy", "prop": "note",
             "visual_event": "note_stick", "caption": "Impossible to miss",
             "narration": "She stuck it on the front door, certain tomorrow would be easy."},
            {"beat": "problem", "setting": "bedroom", "action": "think", "expression": "curious", "prop": "note",
             "visual_event": "note_read", "caption": "What is IT?",
             "narration": "The next morning, she saw the note. But what exactly was it?"},
            {"beat": "change", "setting": "bedroom", "action": "rush", "expression": "worried", "prop": "phone",
             "visual_event": "search_items", "caption": "Phone? Shoes? Book?",
             "narration": "She checked her phone, shoes, and book, getting more confused by the second."},
            {"beat": "payoff", "setting": "bedroom", "action": "plan", "expression": "happy", "prop": "note",
             "visual_event": "note_rewrite", "caption": "A better reminder",
             "narration": "Then she wrote a new note: Next time, write down what IT actually means."},
        ],
    },
}


def built_in_story(topic):
    story = STORIES.get(topic)
    return deepcopy(story) if story else None
