"""Fixed assessment item pools.

Assessments draw from these pools with a seeded, difficulty-stratified selection so that every
checkpoint (day 1 → day 90) uses comparable tasks and identical rubrics. Items are static (not AI
generated) to keep scores comparable over time. Level: 1 = common, 2 = intermediate, 3 = upper-intermediate.
"""

# ---------------------------------------------------------------- speaking (slot -> comparable variants)
SPEAKING_SLOTS = {
    "introduce": [
        "Introduce yourself: who you are, where you live, and what you enjoy doing.",
        "Introduce yourself to a new team you have just joined.",
        "Introduce yourself as if you were meeting a neighbour for the first time.",
        "Introduce yourself at the start of a job interview.",
    ],
    "routine": [
        "Explain your typical daily routine on a working day.",
        "Describe what you usually do on weekends.",
        "Describe your morning routine and how it affects your day.",
        "Explain how you organise a typical work week.",
    ],
    "job": [
        "Talk about your job as a software engineer: what you work on and what you like about it.",
        "Explain what your team builds and who uses it.",
        "Describe the most interesting part of your job and the most difficult part.",
        "Explain how you became a software engineer.",
    ],
    "problem": [
        "Describe a problem you recently solved, at work or in daily life. How did you solve it?",
        "Describe a bug that was hard to find. How did you finally find it?",
        "Talk about a time something went wrong and what you learned from it.",
        "Describe a difficult decision you had to make recently.",
    ],
    "future": [
        "Talk about your goals for the next few years.",
        "Where do you see yourself in five years, and what are you doing to get there?",
        "Describe a skill you want to learn and why.",
        "Talk about a place you want to visit in the future and why.",
    ],
}
SPEAKING_FULL = ["introduce", "routine", "job", "problem", "future"]
SPEAKING_SHORT = ["job", "problem"]

PROFESSIONAL_SLOTS = {
    "teammate_problem": [
        "A teammate asks why the login API is returning errors since this morning. Explain the technical problem: what is happening, the likely cause, and what you are doing about it.",
        "Explain to a teammate why the nightly build is failing and what they should do in the meantime.",
        "Explain to a teammate why a database query became slow after the last release.",
        "Explain to a new teammate a tricky part of the codebase that often causes bugs.",
    ],
    "standup": [
        "Give your daily stand-up update: what you did yesterday, what you will do today, and any blockers.",
        "Give a stand-up update where you are blocked by another team and need help.",
        "Give a stand-up update after a production incident you helped fix yesterday.",
        "Give a stand-up update where your task is taking longer than estimated.",
    ],
    "manager_solution": [
        "Explain to your (non-technical) manager a solution you are proposing for a slow feature, including the trade-offs and the time it will take.",
        "Explain to your manager why the team should spend a sprint on refactoring instead of new features.",
        "Explain to your manager why a deadline needs to move, and propose a plan.",
        "Explain to your manager a technical decision your team made and why it was the right one.",
    ],
}
PROFESSIONAL_FULL = ["teammate_problem", "standup", "manager_solution"]
PROFESSIONAL_SHORT = ["standup"]

# ---------------------------------------------------------------- pronunciation reading passages
READING_PASSAGES = [
    "Last Thursday, our team released a new version of the application. Everything looked fine at first, "
    "but a few hours later, customers started reporting that their payments were failing. We quickly "
    "gathered in a video call, checked the logs, and discovered that a third-party service had changed its "
    "response format. We rolled back the release, fixed the problem, and thoroughly tested it before "
    "deploying again the next morning.",
    "Every morning, I start my day with a cup of strong coffee and a quick look at my calendar. I usually "
    "have three or four meetings, so I try to finish my most difficult work before lunch. In the afternoon, "
    "I review my colleagues' code, answer questions, and plan the next week's tasks. I've learned that "
    "clear communication saves more time than writing code quickly.",
    "Three months ago, I decided to improve my English. I realised that I often understood everything in "
    "meetings, but I hesitated whenever I had to explain my own ideas. So I started practising every day, "
    "recording myself, and listening carefully to the way experienced speakers structure their thoughts. "
    "The results surprised me: I now feel much more comfortable expressing my opinions.",
]
SPONTANEOUS_PRONUNCIATION = [
    "Describe the room you are sitting in right now.",
    "Describe your favourite food and how it is prepared.",
    "Describe the city or town where you grew up.",
    "Describe what you did yesterday evening.",
]

