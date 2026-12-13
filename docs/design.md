# How to review a design from Darkroom

Give [Product Designer](../roles/designer.md) the audience, a real task, one acceptance example and the platform. Include existing visual references when authorized. Ask for the screen after the action as well as the starting state. Use the smallest amount of project context that makes the decision possible.

| Work | What the designer opens | What to look for |
| --- | --- | --- |
| Web product | [Frontend Design](../deploy/paperclip/skills/frontend-design/SKILL.md) and optional Vercel Web Design Guidelines | A useful working surface, legible hierarchy and a path back to the previous selection |
| Phone or tablet | [Mobile Design](../deploy/paperclip/skills/darkroom-mobile-design/SKILL.md) | Reachable controls, readable type and continuity through resize, Back and keyboard changes |
| Illustration or photography | [Art Direction](../deploy/paperclip/skills/darkroom-art-direction/SKILL.md) | One clear visual idea, continuity with prior assets and a usable crop in the real layout |
| Final screen | [Interface Review](../deploy/paperclip/skills/darkroom-interface-review/SKILL.md) | A rendered revision, interaction evidence and remaining uncertainty |

## Three repeatable review briefs

Run each brief in a fresh issue. Use the same content, viewport, model and time allowance when comparing two instruction versions. Keep image generation off unless the project explicitly funds it. Use approved sample assets for a visual comparison.

1. **A child explores rain.** Show a young reader why puddles ripple. The first action must be understandable without reading. With sound off and motion reduced, tapping a drop still produces an obvious change. Check that replay works without leaving the scene. Show the exact frame that communicates cause and effect. A real child usability study requires a separate plan.
2. **A support agent resumes work.** Filter a long orders list, open an item, simulate a failed edit and return. The input survives the failure. Back restores the filter, scroll position and focus. Compare the wide working layout with the narrow detail view. Include a long localized name and a zero-result filter.
3. **One illustration across two placements.** Use a raindrop and its reflection in a 4:5 story cover and a 16:9 banner. Inspect at thumbnail size with the final heading. The drop, reflection and space between them must remain visible. If a center crop loses the reflection, show a better focal point or alternative framing. Preserve texture and lighting across the series.

For a comparison, hide which version produced each candidate. Have the reviewer try the task before reading the explanation. Record the first element they noticed, what they tried, where they hesitated and whether the action worked. Reject broken interactions, inaccessible content and inaccurate imagery. For the remaining candidates, pick the design whose distinctive detail best helps the task. Cite the specific frame and observation. Keep a tie if the evidence is inconclusive.

## Sources reviewed on December 13, 2026

| Source | Decision it informed |
| --- | --- |
| [Apple Design Awards 2026](https://developer.apple.com/design/awards/) | Sago Mini Jinja’s Garden demonstrates interaction without required reading. Tide Guide makes the data itself the main visual feature. Use the principles and create original assets. |
| Apple HIG on [layout](https://developer.apple.com/design/human-interface-guidelines/layout), [typography](https://developer.apple.com/design/human-interface-guidelines/typography), [accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility) and [materials](https://developer.apple.com/design/human-interface-guidelines/materials) | Respect safe areas, support Dynamic Type and reserve glass for controls and navigation. Use 44 pt as the team's iOS target. |
| Android on [adaptive quality](https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-2), [insets](https://developer.android.com/develop/ui/compose/system/insets) and [touch targets](https://developer.android.com/guide/topics/ui/accessibility/apps) | Adapt by window size, check system and keyboard overlap and aim for 48 dp. The quality page was updated December 4, 2026 and the latter two pages December 9. |
| [Anthropic Frontend Design](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/frontend-design) and [Vercel Web Interface Guidelines](https://vercel.com/design/guidelines) | Start with subject-specific compositions. Test keyboard recovery, loading states, gestures and navigation history. |
| [WCAG 2.2](https://www.w3.org/TR/WCAG22/) and the [WAI image decision tree](https://www.w3.org/WAI/tutorials/images/decision-tree/) | Check contrast, resizing, reflow and visible focus. Choose alt text by the image's purpose. The 44 CSS px mobile web target is a team preference. |
| [OpenAI image prompting](https://developers.openai.com/api/docs/guides/image-prompting), [web.dev responsive crops](https://web.dev/learn/images/prescriptive) and [Composio Higgsfield MCP](https://docs.composio.dev/toolkits/higgsfield_mcp) | Name the composition and invariants, inspect the actual crop, validate the live tool schema and request a price before generating. |

These are reference points for human review. The executable checks verify distribution and the structure of the quote example. They cannot determine whether an image or screen works for its audience.
