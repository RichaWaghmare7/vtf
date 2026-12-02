# Evaluation report
4 scored responses (0 API errors excluded).

## Headline: does the model need the image, and does it use it?
| model | condition | task acc (95% CI) | pair acc (95% CI) | abstained |
|---|---|---|---|---|
| mock:ideal (brief) | image | 100% (51%-100%) | 100% (34%-100%) | 0% |

Best constant guess, macro over question types: 50%. Under 'evidence hidden' and 'no image' a calibrated model abstains; accuracy there should sit at or below the constant-guess line.

## By question type (image condition)
| model | question | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal (brief) | nearest | 100% (51%-100%) | 100% | 4 |

## By difficulty dial (image condition)
| model | difficulty | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal (brief) | 0.2 | 100% (51%-100%) | 100% | 4 |

## By drawing style (image condition)
| model | style | task acc (95% CI) | pair acc | n |
|---|---|---|---|---|
| mock:ideal (brief) | cad | 100% (51%-100%) | 100% | 4 |

## Failure taxonomy (wrong image-condition answers)
| model | question | mistake | count |
|---|---|---|---|
