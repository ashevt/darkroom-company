# Interface changes

Start with the agreed user action. Keep the main action visible at phone and desktop widths. Include a recovery path for errors and a useful empty state where applicable.

Follow the existing layout in `public/index.html`. When the project includes `public/starter.css`, reuse its shadcn/ui tokens. That stylesheet is compiled. Put product-specific styles in a separate stylesheet. Tailwind classes absent from the compiled CSS need explicit styles. Keep the managed account route intact. Adapt placeholder copy and imagery to the product.

For references, first check [shadcn blocks](https://ui.shadcn.com/blocks) and [examples](https://ui.shadcn.com/examples). Compare interaction patterns in [The Component Gallery](https://component.gallery/components/). Record the relevant pattern and a source link if it changes a decision. Respect asset licenses.

For SaaS onboarding or dashboards, look at the free screens in [SaaSFrame](https://www.saasframe.io/). For feedback and transitions, consult [Design Spells](https://www.designspells.com/). Use public references only when browsing is available. Describe the useful behavior and implement it with the project components. Keep customer data out of searches. Full flows and MCP access may require a paid license.

PM and Designer agree on one observable success example before implementation. Reviewer checks the running result at mobile and desktop widths, including keyboard focus, overflow and the primary action. Record observed behavior, revision and any limitations. Report an untested view explicitly.

For mobile changes, involve Product Designer when the user flow or visual hierarchy changes. Name the target platform. Check a small and a large phone, long content, keyboard overlap, safe areas, touch targets, accessible labels, and recovery from a failed action. For a mobile browser test, record viewport, user action, observed result and remaining device checks. A native app needs separate device evidence.
