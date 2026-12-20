# Method section, first draft

Draft of 2026-12-19. Describes only what exists in the repository. Parts not yet run are marked.

## 4.1 Reference satellites

We collected 21 CubeSats of 3U or 6U that reached low Earth orbit between 2012 and 2021, in three groups. Seven were
used while developing the tool (the tuned set). Two were held out on 1 December 2026. Twelve were collected on
19 December 2026 from mission pages we had not used, and their records were committed to version control before the
tool was run on any of them. For each satellite we recorded size, mass, orbit, solar power, battery energy, average
load, attitude control class, propulsion, and whether it operated, each with the quoted sentence from its source. A
value the source does not state is recorded as missing and is not scored. Nineteen of the 21 have a stated mass and 17
a stated attitude control class.

A further ten satellites were collected the same day and sealed: no design has been generated for them. They are
reserved for scoring the next version of the tool.

## 4.2 Mission sentences

For each satellite one author wrote a single sentence stating what a customer would know before design begins: the
size, what the payload does, the orbit, and any payload mass, power or mission length the source states. Sentences
do not name the satellite, its builder or its parts. The author had read the source pages, so the sentences are not
blind to the outcome; section 7 discusses this. The 21 sentences were shuffled and given neutral identifiers.

## 4.3 Designers

**A, the fixed picker.** The tool's rule-based reader and part picker with its fix loop. It is deterministic: 13 test
sentences designed twice under different hash seeds gave identical part lists and layouts.

**B, an agent with the tools (not yet run).** A language model given the sentence, the catalog, and the tool's
checks as callable functions (power, thermal, orbit life, link, mass). It returns a part list.

**C, an agent alone (not yet run).** The same model, sentence and catalog, with no checks to call.

B and C work in a copy of the repository from which version history, the reference data, all results and all
documents naming the satellites have been removed. A script builds the copy and searches it for every satellite's
name; a run is valid only if the search returns nothing. An early version of the copy included figures that named
the satellites, which text search could not detect; images are now excluded and inspected by hand. Each run is a new
session with web search and memory off. Each sentence is run three times per agent.

## 4.4 Scoring

One script scores every part list the same way. The tool computes the design's mass and budgets from the part list,
so all three designers are measured by one set of calculations. Where a designer supplies no payload, the tool's
default payload for that sentence is used for all three, because the catalog holds few science instruments and the
payload is then not what is being compared.

Measures: the ratio of design to flown for mass, solar power, battery energy and average load; whether the attitude
control class, propulsion and deployable panels match; and the number of the tool's checks that fail. "Within 30 %"
uses the ratio rounded to two places. Results are reported separately for the tuned set and the never-seen sets,
since the picker's rules were fitted to the former.

## 4.5 Reference uncertainty

Flown masses were checked against a second public reference. The two agreed within 10 % for 8 of 18 satellites. For
the two largest disagreements a third source, from the mission team or the bus builder, matched the first reference.
We report medians over sets rather than single ratios, and give results against both references.

## 4.6 What was fixed in advance

Committed before the corresponding runs: the twelve held-out records and sentences; the prompts for B and C; the
scoring script; and the rule that every run is reported. No rule in the picker was changed after the held-out runs.
