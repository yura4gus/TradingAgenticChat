/**
 * ════════════════════════════════════════════════════════════════════════════════
 *
 * R A T E X A I   —   U N I F I E D   D E S I G N   S Y S T E M   v 1 . 0
 *
 * Extracted from production codebase (dashboard-master)
 * Source files: _colors.scss, _text-size.scss, _media-queries.scss,
 * onboardingAiChat, steps, stepTransition, statusProtocol, footerChat,
 * AlphaLocatorBubbleMap (all subcomponents + v2 clustered graph).
 *
 * ════════════════════════════════════════════════════════════════════════════════
 *
 * PURPOSE
 * ───────
 * This is the SINGLE SOURCE OF TRUTH for every visual property in the RateXAI
 * design language. Hand this file to any Claude / developer to ensure pixel-
 * perfect consistency when building or restyling any RateXAI interface:
 * AI Chat, Event Graph, trading terminal, reports, widgets, etc.
 *
 * All values are EXPLICIT (hex colors, px sizes, exact CSS). No SCSS variables,
 * no abstract tokens — everything resolved to final computed values.
 *
 * ════════════════════════════════════════════════════════════════════════════════
 */

// ── §A1 COLOR PALETTE ───────────────────────────────────────────────────────

export const COLORS = {
  baseStrong:         "#11161b",
  baseStrongUp:       "#414e5e",
  baseStrongDown:     "#1d2732",
  baseStrongBack:     "#1b2b3e",
  baseWeak:           "#ffffff",
  baseWeakBack:       "#161d26",
  faintStrong:        "#353742",
  faintStrongDown:    "#626578",
  faintStrongUp:      "#848798",
  faintWeak:          "#f3f4f6",
  faintWeakDown:      "#a7abc3",
  faintWeakUp:        "#fbfbfc",
  accentStrong:       "#1c64f2",
  accentStrongDown:   "#1e429f",
  accentStrongBack:   "#0c2c7c",
  accentStrongUp:     "#5794fc",
  accentWeak:         "#e1effe",
  accentWeakDown:     "#c3dcf5",
  accentWeakUp:       "#f4f9ff",
  successStrong:      "#30fd82",
  successStrongBack:  "#8afd30",
  successStrongDown:  "#19bd5b",
  successStrongUp:    "#94ffbf",
  successWeak:        "#cfffe2",
  successWeakDown:    "#9cf3bf",
  successWeakUp:      "#eafff2",
  successWeakBack:    "#15392b",
  criticStrong:       "#ff495f",
  criticStrongBack:   "#502525",
  criticStrongDown:   "#c11a2e",
  criticStrongUp:     "#ffc6cc",
  criticWeak:         "#ffe0e4",
  criticWeakDown:     "#ffc3cb",
  criticWeakUp:       "#fff2f4",
  criticWeakBack:     "#2c141b",
  warningStrong:      "#ff9f44",
  warningStrongDown:  "#d17b29",
  warningStrongUp:    "#ffbe81",
  warningStrongBack:  "#50422a",
  warningWeak:        "#fdf6b2",
  warningWeakDown:    "#eece3f",
  warningWeakBack:    "#2c2117",
  warningWeakUp:      "#fffbd1",
  chartBlue:          "#1868ff",
  chartPurple:        "#e201e7",
  chartDarkPurple:    "#8e47cd",
  chartGreen:         "#19bd5b",
  chartRed:           "#da2c2c",
  chartYellow:        "#cbcd28",
  chartAqua:          "#22b08e",
  chartOrange:        "#ff9900",
  siteTraffic:        "#2cdab0",
  chartPink:          "#ff0099",
  ethereum:           "#6065ce",
  bsc:                "#ffbe16",
  complement:         "#901dea",
  complementStrongUp: "#b659ff",
  complementWeakDown: "#daacfe",
  lightSkyBlue:       "#95b8ff",
  sidebar:            "rgba(22, 29, 38, 0.7)",
  sidebarBannerText:  "rgba(28, 100, 242, 0.3)",
  mockupRed:          "#ed6a5e",
  mockupYellow:       "#f4bf4e",
  mockupGreen:        "#62c554",
  chatStepBg:         "#121820",
  chatStepBorderStart:"#703da3",
  chatStepBorderEnd:  "rgba(20, 54, 226, 0.2)",
  chatStepHoverBorderStart: "#ab58ff",
  chatStepGlowPurple: "rgba(144, 77, 255, 0.22)",
  chatStepGlowEdge:   "rgba(144, 77, 255, 0)",
  chatStepShadow:     "rgba(207, 95, 235, 0.1)",
  chatProgressFill:   "#5b0e97",
  chatProgressText:   "#f1dfff",
  chatAmbientCenter:  "#8f59f9",
  chatAmbientEdge:    "rgba(143, 89, 249, 0.04)",
} as const;

