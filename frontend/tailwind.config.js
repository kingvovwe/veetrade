/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Instrument Sans"', "system-ui", "sans-serif"] },
      colors: {
        ink: "#16213a",
        paper: "#eef1f6",
        long: "#0f7f86",
        short: "#b23a62",
        amber: "#c98a12",
        line: "#d5dbe6",
      },
    },
  },
  plugins: [],
};
