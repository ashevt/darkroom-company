---
name: darkroom-mobile-design
description: Design and critique an iOS, Android or mobile web flow across hand positions, text sizes, safe areas, keyboards and changing window sizes.
---

# Mobile design

## Start with the smallest useful interaction

Choose the platform, age range, language and physical situation from the brief. Draw the resting screen, first response and recovery state with the actual longest label. Keep the main task reachable with one hand. Put infrequent options behind a clear secondary action. Show the current selection and where Back leads.

Build a visual rhythm around the content. One readable title, one dominant object and one natural next action can be enough. For a browsing surface, let the next item peek into view if that clarifies scrolling. For a focused task, remove side trips. Avoid squeezing a desktop sidebar and miniature charts onto a phone.

## Follow the platform

- **iOS and iPadOS.** Use native navigation, controls, text styles and Dynamic Type. Aim for 44 pt hit areas in both dimensions. Keep the native back gesture and provide a visible way back. Let backgrounds reach the edge while controls respect the safe area. If using Liquid Glass, keep it in the navigation or control layer. Check readability over the brightest and busiest content with reduced transparency.
- **Android.** Choose layout by available window size. Respect system Back, keyboard and system bar insets on edge-to-edge screens. Aim for 48 dp touch targets. Preserve drafts, scroll and selection on rotation, fold or resize. A single-pane list can become a list and detail view on a wider window.
- **Mobile web.** This team targets 44 CSS px hit areas. Support browser Back, zoom, a changing viewport and the software keyboard. Check the last field and primary action with the keyboard open. Use suitable input types and autocomplete. Give controls room around the home indicator. Keep native and CSS units distinct.

## Make the interaction understandable

Give taps immediate feedback. Let a transition show where an object went, with a reduced-motion alternative. Offer a visible button for essential gestures and a non-color cue for errors. Check meaningful accessibility names and reading order. When text grows, stack controls before shrinking type. Preserve entered values after failure.

For children, derive reading level from the agreed audience. For early readers, demonstrate an action with the object itself, offer replay and let the child explore without a timer. Pair sound with visible feedback. Keep adult decisions behind the agreed parent flow. Use synthetic examples only. Have PM flag any unresolved age, privacy or parental-consent requirement.

## Example and evidence

**Given** a child has opened a drawing of a rain cloud, **When** they tap a falling drop, **Then** the drop lands in the puddle and a ring appears. With reduced motion the puddle changes in place. With sound off the change is still understandable. The tap leaves the child on the same page. Replay is available without reading instructions.

Inspect a compact and a wide phone, an enlarged text setting, and a resize during real work. For mobile web try 320, 390 and 430 CSS px. Use a tablet or split view when in scope. Compare screenshots with real content. Report the touch target measured, what survived Back and what got covered. Only claim native keyboard, screen reader, haptic or device checks on the runtime actually tested.

When online, consult [Apple layout](https://developer.apple.com/design/human-interface-guidelines/layout), [accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility), [materials](https://developer.apple.com/design/human-interface-guidelines/materials), [Android adaptive quality](https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-2), [window insets](https://developer.android.com/develop/ui/compose/system/insets).
