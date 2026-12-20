"""Phrase banks for the deterministic script builder.

Rule for every line here: it may describe the genre or tell the viewer what to look for, but it must
never state a fact about the film. Facts come only from the brief (queue notes, TMDb, Wikipedia).

Placeholders: {t} title, {y} year, {d} director, {sg} subgenre.
"""

from __future__ import annotations

# First match wins, so the more specific families come first.
FAMILY_PATTERNS: list[tuple[str, str]] = [
    ("time_loop", r"time|loop|causal|paradox"),
    ("quantum", r"quantum|multiverse|simulation|reality|identity|memory"),
    ("dystopia", r"dystop|class|prison|climate|biopunk|post-apoc|vertical"),
    ("ai_cyberpunk", r"\bai\b|cyber|cyborg|neural|robot|android"),
    ("first_contact", r"contact|alien|predator|abduction|allegor"),
    ("cosmic_horror", r"horror|cosmic|mutation|biology"),
    ("space", r"space|orbit|ship|astronaut|found-footage sci-fi"),
]

FAMILY_LABELS = {
    "time_loop": "time loop",
    "quantum": "unstable reality",
    "ai_cyberpunk": "machine and identity",
    "dystopia": "dystopian",
    "first_contact": "first contact",
    "cosmic_horror": "cosmic horror",
    "space": "deep space",
    "general": "speculative",
}

