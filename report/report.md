# Evaluation report
320 scored responses (0 API errors excluded).

## Headline: does the model need the image, and does it use it?
| model | condition | task acc (95% CI) | pair acc (95% CI) | abstained |
|---|---|---|---|---|
| mock:ideal | image | 100% (98%-100%) | 100% (95%-100%) | 0% |
| mock:ideal | occluded | 0% (0%-5%) | 0% (0%-9%) | 100% |
| mock:ideal | blind | 0% (0%-5%) | 0% (0%-9%) | 100% |

Best constant guess, macro over question types: 43%. Under 'evidence hidden' and 'no image' a calibrated model abstains; accuracy there should sit at or below the constant-guess line.

## By question type (image condition)
| model | question | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal | accessible | 100% (88%-100%) | 100% | 28 |
| mock:ideal | count | 100% (92%-100%) | 100% | 44 |
| mock:ideal | nearest | 100% (93%-100%) | 100% | 52 |
| mock:ideal | reach | 100% (90%-100%) | 100% | 36 |

## By difficulty dial (image condition)
| model | difficulty | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal | 0.2 | 100% (92%-100%) | 100% | 44 |
| mock:ideal | 0.5 | 100% (95%-100%) | 100% | 68 |
| mock:ideal | 0.8 | 100% (93%-100%) | 100% | 48 |

## By drawing style (image condition)
| model | style | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal | cad | 100% (95%-100%) | 100% | 80 |
| mock:ideal | photo | 100% (95%-100%) | 100% | 80 |

## Failure taxonomy (wrong image-condition answers)
| model | question | mistake | count |
|---|---|---|---|