# ---------------------------------------------------------------- vocabulary
# meaning-MCQ: word, correct meaning, 3 distractors, level
VOCAB_MEANING = [
    ("eventually", "in the end, after a long time", ["immediately", "every time", "by accident"], 1),
    ("appreciate", "to be thankful for something", ["to complain about", "to forget", "to compare"], 1),
    ("convenient", "easy and suitable for your needs", ["expensive", "dangerous", "old-fashioned"], 1),
    ("reliable", "can be trusted to work well", ["very fast", "easy to break", "difficult to use"], 1),
    ("hesitate", "to pause before doing or saying something", ["to hurry", "to refuse loudly", "to repeat"], 1),
    ("available", "free to be used or contacted", ["very busy", "already finished", "not allowed"], 1),
    ("necessary", "needed; must be done", ["optional", "impossible", "funny"], 1),
    ("opportunity", "a chance to do something good", ["a mistake", "a problem", "a rule"], 1),
    ("approximately", "close to but not exactly", ["exactly", "never", "much more than"], 1),
    ("delay", "to make something happen later", ["to cancel completely", "to speed up", "to repeat"], 1),
    ("straightforward", "simple and easy to understand", ["confusing", "very long", "rude"], 2),
    ("clarify", "to make something clearer", ["to hide", "to shorten", "to delete"], 2),
    ("concern", "a worry about something", ["a celebration", "a decision", "a reward"], 2),
    ("feasible", "possible and practical to do", ["impossible", "illegal", "expensive"], 2),
    ("overwhelmed", "having too much to deal with", ["very relaxed", "bored", "well-prepared"], 2),
    ("prioritise", "to decide what is most important", ["to delay everything", "to ignore", "to count"], 2),
    ("thorough", "careful and complete", ["quick and careless", "very small", "unfinished"], 2),
    ("acknowledge", "to accept or admit that something is true", ["to deny", "to forget", "to argue"], 2),
    ("compromise", "an agreement where both sides give up something", ["a total victory", "a fight", "a refusal"], 2),
    ("redundant", "not needed because it repeats something", ["very important", "brand new", "broken"], 3),
    ("ambiguous", "having more than one possible meaning", ["perfectly clear", "very short", "repeated"], 3),
    ("mitigate", "to make something bad less serious", ["to make worse", "to celebrate", "to report"], 3),
    ("comprehensive", "including everything that is needed", ["partial", "too simple", "temporary"], 3),
    ("pragmatic", "dealing with things in a practical way", ["idealistic", "lazy", "emotional"], 3),
]
# recall: show meaning (+ first letter) → type word
VOCAB_RECALL = [
    ("to say sorry", "apologise", ["apologize"], 1),
    ("a meeting at a fixed time with a doctor or other person", "appointment", [], 1),
    ("a short pause or break from work", "break", [], 1),
    ("to say you are going to do something in the future, for sure", "promise", [], 1),
    ("the money you pay to use a service every month", "subscription", ["fee"], 2),
    ("to come to a decision after thinking", "decide", ["conclude"], 1),
    ("the time by which something must be finished", "deadline", [], 1),
    ("a plan of what happens at what time", "schedule", ["timetable"], 1),
    ("to tell someone about a possible danger or problem", "warn", ["alert"], 2),
    ("an answer to a problem", "solution", [], 1),
    ("to make something better", "improve", ["enhance"], 1),
    ("to say what you think will happen in the future", "predict", ["forecast"], 2),
    ("information about how well someone did, to help them improve", "feedback", [], 2),
    ("a temporary way of avoiding a problem", "workaround", [], 2),
    ("to give a job or task to someone", "assign", ["delegate"], 2),
    ("a guess of the amount, time or cost", "estimate", [], 2),
]
# usage: write a sentence using the word (AI-judged 0-2)
VOCAB_USAGE = [
    ("definitely", 1), ("suggest", 1), ("although", 2), ("responsible", 1), ("avoid", 1),
    ("efficient", 2), ("consider", 2), ("whereas", 3), ("assume", 2), ("depend on", 1),
]
# context: choose best word for blank
VOCAB_CONTEXT = [
    ("Could you ___ what you mean by 'soon'? Is it today or next week?", "clarify", ["clarity", "classify", "declare"], 2),
    ("I'm not ___ on Friday afternoon, but Monday works for me.", "available", ["capable", "suitable", "possible"], 1),
    ("The new process is much more ___; it saves us two hours a day.", "efficient", ["effective", "sufficient", "expensive"], 2),
    ("She ___ to the meeting late because of traffic.", "arrived", ["reached", "came at", "approached"], 1),
    ("Let me ___ you of the deadline tomorrow morning.", "remind", ["remember", "recall", "memorise"], 1),
    ("We need to ___ a decision before the end of the day.", "make", ["do", "take off", "give"], 1),
    ("His explanation was so ___ that nobody understood it.", "vague", ["vivid", "valid", "vast"], 3),
    ("I'd like to ___ a table for two at 8 pm.", "book", ["catch", "keep", "hold on"], 1),
    ("The bug only ___ when the user is offline.", "occurs", ["happens to", "makes", "results"], 2),
    ("Thanks for your patience — I really ___ it.", "appreciate", ["apologise", "approve", "admire"], 1),
]