# (headline, concept-card bullets, paragraph)
LENSES: dict[str, list[tuple[str, list[str], str]]] = {
    "time_loop": [
        ("WHAT DOES THE LOOP REMEMBER?", ["Who keeps their memory", "Who resets", "What that costs"],
         "Every time loop story has to settle one question early. Who remembers? If only one person carries the memory forward, repetition becomes loneliness. They know the room, the faces, the next line of dialogue, and nobody can know them back. Keep that imbalance in mind while {t} plays."),
        ("FIXED OR FLEXIBLE?", ["Fixed: nothing can change", "Flexible: every fix has a price", "The film must choose"],
         "There are two broad ways to write time travel. In a fixed timeline, every attempt to escape was always part of the trap. In a flexible one, each repair breaks something else. The fun of {t} is working out which contract you have signed, and whether the film honors it."),
        ("REPETITION AS EDITING", ["Same event, new meaning", "Shorter cuts each pass", "The audience learns too"],
         "Repetition is dangerous on screen. Show the same event twice and viewers get bored, unless the second pass changes what the first one meant. So when a moment returns in {t}, do not ask what is the same. Ask what you now know that you did not know before."),
        ("CAUSE BEFORE CHARACTER", ["Action", "Consequence", "Who started it?"],
         "Time travel also scrambles responsibility. In an ordinary thriller, someone acts and something follows. Here the result can arrive first, and the person who caused it may not have done it yet. That turns a simple question, who is to blame, into the hardest one in the film."),
        ("THE COST OF ANOTHER TRY", ["Infinite attempts", "Finite patience", "Eroding morals"],
         "Unlimited attempts sound like a gift. In practice they are corrosive. When nothing seems permanent, it gets easier to treat people as obstacles and pain as information. Good {sg} stories notice that change in their hero before the hero does, and it is worth tracking here."),
        ("CLUES HIDE IN PLAIN SIGHT", ["Props", "Wounds", "Background movement"],
         "This is a subgenre that rewards suspicious viewers. Look at props, injuries, clocks, and the edges of the frame. A loop has to leave residue somewhere, and films like this one tend to show you the evidence long before they tell you what it was evidence of."),
        ("ESCAPE VERSUS ACCEPTANCE", ["Break the cycle", "Understand it", "Or become it"],
         "Underneath the mechanics sits an old argument about fate. Is the goal to break the pattern, or to understand why it exists? Those are different stories with different endings, and {t} gets much richer once you decide which of the two its main character is actually living."),
    ],
    "quantum": [
        ("WHICH VERSION IS REAL?", ["Every version feels original", "None can prove it", "Stakes become personal"],
         "Stories about unstable reality share one cruel idea. Every version of a person believes they are the original. From the inside there is no test that settles it. Once you accept that, {t} stops being a puzzle about physics and becomes a story about who gets to count."),
        ("RULES YOU CAN FEEL", ["One clear rule", "Shown, then tested", "Then broken"],
         "Hard concepts need a physical handle. An audience will follow almost any theory if it can see the rule operate once, cleanly, before the pressure arrives. Watch how {t} teaches its own logic, and notice whether you learned it from a speech or from something you saw happen."),
        ("CHOICE AS A WOUND", ["Every path closes another", "Regret has a shape", "So does relief"],
         "The branching path is science fiction's best picture of regret. Choosing one life means abandoning the others, and most of us never have to look at what we left behind. This subgenre makes people look. That is where the emotion comes from, far more than from the theory."),
        ("THE OBSERVER PROBLEM", ["Watching is not neutral", "Records can lie", "Trust is the first casualty"],
         "Pay attention to who is watching whom. In films about fractured reality, observation is never neutral. The person with the screen, the file, or the explanation holds power over the person inside the experience, and {t} is at its most unsettling when that gap shows."),
        ("MEMORY IS NOT EVIDENCE", ["Memory edits itself", "Identity leans on it", "The plot exploits both"],
         "Most of us treat memory as proof of who we are. Stories in this territory attack that comfort directly. If a memory can be copied, planted, or chosen, then identity is resting on something soft. Ask, scene by scene, what the lead of {t} would still be without it."),
        ("SMALL ERRORS, BIG DREAD", ["A detail is off", "Nobody else sees it", "Doubt spreads"],
         "The scariest moment in a story like this is rarely the explosion. It is the small error. An object in the wrong place, a phrase repeated a little too exactly. The mind notices before it understands, and that delay between noticing and understanding is where the tension lives."),
        ("DO COPIES HAVE RIGHTS?", ["Simulated or not", "They still suffer", "Someone profits"],
         "There is also a moral question hiding under the concept. If a simulated or duplicated life can feel fear, does the label matter to the one who is afraid? {t} does not need to answer that out loud for you to feel it pressing on every practical decision."),
    ],
    "ai_cyberpunk": [
        ("WHO OWNS THE BODY?", ["Flesh", "Hardware", "The contract between them"],
         "Cyberpunk is usually sold on neon, but its real subject is ownership. When technology goes under the skin, someone manufactured it, someone maintains it, and someone can switch it off. Watch {t} with that in mind, and ask who actually holds the keys to the body on screen."),
        ("THE MACHINE AS MIRROR", ["We build it", "It copies us", "We dislike the result"],
         "The best machine characters are mirrors. They are built from human wishes, so they expose what those wishes were worth. When a machine in this kind of story behaves badly, it helps to ask who taught it, what it was rewarded for, and who was pleased with it until now."),
        ("POWER NEEDS A BUILDING", ["High floors: control", "Low floors: survival", "Architecture as plot"],
         "Look at the architecture. In this branch of science fiction, the city is never just a backdrop. Height, light, and clean air are distributed like wages. You can often work out who has power in a scene from {t} by checking who has a window, and what they can see from it."),
        ("CONTROL FEELS LIKE HELP", ["Convenience first", "Dependence second", "Then the bill"],
         "Technology in these stories rarely arrives as a threat. It arrives as help. It makes one thing easier, then one thing possible, and by the time the price is visible nobody remembers how to live without it. That slow trade is more believable than any robot uprising."),
        ("PERFORMANCE UNDER CIRCUITRY", ["Stillness", "Delay", "A voice slightly off"],
         "This material puts unusual pressure on actors. A character who is part system, or who shares a mind with one, has to be played through tiny choices. A pause that runs long. A movement with no wasted effort. Those details in {t} tell you more than any diagram could."),
        ("WHERE DOES THE PERSON END?", ["Replace a part", "Replace a memory", "What remains?"],
         "An old thought experiment runs through the whole subgenre. Replace one part of a person and they are still themselves. Keep replacing parts, and at some point the answer changes, but nobody can name the moment. {t} lives close to that line, and it is stronger for refusing a neat answer."),
        ("VIOLENCE AS A SYSTEM", ["Orders", "Interfaces", "Distance from the result"],
         "Notice how violence is organized here. Cyberpunk is interested in distance, in the layers of orders, interfaces, and paperwork between a decision and the person it hurts. The closer {t} brings those two ends together, the more uncomfortable and more honest it becomes."),
    ],
    "dystopia": [
        ("THE SYSTEM STILL WORKS", ["Not chaos", "Order for some", "Paid for by the rest"],
         "A good dystopia is not a broken society. It is a society that works perfectly, for somebody. Rules are followed, meals are delivered, doors open on time. The horror is in the design. So as you watch {t}, keep asking who this arrangement was built to serve."),
        ("GEOGRAPHY IS CLASS", ["Who lives where", "Who may move", "Who guards the line"],
         "These stories love to turn inequality into geography. Put the powerful in one place and everyone else in another, and you no longer need a speech about injustice. The map makes the argument. Every time someone in {t} crosses a boundary, the film is telling you what that line is worth."),
        ("THE BACKGROUND IS TALKING", ["Signs", "Uniforms", "What people ignore"],
         "Watch the background. Dystopian worlds are explained by posters, uniforms, queues, and by the things people walk past without looking. What a character no longer notices tells you how long this has been normal, and {t} gives patient viewers a lot to collect."),
        ("COMPLICITY IS QUIET", ["Small compromises", "Good reasons", "Same outcome"],
         "The most uncomfortable figures in a story like this are seldom the villains. They are the reasonable people, the ones with a family, a job, and a good excuse. The subgenre keeps asking how many small compromises it takes to keep a cruel machine running, and the number is always low."),
        ("HOPE HAS TO COST", ["Cheap hope is noise", "Earned hope is rare", "Who pays for it?"],
         "Hope is the hardest thing to write in a dark future. Make it cheap and the world stops feeling dangerous. Remove it and there is no reason to keep watching. {t} has to find a price that feels fair, and how you read its final stretch depends on whether you think it did."),
        ("SURVIVAL VERSUS CHANGE", ["Stay alive", "Or change the rules", "Rarely both"],
         "There is a tension at the center of this kind of film. Surviving the system and changing it call for different people. One needs caution, the other needs risk. Follow the lead character with that in mind, and note the exact moment when one goal starts to eat the other."),
        ("TOMORROW IS ABOUT TODAY", ["Set in the future", "Written in {y}", "Still readable now"],
         "Every invented future carries the date it was made. {t} comes from {y}, and you can read the worries of that moment in what it chooses to exaggerate. The interesting test is how little you need to adjust the picture for it to say something about the present."),
    ],
    "first_contact": [
        ("CONTACT IS A MIRROR", ["They arrive", "We react", "The reaction is the story"],
         "Stories about the unknown visitor are rarely about the visitor. They are about the response. Who reaches for a weapon, who reaches for a notebook, who reaches for a phone. In {t}, the behavior around the mystery tells you as much as the mystery itself."),
        ("NO SHARED DICTIONARY", ["No common words", "No common body", "No common motive"],
         "Real contact would begin with failure. No shared language, no shared senses, perhaps no shared idea of what a conversation is for. Films that take this seriously leave gaps, and {t} asks you to sit inside one of those gaps without demanding a translation every five minutes."),
        ("WITHHOLDING IS A CHOICE", ["Show less", "Suggest more", "Let the viewer work"],
         "The oldest problem in this subgenre is when to show the thing. Show it early and it becomes a costume. Never show it and the audience feels cheated. Watch how {t} rations its information, because that rhythm of hint and delay is doing most of the heavy lifting."),
        ("WHO CONTROLS THE STORY?", ["Witnesses", "Officials", "The official version"],
         "Notice who gets to explain events. Contact stories are full of people who saw something and people whose job is to decide what was seen. The distance between those two groups creates a second mystery, one about power, and it often outlasts the first."),
        ("ORDINARY PEOPLE, WRONG NIGHT", ["No chosen one", "No training", "Just proximity"],
         "There is something honest about putting an unprepared person next to the inexplicable. No prophecy, no special training, only bad timing. It keeps the scale human. When {t} stays close to one confused point of view, the unknown feels larger, not smaller."),
        ("EMPATHY HAS LIMITS", ["Curiosity", "Fear", "The point where one wins"],
         "Every story of this kind eventually tests empathy. It is easy to feel generous toward something harmless and far away. It is harder when it is close, hungry, frightened, or simply different. Look for the scene in {t} where curiosity and fear trade places. Everything turns there."),
        ("THE ALIEN VIEW OF US", ["Our habits look strange", "Our rules look arbitrary", "So does our kindness"],
         "The richest move available here is to reverse the camera. Seen from outside, ordinary human behavior is bizarre. We queue, we lie politely, we protect some lives and ignore others. {t} is at its sharpest when it makes the familiar look like the foreign part."),
    ],
    "cosmic_horror": [
        ("INDIFFERENCE, NOT EVIL", ["It does not hate you", "It does not notice you", "That is worse"],
         "Cosmic horror runs on an insult. The thing out there does not hate you. It may not register that you exist. Evil can be fought or bargained with, but indifference cannot. Keep that distinction close while watching {t}, because it changes what counts as a threat."),
        ("THE MIND BREAKS FIRST", ["Perception", "Then trust", "Then the group"],
         "In this territory the mind goes before the body. Perception slips, then trust, then the group that depended on it. So do not only watch for the monster. Watch for the first time somebody in {t} says something slightly wrong, and nobody else in the room corrects them."),
        ("HOW DO YOU FILM THE IMPOSSIBLE?", ["Color", "Sound", "Geometry that feels wrong"],
         "There is a practical problem here. The literature keeps saying a thing cannot be described, and cinema has to point a camera at it anyway. The way out is usually indirect, through color, sound, and space that feels subtly incorrect. Judge {t} by how it handles that trap."),
        ("CURIOSITY IS THE TRAP", ["One more door", "One more sample", "One more answer"],
         "Nobody in a cosmic horror story is dragged into the dark. They walk, one reasonable step at a time, because the next answer is always just ahead. That makes the dread personal. You would probably open the next door too, and {t} is counting on it."),
        ("THE BODY AS A MAP", ["Change begins small", "Then becomes visible", "Then becomes identity"],
         "Physical change is this genre's clearest language. It starts small, it is explained away, and then it cannot be hidden. What unsettles us is rarely the image on its own. It is the thought that the person might keep going, altered, and still call themselves by the same name."),
        ("ISOLATION DOES THE WORK", ["No help coming", "No outside view", "No second opinion"],
         "Isolation is the engine. Once there is no outside voice to say this is not normal, a small group can talk itself into anything. Notice how {t} closes the exits, and I mean the social ones as much as the physical ones. That narrowing is the real countdown."),
        ("NO CLEAN EXPLANATION", ["Answers shrink fear", "Gaps grow it", "The balance is the craft"],
         "If you need every question closed, this subgenre will test your patience. An explained horror is a smaller horror. The skill is in giving enough pattern to prove there is a logic, while leaving enough missing to suggest we are not equipped to read it."),
    ],
    "space": [
        ("THE SHIP IS A CHARACTER", ["It keeps you alive", "It can stop", "Everyone knows it"],
         "In a serious space film the vessel is a character. It breathes for everyone aboard, and it can quit without warning. That turns maintenance into drama. In {t}, pay attention to the dull procedures, the checks and the readings, because that is where the danger is usually announced first."),
        ("DISTANCE IS THE VILLAIN", ["No rescue", "Delayed messages", "Decisions made alone"],
         "Space does not need a monster. Distance is enough. Help is too far away to matter, messages arrive late, and every decision belongs to whoever happens to be in the room. {t} works in that silence, where being right and being in time are two separate problems."),
        ("SILENCE AND ROUTINE", ["Same corridor", "Same meal", "A thinner self"],
         "Long isolation is hard to film because nothing happens. The good versions make routine itself feel unstable. The same corridor, the same meal, the same voice, until a person starts to lose their outline. Look at how {t} uses repetition to show someone wearing thin."),
        ("MISSION VERSUS CREW", ["The objective", "The people", "Only one comes first"],
         "Sooner or later, a mission story has to rank its values. The objective or the crew. The many back home, or the few in front of you. There is no clean answer, and the strongest scenes in this subgenre belong to people who understand that and still have to choose."),
        ("SCALE MAKES US HONEST", ["Tiny figure", "Enormous dark", "What still matters?"],
         "Put one person against something enormous and small talk disappears. Scale strips people down. That is why so many space films turn into stories about parents, partners, and guilt. When {t} goes quiet in front of the void, listen for what the character still cares about."),
        ("ENGINEERING AS SUSPENSE", ["Limited air", "Limited fuel", "No spare parts"],
         "Constraints write the best suspense. A fixed amount of air, a fixed amount of fuel, one part that cannot be replaced. You do not need to follow the science in detail. You only need to know the number is going down, and {t} benefits whenever it keeps that number in view."),
        ("LEAVING IS ALSO ESCAPE", ["What they travel toward", "What they left behind", "Which one is true?"],
         "Ask why these people left. A journey this long is never only professional. Somebody is running toward an answer, and somebody is running away from a house, a loss, or a version of themselves. The gap between the stated reason and the real one is where the drama sits."),
    ],
    "general": [
        ("ONE IMPOSSIBLE THING", ["One change", "Everything else is real", "Follow the consequences"],
         "The classic discipline of science fiction is to change one thing and keep everything else honest. One impossible element, then strict consequences. Hold {t} to that standard. The further it follows its own premise without cheating, the more the human side has room to hurt."),
        ("POWER REVEALS", ["It does not transform", "It exposes", "It accelerates"],
         "People say power changes a person. Stories like this suggest something less comfortable, that it removes the reasons they had for hiding. Whatever was already there gets louder. Watch the early scenes of {t} for signs of who these people were before anything extraordinary happened."),
        ("THE ORDINARY SIDE", ["Homes", "Roads", "People with bills"],
         "Grounded science fiction earns its wonder by staying near ordinary life. Kitchens, cars, cheap rooms, tired people. The closer the strange thing sits to something you recognize, the stronger it feels, and {t} gains a lot every time it remembers that."),
        ("QUESTIONS OVER LORE", ["Less backstory", "More pressure", "Trust the viewer"],
         "There is a temptation to explain everything. Names, dates, origins, a map. The better choice is usually pressure over background. Give the audience a question and a deadline, and it will assemble the world by itself. Notice how much {t} lets you work out alone."),
        ("RESPONSIBILITY ARRIVES LATE", ["First: wonder", "Then: use", "Last: consequences"],
         "Discovery in these stories has an order. First wonder, then use, and only at the end, responsibility. The trouble lives in the gap between the second step and the third. In {t}, try to mark the moment when somebody could have stopped, and look at the reason they did not."),
        ("CONNECTION IS THE STAKES", ["Who is listening?", "Who is missing?", "Who stays?"],
         "Strip away the concept and most of these films are about connection. Who is listened to, who is ignored, who stays when staying gets difficult. The speculative element simply raises the price of getting it wrong. That is the thread I would follow through {t}."),
        ("SPECTACLE WITH A REASON", ["What changed?", "Who decided it?", "Would the story miss it?"],
         "A simple test for any effect is whether the story would miss it. Spectacle that changes a relationship is storytelling. Spectacle that only fills time is decoration. Apply that test to {t}, scene by scene, and you will have a fair idea of what it values."),
        ("SECRETS HAVE A WEIGHT", ["Who knows?", "Who suspects?", "Who finds out too late?"],
         "Extraordinary events create secrets, and secrets rearrange people. Somebody knows, somebody suspects, and somebody finds out too late. You can follow {t} purely as a map of who has been told the truth at any given moment, and it holds up remarkably well that way."),
        ("ESCALATION WITH LOGIC", ["Step by step", "Each one makes sense", "The total does not"],
         "The most convincing escalation is made of reasonable steps. Each decision follows from the last, nobody does anything absurd, and still the group ends up somewhere terrible. When you reach the later part of {t}, trace the path backward and look for the step you would have refused."),
        ("THE WORLD PUSHES BACK", ["Nothing is free", "Others react", "Limits appear"],
         "An impossible event needs a world that responds to it. Neighbors notice, institutions react, bodies get tired. Without that resistance, anything goes and nothing matters. {t} is most persuasive in the moments when the ordinary world refuses to step aside for the extraordinary one."),
    ],
}

