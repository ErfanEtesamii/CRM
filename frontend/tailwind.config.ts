import type { Config } from "tailwindcss";

// Every colour comes from app/tokens.css (the AttendanceHub palette); components never use raw palette classes
// (scripts/no-raw-colors.mjs enforces it).
const v = (name: string) => `var(--${name})`;

export default {
  darkMode: ["class", '[data-theme="dark"]'],
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontWeight: { extrabold: "700", black: "700" },
      fontFamily: { sans: ['"Vazirmatn Variable"', "Tahoma", "sans-serif"] },
      colors: {
        bg: v("bg"), bg2: v("bg-2"), card: v("card"), card2: v("card-2"), field: v("field"),
        text: v("text"), hint: v("hint"), line: v("border"),
        ov: v("ov-06"), ov4: v("ov-04"), ov8: v("ov-08"), ov12: v("ov-12"),
        brand: { DEFAULT: v("brand"), soft: v("brand-soft"), on: v("on-brand") },
        accent: { DEFAULT: v("accent"), dark: v("accent-dark"), hi: v("accent-hi") },
        "on-accent": v("on-accent"), "on-solid": v("on-solid"),
        teal: { DEFAULT: v("accent-2"), soft: v("accent-2-soft") },
        success: { DEFAULT: v("green"), soft: v("green-soft"), solid: v("green-deco") },
        warning: { DEFAULT: v("orange"), soft: v("orange-soft") },
        danger: { DEFAULT: v("red-text"), soft: v("red-soft"), solid: v("red-solid") },
        info: { DEFAULT: v("info"), soft: v("info-soft") },
        purple: { DEFAULT: v("purple"), soft: v("purple-soft") },
        yellow: { DEFAULT: v("yellow"), soft: v("yellow-soft") },
        rail: { DEFAULT: v("rail"), text: v("rail-text"), active: v("rail-active-text"), hover: v("rail-hover"), on: v("rail-on"), fg: v("rail-fg") },
        scrim: v("scrim"),
      },
      borderColor: { DEFAULT: v("border") },
      ringColor: { DEFAULT: v("accent") },
      borderRadius: { sm: "4px", DEFAULT: "6px", md: "8px", lg: "8px", xl: "10px", "2xl": "10px", "3xl": "10px" },
      boxShadow: { sm: v("shadow-1"), DEFAULT: v("shadow-1"), md: v("shadow-2"), lg: v("shadow-2"), xl: v("shadow-2"), pop: v("lift-pop"), lift: v("lift-sm") },
      transitionTimingFunction: { out: "cubic-bezier(.2,.8,.2,1)" },
      keyframes: {
        shimmer: { "100%": { transform: "translateX(-100%)" } },
        rise: { from: { opacity: "0", transform: "translateY(8px)" }, to: { opacity: "1", transform: "none" } },
        pop: { from: { opacity: "0", transform: "scale(.97)" }, to: { opacity: "1", transform: "none" } },
        slide: { from: { transform: "translateX(100%)" }, to: { transform: "none" } },
      },
      animation: { shimmer: "shimmer 1.4s infinite", rise: "rise .3s cubic-bezier(.2,.8,.2,1)", pop: "pop .3s cubic-bezier(.2,.8,.2,1)", slide: "slide .3s cubic-bezier(.2,.8,.2,1)" },
    },
  },
  plugins: [],
} satisfies Config;
