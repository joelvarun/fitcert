# fitcert

Calibrated width reserves for translated UI labels, measured in shaped pixels against the 76 language parallel corpus that Windows already ships.

## The problem

You lay out a dialog in English. "Settings" is 43 pixels wide, so you give the control 120 and move on. Six weeks later the Russian build comes back and the label is clipped.

The two defences in common use are both guesses:

- **Pseudo-localization.** Pad every English string by a fixed percentage, usually 30 or 40, and look for clipping. One constant for every language and every string.
- **The published expansion table.** Allow 200 percent growth for strings under 10 characters, 100 percent up to 20, and so on down to 30 percent past 70 characters. The allowance is keyed on the English character count.

Neither is measured, and both get the shape of the problem wrong. Character count is the wrong variable: at the same point size, 10 characters of Chinese are wider than 10 of English while 30 characters of Thai are narrower than 30 of English. And a single global allowance has to be set by the worst language, so it overspends on every other one.

The reason nobody calibrates this is that it looks like you would need a parallel corpus of real UI strings in dozens of languages. Every Windows machine already has one.

## What this does

Windows keeps every localized resource DLL for a component side by side in the component store. Those copies share one resource id space, so reading the RT_STRING table out of each language yields real shipped UI strings aligned by meaning. This repository turns that into a width model:

1. Scans the WinSxS component store for components that ship in 70 or more languages and reads their string tables through the Windows loader.
2. Keeps only the string ids present in every language, so each comparison is a genuine translation pair.
3. Measures the shaped advance width of each string in pixels with HarfBuzz, using the face Windows itself uses for that language (Segoe UI, Yu Gothic UI, Nirmala UI, Leelawadee UI and the rest), resolved by name out of the font collection.
4. Fits a split conformal quantile of the expansion ratio per target language and English width bucket, pooling neighbouring buckets until the sample can support the requested level, and makes the result monotone in width without lowering any cell.
5. Answers the only question a UI engineer actually has: how much width does this label need so that it still fits in every language you ship.

The calibration carries a distribution free coverage guarantee, which is what makes it a certificate rather than another rule of thumb.

## Why it is interesting

- **The corpus is free and nobody uses it.** 141,234 aligned (string, language) pairs across 76 languages, extracted in about 15 seconds from a stock Windows install, with no downloads and no translation memory.
- **It reframes the metric.** A rule tuned to average coverage is free to abandon whole locales: the languages that expand most absorb nearly all the overflow, so the average looks fine while Tamil breaks. Every number here is scored on the worst language.
- **It refuses to compare at unequal reliability.** Width is only meaningful at a fixed overflow rate, so each rule is swept across levels to trace its own frontier, and the comparison is read off a point that every rule actually reaches. Nothing is extrapolated past the end of a curve.
- **The measurement is checked against the operating system.** HarfBuzz advance widths agree with the GDI text metrics to a median of 0.09 percent over 3,048 strings in 8 faces.

## Architecture

FigJam board: https://www.figma.com/board/xrQFtdK47Bs9xrBKWKZb4A

The diagram shows the path from the Windows component store through alignment, shaping and conformal calibration to the fit check, with the held out evaluation branch that produces the results below.

```mermaid
graph TD
  A["WinSxS resource DLLs, 9 components x 76 languages"] --> B["Align string ids present in every language"]
  B --> C["Shape with HarfBuzz at 12 px per em, per language UI face"]
  C --> D["Expansion ratio per pair"]
  D --> E["Conformal quantile per language and width bucket"]
  E --> F["calibration.json, fitcert check"]
  D --> G["Leave one component out, matched at equal worst language overflow"]
  G --> H["docs/before_after.png"]
```

## Results

![Before vs After](docs/before_after.png)

The metric is the mean width a rule has to reserve per label, at a reliability every rule is held to equally: no more than 1.00 percent of translations overflow in any one of the 76 languages.

| Rule | Mean reserve | vs fitcert |
|---|---|---|
| Fixed pad, pseudo-localization | 531.8 px | 1.91x |
| Per language constant (ablation) | 420.8 px | 1.51x |
| fitcert, per script only (ablation) | 386.4 px | 1.39x |
| Expansion table, published guidance | 380.6 px | 1.37x |
| **fitcert** | **278.3 px** | 1.00x |

Taking the baseline as the published expansion table, which is the better of the two things people actually use, calibrating on the corpus cuts the width that has to be reserved from 380.6 px to 278.3 px, a factor of 1.37, with no loss of reliability. Against a fixed pseudo-localization pad the factor is 1.91.