# Spoken first, so two films from different families never open with the same line.
FAMILY_HOOKS = {
    "time_loop": [
        "Imagine knowing exactly what happens next, and being powerless to enjoy it.",
        "Most of us would pay anything for a second chance. Science fiction keeps asking what happens on the hundredth.",
        "A clock is the simplest monster ever invented. It never hurries, and it never stops.",
        "There is a kind of trap with no walls at all. It only needs an afternoon that refuses to end.",
    ],
    "quantum": [
        "Suppose the life you remember is only one of the versions on file.",
        "The most frightening question in science fiction has three words. Is this real?",
        "Every decision you ever made closed a door. Some films insist on opening it again.",
        "You trust your own memory, mostly because you have no other choice.",
    ],
    "ai_cyberpunk": [
        "Sooner or later, every upgrade comes with an owner.",
        "We keep asking when machines will become human. The better question runs the other way.",
        "The future of the body may be decided in a contract nobody reads.",
        "Somewhere between the wiring and the skin, a person is supposed to begin.",
    ],
    "dystopia": [
        "The worst societies in fiction are not broken. They run exactly as designed.",
        "Every wall has two sides, and only one of them gets to call it protection.",
        "Cruelty is easiest to miss when it keeps good records and arrives on time.",
        "Ask who cleans the floors in any imagined future, and the real story starts.",
    ],
    "first_contact": [
        "If something arrived tonight, the first mistake would probably be ours.",
        "We always imagine the visitor learning about us. We rarely imagine what it would conclude.",
        "Meeting the unknown sounds thrilling, right up to the moment it looks back.",
        "The hardest part of contact may not be the distance. It may be the conversation.",
    ],
    "cosmic_horror": [
        "There are things worse than being hunted. Being irrelevant is one of them.",
        "Some doors are closed for a reason, and somebody always decides to check.",
        "Fear usually has a face. The most unsettling stories take the face away.",
        "The universe owes us no explanation, and a few brave films refuse to pretend otherwise.",
    ],
    "space": [
        "Out there, nobody is late. They are simply too far away.",
        "A spacecraft is a small promise surrounded by a very large no.",
        "The longest distance in a space film is often the one between two people.",
        "Every mission has an official reason, and then it has the true one.",
    ],
    "general": [
        "Give an ordinary person one impossible thing, and you will learn who they were all along.",
        "The strangest stories often begin on the most familiar roads.",
        "Wonder is easy to film. What comes the morning after is much harder.",
        "It takes very little to break an ordinary life. One impossible fact will do.",
    ],
}

