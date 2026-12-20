# Related work: a first pass

Collected on 2026-12-19 from web searches, not from a database search. Every entry was seen today as a title page,
abstract or publisher page; where only part of an entry was seen, it says so. One line on what each did, one on how
T2S differs. This is a starting list for a paper's related-work section, not a survey.

## Where T2S sits, in one paragraph

Three bodies of work meet here. Work on language models for engineering design mostly generates one part's CAD from
text and scores it by geometry, or benchmarks models on design questions with a simulator as judge. Work on AI for
space mission design mostly helps experts find knowledge or manage requirements in concurrent design sessions. Work on
automated satellite design mostly optimises a layout or a parts selection for one mission with an evolutionary
method. In what was found today, none takes a plain sentence to a whole satellite (parts, budgets, layout, structure)
and then scores the result against satellites that flew, with a held-out set. That comparison, and the practice of
reporting what fails, is the part of T2S that looks new. It is also the part with the weakest numbers (see
`v6/experiments/2026-12-19/set2/RESULTS.md`), which is a reason to publish it carefully, not a reason to hide it.

## A. Language models and agents for engineering design

| # | Work | What it did | How T2S differs |
|---|---|---|---|
| 1 | Makatura et al., "How Can Large Language Models Help Humans in Design and Manufacturing?", 2023, [arXiv:2307.14377](https://arxiv.org/pdf/2307.14377); part 2 in Harvard Data Science Review, 2024 | Probed GPT-4 across the design and manufacturing workflow: text to specification, design variations, performance, manufacturing instructions | T2S is one domain end to end with fixed checks, and reports against real hardware |
| 2 | Guo et al., "Toward Engineering AGI: Benchmarking the Engineering Design Capabilities of LLMs" (EngDesign), NeurIPS 2025 Datasets and Benchmarks, [arXiv:2509.16204](https://arxiv.org/html/2509.16204v2) | Design tasks in nine engineering domains, each judged by an executable pipeline such as SPICE or finite elements | Same idea of a simulator as judge. T2S adds flown hardware as ground truth for one domain |
| 3 | Massoudi and Fuge, "Agentic Large Language Models for Conceptual Systems Engineering and Design", 2025, [arXiv:2507.08619](https://arxiv.org/abs/2507.08619v1) | Compared a nine-role multi-agent system with a two-agent loop on the conceptual design of a water filtration system; requirement coverage stayed under 20 % | The closest in question to the three-designer experiment. T2S compares agent against a fixed picker and against no tools, and scores against flown systems |
| 4 | Khan et al., "Text2CAD: Generating Sequential CAD Designs from Beginner-to-Expert Level Text Prompts", NeurIPS 2024 (seen as a citation) | Text to a parametric CAD sequence for one part | T2S chooses and places bought parts; it generates almost no new geometry |
| 5 | Wang et al., "Text2CAD-Bench", 2026, [arXiv:2605.18430](https://arxiv.org/abs/2605.18430) | 600 curated text-to-CAD cases over four levels of complexity | Benchmark of geometry generation, single parts |
| 6 | "CADTestBench", 2026, [arXiv:2605.07807](https://arxiv.org/pdf/2605.07807) (authors not seen) | Judges text-to-CAD with executable tests of geometric and topological requirements, and uses the tests to guide generation | Same stance as T2S: the checks decide, and the generator is steered by them |
| 7 | "MUSE: Benchmarking Assembly Structure and Interface Geometry in Multi-Component Text-to-CAD Generation", 2026, [arXiv:2605.28579](https://arxiv.org/pdf/2605.28579) (authors not seen) | Multi-part assemblies judged on structure and interfaces by a rubric-based vision model | Assemblies of generated parts; T2S assembles catalog parts and checks by computation |
| 8 | "Text-to-CadQuery: Automating CAD Model Generation from Text with Scalable Large Language Models", 2025, [arXiv:2505.06507](https://arxiv.org/pdf/2505.06507) (authors not seen) | Fine-tuned models that write CadQuery code from text | Single parts |
| 9 | de Curtò, Guillén and de Zarzà, "Foundation Models for Automatic CAD Generation", 2026, [arXiv:2607.05573](https://arxiv.org/abs/2607.05573) | 97 mechanical design problems, with a vision model critiquing each round | Single parts |

## B. AI for space mission design

| # | Work | What it did | How T2S differs |
|---|---|---|---|
| 10 | Aldea Velayos, "Development and assessment of a computation engine module for an LLM-enhanced spacecraft design assistant", TU Munich, 2024, [PDF](https://mediatum.ub.tum.de/doc/1755552/1755552.pdf) | Paired GPT-4 with spacecraft design functions for Earth-observation CubeSats; eight simulated missions, ten runs each, compared with GPT-4 alone for stability | **The closest found.** It measures run-to-run stability of orbit and payload parameters. T2S goes on to parts, layout and structure, and compares with flown satellites |
| 11 | Berquand et al., "Towards an artificial intelligence based design engineering assistant for the early design of space missions", IAC 2018, [Strathclyde](https://strathprints.strath.ac.uk/65924/) | An expert system and knowledge graph to reuse past studies in ESA concurrent design sessions | Knowledge retrieval for experts; no design is produced |
| 12 | Murdaca et al., "Artificial intelligence for early design of space missions in support of concurrent engineering sessions", SECESA 2018, [Strathclyde](https://strathprints.strath.ac.uk/id/eprint/65763) | Early version of the same assistant | As above |
| 13 | Maestro Redondo et al., "Implementation of an AI-Powered Digital Assistant to Support Space System Engineering Activities", CEAS Space Journal, 2025, [PDF](https://strathprints.strath.ac.uk/95290/1/Redondo-etal-2025-Implementation-of-an-AI-powered-digital-assistant_-CEAS.pdf) | An assistant for requirements work in space systems engineering | Requirements management, not design synthesis |
| 14 | "Automated Space Mission Design Concepts Generation with Reinforcement Learning" (AI for Concurrent Engineering, ESA; abstract only, authors not seen), [abstract](https://indico.esa.int/event/407/contributions/7391/attachments/4794/7316/1730%20-%20Abstract%20-%20Automated%20Space%20Mission%20Design%20Concepts%20Generation%20with%20Reinforcement%20Learning.pdf) | Reinforcement learning to select components for a system that meets a team's requirements | Learns a selector; T2S uses stated rules that a reader can audit. Worth reading in full |
| 15 | Salvemini et al., "Enhancing concurrent engineering for space mission design with task prioritization and large language models", SECESA 2024, [PoliTO](https://iris.polito.it/handle/11583/2996284) | Language models for retrieval inside a company's concurrent engineering sessions | Supports a team's process; no design is produced |
| 16 | Maranto, "LLMSat: A Large Language Model-Based Goal-Oriented Agent for Autonomous Space Exploration", 2024, [arXiv:2405.01392](https://arxiv.org/abs/2405.01392v1) | A language model as the high-level controller of a simulated spacecraft | Operations, not design |
| 17 | Campanelli and Hiebl, "Conceptual Use and Architecture of LLM-Agents in Satellite Operations", SpaceOps 2025, [DLR](https://elib.dlr.de/222447/1/DLR-GK-RBT-SpaceOps-2025-ID-118-Paper-v3.pdf) | Agents that watch telemetry and propose responses, with a person in the loop | Operations, not design |

## C. Automated satellite design and layout

| # | Work | What it did | How T2S differs |
|---|---|---|---|
| 18 | Kalita and Thangavelautham, "Automated Design of CubeSats using Evolutionary Algorithm for Trade Space Selection", Aerospace 7(10):142, 2020, [MDPI](https://mdpi.com/2226-4310/7/10/142) | Chose off-the-shelf parts for a 3U Earth-observing CubeSat as a knapsack problem solved by an evolutionary algorithm | **The closest on part selection.** One mission type and an optimiser; whether it was checked against a flown satellite was not seen. T2S starts from a sentence, covers many mission types, packs a layout, and compares with flown satellites |
| 19 | Zhang et al., "Engineering-Oriented Layout Optimization and Trade-Off Design of a 12U CubeSat with In-Orbit Validation", Aerospace 12(6):506, 2025, [MDPI](https://mdpi.com/2226-4310/12/6/506) | Layout of one real 12U with a greedy start and NSGA-III, on mass properties, heat and interference, validated in orbit | A deeper layout method on one satellite, with flight validation T2S does not have |
| 20 | Cuco, de Sousa and Silva Neto, "A multi-objective methodology for spacecraft equipment layouts", Optimization and Engineering, 2015, [Springer](https://link.springer.com/article/10.1007/s11081-014-9252-z) | CAD plus multi-objective optimisation of equipment on spacecraft panels: mass, inertia, thermal | Layout only, larger spacecraft |
| 21 | Gamot et al., "Hidden-Variables Genetic Algorithm for Variable-Size Design Space Optimal Layout Problems with Application to Aerospace Vehicles", 2022, [arXiv:2212.11011](https://arxiv.org/abs/2212.11011); and the same group's two-level assignment and layout method, Applied Sciences 14(18):8120, 2024, [MDPI](https://mdpi.com/2076-3417/14/18/8120) | Layout where the number of components is itself a variable, on a satellite module | Layout research; T2S uses simpler packers and a certifier |
| 22 | Sun and Teng, "Optimal layout design of a satellite module", Engineering Optimization 35(5), 2003 (seen as a citation) | The classic satellite module layout problem | Background for the packing step |
| 23 | "Optimum Placement of Satellite Components with Genetic Algorithms", Small Satellite Conference 2005, [USU](https://digitalcommons.usu.edu/smallsat/2005/all2005/71) (authors not seen) | Grid-based placement of boxes with a genetic algorithm | Early version of the packing step |
| 24 | Alharam, "Linear CubeSat Center of Gravity Optimization", AEC 2021, [PDF](https://psaa.meil.pw.edu.pl/AEC2021/Papers/AEC_2021_070_Alharam_Aysha.pdf) | Ordering units along a CubeSat's long axis to meet the centre-of-mass limit | T2S's stack-of-slices model does this as one part of the layout |

## D. Why the checks matter

| # | Work | What it says | Use in T2S |
|---|---|---|---|
| 25 | Swartwout, "Reliving 24 Years in the Next 12 Minutes: A Statistical and Personal History of University-Class Satellites", Small Satellite Conference 2018, SSC18-WKVIII-03, [PDF](https://core.ac.uk/download/220135965.pdf); and his "CubeSats and Mission Success" updates at NASA's Electronics Technology Workshop, [2016](https://nepp.nasa.gov/workshops/etw2016/talks/14TUE/20160614-0900-Swartwout-etw2016.pdf), [2017](https://nepp.nasa.gov/docs/etw/2017/28-JUN-WED/0900%20-%20swartwout%20etw%202017.pdf) | Success rates of university satellites are poor, and he grades each mission on a scale from launched to primary mission complete | The motivation for a tool that says what it has not checked. His status scale could grade the "worked" field of the flown sets |
| 26 | Bouwmeester et al., TU Delft, a CubeSat reliability study (title not seen), [repository](https://repository.tudelft.nl/file/File_5887006b-0010-4bf3-bf7d-027a85912bfb?preview=1) | Cites that a quarter of university-class missions are dead on arrival, and that a third of failed early CubeSats were never heard from | Same motivation. Read in full before citing |

## E. People designing with AI (the advising lab's field)

| # | Work | What it did | Why it matters here |
|---|---|---|---|
| 27 | Ma, Moore, Shyam, Villarrubia, Goucher-Lambert and Brubaker, "Human-AI Collaboration Among Engineering and Design Professionals: Three Strategies of Generative AI Use", ASME IDETC 2024, DETC2024-143560, [lab page](https://codesign.berkeley.edu/papers/ma-genai-idetc) | Followed a NASA design team and found three ways professionals used generative AI: close co-design, selective delegation, minimal use | From the advising lab, at IDETC. The three-designer experiment is the same question asked of the tool side: what changes when the agent has checks |
| 28 | Guo, Borghini, Goucher-Lambert and Baudoux, "Human-Gen AI Co-Design: Exploring Factors Impacting Trust Calibration", ASME IDETC 2025, [lab page](https://codesign.berkeley.edu/papers/guo-trust) | What moves a designer's trust during co-design with a generative system | T2S's "certified, fails, no data, not checked" labels are a trust-calibration device. A user study in spring could test that |
| 29 | "Generative Design: Reframing the Role of the Designer in Early-Stage Design Process", Journal of Mechanical Design 145(4), 2023, [record](https://par.nsf.gov/biblio/10475562-generative-design-reframing-role-designer-early-stage-design-process) (authors not seen) | How generative design tools change what designers do early on | Framing for "the agent as the designer, the person as the reviewer" |

## F. Standards and practice already used in the code

These are cited with their rules in `v6/docs/DESIGNER.md`: the CubeSat Design Specification, the PC/104 specification,
NASA's CubeSat 101, GEVS, AIAA S-120A mass margins, Rawson's Georgia Tech integration guide, the University Nanosat
Program workshops, Miller's AFIT thesis on a 12U chassis, the ISISPACE structure pages and the MinXSS paper.

## What to do with this list

- Read 3, 10, 14 and 18 in full first. They decide how the paper states its contribution.
- Do a proper database search (Scopus or Web of Science, and the IDETC and Small Satellite Conference proceedings)
  for: automated CubeSat design, satellite design automation, LLM systems engineering, design agent evaluation.
- Entries marked "authors not seen" or "seen as a citation" need their full reference before they go in a paper.