// ── §A3 TYPOGRAPHY ──────────────────────────────────────────────────────────

export const FONT_FAMILY = "'Work Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";

export const TEXT = {
  "xs-regular":   { fontSize: 12, lineHeight: "14px", fontWeight: 400 },
  "xs-medium":    { fontSize: 12, lineHeight: "14px", fontWeight: 500 },
  "xs-semibold":  { fontSize: 12, lineHeight: "14px", fontWeight: 600 },
  "xs-bold":      { fontSize: 12, lineHeight: "14px", fontWeight: 700 },
  "s-regular":    { fontSize: 14, lineHeight: "16px", fontWeight: 400 },
  "s-medium":     { fontSize: 14, lineHeight: "16px", fontWeight: 500 },
  "s-semibold":   { fontSize: 14, lineHeight: "16px", fontWeight: 600 },
  "s-bold":       { fontSize: 14, lineHeight: "16px", fontWeight: 700 },
  "m-regular":    { fontSize: 16, lineHeight: "20px", fontWeight: 400 },
  "m-medium":     { fontSize: 16, lineHeight: "20px", fontWeight: 500 },
  "m-semibold":   { fontSize: 16, lineHeight: "20px", fontWeight: 600 },
  "m-bold":       { fontSize: 16, lineHeight: "20px", fontWeight: 700 },
  "l-regular":    { fontSize: 18, lineHeight: "26px", fontWeight: 400 },
  "l-medium":     { fontSize: 18, lineHeight: "26px", fontWeight: 500 },
  "l-semibold":   { fontSize: 18, lineHeight: "26px", fontWeight: 600 },
  "l-bold":       { fontSize: 18, lineHeight: "26px", fontWeight: 700 },
  "xl-regular":   { fontSize: 22, lineHeight: "26px", fontWeight: 400 },
  "xl-medium":    { fontSize: 22, lineHeight: "26px", fontWeight: 500 },
  "xl-semibold":  { fontSize: 22, lineHeight: "26px", fontWeight: 600 },
  "xl-bold":      { fontSize: 22, lineHeight: "26px", fontWeight: 700 },
  "xxl-regular":  { fontSize: 24, lineHeight: "28px", fontWeight: 400 },
  "xxl-medium":   { fontSize: 24, lineHeight: "28px", fontWeight: 500 },
  "xxl-semibold": { fontSize: 24, lineHeight: "28px", fontWeight: 600 },
  "xxl-bold":     { fontSize: 24, lineHeight: "28px", fontWeight: 700 },
} as const;

// ── §A6 BREAKPOINTS ─────────────────────────────────────────────────────────

export const BREAKPOINTS = {
  mobileM:   450,
  tabletS:   600,
  tabletM:   834,
  tabletL:   900,
  tabletXl:  1040,
  laptopS:   1280,
  laptopM:   1440,
  desktopS:  1680,
  desktopM:  1920,
} as const;

// ── §A7 Z-INDEX ─────────────────────────────────────────────────────────────

export const Z_INDEX = {
  chatShell:      12,
  tooltip:        1000,
  filterFade:     2,
  stepContent:    1,
  stepBorder:     -1,
  skipButton:     5,
} as const;

// ── §A8 TRANSITIONS ────────────────────────────────────────────────────────

export const TRANSITIONS = {
  stepFade:       { duration: "400ms", easing: "cubic-bezier(0.4, 0, 0.2, 1)" },
  progressBar:    { property: "width", duration: "0.4s", easing: "ease-in-out" },
  uiHover:        { property: "opacity", duration: "0.2s", easing: "ease-in-out" },
  stepHover:      { property: "box-shadow, opacity", duration: "0.2s", easing: "ease" },
  graphOpacity:   { property: "opacity", duration: "0.3s", easing: "ease" },
  sentimentFlex:  { property: "flex", duration: "0.5s", easing: "ease" },
  buttonBg:       { property: "background", duration: "0.3s", easing: "ease" },
  labelColor:     { property: "color", duration: "0.2s", easing: "ease" },
} as const;

export default { COLORS, FONT_FAMILY, TEXT, BREAKPOINTS, Z_INDEX, TRANSITIONS } as const;