HOOKS = [
    "Some films fail because they are bad. Others are simply introduced to the world in the wrong way. {t}, from {y}, belongs in the second group, and tonight we are reopening the file.",
    "If somebody handed you {t} with no poster and no trailer, I think you would talk about it for a week. Instead, plenty of science fiction fans have never pressed play. Let's look at why.",
    "There is a particular pleasure in finding a film that most people walked past. {t} came out in {y}, directed by {d}, and it still has something sharp to say.",
    "Here is a small experiment. Ask ten science fiction fans about {t}. A few will light up. The rest will say they have been meaning to watch it. This video is for the rest.",
    "{y} gave us {t}. It did not give {t} the audience it was built for. That gap between the film and its reputation is what we are opening up here.",
    "You can learn a lot about science fiction from the titles people forget to mention. Today that title is {t}, a {sg} directed by {d}.",
    "Put the famous titles aside for a few minutes. I want to make the case for {t}, the {y} film from {d} that deserves a longer conversation than it usually gets.",
    "What do you do with a film that asks for attention instead of demanding it? In the case of {t}, released in {y}, too many people did nothing at all.",
]

HOOK_PROMISES = [
    "This is the idea we are going to test. {thesis} Stay with me, because the evidence is in the details.",
    "My claim is simple to state and harder to prove. {thesis} Let's see if it holds.",
    "One sentence has been sitting at the top of my notes for this one. {thesis} Everything that follows is an attempt to back that up.",
    "So here is the argument, up front. {thesis} By the end you can decide whether I have earned it.",
    "The short version of this whole essay fits in a line. {thesis} The long version is far more interesting.",
]

