# QuietNook asset register

Historical prototype (excluded from this repository), reviewed 2026-12-29. Decoded image payloads in document order, SHA-256.

| Asset | Format, dimensions, bytes | Digest |
|---|---|---|
| Porch portrait | JPEG 911×1727 567435 | f429370a5c0127042ac1e5608198934c5b8efab574b02ed928b4d6e360d6f8b9 |
| Porch wide | JPEG 1914×822 537709 | 2096fc3eaf3eb6595854941e8891c7b8973aca979f1c647edb047ab563024afe |
| Café | PNG 941×1672 2693115 | 0e334e80857ac889af86c03335e9abb35bce8265daf509843379580a60103706 |
| Library | PNG 941×1672 2482311 | c692e57174728ea4e30177956f5d033249ac05f55b8caa6bcf89be79437f1233 |

Inline SVG paths provide mark and icons. Thumbnails reuse room imagery. Canvas supplies motion. Fonts are system references. Inspection of the embedded PNG caBX chunks found C2PA creation assertions for ChatGPT gpt-image, trainedAlgorithmicMedia, café 2026-12-29 15:42:10 UTC and library 15:42:34 UTC, with OpenAI signer information and distinct manifest UUIDs. This is metadata evidence of AI generation. Signature trust and account ownership were not verified.

**Porch production evidence.** Neither JPEG contains equivalent C2PA attribution. The original generation record documents two generated PNGs and their portrait and wide conversions. Repeating each conversion independently with macOS sips, JPEG format and formatOptions 91, reproduced the corresponding embedded JPEG byte for byte. Both output SHA-256 values match the table. This establishes the production chain from the recorded PNGs without inferring a generator model from the JPEGs.

**Rights remain unresolved.** Reproduction and metadata establish no permission. Obtain Owner confirmation of source accounts, commercial use and redistribution rights for all four and acceptance of embedded identifiers before private transfer or retention in shared history. These checks apply if reusing the prototype material. Before release obtain author and usage records for art, icons and synthesis implementation, review native font substitutions and brand rights, prepare launcher and store artwork, and get Owner review of changed crops or replacements.

## Example layer recipes only

[D7](context.md) leaves all artwork, recordings, production techniques, sound identities, mix defaults and effect parameters open. Preserve five independently adjustable controls per room. Record selected roles, bilingual labels, defaults and response profiles for each candidate before evaluating it.

All sliders use **0–100 inclusive, step 1**. Defaults are control values. Each room restarts its slot order at 1. The HTML synthesizes sound using an eight-second random stereo buffer, filters, oscillators, panning and envelopes. There are no supplied recordings or songs.

| ID | English | Vietnamese | Default | Character and recurring spacing |
|---|---|---|---:|---|
| R1 | Soft rain | Mưa nhẹ | 64 | Two continuous noise bands |
| R2 | Roof patter | Mưa trên mái | 38 | Scattered hits 15–100 ms |
| R3 | Leaves | Gió qua lá | 33 | Two beds, modulation every 1.8 s |
| R4 | Fan | Quạt máy | 12 | Low beds and steady motor |
| R5 | Drops | Giọt nước | 47 | Close drips 0.54–4.14 s |
| C1 | Murmur | Tiếng trò chuyện | 65 | Bed and clustered swells 0.18–0.56 s |
| C2 | Cups | Tách sứ | 40 | Ring and tap 6–19 s |
| C3 | Espresso steam | Vòi hơi | 45 | Paired sweeps 9.5–21.5 s |
| C4 | Birds | Chim hót | 40 | Short chirp groups 4.2–14.2 s |
| C5 | Room tone | Trong quán | 60 | Two steady beds |
| L1 | Pages | Lật trang | 58 | Two rustles 7–23 s |
| L2 | Pencil | Bút chì | 44 | Nine strokes 4.2–13.4 s |
| L3 | Wood | Gỗ kêu | 46 | Creak cluster 11–28 s |
| L4 | Clock | Đồng hồ | 34 | Alternating tick every second |
| L5 | Room hush | Phòng yên | 70 | Two continuous beds |

Prototype example only. Café and library scattered events first fire after 0.4–1.3 s. Slot gain is (value/100)^1.5, multiplied during break including pause by [0.52, 0.36, 1.8, 0.6, 0.8] in order across every room. Gain smoothing time constants are 380 ms per layer and 140 ms on master. Active master target 0.68 feeds a compressor. Mute and idle without preview target zero. Scene bus fades in over 750 ms, outgoing timers cancel immediately, bus reaches zero at 720 ms, sources stop at 750 ms and disconnect at 800 ms. Boundary cues bypass layer controls through master. Two completion pulses begin 560 ms apart. The reference sets no compressor parameters. One optional measurement trial uses a native limiter with post-processing peak at or below −1 dBFS, including the boosted third break slot. Require listening approval before accepting any tonal change. Validate native output levels, headroom, transient peaks and cleanup independently before listening review.