# ---------------------------------------------------------------- spelling (word, meaning clue, common misspelling, sentence, level)
SPELLING = [
    ("necessary", "needed; required", "neccessary", "It is necessary to test the code before release.", 1),
    ("definitely", "without any doubt", "definately", "I will definitely join the call.", 1),
    ("separate", "not joined together", "seperate", "Please keep the two files separate.", 1),
    ("receive", "to get something that is sent", "recieve", "Did you receive my email?", 1),
    ("tomorrow", "the day after today", "tommorow", "Let's continue tomorrow.", 1),
    ("beginning", "the start of something", "begining", "At the beginning of the project, we had no tests.", 1),
    ("business", "buying and selling; a company", "buisness", "She runs a small business.", 1),
    ("calendar", "shows days, weeks and months", "calender", "I'll add it to my calendar.", 1),
    ("colleague", "a person you work with", "collegue", "My colleague reviewed the pull request.", 2),
    ("schedule", "a plan of times and events", "shedule", "The schedule has changed.", 1),
    ("believe", "to think something is true", "beleive", "I believe the fix is correct.", 1),
    ("achieve", "to succeed in doing something", "acheive", "We achieved our goal for the quarter.", 1),
    ("occasionally", "sometimes, not often", "occasionaly", "The test fails occasionally.", 2),
    ("environment", "the surroundings; a setup for running code", "enviroment", "Deploy it to the staging environment.", 1),
    ("recommend", "to suggest something is good", "reccomend", "I recommend this library.", 2),
    ("accommodate", "to provide space or adjust for", "acommodate", "We can accommodate the new request.", 3),
    ("guarantee", "a firm promise", "garantee", "I can't guarantee it will be ready by Friday.", 2),
    ("maintenance", "keeping something in good condition", "maintainance", "The server is down for maintenance.", 2),
    ("privilege", "a special right or advantage", "priviledge", "It's a privilege to work with this team.", 3),
    ("occurrence", "something that happens", "occurence", "This error is a rare occurrence.", 3),
    ("address", "where someone lives; to deal with", "adress", "We need to address this issue.", 1),
    ("government", "the group that rules a country", "goverment", "The government announced new rules.", 1),
    ("interrupt", "to stop someone while they speak", "interupt", "Sorry to interrupt, but I have a question.", 2),
    ("until", "up to a point in time", "untill", "Wait until the build finishes.", 1),
    ("which", "used to ask about choices", "wich", "Which branch should I use?", 1),
    ("weird", "strange", "wierd", "The logs show some weird behaviour.", 1),
    ("embarrassed", "feeling shy or ashamed", "embarassed", "I was embarrassed by my mistake.", 2),
    ("immediately", "right now, without delay", "immediatly", "Please restart the service immediately.", 2),
    ("knowledge", "what you know", "knowlege", "She has deep knowledge of databases.", 1),
    ("committed", "promised; saved changes in version control", "commited", "I committed the changes last night.", 2),
    ("argument", "a disagreement; a value passed to a function", "arguement", "The function takes one argument.", 2),
    ("successful", "having achieved what you wanted", "succesful", "The release was successful.", 1),
    ("license", "official permission", "lisence", "Check the license before using the library.", 2),
    ("parallel", "side by side; at the same time", "paralell", "The tests run in parallel.", 2),
    ("efficient", "working well without waste", "efficent", "This algorithm is more efficient.", 2),
    ("independent", "not needing others", "independant", "These two services are independent.", 2),
    ("existence", "the state of being real", "existance", "I didn't know about the existence of that API.", 3),
    ("conscious", "awake and aware", "concious", "I'm conscious of the time, so I'll be brief.", 3),
    ("questionnaire", "a list of questions for a survey", "questionaire", "Please fill in the questionnaire.", 3),
    ("pronunciation", "the way a word is said", "pronounciation", "Her pronunciation is very clear.", 2),
    ("restaurant", "a place where you buy and eat meals", "restaraunt", "Let's meet at the restaurant.", 1),
    ("February", "the second month of the year", "Febuary", "The release is planned for February.", 1),
    ("Wednesday", "the day after Tuesday", "Wensday", "The demo is on Wednesday.", 1),
    ("foreign", "from another country", "foriegn", "Learning a foreign language takes time.", 2),
    ("convenient", "easy and suitable", "convinient", "Is 3 pm convenient for you?", 2),
    ("acquire", "to get or gain", "aquire", "The company plans to acquire a startup.", 3),
]
SPELLING_TYPES_FULL = (["listen"] * 12) + (["meaning"] * 6) + (["missing"] * 6) + (["correct"] * 4) + (["sentence"] * 2)
SPELLING_TYPES_SHORT = (["listen"] * 4) + (["meaning"] * 2) + (["missing"] * 2) + (["correct"] * 2)

