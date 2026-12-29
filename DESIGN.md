# QuietNook design

Apply these documented reference details with the D2 brand override. One logical screen S1 contains a full-bleed room, decorative motion, contrast shade, header, clock and footer in that order. Keep the scene visible between clock and actions. Ready, focus, paused focus, overtime, break, paused break and complete are states. Track room, locale, mute, reading, faded controls, fault and open sheet separately.

| Role | Reference tokens and layout in CSS pixels |
|---|---|
| Base | #09262b, text #fff9ea, system sans 16, warm #ffd292 waveform 29, brand 18 semibold |
| Header | Top safe inset or 18 minimum, sides 5%, gap 8. Brand, Spaces chevron, target language, sound. Round 44 controls, 21 stroke icons. Glass #071f23a6 blur 14, café #301d12aa, library #111630ad. |
| Clock | Center at 26% height. Georgia or Times serif tabular lining figures, min(23vw,12vh), line 1.07, tracking −0.045em. Stage 14 beneath, interactive only in Ready. |
| Footer | Bottom safe inset or 2.8%. Primary 56 high, width at least min(52vw,245px), 17 semibold #342211 on #ffda9e. Mix circle 56, gap 12. Demo or End 14 below. Press scale 0.97. Audio retry above footer on #512719. |
| Sheets | Bottom center, width min(95%,420px), max height 94dvh, radius 26, padding 18 × 22, #102b2cf7 on dark blurred backdrop. Heading 19, close ×, labels 15. |
| Wide | Clock 39% and 20vh, header 10px by 4vw, footer 1%, main buttons 48, sheets centered. |

S1 opens P1 Spaces with three stacked scene previews (88 high or 17vh wide-layout height, radius 18, left shade, selected check and 2px amber inset). P2 Focus duration and P3 Break length use equal option pills, amber selection. P2 (Ready only) and P4 (below all five sliders, also mid-session) share one reading checkbox. P4 Sound mix shows the current five named rows in the candidate’s documented order (see [examples](docs/assets.md)) with 55% tracks. Changes apply live. Closing P4 stops Ready preview. Sheet dismissal leaves elapsed time intact.

Keep the place recognizable, the timer readable and movement quiet. The following crops, effects and parameters describe the prototype only. It uses cover cropping and shade gradients. Porch has a separate wide image, amber light, 170 rain strokes and 65 trailing beads clipped to the window. Café and library center at 58% vertically or 60% wide on a 941 × 1672 art plane. Both carry 64 golden motes. Café adds steam at the cup and four falling leaves. Library pulses lamplight slowly. Overlay opacity changes over 850 ms, controls over 650 ms. Canvas redraws roughly every 32 ms when enabled. Reduced motion freezes decoration and removes transitions.

## Native adaptations to check

QuietNook stays unchanged in VI and EN. At ≤384px the reference hides wordmark text and uses 5px gaps. At 320px the 288px inner row leaves 156px for Spaces after 29 + 88 + 15px of logo, controls and gaps. At 390px only 239px remains for brand plus Spaces before margins. Measure actual localized strings on device. Pending Owner choice, hide text earlier whenever the full name and longest place cannot fit. Keep the icon named QuietNook. Reflow controls to a second row if needed. Never shorten the brand or sacrifice controls. These are layout budgets, pending render checks.

Allow scrollable sheets, safe insets, wrapping labels, scalable digits including +100:00, 48dp Android and 44pt iOS target floors. Test large text at 200%, compact and wide, both languages. Check text contrast over each crop and transition (proposed 4.5 to 1 for ordinary text). Strengthen backing if needed. Use focus containment and return, spoken slider percentages, selected states, localized action names and phase announcements without per-second chatter. Keep controls available during assistive navigation. Hide decorative layers from traversal. Proposed stable testID values include S1.primary, P4.reading and P4.R1. Expose exact slider values. Exclude hidden digits from accessibility traversal and announce phase only. Wake faded controls before acting. Use normal screen timeout pending Owner choice.
