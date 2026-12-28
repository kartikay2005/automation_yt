"""Additional scripted history episodes, with scene references to the listed sources."""


def scene(visual, headline, marker, body, source, narration, **details):
    return dict(visual=visual, headline=headline, marker=marker, body=body,
                source=source, narration=narration, **details)


FLIGHT = "Why the Wright brothers' 1903 telegram got the flight time wrong"
CHARTER = "How 50 signatures led to 51 founding members of the United Nations"
MOON = "Why only one part of Apollo 11 came back to Earth"
GPS = "How a policy change made civilian GPS more accurate in May 2000"

EPISODES = {
    GPS: {
        "title": "The night GPS got more accurate", "date": "MAY 2000",
        "sources": [
            {"name": "US Forest Service", "url": "https://www.govinfo.gov/content/pkg/GOVPUB-A13-PURL-gpo246202/pdf/GOVPUB-A13-PURL-gpo246202.pdf"},
            {"name": "US Commerce Department", "url": "https://archive.gps.gov/systems/gps/modernization/sa/daley/"},
            {"name": "GPS.gov", "url": "https://archive.gps.gov/systems/gps/modernization/sa/benefits/"},
        ],
        "scenes": [
            scene("accuracy", "Why did the circle shrink?", "CIVILIAN GPS",
                  "A policy decision changed civilian GPS accuracy.", 0,
                  "How did civilian GPS get more accurate overnight? In May two thousand, the United States switched something off."),
            scene("document", "The error was deliberate", "SATELLITE TIMING",
                  "Selective Availability", 1,
                  "It was called Selective Availability. The system deliberately introduced errors into satellite timing, making civilian positions less precise."),
            scene("compare", "Why add an error?", "THE POLICY",
                  "Military navigation had an advantage in a crisis.", 1,
                  "The aim was to give the United States and its allies a navigation advantage in a conflict.",
                  left="Civilian signal", right="Military advantage"),
            scene("accuracy", "Same scale, smaller radius", "PREDICTED ERROR",
                  "Officials predicted a change from 100 metres to about 20.", 2,
                  "Watch the circle around the same point. Officials predicted a change from a hundred metres of error to about twenty.", reveal=True),
            scene("stat", "What changed that night?", "THE DECISION",
                  "The US switched off Selective Availability.", 0,
                  "Your receiver could stay exactly where it was. What changed was the signal reaching it. The deliberate error was gone.",
                  value="May 2000"),
        ],
    },
    FLIGHT: {
        "title": "The two seconds lost in a telegram", "date": "17 DEC 1903",
        "sources": [
            {"name": "National Park Service", "url": "https://www.nps.gov/places/3-four-powered-flights.htm"},
            {"name": "Library of Congress", "url": "https://www.loc.gov/item/mcc.061/"},
        ],
        "scenes": [
            scene("stat", "A telegram lost two seconds", "THE MESSAGE",
                  "The wire reported a flight of 57 seconds.", 1,
                  "How did a telegram lose two seconds? The Wright brothers timed their longest flight at fifty-nine seconds. Their father read fifty-seven.",
                  value="57 SEC"),
            scene("timeline", "Four flights in one day", "THE EXPERIMENT",
                  "The Flyer rolled along a rail over the sand.", 0,
                  "On December seventeenth, nineteen oh three, the brothers used a rail to launch their airplane over soft sand. The first flight lasted twelve seconds.",
                  points=["Launch rail", "Lift off", "120 feet"]),
            scene("distances", "How far did they fly?", "DISTANCE IN FEET",
                  "The last flight went over seven times as far as the first.", 0,
                  "That first flight covered a hundred and twenty feet. The next two reached a hundred and seventy-five, then two hundred feet."),
            scene("stat", "Almost a minute in the air", "THE RECORD",
                  "Wilbur covered 852 feet in 59 seconds.", 0,
                  "On the fourth try, Wilbur stayed in the air for fifty-nine seconds and traveled eight hundred and fifty-two feet.", value="59 SEC"),
            scene("telegram", "The error was on the wire", "THE TRANSMISSION",
                  "The message even misspelled Orville's name.", 1,
                  "The two seconds disappeared in transmission. The telegram even got Orville’s name wrong. Look at the signature. It reads Orevelle."),
        ],
    },
    CHARTER: {
        "title": "The missing signature at the UN", "date": "1945",
        "sources": [
            {"name": "United Nations Library", "url": "https://research.un.org/en/unmembers/founders"},
            {"name": "US National Archives", "url": "https://www.archives.gov/milestone-documents/united-nations-charter"},
            {"name": "United Nations", "url": "https://www.un.org/en/about-us/history-of-the-un/san-francisco-conference"},
        ],
        "scenes": [
            scene("compare", "Who was the UN’s 51st founder?", "THE PUZZLE",
                  "Fifty countries signed in June. The UN had 51 founders.", 0,
                  "Fifty countries signed. So why fifty-one founders?",
                  left="50 signed in June", right="51 founders"),
            scene("document", "One space stayed empty", "SAN FRANCISCO",
                  "United Nations Charter / 26 June 1945", 1,
                  "On June twenty-sixth, nineteen forty-five, representatives of fifty countries signed the United Nations Charter in San Francisco."),
            scene("signature", "Room for one more", "THE MISSING SIGNATURE",
                  "The organizers left space for Poland.", 2,
                  "But the organizers left space for one more signature. The country they were waiting for was Poland."),
            scene("timeline", "Why the delay?", "THE CONFERENCE",
                  "Poland had no generally recognized government at the time.", 2,
                  "At the time of the conference, Poland had no generally recognized government. Two days after the signing, a government was announced.",
                  points=["26 June / Signing", "28 June / Government announced"]),
            scene("members", "Count the founders", "15 OCTOBER 1945",
                  "Poland signed on 15 October 1945.", 0,
                  "Poland signed on October fifteenth. So fifty counts the countries that signed in June. Fifty-one counts all the founding members."),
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
                  "Which part of Apollo eleven came home? Only one part of the spacecraft returned to Earth. It never touched the Moon's surface."),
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
