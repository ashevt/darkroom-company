# MOB-1 · Half & Half

This [standalone mobile web example](half-and-half.html) came from the Product Designer's offline Paperclip answer. Open it in a browser. No account, server or external assets are needed.

Given a receipt for $12.51, when someone taps Split, Alex receives $6.26 and Sam receives $6.25. The form preserves invalid input, reports a correction and resets to the original sample. The first participant receives the odd cent.

Run `python examples/mobile/verify.py` from the repository with Playwright and Chromium installed. An optional existing directory argument saves screenshots. The checks cover simulated touch at 320, 390 and 430 CSS pixels, visible errors, correction, reset and horizontal overflow. Physical devices, assistive technology and native mobile builds need separate evidence.

## Pocket Tip

TIP-1 covers the approved synthetic bill example. Given a $12.50 bill with 15% selected, when the diner chooses 20%, then the total changes from $14.38 to $15.00. The browser check also exercises invalid input, recovery, half cents, keyboard focus, target sizes and three portrait widths. The offline [page](pocket-tip.html) preserves the exact reviewed output including its commented test. Run only reviewed content locally.

```sh
DARKROOM_CHROMIUM="$(command -v chromium)" .venv/bin/python examples/mobile/check_tip.py < examples/mobile/pocket-tip.html
```

## Pocket Tip 18%

TIP-2 adds one choice to the approved static sample. The [saved patch](tip-18.md) and the original page reproduce the browser-tested bytes. From the repository root, run the following in the test environment.

```sh
python -c 'from deploy.paperclip.trial import build; import sys; sys.stdout.write(build(open("examples/mobile/tip-18.md").read()))' > /tmp/tip2.html
sha256sum /tmp/tip2.html
DARKROOM_CHROMIUM="$(command -v chromium)" python examples/mobile/check_tip.py --tip18 < /tmp/tip2.html
```

The expected digest is `2e50119e8d9a823e8cefd3269d35faf0dd1f81d6d37571ddbdd2391b2f0fa6c5`. Use [the isolated runner](../../deploy/paperclip/trial.py) for newly generated code.

## Pocket Tip breakdown

TIP-3 starts from the TIP-2 page. The diner sees the tip above the total. A $0.25 bill at 18% rounds a half cent up to a $0.05 tip. An invalid bill clears both amounts. Open the [reviewed page](pocket-tip-breakdown.html) directly or run the browser check locally.

```sh
DARKROOM_CHROMIUM="$(command -v chromium)" python examples/mobile/check_tip.py --tip18 --breakdown < examples/mobile/pocket-tip-breakdown.html
```

The file preserves the reviewed bytes. SHA-256 is `fb24705664a901314186d3f6a5a722c10d868573fa3f312e28efda386218f46e`. See [the handoff record](../../journal/2026-12-12-breakdown.md) for the difference between assignment and recovery runs.
