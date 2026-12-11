import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Vazirmatn Variable"', "Tahoma", "sans-serif"] },
      colors: {
        brand: { DEFAULT: "#9a3412", soft: "#fff7ed", dark: "#7c2d12" },
      },
    },
  },
  plugins: [],
} satisfies Config;
