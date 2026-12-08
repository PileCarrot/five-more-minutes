# Coursework brief and submission checklist

DESE71003 – Sensing and Internet of Things · Module leader: Dr David E Boyle
Coursework = 100% of the module.

> **Deadline: Thursday 10 December 2026, 16:00 (UK), on Canvas.**
> Resubmission before the deadline is allowed; the last upload counts.

Sources: Lecture 1 slides (*"Submission: Report, code & video demonstration due by 4pm on 10/12/2026"*), our notes from the 9 Oct lecture and the Coursework Outline checks on 23 Oct and 10 Nov.
Font, margins, file naming and the exact AI-statement format were **not** re-checked against the latest Outline (v1.2) — confirm on Canvas before submitting.

## Deliverables

| item | requirement |
|---|---|
| Report | PDF, **max 6 pages of body**; must stand on its own |
| Cover | separate page, not counted |
| References | separate, not counted |
| Appendix | allowed, but may not be read: nothing essential goes there |
| Code | accessible link (this repository) |
| Data | accessible link to the collected data |
| Video | **max 5 minutes**, link, shows the working prototype |
| AI use | declared as the module requires |

## Marking

| Sensing — 40% | Internet of Things — 60% |
|---|---|
| at least **two heterogeneous time-series data sources** | a working IoT prototype |
| about **one week** of data collection | data used for interaction, control or actuation |
| data storage | hardware/software integration |
| processing and analysis | evaluation of performance and design quality |
| interpretation of the results | engineering decisions and limitations |

The module leader stressed engineering judgement, design decisions, analysis and discussion, not only "it runs".

## Report plan (6 body pages)

Our own structure, not a required one.

| page | section | content |
|---|---|---|
| — | Cover | names, CIDs, module, project title, links (code, data, video) |
| 1 | Introduction & design rationale | task-initiation problem, "five more minutes" concept, design goals, requirements |
| 2 | Sensing & data acquisition | the two+ data sources, sampling, data schema, storage |
| 3 | Data analysis | time-series plots, behaviour patterns, how the data sets the robot's rules |
| 4 | IoT system architecture | architecture diagram, hardware list, serial protocol, data flow |
| 5 | Prototype & implementation | photos, web UI, state machine, run-through |
| 6 | Evaluation & discussion | functional tests, latency, reliability, limitations, privacy, future work |
| — | References | |

## Checklist

- [ ] Cover page: names, CIDs, module, project title
- [ ] 6-page body that stands on its own
- [ ] References
- [ ] Two heterogeneous time-series data sources, collected and analysed
- [ ] Working IoT prototype
- [ ] Hardware architecture diagram and wiring record
- [x] Code repository with README
- [ ] Data files at an accessible link
- [ ] Demo video ≤ 5 min
- [ ] AI-use statement
- [ ] All links checked from a logged-out browser (repo is private: share or make public before submitting)
- [ ] Uploaded to Canvas and submission confirmed

## Status (8 Dec, 21:00)

Done:
- Mac-side state machine, local web UI, CSV logging (real and simulated data kept apart), 11 tests passing
- FireBeetle 2 ESP32-C6 firmware v1: line protocol, local safety stop, simulated motion, BOOT button as phone switch
- XIAO ESP32-S3 Sense checked (spare)

Not started: motors, ToF and IR sensors, buzzer, enclosure, data collection, report, video.

## Risks

1. **Sensing (40%) needs ~1 week of data from two sources; we have ~43 hours.** Start continuous logging tonight, report the real collection period, state the shortfall as a limitation. Never fill gaps with made-up data.
2. No motor power supply yet: the robot may only move in a bench test. The demo can show the full flow with simulated motion and a real phone sensor.
3. Repository is private: the marker must be able to open the code and data links.

## Priorities until the deadline

- P0: sensor reading, storage and networking; core Five More Minutes flow running
- P1: collect experimental data, save screenshots and test evidence; record the demo
- P2: enclosure, animation, UI polish, extra features