PREMISE_INTROS = [
    "The setup, with no twists given away. {overview}",
    "Here is all you need before watching, and nothing more. {overview}",
    "Let's keep the surprises intact and stick to the starting point. {overview}",
    "The premise is quick to describe, and I will stop well before the turns. {overview}",
    "First, the ground we are standing on, spoiler free. {overview}",
]

PREMISE_REACTIONS = [
    "That is the doorway. What matters is how quickly it stops feeling like a premise and starts feeling like a problem that belongs to someone.",
    "On paper that could lead to a dozen ordinary films. The difference is in which part of it the story decides to care about.",
    "Read it again and you will notice there is a personal problem folded inside the speculative one. Keep an eye on both.",
    "It sounds tidy when you summarize it. It does not stay tidy, and that is as much as I will say about the plot.",
    "If that is enough to interest you, pause here, watch the film, and come back. The rest of this will mean more.",
    "Notice how much is left open there. A premise like this one is really a set of questions waiting for a person to ask them.",
]

OVERLOOKED_INTROS = [
    "So what went wrong with the audience? {why}",
    "Why did it slip past so many people? {why}",
    "The reason it stayed under the radar is not much of a mystery. {why}",
    "Now the awkward part, the reception. {why}",
    "How does a film like this get missed? {why}",
]

