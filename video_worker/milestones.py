"""Additional scripted history episodes, with scene references to the listed sources."""


def scene(visual, headline, marker, body, source, narration, **details):
    return dict(visual=visual, headline=headline, marker=marker, body=body,
                source=source, narration=narration, **details)


FLIGHT = "Why the Wright brothers' 1903 telegram got the flight time wrong"
CHARTER = "How 50 signatures led to 51 founding members of the United Nations"
MOON = "Why only one part of Apollo 11 came back to Earth"

EPISODES = {
    FLIGHT: {
        "title": "The two seconds lost in a telegram", "date": "17 DEC 1903",
        "sources": [
            {"name": "National Park Service", "url": "https://www.nps.gov/places/3-four-powered-flights.htm"},
            {"name": "Library of Congress", "url": "https://www.loc.gov/item/mcc.061/"},
        ],
        "scenes": [
            scene("stat", "A telegram lost two seconds", "THE MESSAGE",
                  "The wire reported a flight of 57 seconds.", 1,
                  "The Wright brothers sent their father news of a flight that lasted fifty-nine seconds. His telegram said fifty-seven. What happened?",
                  value="57 SEC"),
            scene("timeline", "Four flights in one day", "THE EXPERIMENT",
                  "The Flyer rolled along a rail over the sand.", 0,
                  "On December seventeenth, nineteen oh three, the brothers used a rail to launch their airplane over soft sand. The first flight lasted twelve seconds.",
                  points=["Launch rail", "Lift off", "120 feet"]),
            scene("distances", "The fourth flight took off", "DISTANCE IN FEET",
                  "The last flight went over seven times as far as the first.", 0,
                  "That first flight covered a hundred and twenty feet. The next two reached a hundred and seventy-five, then two hundred feet."),
            scene("stat", "Almost a minute in the air", "THE RECORD",
                  "Wilbur covered 852 feet in 59 seconds.", 1,
                  "On the fourth try, Wilbur stayed in the air for fifty-nine seconds and traveled eight hundred and fifty-two feet.", value="59 SEC"),
            scene("document", "The error was on the wire", "THE TRANSMISSION",
                  "The message even misspelled Orville's name.", 1,
                  "The brothers walked four miles to send their news. The time changed in transmission. Even Orville's first name came through wrong."),
        ],
    },
    CHARTER: {
        "title": "The missing signature at the UN", "date": "1945",
        "sources": [
            {"name": "United Nations Library", "url": "https://research.un.org/en/unmembers/founders"},
            {"name": "US National Archives", "url": "https://www.archives.gov/milestone-documents/united-nations-charter"},
            {"name": "United Nations", "url": "https://www.un.org/en/about-us/history-of-the-un/preparatory-years"},
        ],
        "scenes": [
            scene("compare", "Who was number 51?", "THE PUZZLE",
                  "Fifty countries signed in June. The UN had 51 founders.", 0,
                  "Fifty countries signed the United Nations Charter in San Francisco. So how did the organization end up with fifty-one founding members?",
                  left="50 signers", right="51 founders"),
            scene("document", "A signature was one step", "SAN FRANCISCO",
                  "Delegates signed the Charter on 26 June 1945.", 1,
                  "On June twenty-sixth, nineteen forty-five, delegates signed the Charter. But a signature alone did not make the agreement take effect."),
            scene("members", "One country signed later", "THE EXTRA SIGNATURE",
                  "Poland signed on 15 October 1945.", 0,
                  "Poland had missed the San Francisco conference. Its signature came later, on October fifteenth. That accounts for the extra founding member."),
            scene("stat", "Five countries held the key", "ARTICLE 110",
                  "All five permanent members had to ratify.", 1,
                  "The Charter required ratification by all five permanent members of the Security Council and a majority of the other signatories.", value="5"),
            scene("timeline", "When the UN began", "THE FOUNDING",
                  "The Charter took effect on 24 October 1945.", 2,
                  "The United Nations officially came into existence on October twenty-fourth, just nine days after Poland added its signature.",
                  points=["26 Jun · Signing", "15 Oct · Poland", "24 Oct · In force"]),
        ],
    },
    MOON: {
        "title": "The part of Apollo 11 that came home", "date": "JUL 1969",
        "sources": [
            {"name": "NASA", "url": "https://www.nasa.gov/missions/apollo/apollo-11-mission-overview/"},
            {"name": "Smithsonian", "url": "https://airandspace.si.edu/sites/default/files/documents/Destination%20Moon%20Fact%20Sheet.pdf"},
        ],
        "scenes": [
            scene("orbit", "Which part came home?", "APOLLO 11",
                  "The capsule that returned never landed on the Moon.", 1,
                  "Only one part of the Apollo eleven spacecraft made it back to Earth. And that part never touched the surface of the Moon."),
            scene("timeline", "Three astronauts set out", "16 JULY 1969",
                  "The crew launched from Cape Kennedy.", 0,
                  "Neil Armstrong, Buzz Aldrin and Michael Collins left Earth on July sixteenth, nineteen sixty-nine. At the Moon, their paths split.",
                  points=["Launch", "Lunar orbit", "Separation"]),
            scene("stat", "Two went down in Eagle", "THE LANDING",
                  "Armstrong and Aldrin collected samples on the Moon.", 0,
                  "Armstrong and Aldrin descended in the lunar module, Eagle. They gathered samples to bring back. But where was their ride home?", value="2"),
            scene("orbit", "One stayed in orbit", "THE COMMAND MODULE",
                  "Michael Collins orbited the Moon in Columbia.", 0,
                  "Collins was circling the Moon in Columbia, the command module. To get home, the other two astronauts had to fly back up and meet him."),
            scene("stat", "One capsule came back", "24 JULY 1969",
                  "Columbia carried all three astronauts and lunar samples.", 1,
                  "Columbia carried all three astronauts and their lunar samples back through Earth's atmosphere. The capsule that missed the landing brought the Moon home.",
                  value="1"),
        ],
    },
}
