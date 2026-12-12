# MOB-1 · Half & Half

This [standalone mobile web example](half-and-half.html) came from the Product Designer's offline Paperclip answer. Open it in a browser. No account, server or external assets are needed.

Given a receipt for $12.51, when someone taps Split, Alex receives $6.26 and Sam receives $6.25. The form preserves invalid input, reports a correction and resets to the original sample. The first participant receives the odd cent.

Run `python examples/mobile/verify.py` from the repository with Playwright and Chromium installed. An optional existing directory argument saves screenshots. The checks cover simulated touch at 320, 390 and 430 CSS pixels, visible errors, correction, reset and horizontal overflow. Physical devices, assistive technology and native mobile builds need separate evidence.

## Pocket Tip

TIP-1 covers the approved synthetic bill example. Given a $12.50 bill with 15% selected, when the diner chooses 20%, then the total changes from $14.38 to $15.00. The browser check also exercises invalid input, recovery, half cents, keyboard focus, target sizes and three portrait widths. The offline [page](pocket-tip.html) preserves the exact reviewed output including its commented test. Run only reviewed content locally.

```sh
DARKROOM_CHROMIUM="$(command -v chromium)" .venv/bin/python examples/mobile/check_tip.py < examples/mobile/pocket-tip.html
```