# ---------------------------------------------------------------- grammar (category, prompt, options, answer_index, explanation, level)
GRAMMAR = [
    ("tenses", "I ___ on this bug since Monday, and I still haven't fixed it.", ["work", "am working", "have been working", "worked"], 2, "Use present perfect continuous for an action that started in the past and continues now.", 2),
    ("tenses", "Yesterday we ___ the new feature to production.", ["deploy", "deployed", "have deployed", "are deploying"], 1, "'Yesterday' is a finished time, so use the past simple.", 1),
    ("tenses", "By the time you join the call, I ___ the slides.", ["finish", "will have finished", "finished", "am finishing"], 1, "Future perfect: an action that will be complete before a future moment.", 3),
    ("tenses", "I ___ you as soon as the build finishes.", ["will call", "call", "am calling", "called"], 0, "A promise about the future uses 'will'. (After 'as soon as' we use present: 'finishes'.)", 1),
    ("tenses", "She usually ___ from home on Fridays.", ["work", "works", "is working", "worked"], 1, "Habits use present simple; third person adds -s.", 1),
    ("tenses", "When I joined the company, they ___ already ___ the migration.", ["have / started", "had / started", "did / start", "were / starting"], 1, "Past perfect for an action completed before another past action.", 3),
    ("articles", "I'm facing ___ issue with the API.", ["a", "an", "the", "—"], 1, "'Issue' starts with a vowel sound, so use 'an'.", 1),
    ("articles", "Can you share ___ link you mentioned in the meeting?", ["a", "an", "the", "—"], 2, "Use 'the' for a specific thing both people know about.", 1),
    ("articles", "He's ___ honest person; you can trust him.", ["a", "an", "the", "—"], 1, "'Honest' starts with a vowel sound (the h is silent).", 2),
    ("articles", "I usually go to ___ office twice a week.", ["a", "an", "the", "—"], 2, "'The office' = the specific office where you work.", 1),
    ("articles", "___ communication is important in remote teams.", ["A", "An", "The", "— (no article)"], 3, "Uncountable nouns used in a general sense take no article.", 2),
    ("prepositions", "The meeting is ___ Monday ___ 10 am.", ["in / on", "on / at", "at / in", "on / in"], 1, "'On' for days, 'at' for clock times.", 1),
    ("prepositions", "I'm not familiar ___ this framework.", ["about", "with", "to", "for"], 1, "The fixed phrase is 'familiar with'.", 2),
    ("prepositions", "It depends ___ the requirements.", ["of", "from", "on", "in"], 2, "'Depend on' is the correct collocation.", 1),
    ("prepositions", "Please reply ___ this email by Friday.", ["to", "on", "for", "at"], 0, "'Reply to' something.", 1),
    ("prepositions", "We discussed ___ the new design.", ["about", "on", "— (nothing)", "over"], 2, "'Discuss' takes a direct object: 'discuss the design' (not 'discuss about').", 2),
    ("prepositions", "I've been working here ___ 2021.", ["for", "since", "from", "in"], 1, "'Since' + a starting point in time; 'for' + a duration.", 1),
    ("agreement", "Each of the services ___ its own database.", ["have", "has", "are having", "were"], 1, "'Each' is singular, so use 'has'.", 2),
    ("agreement", "The list of open bugs ___ getting longer.", ["are", "is", "were", "be"], 1, "The subject is 'the list' (singular).", 2),
    ("agreement", "Neither the tests nor the build ___ passing.", ["is", "are", "were", "be"], 0, "With 'neither…nor', the verb agrees with the nearer subject ('the build').", 3),
    ("agreement", "Everyone in my team ___ remotely.", ["work", "works", "are working", "working"], 1, "'Everyone' is singular, so the verb takes -s.", 1),
    ("sentence_construction", "Choose the most natural sentence.", ["Yesterday I went to office and done my work.", "Yesterday I went to the office and did my work.", "Yesterday I have gone to the office and did my work.", "I yesterday went office and did my work."], 1, "Past simple for both verbs, and 'the office'.", 1),
    ("sentence_construction", "Choose the correct word order.", ["I always am late on Mondays.", "Always I am late on Mondays.", "I am always late on Mondays.", "I am late always on Mondays."], 2, "Frequency adverbs go after 'be'.", 1),
    ("sentence_construction", "Choose the best way to join the ideas.", ["The test failed, so I checked the logs.", "The test failed, because I checked the logs.", "The test failed, although I checked the logs.", "The test failed, unless I checked the logs."], 0, "'So' shows a result.", 1),
    ("sentence_construction", "Choose the most natural sentence.", ["Despite of the delay, we shipped on time.", "Despite the delay, we shipped on time.", "Although the delay, we shipped on time.", "In spite the delay, we shipped on time."], 1, "'Despite' + noun (no 'of'); 'in spite of' needs 'of'.", 2),
    ("sentence_construction", "Choose the clearest sentence.", ["The reason is because the cache was stale.", "The reason is that the cache was stale.", "The reason why is because the cache stale.", "Because the cache was stale is the reason."], 1, "'The reason is that…' is correct; 'the reason is because' is redundant.", 3),
    ("questions", "Choose the correct question.", ["What time the meeting starts?", "What time does the meeting start?", "What time does the meeting starts?", "What time is the meeting start?"], 1, "Present simple questions need 'does' + base verb.", 1),
    ("questions", "Choose the correct question.", ["Where you were yesterday?", "Where did you was yesterday?", "Where were you yesterday?", "Where you did go yesterday?"], 2, "With 'be', invert the verb: 'were you'.", 1),
    ("questions", "Choose the correct indirect question.", ["Could you tell me where is the meeting room?", "Could you tell me where the meeting room is?", "Could you tell me where does the meeting room is?", "Could you tell me the meeting room where is?"], 1, "Indirect questions use statement word order.", 2),
    ("questions", "Choose the correct question tag: 'You've pushed the changes, ___?'", ["didn't you", "haven't you", "aren't you", "don't you"], 1, "Tag uses the same auxiliary: 'have' → 'haven't you'.", 2),
    ("questions", "Choose the correct question.", ["How long you have worked here?", "How long have you worked here?", "How long are you working here?", "How long did you work here since?"], 1, "Present perfect question: 'have you worked'.", 2),
    ("conversational", "Your colleague says 'Thanks for your help!' The most natural reply is:", ["Welcome.", "You're welcome / No problem.", "Mention not.", "It's okay, I am welcome."], 1, "'Mention not' sounds unnatural internationally; 'You're welcome' or 'No problem' is natural.", 1),
    ("conversational", "Which is the most natural way to ask for a repeat?", ["Repeat again.", "Sorry, could you say that again?", "What you said?", "Tell once more."], 1, "Polite request with 'could you'.", 1),
    ("conversational", "Choose the natural sentence.", ["I am having two brothers.", "I have two brothers.", "I have got two brother.", "I am have two brothers."], 1, "'Have' for possession is not used in the continuous form.", 1),
    ("conversational", "Choose the natural sentence.", ["Let's discuss and revert back.", "Let's discuss it and get back to you.", "Let's discuss about it and revert.", "We will revert back soon."], 1, "'Revert back' is redundant and unclear internationally; 'get back to you' is natural.", 2),
    ("conversational", "Choose the natural sentence.", ["Kindly do the needful.", "Could you please take care of this?", "Please do the needful asap.", "Do needful."], 1, "'Do the needful' is unclear to many international colleagues; be specific and polite.", 2),
    ("conversational", "Choose the most natural way to disagree politely.", ["You are wrong.", "I see your point, but I'm not sure that will scale.", "No, this is wrong idea.", "I am not agree with you."], 1, "Acknowledge, then disagree softly. ('I don't agree', not 'I am not agree'.)", 2),
    ("conversational", "Choose the correct sentence.", ["I didn't went to the meeting.", "I didn't go to the meeting.", "I not went to the meeting.", "I don't went to the meeting."], 1, "After 'didn't' use the base form.", 1),
    ("conversational", "Choose the correct sentence.", ["I'm used to work late.", "I'm used to working late.", "I use to working late.", "I used to working late."], 1, "'Be used to' + -ing = be accustomed to.", 3),
    ("conversational", "Choose the correct sentence.", ["If I would have known, I would have told you.", "If I had known, I would have told you.", "If I knew, I would have told you.", "If I have known, I would tell you."], 1, "Third conditional: if + had + past participle.", 3),
]