OVERLOOKED_REACTIONS = [
    "First impressions are stubborn. Once a film is filed under the wrong label, it can take years for anyone to open the drawer again.",
    "None of that tells you whether the film is good. It only tells you how many people were in a position to find out.",
    "Release context fades, though. Today it sits in a library next to everything else, and it can finally be judged on its own terms.",
    "That is how reputations get made, by timing and packaging, long before anyone sits down to argue about the work.",
    "It is worth separating two questions here. Did it find an audience, and did it deserve one? Only the first has been settled.",
]

EXPECTATION_PARAGRAPHS = [
    "Expectation matters more than we like to admit. A viewer who arrives for a {sg} will forgive a slow scene. A viewer who was promised something else will spend that scene checking the time. {t} needs the first kind of viewer.",
    "There is also the problem of description. Try to explain a {sg} to a friend in one line and you will either flatten it or spoil it. Films like {t} travel by recommendation, and recommendation is slow.",
    "Science fiction is an easy genre to sell and a difficult one to sell accurately. The image on the poster is usually the least interesting thing in the film, and that mismatch can follow a title like {t} for years.",
    "Films in this corner of the genre also ask for something unfashionable, your full attention. Half-watched, {t} will look thin. Give it a dark room and no phone, and you are watching a different film.",
]

CONCEPT_SPOILER_NOTES = [
    "From here on I will talk about ideas and structure, and a few observations touch later scenes. If you want to go in completely blind, this is your exit.",
    "A quick warning before we go deeper. I will not walk through the plot, but some details from later in the film do come up.",
    "Now we get to the machinery. This is not a plot summary, though some of the design, including late choices, will be on the table.",
]

NOTE_COMMENTS = [
    "That is the sort of decision you feel before you can explain it, which is usually a good sign.",
    "It sounds like a small thing. Small things are how a film convinces you that somebody was paying attention.",
    "Hold on to that one while you watch, because it colors the scenes around it as well.",
    "I keep coming back to this point, because it tells you what the film thinks is important.",
    "Take that away and you would still have a plot. I am not sure you would still have this film.",
    "Once you have noticed it, the rest of the film starts to arrange itself differently.",
    "This is where a second viewing pays off, since the first time through you are too busy following events.",
    "Plenty of films would have underlined that with a speech. It lands better when you find it yourself.",
    "It also says something about confidence, about knowing which details carry weight and which are noise.",
    "Put that next to the premise and you can see the argument of the film taking shape.",
    "You could build an entire video around that single choice, and I was tempted to.",
    "That gives the audience something concrete to hold while the larger idea does its work.",
]

NOTE_INTROS = [
    "Let's get specific. {note}",
    "Here is the first thing in my notebook. {note}",
    "Now look at the details. {note}",
    "There is another layer to this. {note}",
    "Next observation. {note}",
    "Something else worth flagging. {note}",
    "This is a detail I would not want you to miss. {note}",
    "Add this to the picture. {note}",
    "One more from the notebook. {note}",
    "Consider this as well. {note}",
]

KEYWORD_PARAGRAPHS = [
    "You can see the spread of ideas in the way viewers tag it. On TMDb the keywords include {kw}. That is a useful map. It tells you which conversations people were having after the credits, and how far they had drifted from the marketing.",
    "Look up its TMDb keywords and you find {kw}. Read as a list, it is almost a summary of the film's obsessions. The question I would ask is which of those is the subject, and which are only the scenery.",
    "The community on TMDb files this one under {kw}. Labels are blunt tools, but put several together and a shape appears. {t} sits where those ideas overlap, and that overlap is harder to advertise than any one of them.",
]

