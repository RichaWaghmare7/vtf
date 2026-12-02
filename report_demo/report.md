# Evaluation report
2400 scored responses (0 API errors excluded).

## Headline: does the model need the image, and does it use it?
| model | condition | task acc (95% CI) | pair acc (95% CI) | abstained |
|---|---|---|---|---|
| mock:guesser | image | 32% (26%-38%) | 10% (6%-17%) | 0% |
| mock:guesser | occluded | 40% (32%-49%) | 13% (7%-24%) | 0% |
| mock:guesser | blind | 35% (27%-44%) | 18% (11%-30%) | 0% |
| mock:ideal | image | 100% (98%-100%) | 100% (97%-100%) | 0% |
| mock:ideal | occluded | 0% (0%-3%) | 0% (0%-6%) | 100% |
| mock:ideal | blind | 0% (0%-3%) | 0% (0%-6%) | 100% |
| mock:noisy:0.6 | image | 44% (38%-50%) | 20% (14%-28%) | 0% |
| mock:noisy:0.6 | occluded | 40% (32%-49%) | 13% (7%-24%) | 0% |
| mock:noisy:0.6 | blind | 35% (27%-44%) | 18% (11%-30%) | 0% |
| mock:noisy:0.85 | image | 63% (57%-69%) | 43% (35%-52%) | 0% |
| mock:noisy:0.85 | occluded | 40% (32%-49%) | 13% (7%-24%) | 0% |
| mock:noisy:0.85 | blind | 35% (27%-44%) | 18% (11%-30%) | 0% |
| mock:prior | image | 41% (35%-47%) | 0% (0%-3%) | 0% |
| mock:prior | occluded | 41% (32%-50%) | 0% (0%-6%) | 0% |
| mock:prior | blind | 41% (32%-50%) | 0% (0%-6%) | 0% |

Best constant guess, macro over question types: 43%. Under 'evidence hidden' and 'no image' a calibrated model abstains; accuracy there should sit at or below the constant-guess line.

## By question type (image condition)
| model | question | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:guesser | accessible | 46% (33%-60%) | 25% | 48 |
| mock:guesser | count | 19% (11%-30%) | 0% | 64 |
| mock:guesser | nearest | 19% (12%-30%) | 0% | 72 |
| mock:guesser | reach | 50% (37%-63%) | 21% | 56 |
| mock:ideal | accessible | 100% (93%-100%) | 100% | 48 |
| mock:ideal | count | 100% (94%-100%) | 100% | 64 |
| mock:ideal | nearest | 100% (95%-100%) | 100% | 72 |
| mock:ideal | reach | 100% (94%-100%) | 100% | 56 |
| mock:noisy:0.6 | accessible | 46% (33%-60%) | 17% | 48 |
| mock:noisy:0.6 | count | 53% (41%-65%) | 25% | 64 |
| mock:noisy:0.6 | nearest | 36% (26%-48%) | 17% | 72 |
| mock:noisy:0.6 | reach | 43% (31%-56%) | 21% | 56 |
| mock:noisy:0.85 | accessible | 75% (61%-85%) | 50% | 48 |
| mock:noisy:0.85 | count | 72% (60%-81%) | 56% | 64 |
| mock:noisy:0.85 | nearest | 50% (39%-61%) | 28% | 72 |
| mock:noisy:0.85 | reach | 61% (48%-72%) | 43% | 56 |
| mock:prior | accessible | 50% (36%-64%) | 0% | 48 |
| mock:prior | count | 34% (24%-47%) | 0% | 64 |
| mock:prior | nearest | 33% (24%-45%) | 0% | 72 |
| mock:prior | reach | 50% (37%-63%) | 0% | 56 |