# ---------------------------------------------------------------- listening clips (lines, speed, questions)
LISTENING = [
    {
        "key": "standup_delay", "level": 1, "rate": 0.95, "title": "A quick stand-up",
        "lines": [("Priya", "Morning, everyone. Yesterday I finished the search filters, and they're in code review now."),
                  ("Priya", "Today I'm starting on the export feature, but I might need some help from Arjun with the database part."),
                  ("Priya", "Oh, and one blocker: the staging server has been down since last night, so I can't test anything end to end."),
                  ("Priya", "If someone from DevOps could take a look this morning, that'd be great.")],
        "questions": [("What did Priya finish yesterday?", ["The export feature", "The search filters", "The database migration", "The staging server"], 1, "detail"),
                      ("What is her blocker?", ["Code review is slow", "Arjun is on leave", "The staging server is down", "The export feature is too big"], 2, "detail"),
                      ("What does she want from DevOps?", ["To review her code", "To look at the staging server this morning", "To join the stand-up", "To write the export feature"], 1, "intention"),
                      ("What is the main purpose of her update?", ["To complain about DevOps", "To share progress and ask for help", "To cancel the meeting", "To introduce Arjun"], 1, "main_idea")],
    },
    {
        "key": "restaurant", "level": 1, "rate": 1.0, "title": "Booking a table",
        "lines": [("Host", "Good evening, Spice Garden. How can I help you?"),
                  ("Caller", "Hi, I'd like to book a table for four tomorrow night, around eight, if possible."),
                  ("Host", "Let me check... I'm afraid eight is fully booked. I can do seven thirty or nine fifteen."),
                  ("Caller", "Seven thirty works. Could we have a table by the window?"),
                  ("Host", "I can't promise that, but I'll make a note. Can I take a name?"),
                  ("Caller", "Sure, it's Kumar. K-U-M-A-R.")],
        "questions": [("How many people is the booking for?", ["Two", "Three", "Four", "Eight"], 2, "detail"),
                      ("What time is the table booked for?", ["Eight", "Seven thirty", "Nine fifteen", "Seven"], 1, "detail"),
                      ("What does 'I can't promise that' mean here?", ["The window table is guaranteed", "A window table might not be possible", "The restaurant is closed", "The host refuses the booking"], 1, "phrase_meaning"),
                      ("Why does the caller spell the name?", ["To be polite", "To make sure the name is written correctly", "Because the host asked twice", "To change the booking"], 1, "intention")],
    },
    {
        "key": "code_review", "level": 2, "rate": 1.05, "title": "Code review discussion",
        "lines": [("Maya", "Hey, I left a few comments on your pull request. Overall it looks solid, but I'm a bit worried about the retry logic."),
                  ("Ravi", "Oh, what's the concern?"),
                  ("Maya", "Right now, if the payment service times out, we retry immediately, up to five times. Under heavy load, that could make things worse."),
                  ("Ravi", "Ah, so we'd basically be hammering a service that's already struggling."),
                  ("Maya", "Exactly. I'd suggest exponential backoff and maybe cap it at three attempts. It's not a blocker, though — we can do it in a follow-up if you're short on time."),
                  ("Ravi", "No, I'd rather fix it now. Thanks for catching that.")],
        "questions": [("What is Maya worried about?", ["The test coverage", "The retry logic", "The variable names", "The database schema"], 1, "detail"),
                      ("What does 'hammering a service' mean?", ["Fixing a service quickly", "Sending it too many requests", "Shutting it down", "Testing it manually"], 1, "phrase_meaning"),
                      ("What does Maya suggest?", ["Remove retries completely", "Retry ten times", "Exponential backoff with a maximum of three attempts", "Rewrite the payment service"], 2, "detail"),
                      ("What does Ravi decide?", ["To ignore the comment", "To fix it in a follow-up", "To fix it now", "To ask another reviewer"], 2, "intention")],
    },
    {
        "key": "manager_checkin", "level": 2, "rate": 1.05, "title": "A one-to-one with a manager",
        "lines": [("Manager", "So, how are you finding the new project so far?"),
                  ("Engineer", "Honestly, it's been a bit of a learning curve. The codebase is huge, and the documentation is pretty outdated."),
                  ("Manager", "That's fair. Is there anything that would make it easier?"),
                  ("Engineer", "It'd really help to pair with someone from the original team for a couple of sessions, just to get the big picture."),
                  ("Manager", "Good idea. I'll ask Sam — he wrote most of the core modules. Anything else on your mind?"),
                  ("Engineer", "Not really. I'm enjoying it, it's just slower than I expected.")],
        "questions": [("How does the engineer feel about the project?", ["Bored", "Enjoying it but finding it slow at first", "Wanting to leave it", "Completely comfortable"], 1, "main_idea"),
                      ("What does 'a learning curve' mean here?", ["A mistake", "A period of learning something difficult", "A training course", "A chart in a report"], 1, "phrase_meaning"),
                      ("What does the engineer ask for?", ["More time off", "Pairing sessions with someone from the original team", "A new laptop", "Updated documentation by tomorrow"], 1, "detail"),
                      ("Who will the manager ask?", ["The original team lead", "Sam", "HR", "The engineer's friend"], 1, "detail")],
    },
    {
        "key": "weekend_plans", "level": 2, "rate": 1.1, "title": "Weekend plans",
        "lines": [("Anna", "Any plans for the weekend?"),
                  ("Dev", "Not much, to be honest. I was going to go hiking, but the forecast says it'll rain all Saturday."),
                  ("Anna", "That's a shame. You could do it on Sunday instead — I think it clears up by then."),
                  ("Dev", "Maybe. Although my cousin's coming over on Sunday, so I'll probably end up cooking for the whole family."),
                  ("Anna", "Sounds like a busy weekend either way!"),
                  ("Dev", "Yeah, I could do with a weekend that's actually relaxing for once.")],
        "questions": [("Why might Dev not go hiking on Saturday?", ["He's too tired", "It is going to rain", "His cousin is visiting", "He has to work"], 1, "detail"),
                      ("What will Dev probably do on Sunday?", ["Go hiking", "Cook for his family", "Work from home", "Visit Anna"], 1, "detail"),
                      ("What does 'I could do with' mean?", ["I would like / I need", "I already have", "I can't stand", "I don't care about"], 0, "phrase_meaning"),
                      ("What is the general feeling of Dev about his weekend?", ["Excited", "It will be busy rather than relaxing", "Angry with his cousin", "Happy to be working"], 1, "main_idea")],
    },
    {
        "key": "incident", "level": 3, "rate": 1.12, "title": "Incident post-mortem",
        "lines": [("Lead", "Okay, let's walk through what happened on Tuesday. Around two p.m., error rates on checkout jumped to about forty percent."),
                  ("Lead", "The on-call engineer got paged within five minutes, which is good, but it took us nearly an hour to identify the root cause."),
                  ("Lead", "It turned out a config change had reduced the connection pool size, so requests were queuing up and timing out."),
                  ("Lead", "The change itself was reviewed, but nobody realised the value was environment-specific."),
                  ("Lead", "Going forward, I'd like us to add config validation to the pipeline, and set up an alert on connection-pool saturation, so we catch this kind of thing much earlier."),
                  ("Lead", "To be clear, this isn't about blaming anyone. The process let us down, not the person.")],
        "questions": [("What was the root cause of the incident?", ["A database crash", "A config change reduced the connection pool size", "A bad code deployment", "A network outage"], 1, "detail"),
                      ("What took the longest?", ["Paging the on-call engineer", "Finding the root cause", "Rolling back", "Writing the report"], 1, "detail"),
                      ("What does 'the process let us down' mean?", ["The process worked perfectly", "The process failed to protect us", "The process is too slow", "Someone must be punished"], 1, "phrase_meaning"),
                      ("What is the lead's main intention?", ["To find who is responsible", "To explain what happened and prevent it happening again", "To cancel future releases", "To praise the on-call engineer"], 1, "intention")],
    },
]
LISTENING_FULL = 3
LISTENING_SHORT = 1
