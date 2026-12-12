# MOB-1 · Half & Half

This [standalone mobile web example](half-and-half.html) came from the Product Designer's offline Paperclip answer. Open it in a browser. No account, server or external assets are needed.

Given a receipt for $12.51, when someone taps Split, Alex receives $6.26 and Sam receives $6.25. The form preserves invalid input, reports a correction and resets to the original sample. The first participant receives the odd cent.

Run `python examples/mobile/verify.py` from the repository with Playwright and Chromium installed. An optional existing directory argument saves screenshots. The checks cover simulated touch at 320, 390 and 430 CSS pixels, visible errors, correction, reset and horizontal overflow. Physical devices, assistive technology and native mobile builds need separate evidence.
