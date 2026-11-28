# Judge demo, about six minutes

The judges are the chain. You are not testing them, you are finding where an idea breaks, and they become the experiment.

## Before the judges arrive

- Set `GEMINI_API_KEY` and `ELEVENLABS_API_KEY`, then run `python3 -m whisperchain setup-agent`. It prints a facilitator id and confirms a private conversation link can be issued. Do this on a network you trust, once, before the demo.
- Do one full rehearsal with the real services: the analysis, the voiced debrief, one conversation with the facilitator. Gemini, Groq and Cohere have been called live in testing. ElevenLabs text to speech, Scribe and the voice facilitator have not been run against the real service, so check them first and keep the browser voice as the backup.
- Headphones plugged in, microphone allowed in Chrome, volume checked.
- Have a phone hotspot ready. Venue Wi-Fi sometimes blocks the websocket the facilitator needs. The debrief and the analysis still work without it.
- Keep one finished rehearsal round on the laptop as a backup, and say it is a rehearsal if you show it.
- Pick the number of students in the chain to match the number of judges (3, 4 or 5), before you press "Start a chain".

## Pick an idea that can go wrong

Something short where one verb carries the meaning. For example:

    A fridge moves heat from inside to outside | wrong: makes cold, creates cold, removes cold
    It needs work from the compressor to move heat the wrong way | wrong: needs no energy
    The refrigerant takes in heat as it evaporates and gives it out as it condenses

## Script

1. Hook, 20 seconds. "You are about to be the experiment. We are not scoring you. We are finding where an idea breaks."
2. Consent, 30 seconds. Type the judges' names, tick Gemini and ElevenLabs only if every one of them agrees. If anyone does not, leave both boxes empty and run the whole demo offline, with typed transcripts and the offline comparison.
3. Lecturer, 45 seconds. You record the explanation in about 30 seconds. Nobody sees the key points.
4. Relay, two to three minutes. Press "Screen-free mode". Each judge puts on the headphones in turn, hears only the recording before theirs, then explains it in their own words. The others step back. The laptop screen shows one big button and nothing else.
5. Reconnect, 15 seconds. Say it out loud: "Everything so far stayed on this laptop. With your consent we now go online." Add transcripts here, either typed or with "Transcribe with Gemini".
6. Reveal, one minute. Press "Compare the chain". Walk along the timeline one column at a time. Stop at the outlined cell, the first change, and let the judges react before you play it.
7. Debrief, one minute. "Play voiced debrief". At the end of each line, let the judges argue the test question before you open the expected answer.
8. Challenge and repair, one minute. Say "we disagree about the second one", either to the facilitator or in the challenge box. The challenge waits on screen until the group presses "Apply this verdict". Then the group says a repaired version and you check it.

## The pitch line

"The telephone game and peer discussion tools already exist. We trace meaning through spoken, student-to-student explanations, show the first place it moved, and help the group repair it."

Do not claim it has never been done. Do not claim the AI is always right. Do not claim the whole thing works offline: the exercise and the recordings do, the analysis and the voices do not.

## Questions you will get

- What if the AI is wrong? Replay the recording, set a group verdict, or ask the facilitator to listen again. The group has the last word, and the verdict can be undone.
- Is this assessing students? No scores and no ranking. Steps are numbered so the idea can be traced, nothing else.
- What leaves the laptop? Nothing until consent is recorded and someone presses an analysis or voice button. The Data section lists every call and its size. The offline-only switch blocks all of it.
- What if the lecturer was unclear? If the lecturer's own recording did not carry a point, the offline comparison marks it as such and blames no student.

## Quick look without a room

Press Try the demo on the home page. It loads a four-voice sample chain with a voiced debrief. Student 2 is where "moves heat" turns into "creates heat". Use it to check the screen before you run the real chain. The sample voices are synthetic.