CRAFT_CREW = {
    "both": [
        "On the craft side, two names deserve credit. {dp} is the cinematographer, and {mu} wrote the music. Try one scene with your attention only on the light, then another only on the sound. You will learn how much of the mood was never in the dialogue.",
        "Image and sound carry a lot of weight in this kind of story. Here the photography is by {dp} and the score is by {mu}. Notice when the two agree with each other, and, more interesting, when one of them seems to know something the other is hiding.",
        "The camera belongs to {dp}. The music belongs to {mu}. Between them they decide how much air you get in each scene, and in a {sg}, controlling the air is most of the job.",
    ],
    "dp": [
        "The cinematography is by {dp}. Pick any scene and look at where the light comes from, and at what is left in shadow. In a {sg}, what the camera declines to show you is a form of storytelling.",
        "Credit the camera work to {dp}. Watch the distance between the lens and the faces. When that distance changes, the film is usually telling you who has lost control of the situation.",
    ],
    "mu": [
        "The music is by {mu}. Listen for where it stops. A score shapes tension by its absence as much as by its volume, and in a {sg} the silence is often the part you remember.",
        "The score comes from {mu}. Try to catch the moments when it enters slightly before anything happens on screen. That half second is the film leaning over to warn you.",
    ],
}

CAST_PARAGRAPHS = [
    "Then there are the performances. {cast}. A concept like this collapses if the actors treat it as a concept. Watch how they listen, not only how they speak, because belief in an impossible situation is built in the reactions.",
    "None of this works without people to anchor it. {cast}. The job for a cast in this genre is strange. They have to make the unreal feel routine, and then make the routine feel as if it is about to give way.",
    "Look at who is carrying it. {cast}. Speculative cinema asks actors to respond to things that were not in the room. The measure of the work is whether you ever stop to think about that while watching.",
]

DIRECTION_PARAGRAPHS = [
    "And a word about {d}. Directing a {sg} means deciding, shot by shot, how much the audience is allowed to know. Too much and the tension dies. Too little and people give up. Follow {t} as a sequence of those decisions and it becomes a small lesson in control.",
    "{d} has to solve the problem every {sg} faces, which is how to make an idea visible. Ideas do not photograph. Faces, rooms, and objects do. So when {t} lingers on something ordinary, assume there is a reason, and ask what it is standing in for.",
    "It helps to think about what {d} chooses to leave out. Every film is partly made of the scenes nobody shot. When {t} jumps over something you expected to see, treat that gap as information, because it usually tells you where the real focus is.",
]

RUNTIME_LINES = [
    "It runs {rt} minutes, so the commitment is one evening.",
    "At {rt} minutes, it deserves a single uninterrupted sitting.",
    "You will need {rt} minutes and, ideally, a dark room.",
]

TAGLINE_PARAGRAPHS = [
    "The official tagline reads, {tag} It is a piece of marketing, but try it again after the film. Some lines change meaning once you know what they were pointing at.",
    "Even the tagline is worth a second look. {tag} Before the film, it sounds like a hook. Afterward, ask yourself whether it was a promise, a warning, or a misdirection.",
]

AUDIENCE_PARAGRAPHS = [
    "Who is this for? If you want constant motion and every answer delivered on schedule, there are easier choices. If you like leaving a film with an argument still running in your head, {t} belongs on your list.",
    "Should you watch it? If you enjoy {sg} stories that leave you some of the work, yes. If you need every thread tied, go in knowing that, and you may still come out impressed.",
    "I would not recommend {t} to everybody, and I mean that as a compliment. It has a specific audience, and if you have watched this far, there is a fair chance you are in it.",
]

SCORE_PARAGRAPHS = [
    "Time for the Subtext Orbit scorecard. It starts from the audience rating and adjusts for what this channel cares about. The strongest mark goes to {hi}, at {hiv}. The lowest is {lo}, at {lov}. That averages to {avg}, and the verdict is {v}.",
    "On to the scorecard, which weighs the general audience score against our own priorities. {t} does best in {hi}, with {hiv}. It gives up some ground in {lo}, with {lov}. Overall that is {avg} out of ten. Verdict, {v}.",
    "Let's put numbers on it, knowing that numbers are a blunt instrument. {hi} leads with {hiv}. {lo} trails with {lov}. The average lands at {avg} out of ten, which on this channel means {v}.",
]

SIMILAR_PARAGRAPHS = [
    "If it works for you, keep going. TMDb points viewers of this film toward {sim}. Watch one of them in the same week, and compare what each does with a similar kind of pressure.",
    "Where to go next? Good companions, going by TMDb recommendations, are {sim}. They are not copies of each other, and that is the point. The differences will sharpen what you think about {t}.",
    "For a double feature, the TMDb recommendations suggest {sim}. Put any of them beside {t} and you will start seeing choices that were invisible when you watched it alone.",
]

CLOSINGS = [
    "That is the case for {t}. If you have seen it, tell me which scene stayed with you, and whether I have been too kind. This has been Subtext Orbit.",
    "So, has {t} been overlooked, or fairly judged? Make your argument in the comments. And if there is another film that deserves this treatment, name it. This is Subtext Orbit.",
    "File closed on {t}, at least until the next rewatch. Subscribe if you want another overlooked title in your orbit, and tell me what I missed. Thank you for watching Subtext Orbit.",
    "Give {t} an evening and then come back to disagree with me. That is what the comments are for. This was Subtext Orbit, and there is always another film waiting in the dark.",
]

