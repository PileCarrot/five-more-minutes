# Camera experiment: working vs watching videos

**Status: preliminary run, 8–9 Dec 2026.** More data (longer work segments, different lighting) planned for 9 Dec.

## Question
Can the laptop camera tell "working" from "watching videos" for this one user, and from which cues?

## Protocol
- `python -m fmm.collect --save-faces`; the user types `w` / `v` / `o` live to label the activity.
- Same seat and desk light; work and video segments alternated.
- Every 2 s: faces in frame, largest-face width (closeness) and centre (head movement), smiles inside the face (OpenCV Haar smile cascade), mean brightness. Face crops (64×64 grey) kept only on the user's machine.
- Per-minute features: presence, face width, sd of face width, median head movement (face widths / s), share of frames with a smile.
- Evaluation: logistic regression, tested on recording segments it never saw (k-th work segment paired with k-th video segment). Control: the same model on brightness only.

## Data in this run
| label | segments | minutes | 1-min windows |
|---|---|---|---|
| video | 3 | 37.6 + 20.5 + 11.4 | 71 |
| work | 3 main (+ short fragments) | 7.5 + 24.5 (+ ~7 in fragments) | 45 |

## Results (behaviour model, camera log only)
| feature (mean per minute) | work | video |
|---|---|---|
| in front of camera | 75 % | 97 % |
| face width (closer = larger) | 338 px | 393 px |
| distance variation (sd of face width) | 40 px | 22 px |
| head movement | 2.7 % face width / s | 1.2 % / s |
| frames with a smile | 7 % | 43 % |

- Balanced accuracy on unseen segments: **71 %** (folds 65 / 86 / 63 %). Brightness-only control: **46 %** (chance 50 %).
- Largest model weights toward "video": smile rate (+1.39), then less head movement (−0.74).
- Smile rate across all frames: work 8.3 %, video 43.5 %.

Figure: `report/figures/prelim/fig7_camera_experiment_2026-12-08.png`. The face-image (HOG) model runs on the user's Mac only (needs the private crops).

## Caveats
- Small sample: one evening, work segments partly short; one user.
- The Haar smile detector is not validated here: open mouth or talking can count as a smile, so absolute smile rates are likely high; the work/video gap is the meaningful part.
- Lighting was nearly constant; tomorrow's runs vary the room light on purpose to test robustness (the brightness control should stay near chance).
- Labels are self-reported live; "work" includes reading and talking, not only typing.

## Design implication (so far)
Camera behaviour is a usable *supporting* signal (~70 %), not a reliable judge on its own. Screen/app data says *what* is on screen; the camera adds *whether and how* the user is engaged. This supports keeping the robot's core interaction voluntary (dock the phone) rather than automated surveillance.
