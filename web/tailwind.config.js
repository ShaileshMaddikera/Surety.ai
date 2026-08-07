/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ground: "var(--ground)",
        record: "var(--record)",
        ink: "var(--ink)",
        annotation: "var(--annotation)",
        rule: "var(--rule)",
        oxblood: "var(--oxblood)",
        brass: "var(--brass)",
        verdigris: "var(--verdigris)",
      },
      fontFamily: {
        display: ["Spectral", "Georgia", "serif"],
        body: ["Public Sans", "system-ui", "sans-serif"],
        data: ["IBM Plex Mono", "monospace"],
      },
      borderRadius: {
        DEFAULT: "2px",
      },
    },
  },
  plugins: [],
};