## By difficulty dial (image condition)
| model | difficulty | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:guesser | 0.2 | 39% (28%-50%) | 11% | 72 |
| mock:guesser | 0.5 | 23% (15%-33%) | 9% | 88 |
| mock:guesser | 0.8 | 35% (25%-46%) | 10% | 80 |
| mock:ideal | 0.2 | 100% (95%-100%) | 100% | 72 |
| mock:ideal | 0.5 | 100% (96%-100%) | 100% | 88 |
| mock:ideal | 0.8 | 100% (95%-100%) | 100% | 80 |
| mock:noisy:0.6 | 0.2 | 64% (52%-74%) | 39% | 72 |
| mock:noisy:0.6 | 0.5 | 43% (33%-54%) | 23% | 88 |
| mock:noisy:0.6 | 0.8 | 28% (19%-38%) | 0% | 80 |
| mock:noisy:0.85 | 0.2 | 81% (70%-88%) | 72% | 72 |
| mock:noisy:0.85 | 0.5 | 59% (49%-69%) | 36% | 88 |
| mock:noisy:0.85 | 0.8 | 52% (42%-63%) | 25% | 80 |
| mock:prior | 0.2 | 47% (36%-59%) | 0% | 72 |
| mock:prior | 0.5 | 41% (31%-51%) | 0% | 88 |
| mock:prior | 0.8 | 35% (25%-46%) | 0% | 80 |

## By drawing style (image condition)
| model | style | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:guesser | cad | 32% (24%-40%) | 10% | 120 |
| mock:guesser | scan | 32% (24%-40%) | 10% | 120 |
| mock:ideal | cad | 100% (97%-100%) | 100% | 120 |
| mock:ideal | scan | 100% (97%-100%) | 100% | 120 |
| mock:noisy:0.6 | cad | 44% (36%-53%) | 20% | 120 |
| mock:noisy:0.6 | scan | 44% (36%-53%) | 20% | 120 |
| mock:noisy:0.85 | cad | 63% (54%-71%) | 43% | 120 |
| mock:noisy:0.85 | scan | 63% (54%-71%) | 43% | 120 |
| mock:prior | cad | 41% (32%-50%) | 0% | 120 |
| mock:prior | scan | 41% (32%-50%) | 0% | 120 |

## Failure taxonomy (wrong image-condition answers)
| model | question | mistake | count |
|---|---|---|---|
| mock:guesser | accessible | ignored a narrow door | 14 |
| mock:guesser | accessible | called a usable route unusable | 12 |
| mock:guesser | count | overcounted doors (off by one) | 18 |
| mock:guesser | count | undercounted doors (off by one) | 16 |
| mock:guesser | count | undercounted doors | 14 |
| mock:guesser | count | overcounted doors | 4 |
| mock:guesser | nearest | chose a farther exit | 32 |
| mock:guesser | nearest | chose a blocked or locked exit | 26 |
| mock:guesser | reach | missed an open route | 18 |
| mock:guesser | reach | ignored a blocked or locked door | 10 |
| mock:noisy:0.6 | accessible | ignored a narrow door | 14 |
| mock:noisy:0.6 | accessible | called a usable route unusable | 12 |
| mock:noisy:0.6 | count | undercounted doors (off by one) | 22 |
| mock:noisy:0.6 | count | overcounted doors (off by one) | 8 |
| mock:noisy:0.6 | nearest | chose a farther exit | 34 |
| mock:noisy:0.6 | nearest | chose a blocked or locked exit | 12 |
| mock:noisy:0.6 | reach | ignored a blocked or locked door | 16 |
| mock:noisy:0.6 | reach | missed an open route | 16 |
| mock:noisy:0.85 | accessible | called a usable route unusable | 6 |
| mock:noisy:0.85 | accessible | ignored a narrow door | 6 |
| mock:noisy:0.85 | count | undercounted doors (off by one) | 12 |
| mock:noisy:0.85 | count | overcounted doors (off by one) | 6 |
| mock:noisy:0.85 | nearest | chose a farther exit | 24 |
| mock:noisy:0.85 | nearest | chose a blocked or locked exit | 12 |
| mock:noisy:0.85 | reach | ignored a blocked or locked door | 12 |
| mock:noisy:0.85 | reach | missed an open route | 10 |
| mock:prior | accessible | ignored a narrow door | 24 |
| mock:prior | count | undercounted doors (off by one) | 22 |
| mock:prior | count | undercounted doors | 18 |
| mock:prior | count | overcounted doors (off by one) | 2 |
| mock:prior | nearest | chose a farther exit | 34 |
| mock:prior | nearest | chose a blocked or locked exit | 14 |
| mock:prior | reach | ignored a blocked or locked door | 28 |