Two details make the comparison fair rather than flattering. First, every rule is calibrated on eight components and scored on the ninth, so no number comes from strings the rule was fitted to. Second, the matched operating point of 1.00 percent is chosen as the tightest level that every rule reaches on held out data, and widths are interpolated strictly inside each measured frontier, so a rule whose frontier stops short is never quoted past its end.

The ablations locate where the result comes from. Conditioning on the target language alone costs 420.8 px and conditioning on script and width costs 386.4 px, against 278.3 px for language and width together. Neither variable is sufficient on its own.

The honest limit is at the tight end of the curve. fitcert reaches 0.639 percent worst language overflow and no further, because certifying a level of 1 minus alpha needs roughly 1 over alpha calibration points per cell and the corpus runs out. The fixed pad, spending 717.9 px, reaches 0.107 percent. If you need better than about half a percent, this corpus is too small, and the answer is more components rather than a different rule.

## How to run it

Requires Windows, because it reads the local component store and the system fonts, and Python 3.9 or newer.

```
pip install -r requirements.txt
```

Reproduce the figure and the table end to end, roughly 90 seconds, of which about 20 is reading WinSxS:

```
python scripts/run_benchmark.py --rebuild
python scripts/make_chart.py
```

Check the width measurement against the Windows text stack:

```
python scripts/verify_widths.py
```

Calibrate a model and check your own strings:

```
python -m fitcert fit
python -m fitcert check "Settings" --width 200
```

check exits non zero when any language overflows the width you pass, so it drops into a build or a pre-commit hook as a layout regression gate.

## Example output

Calibration over the full corpus:

```
calibrated on 141234 pairs across 76 languages at target 0.990
```

A short label, with 200 px of control to spend:

```
> python -m fitcert check "Settings" --width 200
english: "Settings"
measured width: 42.6 px at 12 px per em (Segoe UI)
width bucket: 2, calibration target: 99.0% per language

reserve 155.7 px to hold every one of the 76 calibrated languages
  binding language: ru-ru (x3.653)

widest five:
  ru-ru    x3.653    155.7 px
  ml-in    x3.623    154.5 px
  ta-in    x3.431    146.3 px
  bg-bg    x3.381    144.2 px
  ka-ge    x3.251    138.6 px
narrowest five:
  km-kh    x1.848     78.8 px
  is-is    x1.837     78.3 px
  pa-in    x1.828     77.9 px
  hi-in    x1.782     76.0 px
  en-gb    x1.172     50.0 px

fits: all 76 languages are within 200 px
```

A 3.65x reserve on an 8 character string looks extreme until you read the corpus. Microsoft's own shipped translation of the accessibility label "Horizontal Large Increase" (25 characters, 134 px) into Russian runs to 73 characters and 456 px, a measured 3.40x on a string that the published table would have allowed 60 percent for.

Width measurement checked against the operating system:

```
compared 3048 strings across 8 faces
face                         n   median dev  p95 abs dev
Ebrima                      40       -0.15%        5.30%
Leelawadee UI               80        0.48%        5.30%
Malgun Gothic               40       -0.04%        5.02%
Microsoft JhengHei UI       40        0.00%        2.81%
Microsoft YaHei UI          40        0.00%        2.78%
Nirmala UI                 480       -0.05%        9.96%
Segoe UI                  2288       -0.19%        9.96%
Yu Gothic UI                40        0.37%        5.30%
ALL                       3048       -0.09%        9.96%
```

## Layout

```
fitcert/
  rsrc.py       RT_STRING extraction through the Windows loader
  corpus.py     component store discovery and cross language alignment
  shape.py      per language UI face selection and HarfBuzz widths
  measure.py    builds the measured width table
  model.py      split conformal reserve, bucket pooling, monotone envelope
  baselines.py  fixed pad, published expansion table, per language ablation
  evaluate.py   leave one component out scoring at matched reliability
  cli.py        fit and check
scripts/
  run_benchmark.py  sweeps the frontier and writes docs/results.json
  make_chart.py     renders docs/before_after.png
  verify_widths.py  cross checks HarfBuzz against the GDI metrics
```

## Notes and limits

- The corpus is Microsoft's own localization of Windows shell components. It is professional translation of short UI strings, which is the right distribution for UI labels and the wrong one for prose.
- Widths are advance widths at a 12 px em with no wrapping, which is the right model for a single line label and not for a wrapped paragraph.
- 2,213 of 273,731 measured pairs were dropped because the Windows UI face for that language could not render the string. They are reported rather than silently skipped.
- The nine components are the ones in the local component store that ship in 70 or more languages. A machine with more language packs installed will find more.
