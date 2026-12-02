# Evaluation report
240 scored responses (0 API errors excluded).

## Headline: does the model need the image, and does it use it?
| model | condition | task acc (95% CI) | pair acc (95% CI) | abstained |
|---|---|---|---|---|
| mock:noisy:0.8 | image | 54% (43%-64%) | 32% (20%-48%) | 0% |
| mock:noisy:0.8 | occluded | 35% (25%-46%) | 12% (5%-26%) | 0% |
| mock:noisy:0.8 | blind | 34% (24%-45%) | 18% (9%-32%) | 0% |

Best constant guess, macro over question types: 43%. Under 'evidence hidden' and 'no image' a calibrated model abstains; accuracy there should sit at or below the constant-guess line.

## By question type (image condition)
| model | question | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:noisy:0.8 | accessible | 64% (39%-84%) | 43% | 14 |
| mock:noisy:0.8 | count | 68% (47%-84%) | 45% | 22 |
| mock:noisy:0.8 | nearest | 42% (26%-61%) | 23% | 26 |
| mock:noisy:0.8 | reach | 44% (25%-66%) | 22% | 18 |

## By difficulty dial (image condition)
| model | difficulty | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:noisy:0.8 | 0.2 | 68% (47%-84%) | 55% | 22 |
| mock:noisy:0.8 | 0.5 | 59% (42%-74%) | 35% | 34 |
| mock:noisy:0.8 | 0.8 | 33% (18%-53%) | 8% | 24 |

## By drawing style (image condition)
| model | style | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:noisy:0.8 | cad | 54% (43%-64%) | 32% | 80 |

## Failure taxonomy (wrong image-condition answers)
| model | question | mistake | count |
|---|---|---|---|
| mock:noisy:0.8 | accessible | called a usable route unusable | 3 |
| mock:noisy:0.8 | accessible | ignored a narrow door | 2 |
| mock:noisy:0.8 | count | undercounted doors (off by one) | 6 |
| mock:noisy:0.8 | count | overcounted doors (off by one) | 1 |
| mock:noisy:0.8 | nearest | chose a farther exit | 11 |
| mock:noisy:0.8 | nearest | chose a blocked or locked exit | 4 |
| mock:noisy:0.8 | reach | ignored a blocked or locked door | 5 |
| mock:noisy:0.8 | reach | missed an open route | 5 |