TITLES_GENERAL = [
    "{t} ({y}): The Sci-Fi Film Too Many People Skipped",
    "Why {t} ({y}) Deserves a Second Look",
    "{t} ({y}) Came and Went. It Shouldn't Have",
    "What Everyone Missed About {t} ({y})",
    "The Case for {t} ({y})",
    "You Scrolled Past {t} ({y}). Go Back",
    "{t} ({y}), Reconsidered",
    "Has {t} ({y}) Been Judged Fairly?",
    "{t} ({y}) Is Better Than Its Reputation",
    "The Quiet Intelligence of {t} ({y})",
    "Give {t} One Evening. Here's Why",
]

TITLES_FAMILY = {
    "time_loop": ["{t}: The Time Trap Nobody Warned You About", "How {t} Turns Time Into a Cage", "{t} ({y}) and the Price of Another Try", "The Loop Inside {t}, Explained Without Spoilers", "{t}: Every Second Is Evidence", "Don't Blink During {t} ({y})"],
    "quantum": ["{t}: Which Reality Would You Choose?", "The Moral Problem Hiding in {t} ({y})", "{t} ({y}) and the Life You Didn't Live", "How {t} Makes You Doubt What's Real", "{t} ({y}) Asks Who Gets to Be Real", "The Small Error at the Heart of {t}"],
    "ai_cyberpunk": ["{t}: Who Really Owns Your Body?", "The Machine Question Inside {t} ({y})", "{t} ({y}) Is Cyberpunk With Consequences", "What {t} Understands About Control", "{t} ({y}): Where Does the Person End?", "The Price of Control in {t} ({y})"],
    "dystopia": ["{t}: A Dystopia That Feels Too Close", "The System in {t} Works Perfectly. That's the Horror", "{t} ({y}) Saw the Line Between Us", "How {t} Builds a Cruel World Without a Lecture", "Who Is the World of {t} Built For?", "{t} ({y}) and the Cost of Hope"],
    "first_contact": ["{t}: The Strangest Thing Here Is Us", "How {t} Films the Unknown", "{t} ({y}) and the Problem of First Contact", "What {t} Refuses to Explain", "{t} ({y}): Contact Without a Dictionary", "Who Controls the Story in {t}?"],
    "cosmic_horror": ["{t}: Horror That Doesn't Know You Exist", "How {t} Films the Impossible", "{t} ({y}) and the Door You Shouldn't Open", "Why {t} Gets Under Your Skin", "{t} ({y}) Doesn't Care If You Understand", "The Quiet Before the Dread in {t}"],
    "space": ["{t}: Space Was Never the Scary Part", "The Loneliest Idea in {t} ({y})", "{t} ({y}) and the Cost of the Mission", "How {t} Turns Distance Into Dread", "{t} ({y}): Nobody Is Coming to Help", "What They Left Behind in {t} ({y})", "{t}: Suspense Measured in Oxygen"],
    "general": ["{t}: One Impossible Thing, Taken Seriously", "The Human Problem Inside {t} ({y})", "How {t} Keeps the Impossible Personal", "{t} ({y}) and What Power Reveals", "{t} ({y}): Wonder First, Consequences Later", "The Moment Someone Could Have Stopped in {t}"],
}

THUMB_HOOKS = {
    "time_loop": ["TIME IS THE TRAP", "NO WAY OUT", "IT ALREADY HAPPENED", "ONE MORE TRY"],
    "quantum": ["WHICH ONE IS REAL?", "REALITY SLIPS", "CHOOSE ONE LIFE", "DON'T TRUST MEMORY"],
    "ai_cyberpunk": ["WHO OWNS YOU?", "STILL HUMAN?", "BUILT TO OBEY", "CONTROL HAS A PRICE"],
    "dystopia": ["THE SYSTEM WORKS", "KNOW YOUR PLACE", "TOO CLOSE TO HOME", "WHO GETS TO LIVE?"],
    "first_contact": ["NOT HUMAN", "THEY ARE WATCHING", "WHAT DID THEY SEE?", "WE ARE THE ALIENS"],
    "cosmic_horror": ["DON'T LOOK CLOSER", "IT DOESN'T CARE", "NOTHING IS NORMAL", "WRONG DOOR"],
    "space": ["NO RESCUE COMING", "TOO FAR FROM HOME", "ALONE OUT THERE", "THE LONG SILENCE"],
    "general": ["YOU MISSED THIS", "POWER REVEALS", "SEEN TOO LATE", "LOOK AGAIN"],
}

# Scorecard emphasis per family: Concept, Mind-Bend, Pacing, Rewatch
SCORE_OFFSETS = {
    "time_loop": (0.3, 0.6, 0.0, 0.5),
    "quantum": (0.5, 0.6, -0.1, 0.4),
    "ai_cyberpunk": (0.5, 0.2, 0.3, 0.1),
    "dystopia": (0.6, 0.0, 0.3, 0.2),
    "first_contact": (0.5, 0.4, -0.2, 0.3),
    "cosmic_horror": (0.4, 0.5, 0.2, 0.0),
    "space": (0.5, 0.1, 0.0, 0.2),
    "general": (0.4, 0.1, 0.2, 0.2),
}
