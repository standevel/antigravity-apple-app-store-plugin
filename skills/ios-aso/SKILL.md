---
name: ios-aso
description: Optimize Apple App Store listings for discoverability and conversion — iOS Title (30 chars), Subtitle (30 chars), Keyword Field (100 chars), Promotional Text (170 chars), Description (4000 chars), What's New notes, screenshot sizes, and localization strategy. Use when writing or auditing iOS App Store metadata.
---

# iOS App Store Optimization (ASO)

Use this skill when drafting, auditing, or localizing an **Apple App Store** product page.

## 1. Exact Apple Character Limits & Indexing Rules

Always verify character counts before delivering final copy:

| Field | Max Chars | Search Indexed? | Editable Without New Build? |
| :--- | :---: | :---: | :---: |
| **App Name (Title)** | 30 | **Yes (Highest weight)** | No |
| **Subtitle** | 30 | **Yes (High weight)** | No |
| **Keywords** | 100 | **Yes** | No |
| **Promotional Text** | 170 | No | **Yes (live anytime)** |
| **Description** | 4,000 | No (conversion & web SEO) | No |
| **What's New** | 4,000 | No | On version update |

## 2. Keyword Field Rules (100-Character Budget)

Follow Apple's indexing mechanics to maximize unique keyword combinations:
- **Comma-separated, no spaces after commas**: `bible,devotional,prayer,sermon,notes,hymns,study,journal`
- **Never duplicate words** already in the App Name, Subtitle, or Primary Category name (Apple combines terms across Title + Subtitle + Keywords automatically).
- **Use singular forms** in English (Apple stems singular/plural automatically in most cases).
- **Avoid**: spaces after commas, stop words (`a`, `the`, `for`, `and`, `app`, `free`), competitor trademarks (violates Guideline 4.1), or `#`/special symbols.
- **Cross-localization trick (US storefront)**: The US App Store indexes both `English (U.S.)` and `Spanish (Mexico)` metadata, effectively giving a second 30 + 30 + 100 character keyword set when localized thoughtfully.

## 3. High-Converting Copy Structure

1. **Title (≤ 30 chars)**: `BrandName: Core Value` or `BrandName – Primary Keyword`
2. **Subtitle (≤ 30 chars)**: Action-oriented complement covering secondary high-intent terms without repeating Title words.
3. **Promotional Text (≤ 170 chars)**: Highlight timely launches, seasonal events, or flagship new features; update anytime without waiting for App Review.
4. **Description (≤ 4,000 chars)**:
   - **First 3 lines (~255 chars)** appear above the "more" fold — lead with the strongest user outcome and social proof.
   - Use scannable uppercase section headers and short bullet points (`•`).
   - Clearly disclose auto-renewing subscriptions, free trials, and links to Privacy Policy & Terms of Use (required for Guideline 3.1.2).

## 4. Required Screenshot Sizes (App Store Connect)

Provide clean, benefit-led captions on the first 3 screenshots (visible in search results):
- **iPhone 6.9" Display** (mandatory — scales down to smaller iPhones): `1320 × 2868 px` (or `1290 × 2796 px` for 6.7")
- **iPad 13" Display** (mandatory if iPad is supported): `2064 × 2752 px` (or `2048 × 2732 px`)
- Keep status bars clean (9:41 AM, full signal/battery) and avoid showing Android UI elements or unapproved pricing claims.

## 5. Deliverable Format

When optimizing an iOS listing, output:
1. Title + exact character count (`X / 30`)
2. Subtitle + exact character count (`X / 30`)
3. Keyword field + exact character count (`X / 100`) and deduplication check
4. Promotional Text + exact character count (`X / 170`)
5. Full Description + What's New release notes
6. Suggested screenshot storyline (frames 1–6)
